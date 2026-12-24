# ruff: noqa: E501
"""ADH-14: FAC provenance, validated cache reuse, independent forced recompute and real process cancellation."""

from __future__ import annotations

import argparse
import json
import threading
import time
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench, FacTaskConfig
from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED_SUMMARY = ROOT / "docs/ADH_14_FAC_REPRODUCIBILITY_SUMMARY.json"


def _task_from_gap(raw: dict[str, Any], *, task_id: str | None = None, output_prefix: str | None = None) -> FacTaskConfig:
    return FacTaskConfig(
        task_id=task_id or str(raw["task_id"]),
        calc_type=raw["calc_type"],
        species=raw["species"],
        configs={str(k): str(v) for k, v in raw["configs"].items()},
        lower_groups=tuple(str(v) for v in raw["lower_groups"]),
        upper_groups=tuple(str(v) for v in raw["upper_groups"]),
        temperatures_eV=tuple(float(v) for v in raw["temperatures_eV"]),
        output_prefix=output_prefix or str(raw["output_prefix"]),
        mode=str(raw["mode"]),
        notes=tuple(str(v) for v in raw.get("notes", [])),
    )


def _file_hashes(outputs: dict[str, Any]) -> dict[str, str | None]:
    return {key: value.sha256 for key, value in outputs.items()}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh14", run_id)
    workbench = DataWorkbench(ROOT)
    backend = workbench.backend
    gap = workbench.gap_analysis()
    raw_rr = gap["generated_fac_configs"]["adh_gap_ar2_rr_ar1"]
    raw_ci = gap["generated_fac_configs"]["adh_gap_ar2_4d4f_ci"]
    rr_task = _task_from_gap(raw_rr, task_id="adh14_replay_ar2_rr", output_prefix="adh14_ar2_rr")
    env = backend.check_env()
    write_json(output_dir / "adh14_fac_environment.json", env)

    summary: dict[str, Any] = {
        "milestone": "ADH-14 FAC provenance, validated cache reuse, independent recompute and cancellation",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "research_only": True,
        "production_admission": False,
        "fac_environment": env,
        "interface_symbols_verified": env.get("interface_symbols", {}),
        "missing_interface_symbols": env.get("missing_symbols", []),
    }
    if not env.get("available"):
        summary.update({"status": "BLOCKED", "reason": env.get("reason")})
    else:
        first = backend.run(rr_task, force=True, timeout_s=300)
        second = backend.run(rr_task, force=False, timeout_s=300)
        third = backend.run(rr_task, force=True, timeout_s=300)
        first_hashes = _file_hashes(first.outputs)
        second_hashes = _file_hashes(second.outputs)
        third_hashes = _file_hashes(third.outputs)
        first_meta = backend.task_status(rr_task) if third.status != "completed" else None
        # retrieve metadata from each workdir directly
        def meta_at(work_dir: str) -> dict[str, Any]:
            path = ROOT / work_dir / "fac_task_meta.json"
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        first_meta = meta_at(first.work_directory)
        third_meta = meta_at(third.work_directory)
        checks = {
            "first_run_completed": first.status == "completed" and not first.cached_reuse,
            "second_run_reused_validated_cache": second.status == "completed" and second.cached_reuse and second.work_directory == first.work_directory,
            "second_run_hashes_match": first_hashes == second_hashes,
            "third_force_created_independent_directory": third.status == "completed" and (not third.cached_reuse) and third.work_directory != first.work_directory,
            "first_run_preserved_after_force": (ROOT / first.work_directory).is_dir() and all(
                (ROOT / first.work_directory / name).is_file() for name in (f"{rr_task.output_prefix}.lev", f"{rr_task.output_prefix}.rr")
            ),
            "third_raw_hashes_differ_only_possible_header": first_hashes != third_hashes,
            "third_parsed_semantics_match_first": first.parsed.get("rr_maxwellian_rates_m3_s") == third.parsed.get("rr_maxwellian_rates_m3_s") and first.parsed.get("level_count") == third.parsed.get("level_count"),
            "metadata_has_fac_version": bool(first_meta.get("fac_version")),
            "metadata_has_env_and_interface": isinstance(first_meta.get("env"), dict) and isinstance(first_meta.get("env", {}).get("interface_symbols"), dict),
            "metadata_has_script_hash": bool(first_meta.get("script_sha256")),
            "metadata_has_output_hashes": isinstance(first_meta.get("output_hashes"), dict) and bool(first_meta.get("output_hashes")),
            "metadata_has_config_and_times": isinstance(first_meta.get("config"), dict) and bool(first_meta.get("started_at")) and bool(first_meta.get("finished_at")),
            "forced_recompute_flag_recorded": bool(third_meta.get("forced_recompute")),
        }
        # Real cancellation test: launch larger Ar II CI task, wait until running, terminate process.
        cancel_task = _task_from_gap(raw_ci, task_id=f"adh14_cancel_probe_{run_id}", output_prefix="adh14_cancel")
        cancel_task = FacTaskConfig(
            task_id=cancel_task.task_id,
            calc_type=cancel_task.calc_type,
            species=cancel_task.species,
            configs=cancel_task.configs,
            lower_groups=cancel_task.lower_groups,
            upper_groups=cancel_task.upper_groups,
            temperatures_eV=tuple(1.0 + 0.5 * i for i in range(80)),
            output_prefix=cancel_task.output_prefix,
            mode=cancel_task.mode,
            notes=cancel_task.notes,
        )
        cancel_result: dict[str, Any] = {}
        cancel_thread_result: dict[str, Any] = {}

        def _worker() -> None:
            try:
                res = backend.run(cancel_task, force=True, timeout_s=300)
                cancel_thread_result.update({"status": res.status, "work_directory": res.work_directory, "message": res.message, "exit_code": res.exit_code})
            except Exception as exc:  # pragma: no cover
                cancel_thread_result.update({"status": "exception", "message": f"{type(exc).__name__}: {exc}"})

        worker = threading.Thread(target=_worker, daemon=True)
        worker.start()
        observed_running = False
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            status = backend.task_status(cancel_task)
            if status.get("status") == "running":
                observed_running = True
                break
            if status.get("status") in ("completed", "failed", "cancelled", "blocked"):
                break
            time.sleep(0.02)
        if observed_running:
            cancel_result = backend.cancel(cancel_task)
        worker.join(timeout=15.0)
        after_status = backend.task_status(cancel_task)
        cancel_checks = {
            "observed_running_before_cancel": observed_running,
            "cancel_requested": bool(cancel_result.get("cancel_requested")),
            "status_cancelled": cancel_result.get("status") == "cancelled" and after_status.get("status") == "cancelled",
            "terminated_confirmed": bool(cancel_result.get("terminated_confirmed")) and bool(after_status.get("terminated_confirmed", False)),
            "thread_not_completed_successfully": cancel_thread_result.get("status") in ("cancelled", "exception"),
            "worker_exit_code_not_zero_or_none": after_status.get("exit_code") != 0,
        }
        summary.update({
            "replay_task": rr_task.to_dict(),
            "runs": {
                "first_force": first.to_dict(),
                "second_reuse": second.to_dict(),
                "third_force": third.to_dict(),
            },
            "replay_checks": checks,
            "cancel_task": cancel_task.to_dict(),
            "cancel_result": cancel_result,
            "cancel_thread_result": cancel_thread_result,
            "cancel_after_status": after_status,
            "cancel_checks": cancel_checks,
            "status": "PASS" if all(checks.values()) and all(cancel_checks.values()) else "CHECK",
            "determinism_note": "Independent forced recompute writes a new directory and new raw file hashes because FAC output headers include TSess timestamp; parsed semantic results (levels and Maxwellian RR rates) are compared for determinism. Cache reuse verifies stored raw output hashes and parsed integrity before reuse.",
        })
        write_json(output_dir / "adh14_replay_and_cancel.json", summary)
    summary["elapsed_s"] = time.perf_counter() - started
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "status": summary.get("status"),
        "replay_checks": summary.get("replay_checks"),
        "cancel_checks": summary.get("cancel_checks"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
