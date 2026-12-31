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
import time
from datetime import UTC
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
        "user_energy_grid_eV": list(task.user_energy_grid_eV),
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
    if task.user_energy_grid_eV:
        if task.calc_type != "rr":
            raise ValueError("user_energy_grid_eV is supported only for rr tasks")
        grid = task.user_energy_grid_eV
        if len(grid) < 2 or len(grid) > 64:
            raise ValueError("user_energy_grid_eV must have 2..64 points (FAC MAXRRNUSR=64)")
        if any((not math.isfinite(v)) or v <= 0.0 or v > 10000.0 for v in grid):
            raise ValueError("user_energy_grid_eV values must be finite in (0, 10000] eV")
        if any(b <= a for a, b in zip(grid, grid[1:], strict=False)):
            raise ValueError("user_energy_grid_eV must be strictly increasing")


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
            "\"import json, sys; from pfac import fac; "
            "syms = ['Config','ConfigEnergy','OptimizeRadial','Structure','MemENTable','PrintTable','CITable','MaxwellRate','RRTable','RRCrossH','PrepRRUTA','FreeRecPk','ReinitRecombination','AITable','AutoionizeRate']; "
            "print('ADH_ENV_JSON=' + json.dumps({'version': str(getattr(fac, 'VERSION', 'unknown')), "
            "'python_version': sys.version.split()[0], "
            "'has_RRTable': hasattr(fac, 'RRTable'), 'has_DRTable': hasattr(fac, 'DRTable'), "
            "'interface_symbols': {s: hasattr(fac, s) for s in syms}, "
            "'missing_symbols': [s for s in syms if not hasattr(fac, s)]}))\""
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
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._env_cache = {"available": False, "reason": f"WSL/FAC environment check failed: {exc}"}
            return self._env_cache
        stdout_text = (completed.stdout or "").strip()
        stderr_text = (completed.stderr or "").strip()
        payload: dict[str, Any] = {
            "available": False,
            "returncode": completed.returncode,
            "stdout": stdout_text,
            "stderr": stderr_text,
        }
        for line in stdout_text.splitlines():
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
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=True,
        )
        value = (completed.stdout or "").strip()
        if not value:
            raise RuntimeError(f"wslpath did not resolve {path}")
        return value

    def _work_directory(self, task: FacTaskConfig, fingerprint: str) -> Path:
        return self.root / FAC_OUTPUT_ROOT / f"{task.task_id}_{fingerprint[:12]}"

    def _index_path(self) -> Path:
        return self.root / FAC_OUTPUT_ROOT / "task_index.json"

    def _read_index(self) -> dict[str, Any]:
        path = self._index_path()
        if not path.is_file():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _write_index(self, payload: dict[str, Any]) -> None:
        write_text_atomic(self._index_path(), json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + chr(10))

    def _latest_work_dir(self, task_id: str) -> Path | None:
        entry = self._read_index().get(task_id)
        if not isinstance(entry, dict):
            return None
        latest = entry.get("latest")
        if not isinstance(latest, str):
            return None
        path = self.root / latest
        return path if path.is_dir() else None

    def _register_run(self, task_id: str, work_dir: Path, *, active: bool) -> None:
        index = self._read_index()
        rel = work_dir.relative_to(self.root).as_posix()
        entry = index.get(task_id)
        if not isinstance(entry, dict):
            entry = {"runs": []}
        runs = [str(item) for item in entry.get("runs", []) if isinstance(item, str)]
        if rel not in runs:
            runs.append(rel)
        entry["runs"] = runs
        entry["latest"] = rel
        if active:
            entry["active"] = rel
            entry["active_task"] = task_id
        elif entry.get("active") == rel:
            entry["active"] = None
            entry["active_task"] = None
        index[task_id] = entry
        self._write_index(index)

    def _new_run_directory(self, task: FacTaskConfig, fingerprint: str, *, force: bool) -> Path:
        base = self._work_directory(task, fingerprint)
        if not force and not base.exists():
            base.mkdir(parents=True, exist_ok=True)
            return base
        suffix = hashlib.sha256(f"{task.task_id}:{fingerprint}:{time.time_ns()}:{os.getpid()}".encode()).hexdigest()[:8]
        candidate = base.parent / f"{base.name}_r{suffix}"
        candidate.mkdir(parents=True, exist_ok=False)
        return candidate

    def _validate_cached_run(self, task: FacTaskConfig, work_dir: Path, fingerprint: str, paths: dict[str, Path]) -> tuple[bool, dict[str, Any] | None, str]:
        cached = self._read_meta(work_dir)
        if cached is None:
            return False, None, "no metadata"
        if cached.get("config_fingerprint") != fingerprint:
            return False, cached, "config fingerprint mismatch"
        if cached.get("status") not in ("completed", "imported"):
            return False, cached, f"status={cached.get('status')}"
        if not all(p.is_file() and p.stat().st_size > 0 for p in paths.values()):
            return False, cached, "missing or empty output file"
        stored_hashes = cached.get("output_hashes")
        if not isinstance(stored_hashes, dict):
            return False, cached, "missing stored output hashes in legacy metadata"
        for name, path in paths.items():
            expected = stored_hashes.get(name)
            actual = sha256_file(path)
            if expected != actual:
                return False, cached, f"output hash mismatch for {name}"
        script_rel = cached.get("script")
        if task.mode == "local_wsl" and isinstance(script_rel, str):
            script_path = self.root / script_rel
            if not script_path.is_file() or sha256_file(script_path) != cached.get("script_sha256"):
                return False, cached, "input script missing or hash mismatch"
        parsed = self.parse_outputs(task, work_dir)
        if not parsed.get("integrity_ok"):
            return False, cached, f"parsed output integrity failed: {parsed.get('reason')}"
        return True, cached, "cache valid"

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
                f"fac.OptimizeRadial({[task.lower_groups[0]]!r})",
                "fac.ConfigEnergy(1)",
                f"fac.Structure({prefix!r} + '.lev.b', {list(task.lower_groups)!r})",
                f"fac.Structure({prefix!r} + '.lev.b', {list(task.upper_groups)!r})",
                f"fac.MemENTable({prefix!r} + '.lev.b')",
                f"fac.PrintTable({prefix!r} + '.lev.b', {prefix!r} + '.lev', 1)",
                # SetPEGrid only: pfac's SetUsrPEGrid(list) stack buffer MAXNUSR=32 while RR grids allow 64 points; PrepRREGrids copies egrid to usr_egrid.
                *([f"fac.SetPEGrid({list(task.user_energy_grid_eV)!r})"] if task.user_energy_grid_eV else []),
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
            parsed["rr_user_energy_grid_supplied"] = bool(task.user_energy_grid_eV)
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
        meta: dict[str, Any]

        if not force:
            cached_dir = self._latest_work_dir(task.task_id) or self._work_directory(task, fingerprint)
            if cached_dir.is_dir():
                cached_paths = self._output_paths(task, cached_dir)
                ok, cached_meta, cache_reason = self._validate_cached_run(task, cached_dir, fingerprint, cached_paths)
                if ok and cached_meta is not None:
                    parsed = self.parse_outputs(task, cached_dir)
                    outputs = self._file_identities(cached_dir, cached_paths)
                    script_rel = cached_meta.get("script")
                    script_exists = isinstance(script_rel, str) and (self.root / script_rel).is_file()
                    return FacTaskResult(
                        task_id=task.task_id,
                        config_fingerprint=fingerprint,
                        status="completed" if cached_meta.get("mode") == "local_wsl" else "imported",
                        work_directory=cached_dir.relative_to(self.root).as_posix(),
                        input_script=script_rel if script_exists else None,
                        outputs=outputs,
                        command=tuple(str(v) for v in cached_meta.get("command", [])),
                        exit_code=int(cached_meta.get("exit_code", 0)) if cached_meta.get("exit_code") is not None else None,
                        message=f"reused existing validated FAC task (output hashes verified): {cache_reason}",
                        parsed=parsed,
                        cached_reuse=True,
                    )

        if task.mode == "planned":
            work_dir = self._work_directory(task, fingerprint)
            work_dir.mkdir(parents=True, exist_ok=True)
            paths = self._output_paths(task, work_dir)
            return FacTaskResult(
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

        env = self.check_env()
        if not env.get("available"):
            work_dir = self._new_run_directory(task, fingerprint, force=force)
            paths = self._output_paths(task, work_dir)
            message = str(env.get("reason", "FAC environment unavailable"))
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "blocked",
                "mode": task.mode,
                "message": message,
                "env": env,
                "exit_code": None,
                "started_at": _utc_now(),
                "finished_at": _utc_now(),
                "work_directory": work_dir.relative_to(self.root).as_posix(),
            }
            self._write_meta(work_dir, meta)
            self._register_run(task.task_id, work_dir, active=False)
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

        if task.mode == "existing_import":
            if not task.existing_directory:
                raise ValueError("existing_import requires existing_directory")
            import_dir = (self.root / task.existing_directory).resolve()
            if not import_dir.is_relative_to(self.root.resolve()) or not import_dir.is_dir():
                raise ValueError("existing_directory must be an existing directory inside repository root")
            import_paths = self._output_paths(task, import_dir)
            parsed = self.parse_outputs(task, import_dir)
            outputs = self._file_identities(import_dir, import_paths)
            if not parsed.get("integrity_ok"):
                raise ValueError(f"existing_import output integrity failed: {parsed.get('reason')}")
            work_dir = self._new_run_directory(task, fingerprint, force=force)
            self._register_run(task.task_id, work_dir, active=False)
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "imported",
                "mode": "existing_import",
                "existing_directory": task.existing_directory,
                "outputs": {k: v.path for k, v in outputs.items()},
                "output_hashes": {k: v.sha256 for k, v in outputs.items()},
                "output_bytes": {k: v.bytes for k, v in outputs.items()},
                "exit_code": 0,
                "message": "imported existing FAC output for deterministic reuse after integrity check",
                "parsed_integrity_ok": True,
                "started_at": _utc_now(),
                "finished_at": _utc_now(),
                "work_directory": work_dir.relative_to(self.root).as_posix(),
                "source_directory": import_dir.relative_to(self.root).as_posix(),
                "config": task.to_dict(),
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

        symbols = env.get("interface_symbols", {}) if isinstance(env.get("interface_symbols"), dict) else {}
        required_symbols = {
            "structure": ("Structure", "MemENTable", "PrintTable"),
            "rr": ("Structure", "MemENTable", "PrintTable", "RRTable"),
            "excitation_ionization": ("Structure", "MemENTable", "PrintTable", "CITable", "MaxwellRate"),
        }[task.calc_type]
        missing = [symbol for symbol in required_symbols if not symbols.get(symbol, False)]
        if missing:
            message = f"FAC runtime missing required interface symbols for {task.calc_type}: {missing}"
            work_dir = self._new_run_directory(task, fingerprint, force=force)
            paths = self._output_paths(task, work_dir)
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "blocked",
                "mode": task.mode,
                "message": message,
                "env": env,
                "exit_code": None,
                "started_at": _utc_now(),
                "finished_at": _utc_now(),
                "work_directory": work_dir.relative_to(self.root).as_posix(),
            }
            self._write_meta(work_dir, meta)
            self._register_run(task.task_id, work_dir, active=False)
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

        work_dir = self._new_run_directory(task, fingerprint, force=force)
        paths = self._output_paths(task, work_dir)
        script_path = work_dir / f"{task.task_id}.py"
        self._generate_script(task, script_path)
        script_sha = sha256_file(script_path)
        cancel_flag = work_dir / "CANCEL"
        if cancel_flag.exists() and not force:
            message = "task cancelled before launch"
            meta = {
                "task_id": task.task_id,
                "config_fingerprint": fingerprint,
                "status": "cancelled",
                "mode": task.mode,
                "message": message,
                "exit_code": None,
                "cancelled": True,
                "terminated_confirmed": False,
                "started_at": _utc_now(),
                "finished_at": _utc_now(),
                "work_directory": work_dir.relative_to(self.root).as_posix(),
                "script": script_path.relative_to(self.root).as_posix(),
                "script_sha256": script_sha,
                "config": task.to_dict(),
                "env": env,
            }
            self._write_meta(work_dir, meta)
            self._register_run(task.task_id, work_dir, active=False)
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
        started_at = _utc_now()
        running_meta: dict[str, Any] = {
            "task_id": task.task_id,
            "config_fingerprint": fingerprint,
            "status": "running",
            "mode": task.mode,
            "message": "FAC task running",
            "command": command,
            "config": task.to_dict(),
            "env": env,
            "fac_version": env.get("version"),
            "script": script_path.relative_to(self.root).as_posix(),
            "script_sha256": script_sha,
            "work_directory": work_dir.relative_to(self.root).as_posix(),
            "started_at": started_at,
            "finished_at": None,
            "exit_code": None,
        }
        self._write_meta(work_dir, running_meta)
        self._register_run(task.task_id, work_dir, active=True)

        timed_out = False
        cancelled = False
        terminated_confirmed = False
        process: subprocess.Popen[str] | None = None
        stdout = ""
        stderr = ""
        exit_code: int | None = None
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            running_meta["pid"] = process.pid
            self._write_meta(work_dir, running_meta)
            launched_monotonic = time.monotonic()
            while process.poll() is None:
                if cancel_flag.exists():
                    cancelled = True
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                    terminated_confirmed = process.poll() is not None
                    break
                if time.monotonic() - launched_monotonic > timeout_s:
                    timed_out = True
                    process.kill()
                    process.wait(timeout=5)
                    terminated_confirmed = process.poll() is not None
                    break
                time.sleep(0.2)
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                stdout, stderr = process.communicate(timeout=5)
            exit_code = process.returncode
        except Exception as exc:
            stderr = f"{type(exc).__name__}: {exc}"
            exit_code = None

        status: str
        if cancelled:
            status = "cancelled"
            message = f"task cancelled; process_terminated_confirmed={terminated_confirmed}"
        elif timed_out:
            status = "failed"
            message = f"FAC task timed out after {timeout_s}s; process_terminated_confirmed={terminated_confirmed}"
        elif exit_code is None:
            status = "failed"
            message = f"FAC task failed to launch/run: {stderr[:300]}"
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
            f"exit_code={exit_code}\nstatus={status}\nmessage={message}\nterminated_confirmed={terminated_confirmed}\n---stdout---\n{stdout}\n---stderr---\n{stderr}\n",
        )
        meta = {
            "task_id": task.task_id,
            "config_fingerprint": fingerprint,
            "status": status,
            "mode": task.mode,
            "exit_code": exit_code,
            "message": message,
            "command": command,
            "config": task.to_dict(),
            "env": env,
            "fac_version": env.get("version"),
            "script": script_path.relative_to(self.root).as_posix(),
            "script_sha256": script_sha,
            "work_directory": work_dir.relative_to(self.root).as_posix(),
            "outputs": {k: v.path for k, v in outputs.items()},
            "output_hashes": {k: v.sha256 for k, v in outputs.items()},
            "output_bytes": {k: v.bytes for k, v in outputs.items()},
            "output_log": log_path.relative_to(self.root).as_posix(),
            "started_at": started_at,
            "finished_at": _utc_now(),
            "timeout_s": timeout_s,
            "cancelled": cancelled,
            "terminated_confirmed": terminated_confirmed,
            "timed_out": timed_out,
            "parsed_integrity_ok": status == "completed",
            "forced_recompute": force,
        }
        self._write_meta(work_dir, meta)
        self._register_run(task.task_id, work_dir, active=False)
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
        index = self._read_index()
        entry = index.get(task.task_id)
        active_rel = entry.get("active") if isinstance(entry, dict) else None
        work_dir = self.root / active_rel if isinstance(active_rel, str) else self._latest_work_dir(task.task_id)
        if work_dir is None or not work_dir.is_dir():
            return {"task_id": task.task_id, "status": "not_started", "cancel_requested": False, "terminated_confirmed": False}
        meta = self._read_meta(work_dir)
        if meta is None:
            return {"task_id": task.task_id, "status": "not_started", "cancel_requested": False, "terminated_confirmed": False}
        if meta.get("status") in ("completed", "imported", "failed", "blocked"):
            return {
                "task_id": task.task_id,
                "status": meta.get("status"),
                "cancel_requested": False,
                "terminated_confirmed": False,
                "work_directory": work_dir.relative_to(self.root).as_posix(),
                "note": "terminal task unchanged",
            }
        write_text_atomic(work_dir / "CANCEL", "cancel requested\n")
        meta["cancel_requested"] = True
        self._write_meta(work_dir, meta)
        deadline = time.monotonic() + 10.0
        latest_meta = meta
        while time.monotonic() < deadline:
            fresh = self._read_meta(work_dir)
            if fresh is not None:
                latest_meta = fresh
                if fresh.get("status") in ("cancelled", "completed", "failed", "blocked"):
                    break
            time.sleep(0.1)
        return {
            "task_id": task.task_id,
            "status": latest_meta.get("status", "running"),
            "cancel_requested": True,
            "terminated_confirmed": bool(latest_meta.get("terminated_confirmed", False)),
            "work_directory": work_dir.relative_to(self.root).as_posix(),
            "message": latest_meta.get("message", ""),
        }

    def task_status(self, task: FacTaskConfig) -> dict[str, Any]:
        validate_task(task)
        fingerprint = _task_fingerprint(task)
        work_dir = self._latest_work_dir(task.task_id) or self._work_directory(task, fingerprint)
        if not work_dir.is_dir():
            return {"task_id": task.task_id, "config_fingerprint": fingerprint, "status": "not_started"}
        meta = self._read_meta(work_dir)
        if meta is None:
            return {"task_id": task.task_id, "config_fingerprint": fingerprint, "status": "not_started"}
        result = dict(meta)
        result["work_directory"] = work_dir.relative_to(self.root).as_posix()
        return result


