"""Controlled external FAC/pfac compute backend for the Atomic Data Hub.

Only allow-listed templates are generated from validated task configuration; no
shell text or arbitrary command lines are accepted from catalog/UI data. All FAC
outputs remain unvalidated theoretical research candidates.
"""
# ruff: noqa: E501

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from .models import FacTaskConfig, FacTaskResult, FileIdentity
from .registry import default_root, sha256_file, write_text_atomic

FAC_OUTPUT_ROOT = Path("outputs/adh01-08/fac")
_GROUP_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_CONFIG_RE = re.compile(r"^[0-9A-Za-z*(). ]+$")
_TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_SPECIES = {"ar1": "Ar", "ar2": "Ar", "ar3": "Ar"}
_ALLOWED_CALC = ("structure", "excitation_ionization", "rr", "existing_import")
# FAC PrintRRTable multiplies cross sections by AREA_AU20, whose unit is 10^-20 cm^2 = 1e-24 m^2.
RR_PRINTED_AREA_TO_M2 = 1.0e-24


def _task_fingerprint(task: FacTaskConfig) -> str:
    payload = {
        "calc_type": task.calc_type,
        "species": task.species,
        "configs": task.configs,
        "lower_groups": list(task.lower_groups),
        "upper_groups": list(task.upper_groups),
        "temperatures_eV": list(task.temperatures_eV),
        "output_prefix": task.output_prefix,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def validate_task(task: FacTaskConfig) -> None:
    if task.calc_type not in _ALLOWED_CALC:
        raise ValueError(f"unsupported FAC calc_type: {task.calc_type}")
    if task.species not in _SPECIES:
        raise ValueError(f"unsupported FAC species: {task.species}")
    if not _TASK_ID_RE.fullmatch(task.task_id):
        raise ValueError("task_id must match [A-Za-z0-9_-]{1,80}")
    if not _GROUP_RE.fullmatch(task.output_prefix):
        raise ValueError("output_prefix contains unsupported characters")
    if not task.configs:
        raise ValueError("FAC task requires at least one configuration")
    for group, config in task.configs.items():
        if not _GROUP_RE.fullmatch(group):
            raise ValueError(f"invalid FAC group name: {group!r}")
        if not _CONFIG_RE.fullmatch(config) or len(config) > 120:
            raise ValueError(f"invalid FAC configuration for group {group!r}")
    for group in (*task.lower_groups, *task.upper_groups):
        if group not in task.configs:
            raise ValueError(f"group {group!r} missing from configs")
    if not task.lower_groups:
        raise ValueError("lower_groups must not be empty")
    if task.calc_type in ("excitation_ionization", "rr") and not task.upper_groups:
        raise ValueError("upper_groups required for this calculation")
    if task.calc_type == "excitation_ionization" and not task.temperatures_eV:
        raise ValueError("temperature grid required")
    for temp in task.temperatures_eV:
        if not math.isfinite(temp) or temp <= 0.0 or temp > 100.0:
            raise ValueError("FAC temperatures must be finite in (0, 100] eV")
    if len(set(task.temperatures_eV)) != len(task.temperatures_eV):
        raise ValueError("duplicate FAC temperatures")


class FacBackend:
    """Minimal synchronous FAC task runner using WSL/pfac (no fake execution)."""

    def __init__(self, root: Path | None = None, *, wsl_distro: str | None = None) -> None:
        self.root = default_root(root)
        self.wsl_distro = wsl_distro
        self._env_cache: dict[str, Any] | None = None

    def _wsl_prefix(self) -> list[str]:
        prefix = ["wsl"]
        if self.wsl_distro:
            prefix.extend(["-d", self.wsl_distro])
        prefix.extend(["-e", "bash", "-lc"])
        return prefix

    def check_env(self) -> dict[str, Any]:
        if self._env_cache is not None:
            return self._env_cache
        snippet = (
            "$HOME/akd-fac/env/bin/python -c "
            "\"import json; from pfac import fac; "
            "print('ADH_ENV_JSON=' + json.dumps({'version': str(getattr(fac, 'VERSION', 'unknown')), "
            "'has_RRTable': hasattr(fac, 'RRTable'), 'has_DRTable': hasattr(fac, 'DRTable')}))\""
        )
        command = (
            "test -x $HOME/akd-fac/env/bin/python && "
            "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 " + snippet
        )
        try:
            completed = subprocess.run(
                [*self._wsl_prefix(), command],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._env_cache = {"available": False, "reason": f"WSL/FAC environment check failed: {exc}"}
            return self._env_cache
        payload: dict[str, Any] = {
            "available": False,
            "returncode": completed.returncode,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }
        for line in completed.stdout.splitlines():
            if line.startswith("ADH_ENV_JSON="):
                try:
                    info = json.loads(line.split("=", 1)[1])
                except json.JSONDecodeError:
                    info = {}
                payload.update(info)
                payload["available"] = True
                payload["environment"] = "$HOME/akd-fac (pfac in external WSL environment)"
        if not payload["available"]:
            payload["reason"] = "FAC/pfac environment unavailable; task marked blocked, no fabricated output"
        self._env_cache = payload
        return payload

    def _windows_to_wsl_path(self, path: Path) -> str:
        completed = subprocess.run(
            ["wsl", "-e", "wslpath", "-a", "-u", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        value = completed.stdout.strip()
        if not value:
            raise RuntimeError(f"wslpath did not resolve {path}")
        return value

    def _work_directory(self, task: FacTaskConfig, fingerprint: str) -> Path:
        return self.root / FAC_OUTPUT_ROOT / f"{task.task_id}_{fingerprint[:12]}"

    def _generate_script(self, task: FacTaskConfig, script_path: Path) -> None:
        atom = _SPECIES[task.species]
        configs = json.dumps(task.configs, ensure_ascii=False, indent=2, sort_keys=True)
        prefix = task.output_prefix
        temps = "[" + ", ".join(repr(float(v)) for v in task.temperatures_eV) + "]"
        common = [
            "from pfac import fac",
            f"fac.SetAtom({atom!r})",
            f"CONFIGS = {configs}",
            "for name in CONFIGS:",
            "    fac.Config(CONFIGS[name], group=name)",
            "fac.ConfigEnergy(0)",
        ]
        if task.calc_type == "structure":
            body = [
                *common,
                "fac.ConfigEnergy(1)",
                f"fac.Structure({prefix!r} + '.lev.b', {list(task.lower_groups)!r})",
                f"fac.MemENTable({prefix!r} + '.lev.b')",
                f"fac.PrintTable({prefix!r} + '.lev.b', {prefix!r} + '.lev', 1)",
            ]
        elif task.calc_type == "rr":
            body = [
                *common,
                f"fac.OptimizeRadial({list(task.lower_groups)!r})",
                "fac.ConfigEnergy(1)",
                f"fac.Structure({prefix!r} + '.lev.b', {list(task.lower_groups)!r})",
                f"fac.Structure({prefix!r} + '.lev.b', {list(task.upper_groups)!r})",
                f"fac.MemENTable({prefix!r} + '.lev.b')",
                f"fac.PrintTable({prefix!r} + '.lev.b', {prefix!r} + '.lev', 1)",
                f"fac.RRTable({prefix!r} + '.rr.b', {list(task.lower_groups)!r}, {list(task.upper_groups)!r})",
                f"fac.PrintTable({prefix!r} + '.rr.b', {prefix!r} + '.rr', 1)",
            ]
        else:
            all_groups = [*task.lower_groups, *task.upper_groups]
            body = [
                *common,
                f"fac.OptimizeRadial({[task.lower_groups[0]]!r})",
                "fac.ConfigEnergy(1)",
                f"fac.Structure({prefix!r} + '.lev.b', {all_groups!r})",
                f"fac.MemENTable({prefix!r} + '.lev.b')",
                f"fac.PrintTable({prefix!r} + '.lev.b', {prefix!r} + '.lev', 1)",
                f"fac.CITable({prefix!r} + '.ci.b', {list(task.lower_groups)!r}, {list(task.upper_groups)!r})",
                f"fac.MaxwellRate({prefix!r} + '.ci.b', {prefix!r} + '.cir', -1, -1, {temps})",
            ]
        body.append(f"print('ADH_FAC_OK {task.calc_type} {task.species}')")
        write_text_atomic(script_path, "\n".join(body) + "\n")

    def _meta_path(self, work_dir: Path) -> Path:
        return work_dir / "fac_task_meta.json"

    def _read_meta(self, work_dir: Path) -> dict[str, Any] | None:
        path = self._meta_path(work_dir)
        if not path.is_file():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else None

    def _write_meta(self, work_dir: Path, payload: dict[str, Any]) -> None:
        write_text_atomic(self._meta_path(work_dir), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    def _output_paths(self, task: FacTaskConfig, work_dir: Path) -> dict[str, Path]:
        prefix = task.output_prefix
        if task.calc_type == "structure":
            names = ["lev"]
        elif task.calc_type == "rr":
            names = ["lev", "rr"]
        else:
            names = ["lev", "cir"]
        return {name: work_dir / f"{prefix}.{name}" for name in names}

    def _file_identities(self, work_dir: Path, paths: dict[str, Path], layer: str = "theory_raw") -> dict[str, FileIdentity]:
        result: dict[str, FileIdentity] = {}
        for name, path in paths.items():
            exists = path.is_file() and path.stat().st_size > 0
            result[name] = FileIdentity(
                path=path.relative_to(self.root).as_posix() if path.is_relative_to(self.root) else str(path),
                role="theory_raw",
                bytes=path.stat().st_size if exists else None,
                sha256=sha256_file(path) if exists else None,
                exists=exists,
                layer=layer,  # type: ignore[arg-type]
            )
        return result

    def parse_outputs(self, task: FacTaskConfig, work_dir: Path) -> dict[str, Any]:
        paths = self._output_paths(task, work_dir)
        parsed: dict[str, Any] = {"outputs_expected": {k: str(v) for k, v in paths.items()}}
        if not all(p.is_file() and p.stat().st_size > 0 for p in paths.values()):
            parsed["integrity_ok"] = False
            parsed["reason"] = "missing or empty FAC output file"
            return parsed
        parsed["integrity_ok"] = True
        if "lev" in paths:
            levels = parse_fac_levels(paths["lev"])
            parsed["levels"] = levels[:24]
            parsed["level_count"] = len(levels)
            parsed["levels_finite_nonnegative_degeneracy"] = bool(
                levels
                and all(math.isfinite(float(level["energy_eV"])) for level in levels)
                and all(int(level["two_j"]) >= 0 for level in levels)
                and len({int(level["index"]) for level in levels}) == len(levels)
            )
        if task.calc_type == "rr" and "rr" in paths:
            rr_blocks = parse_fac_rr_table(paths["rr"])
            parsed["rr_block_count"] = len(rr_blocks)
            parsed["rr_columns"] = ["electron_energy_eV", "sigma_rr_printed", "sigma_pi_printed", "weighted_ostrength"]
            parsed["rr_area_unit_note"] = (
                "FAC PrintRRTable prints cross sections with AREA_AU20 scaling: unit 10^-20 cm^2 = 1e-24 m^2; "
                "conversion to m^2 multiplies printed value by 1e-24 (verified from faclib/dbase.c + consts.h)"
            )
            parsed["rr_positive_finite"] = bool(
                rr_blocks
                and all(
                    math.isfinite(float(row[1])) and float(row[1]) >= 0.0
                    for block in rr_blocks
                    for row in block["rows"]
                )
            )
            temps = list(task.temperatures_eV) or [2.0]
            rates = rr_maxwellian_rates(rr_blocks, temps)
            parsed["rr_temperatures_eV"] = temps
            parsed["rr_maxwellian_rates_m3_s"] = rates
            parsed["rr_threshold_range_eV"] = (
                [min(float(b["threshold_eV"]) for b in rr_blocks), max(float(b["threshold_eV"]) for b in rr_blocks)]
                if rr_blocks
                else []
            )
            parsed["rr_energy_grid_limits_eV"] = (
                [
                    min(float(row[0]) for b in rr_blocks for row in b["rows"]),
                    max(float(row[0]) for b in rr_blocks for row in b["rows"]),
                ]
                if rr_blocks
                else []
            )
            parsed["rr_near_threshold_note"] = (
                "Maxwellian integration uses only the FAC printed energy grid; no extrapolation below its minimum. "
                "Near-threshold contribution, higher bound levels, cascades and DR are not covered."
            )
            parsed["supported_recombination_process"] = "non-resonant radiative recombination (RR) only; DRTable API not present"
        if task.calc_type == "excitation_ionization" and "cir" in paths:
            blocks = parse_fac_rate_table(paths["cir"])
            parsed["rate_block_count"] = len(blocks)
            parsed["rate_table_summary"] = summarize_fac_rate_table(blocks)
            parsed["rate_columns_note"] = (
                "FAC .cir columns: temperature_eV, FAC cs integral column, FAC printed rate column. "
                "Absolute rate units remain candidate-level pending independent verification; "
                "only finite/nonnegative checks and relative task comparisons are claimed."
            )
        return parsed

    def run(self, task: FacTaskConfig, *, force: bool = False, timeout_s: int = 600) -> FacTaskResult:
        validate_task(task)
        fingerprint = _task_fingerprint(task)
        work_dir = self._work_directory(task, fingerprint)
        work_dir.mkdir(parents=True, exist_ok=True)
        paths = self._output_paths(task, work_dir)
        script_path = work_dir / f"{task.task_id}.py"

        cached = self._read_meta(work_dir)
        if (
            not force
            and cached is not None
            and cached.get("status") in ("completed", "imported")
            and cached.get("config_fingerprint") == fingerprint
            and all(p.is_file() and p.stat().st_size > 0 for p in paths.values())
        ):
            parsed = self.parse_outputs(task, work_dir)
            outputs = self._file_identities(work_dir, paths)
            return FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="completed" if cached.get("mode") == "local_wsl" else "imported",
                work_directory=work_dir.relative_to(self.root).as_posix(),
                input_script=script_path.relative_to(self.root).as_posix() if script_path.is_file() else None,
                outputs=outputs,
                command=tuple(str(v) for v in cached.get("command", [])),
                exit_code=int(cached.get("exit_code", 0)) if cached.get("exit_code") is not None else None,
                message="reused existing completed FAC task with identical configuration fingerprint",
                parsed=parsed,
                cached_reuse=True,
            )

        if task.mode == "planned":
            result = FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="blocked",
                work_directory=work_dir.relative_to(self.root).as_posix(),
                input_script=None,
                outputs=self._file_identities(work_dir, paths),
                command=(),
                exit_code=None,
                message="planned task not executed; no fabricated output",
                parsed={"integrity_ok": False, "reason": "planned only"},
            )
            return result

        if task.mode == "existing_import":
            if not task.existing_directory:
                raise ValueError("existing_import requires existing_directory")
            import_dir = (self.root / task.existing_directory).resolve()
            if not import_dir.is_relative_to(self.root.resolve()) or not import_dir.is_dir():
                raise ValueError("existing_directory must be an existing directory inside repository root")
            # Parse from the existing directory; copy identity paths without mutating originals.
            import_task = FacTaskConfig(
                task_id=task.task_id,
                calc_type=task.calc_type,
                species=task.species,
                configs=task.configs,
                lower_groups=task.lower_groups,
                upper_groups=task.upper_groups,
                temperatures_eV=task.temperatures_eV,
                output_prefix=task.output_prefix,
                mode="existing_import",
                existing_directory=task.existing_directory,
                notes=task.notes,
            )
            parsed = self.parse_outputs(import_task, import_dir)
            outputs = self._file_identities(import_dir, self._output_paths(task, import_dir))
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "imported",
                "mode": "existing_import",
                "existing_directory": task.existing_directory,
                "outputs": {k: v.path for k, v in outputs.items()},
                "exit_code": 0,
                "message": "imported existing FAC output for deterministic reuse",
                "parsed_integrity_ok": bool(parsed.get("integrity_ok")),
            }
            self._write_meta(work_dir, meta)
            return FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="imported",
                work_directory=import_dir.relative_to(self.root).as_posix(),
                input_script=None,
                outputs=outputs,
                command=(),
                exit_code=0,
                message="imported existing FAC output",
                parsed=parsed,
                cached_reuse=True,
            )

        env = self.check_env()
        if not env.get("available"):
            message = str(env.get("reason", "FAC environment unavailable"))
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "blocked",
                "mode": task.mode,
                "message": message,
                "env": env,
                "exit_code": None,
            }
            self._write_meta(work_dir, meta)
            return FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="blocked",
                work_directory=work_dir.relative_to(self.root).as_posix(),
                input_script=None,
                outputs=self._file_identities(work_dir, paths),
                command=(),
                exit_code=None,
                message=message,
                parsed={"integrity_ok": False, "reason": message},
            )

        if task.calc_type == "rr" and "has_RRTable" in env and not env.get("has_RRTable"):
            message = "FAC runtime does not expose RRTable; RR task blocked"
            return FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="blocked",
                work_directory=work_dir.relative_to(self.root).as_posix(),
                input_script=None,
                outputs=self._file_identities(work_dir, paths),
                command=(),
                exit_code=None,
                message=message,
                parsed={"integrity_ok": False, "reason": message},
            )

        self._generate_script(task, script_path)
        cancel_flag = work_dir / "CANCEL"
        if cancel_flag.exists() and not force:
            message = "task cancelled before launch"
            self._write_meta(work_dir, {"task_id": task.task_id, "config_fingerprint": fingerprint, "status": "cancelled", "message": message})
            return FacTaskResult(
                task_id=task.task_id,
                config_fingerprint=fingerprint,
                status="cancelled",
                work_directory=work_dir.relative_to(self.root).as_posix(),
                input_script=script_path.relative_to(self.root).as_posix(),
                outputs=self._file_identities(work_dir, paths),
                command=(),
                exit_code=None,
                message=message,
                parsed={"integrity_ok": False, "reason": message},
            )

        wsl_dir = self._windows_to_wsl_path(work_dir)
        script_name = script_path.name
        command_text = (
            "set -e; "
            f"cd {shlex.quote(wsl_dir)}; "
            "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
            f"$HOME/akd-fac/env/bin/python {shlex.quote(script_name)}"
        )
        command = [*self._wsl_prefix(), command_text]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
            exit_code = completed.returncode
            stdout = completed.stdout
            stderr = completed.stderr
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            exit_code = None
            stdout = str(exc.stdout or "")
            stderr = str(exc.stderr or "")
            timed_out = True
        cancelled = cancel_flag.exists()
        status: str
        if cancelled:
            status = "cancelled"
            message = "task cancelled via CANCEL flag"
        elif timed_out:
            status = "failed"
            message = f"FAC task timed out after {timeout_s}s"
        elif exit_code != 0:
            status = "failed"
            message = f"FAC task exited with code {exit_code}"
        elif "ADH_FAC_OK" not in stdout:
            status = "failed"
            message = "FAC process returned zero but completion marker missing"
        else:
            parsed_check = self.parse_outputs(task, work_dir)
            if not parsed_check.get("integrity_ok"):
                status = "failed"
                message = f"output integrity check failed: {parsed_check.get('reason', 'unknown')}"
            else:
                status = "completed"
                message = "FAC task completed and outputs passed integrity parsing"
        outputs = self._file_identities(work_dir, paths)
        log_path = work_dir / "fac_run.log"
        write_text_atomic(
            log_path,
            f"exit_code={exit_code}\nstatus={status}\nmessage={message}\n---stdout---\n{stdout}\n---stderr---\n{stderr}\n",
        )
        meta = {
            "task_id": task.task_id,
            "config_fingerprint": fingerprint,
            "status": status,
            "mode": task.mode,
            "exit_code": exit_code,
            "message": message,
            "command": command,
            "outputs": {k: v.path for k, v in outputs.items()},
            "env": env,
            "script": script_path.relative_to(self.root).as_posix(),
        }
        self._write_meta(work_dir, meta)
        parsed = self.parse_outputs(task, work_dir) if status == "completed" else {"integrity_ok": False, "reason": message}
        if status == "completed":
            parsed["stdout_marker"] = "ADH_FAC_OK"
        return FacTaskResult(
            task_id=task.task_id,
            config_fingerprint=fingerprint,
            status=status,  # type: ignore[arg-type]
            work_directory=work_dir.relative_to(self.root).as_posix(),
            input_script=script_path.relative_to(self.root).as_posix(),
            outputs=outputs,
            command=tuple(str(v) for v in command),
            exit_code=exit_code,
            message=message,
            parsed=parsed,
        )

    def cancel(self, task: FacTaskConfig) -> dict[str, Any]:
        validate_task(task)
        fingerprint = _task_fingerprint(task)
        work_dir = self._work_directory(task, fingerprint)
        work_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(work_dir / "CANCEL", "cancel requested\n")
        meta = self._read_meta(work_dir)
        if meta is not None and meta.get("status") in ("completed", "imported", "failed", "blocked"):
            return {"task_id": task.task_id, "status": meta.get("status"), "cancel_flag_written": True, "note": "terminal task unchanged"}
        self._write_meta(
            work_dir,
            {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "cancelled",
                "message": "cancel requested before/during launch",
                "exit_code": None,
            },
        )
        return {"task_id": task.task_id, "status": "cancelled", "cancel_flag_written": True}

    def task_status(self, task: FacTaskConfig) -> dict[str, Any]:
        validate_task(task)
        fingerprint = _task_fingerprint(task)
        work_dir = self._work_directory(task, fingerprint)
        meta = self._read_meta(work_dir)
        if meta is None:
            return {"task_id": task.task_id, "config_fingerprint": fingerprint, "status": "not_started"}
        return dict(meta)