def _utc_now() -> str:
    from datetime import datetime
    return datetime.now(UTC).isoformat()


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


def parse_fac_transition_table(path: Path) -> list[dict[str, Any]]:
    """Parse FAC PrintTR verbose transition table (8 numeric columns)."""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) != 8:
            continue
        try:
            vals = [float(x) for x in parts]
        except ValueError:
            continue
        rows.append({
            "upper_index": int(vals[0]),
            "upper_two_j": int(vals[1]),
            "lower_index": int(vals[2]),
            "lower_two_j": int(vals[3]),
            "energy_eV": vals[4],
            "gf": vals[5],
            "a_s": vals[6],
        })
    return rows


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
        qk_mode: int | None = None
        while index < len(lines):
            current = lines[index].strip()
            if current.startswith("NELE"):
                break
            if current.startswith("QKMODE") and "=" in current:
                qk_mode = int(current.split("=", 1)[1].strip())
            if current.startswith("NTRANS") and "=" in current:
                ntrans = int(current.split("=", 1)[1].strip())
            parts = current.split()
            if (
                len(parts) == 6
                and parts[0].isdigit()
                and parts[2].isdigit()
                and _is_number(parts[4])
                and parts[5].isdigit()
            ):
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
            # QK_FIT records are followed by a four-parameter fit line; other
            # QK modes go directly to data rows and must not lose their first point.
            if qk_mode == 2:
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
                    "qk_mode": qk_mode,
                    "rows": rows,
                }
            )
    return blocks


def _rr_tail_fraction_bound(
    energy_max_j: float, kt_j: float, sigma_max_m2: float, rate_m3_s: float,
) -> float:
    """Conservative upper bound for the Maxwellian tail beyond the printed grid.

    Uses sigma(E) <= sigma_max and integrates the Maxwellian speed factor
    analytically from the last printed energy to infinity.
    """
    if rate_m3_s <= 0.0 or sigma_max_m2 <= 0.0:
        return 0.0
    x = energy_max_j / kt_j
    if x > 700.0:
        return 0.0
    speed_tail = (
        (2.0 / math.sqrt(pi))
        * math.sqrt(2.0 * kt_j / ELECTRON_MASS_KG)
        * (x + 1.0)
        * math.exp(-x)
    )
    return float(sigma_max_m2 * speed_tail / rate_m3_s)


def _rr_low_tail_fraction_bound(
    energy_min_j: float,
    kt_j: float,
    sigma_max_m2: float,
    rate_m3_s: float,
) -> float:
    """Diagnostic low-energy estimate under an unproven constant-sigma assumption.

    FAC RR rows use incident electron kinetic energy, whose physical lower limit
    is zero; the header threshold is the binding energy and must not be used as
    a kinetic cutoff. This estimate assumes sigma(E) <= max(printed sigma) below
    the first printed energy, which is NOT physically validated (bound-free
    cross sections can rise toward zero energy). It is reported for diagnosis and
    must not be used as an integration acceptance gate; acceptance instead
    requires the printed grid to start close enough to zero
    (``low_energy_start_tolerance_eV``).
    """
    if rate_m3_s <= 0.0 or sigma_max_m2 <= 0.0:
        return 0.0
    x = energy_min_j / kt_j
    low_fraction = 1.0 - (x + 1.0) * math.exp(-x) if x < 700.0 else 1.0
    speed_low = (
        (2.0 / math.sqrt(pi))
        * math.sqrt(2.0 * kt_j / ELECTRON_MASS_KG)
        * low_fraction
    )
    return float(sigma_max_m2 * speed_low / rate_m3_s)