def _is_number(token: str) -> bool:
    try:
        float(token)
        return True
    except ValueError:
        return False


def parse_fac_levels(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    levels: list[dict[str, Any]] = []
    started = False
    for line in lines:
        if line.strip().startswith("ILEV"):
            started = True
            continue
        if not started:
            continue
        parts = line.split()
        if len(parts) < 7 or not parts[0].isdigit():
            continue
        try:
            energy = float(parts[2])
            parity_code = int(parts[3])
            two_j = int(parts[5])
        except ValueError:
            continue
        levels.append(
            {
                "index": int(parts[0]),
                "energy_eV": energy,
                "parity": "even" if parity_code == 0 else "odd",
                "two_j": two_j,
                "degeneracy": two_j + 1,
                "configuration": parts[7] if len(parts) > 7 else parts[6],
                "tail": " ".join(parts[8:] if len(parts) > 8 else parts[7:]),
            }
        )
    return levels


def parse_fac_rate_table(path: Path) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            parts = line.lstrip("#").split()
            if len(parts) >= 6 and all(part.isdigit() for part in parts[:4]) and _is_number(parts[4]):
                current = {
                    "lower_index": int(parts[0]),
                    "lower_two_j": int(parts[1]),
                    "upper_index": int(parts[2]),
                    "upper_two_j": int(parts[3]),
                    "threshold_eV": float(parts[4]),
                    "rows": [],
                }
                blocks.append(current)
            continue
        parts = line.split()
        if current is not None and len(parts) in (3, 5) and all(_is_number(part) for part in parts):
            current["rows"].append([float(part) for part in parts])
    return blocks


def summarize_fac_rate_table(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [row for block in blocks for row in block["rows"]]
    array = np.asarray(rows, dtype=np.float64) if rows else np.empty((0, 3))
    data = array[:, 1:] if array.size else array
    return {
        "blocks": len(blocks),
        "rows": int(array.shape[0]),
        "all_finite": bool(np.all(np.isfinite(array))) if array.size else True,
        "nonnegative_after_temperature": bool(np.all(data >= 0.0)) if data.size else None,
        "threshold_min_eV": float(min(b["threshold_eV"] for b in blocks)) if blocks else None,
        "threshold_max_eV": float(max(b["threshold_eV"] for b in blocks)) if blocks else None,
        "column_names": ["temperature_eV", "fac_cs_integral_column", "fac_rate_column"],
        "semantics_note": "column semantics follow FAC table layout; absolute rate units not admitted; relative comparison only",
    }


def parse_fac_rr_table(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line.startswith("NELE") or "=" not in line:
            index += 1
            continue
        nele = int(line.split("=", 1)[1].strip())
        index += 1
        ntrans = 0
        while index < len(lines):
            current = lines[index].strip()
            if current.startswith("NTRANS") and "=" in current:
                ntrans = int(current.split("=", 1)[1].strip())
                index += 1
                break
            if current.startswith("NELE"):
                break
            index += 1
        for _ in range(ntrans):
            while index < len(lines):
                parts = lines[index].strip().split()
                if (
                    len(parts) == 6
                    and parts[0].isdigit()
                    and parts[2].isdigit()
                    and _is_number(parts[4])
                    and parts[5].isdigit()
                ):
                    break
                if lines[index].strip().startswith("NELE"):
                    index = len(lines)
                    break
                index += 1
            if index >= len(lines):
                break
            parts = lines[index].split()
            lower_index = int(parts[0])
            upper_index = int(parts[2])
            threshold = float(parts[4])
            index += 1
            fit_parts = lines[index].split() if index < len(lines) else []
            if len(fit_parts) == 4 and all(_is_number(item) for item in fit_parts):
                index += 1
            rows: list[list[float]] = []
            while index < len(lines):
                row_parts = lines[index].strip().split()
                if len(row_parts) == 4 and all(_is_number(item) for item in row_parts):
                    rows.append([float(item) for item in row_parts])
                    index += 1
                else:
                    break
            blocks.append(
                {
                    "nele": nele,
                    "lower_index": lower_index,
                    "upper_index": upper_index,
                    "threshold_eV": threshold,
                    "rows": rows,
                }
            )
    return blocks


def rr_maxwellian_rates(
    blocks: list[dict[str, Any]],
    temperatures_eV: list[float],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for block in blocks:
        rows = np.asarray(block["rows"], dtype=np.float64)
        if rows.size == 0:
            continue
        energy_ev = rows[:, 0]
        sigma_m2 = np.maximum(rows[:, 1], 0.0) * RR_PRINTED_AREA_TO_M2
        e_j = energy_ev * ELEMENTARY_CHARGE_C
        velocity = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
        rates: list[float] = []
        for temp in temperatures_eV:
            kt_j = temp * ELEMENTARY_CHARGE_C
            f_e = (2.0 / math.sqrt(pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
            rates.append(float(np.trapezoid(sigma_m2 * velocity * f_e, e_j)))
        results.append(
            {
                "lower_index": int(block["lower_index"]),
                "upper_index": int(block["upper_index"]),
                "threshold_eV": float(block["threshold_eV"]),
                "temperatures_eV": [float(t) for t in temperatures_eV],
                "rate_coefficients_m3_s": rates,
            }
        )
    return results


def env_without_shell() -> dict[str, str | None]:
    """Read only non-sensitive environment indicators for diagnostics (no machine-only defaults)."""
    return {
        "ARSPECTWIN_FAC_WSL_DISTRO": os.environ.get("ARSPECTWIN_FAC_WSL_DISTRO"),
    }