def rr_maxwellian_rates(
    blocks: list[dict[str, Any]],
    temperatures_eV: list[float],
    *,
    quadrature_relative_tolerance: float = 0.05,
    tail_fraction_tolerance: float = 1.0e-4,
    low_energy_start_tolerance_eV: float = 1.0e-4,
    quadrature: str = "trapezoid",
) -> list[dict[str, Any]]:
    """Integrate FAC RR cross sections with Maxwellian EEDF and strict quality gates.

    Numerical integration quality only: rejects too-short, non-finite/non-positive,
    non-increasing energy grids and negative cross sections (never clipping them to
    zero), reports an independent Simpson cross-check plus the analytic high-energy
    tail bound, requires the printed grid to start near physical zero energy
    instead of relying on an unproven low-energy sigma assumption, and
    distinguishes a computed zero rate from positive rates. The low-energy tail
    estimate is diagnostic only. These flags do not constitute physical or model
    admission.
    """
    from scipy.integrate import simpson

    if not temperatures_eV or any(
        (not math.isfinite(float(t))) or float(t) <= 0.0 for t in temperatures_eV
    ):
        raise ValueError("RR temperatures must be finite and positive")
    results: list[dict[str, Any]] = []
    for block in blocks:
        rows = np.asarray(block["rows"], dtype=np.float64)
        if rows.size == 0 or rows.ndim != 2 or rows.shape[1] < 2 or not np.isfinite(rows[:, :2]).all():
            raise ValueError("RR block requires finite energy and cross-section rows")
        if len(rows) < 3:
            raise ValueError(
                "RR block requires at least three energy rows for quadrature validation"
            )
        energy_ev = rows[:, 0]
        printed_sigma = rows[:, 1]
        if np.any(energy_ev <= 0.0):
            raise ValueError("RR energy grid must be strictly positive")
        if np.any(np.diff(energy_ev) <= 0.0):
            raise ValueError("RR energy grid must be strictly increasing")
        negative_rows = int(np.sum(printed_sigma < 0.0))
        if negative_rows:
            raise ValueError(
                f"RR cross section contains {negative_rows} negative rows; clipping is forbidden"
            )
        zero_rows = int(np.sum(printed_sigma == 0.0))
        threshold_ev = float(block["threshold_eV"])
        low_energy_grid_start_eV = float(energy_ev[0])
        low_energy_grid_coverage_ok = low_energy_grid_start_eV <= low_energy_start_tolerance_eV
        sigma_m2 = printed_sigma * RR_PRINTED_AREA_TO_M2
        e_j = energy_ev * ELEMENTARY_CHARGE_C
        velocity = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
        rates: list[float] = []
        diagnostics: list[dict[str, Any]] = []
        for temp in temperatures_eV:
            kt_j = float(temp) * ELEMENTARY_CHARGE_C
            f_e = (2.0 / math.sqrt(pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
            integrand = sigma_m2 * velocity * f_e
            trap_rate = float(np.trapezoid(integrand, e_j))
            simpson_rate = float(simpson(integrand, x=e_j))
            relative = abs(simpson_rate - trap_rate) / max(abs(simpson_rate), abs(trap_rate), 1e-300)
            max_sigma = float(np.max(sigma_m2))
            tail_bound = _rr_tail_fraction_bound(float(e_j[-1]), kt_j, max_sigma, trap_rate)
            low_tail_bound = _rr_low_tail_fraction_bound(
                float(e_j[0]), kt_j, max_sigma, trap_rate,
            )
            rates.append(trap_rate)
            diagnostics.append(
                {
                    "temperature_eV": float(temp),
                    "trapezoid_m3_s": trap_rate,
                    "simpson_m3_s": simpson_rate,
                    "quadrature_relative_difference": relative,
                    "tail_fraction_bound": tail_bound,
                    "low_tail_fraction_bound": low_tail_bound,
                    "quadrature_ok": relative <= quadrature_relative_tolerance,
                    "tail_ok": tail_bound <= tail_fraction_tolerance,
                    "low_energy_grid_start_eV": low_energy_grid_start_eV,
                    "low_energy_grid_coverage_ok": low_energy_grid_coverage_ok,
                }
            )
        status = "computed_positive" if float(np.max(printed_sigma)) > 0.0 else "computed_zero"
        integration_quality_passed = bool(
            status == "computed_positive"
            and all(
                item["quadrature_ok"] and item["tail_ok"]
                and item["low_energy_grid_coverage_ok"]
                for item in diagnostics
            )
        )
        results.append(
            {
                "lower_index": int(block["lower_index"]),
                "upper_index": int(block["upper_index"]),
                "threshold_eV": threshold_ev,
                "temperatures_eV": [float(t) for t in temperatures_eV],
                "rate_coefficients_m3_s": rates,
                "quality": {
                    "status": status,
                    "row_count": int(len(rows)),
                    "negative_cross_section_rows": negative_rows,
                    "zero_cross_section_rows": zero_rows,
                    "energy_grid_strictly_increasing": True,
                    "print_quadrature": quadrature,
                    "quadrature_relative_tolerance": quadrature_relative_tolerance,
                    "tail_fraction_tolerance": tail_fraction_tolerance,
                    "low_energy_start_tolerance_eV": low_energy_start_tolerance_eV,
                    "low_energy_grid_start_eV": low_energy_grid_start_eV,
                    "low_energy_grid_coverage_ok": low_energy_grid_coverage_ok,
                    "low_tail_bound_scope": (
                        "diagnostic only; constant max sampled sigma below first row "
                        "is an unvalidated assumption and is not an acceptance gate"
                    ),
                    "quadrature_scheme": "simpson_cross_check",
                    "temperatures": diagnostics,
                    "integration_quality_passed": integration_quality_passed,
                    "physical_admission": False,
                    "quality_scope": "numerical integration check only; not physical/model admission",
                },
            }
        )
    return results


def env_without_shell() -> dict[str, str | None]:
    """Read only non-sensitive environment indicators for diagnostics (no machine-only defaults)."""
    return {
        "ARSPECTWIN_FAC_WSL_DISTRO": os.environ.get("ARSPECTWIN_FAC_WSL_DISTRO"),
    }
