# ruff: noqa: E501
"""Full Paper 1 evidence replay for ATM-08 through ATM-13.

Runs every research stage with a fresh system-issued 12-hex run ID, compares CSV,
figure hash and summary consistency against the authoritative local runs, rebuilds
the ATM-13 convergence package from fresh runs, and records elapsed times, failures,
consistency outcomes and unreplayed reasons. Read-only with respect to production code.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
import traceback
from pathlib import Path
from typing import Any

from scripts.atm08_13_common import ROOT, new_run_dir, write_json
from scripts.build_atm13_paper_convergence import (
    AUTHORITATIVE,
    REGISTRY_PATH,
    build_convergence,
)

AUTHORITATIVE_ATM13_RUN_ID = "a13d13d13d13"
VOLATILE_SUMMARY_KEYS = {
    "elapsed_s", "run_id", "output_root", "figures", "atomic_audit_file",
    "catalog_path", "claim_registry_path",
}


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalize(value: Any, fresh_run_id: str, authority_run_id: str, key: str | None = None) -> Any:
    if key in VOLATILE_SUMMARY_KEYS:
        return "<removed>"
    if isinstance(value, dict):
        return {k: _normalize(v, fresh_run_id, authority_run_id, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize(v, fresh_run_id, authority_run_id, key) for v in value]
    if isinstance(value, str):
        return value.replace(fresh_run_id, authority_run_id)
    return value


def _catalog_logically_matches(fresh_path: Path, auth_path: Path) -> bool:
    keys = (
        "candidate_figure_id", "stage", "figure_name", "caption",
        "png_sha256", "figure_hash_verified", "main_figure_selected",
    )
    with fresh_path.open(encoding="utf-8", newline="") as stream:
        fresh_rows = list(csv.DictReader(stream))
    with auth_path.open(encoding="utf-8", newline="") as stream:
        auth_rows = list(csv.DictReader(stream))
    if len(fresh_rows) != len(auth_rows):
        return False
    return all(
        all(fresh.get(key) == auth.get(key) for key in keys)
        for fresh, auth in zip(fresh_rows, auth_rows, strict=True)
    )


def _normalized_figure_bytes(path: Path, ext: str) -> bytes:
    payload = path.read_bytes()
    if ext == "png":
        return payload
    if ext == "svg":
        payload = re.sub(rb"<dc:date>[^<]*</dc:date>", b"<dc:date>X</dc:date>", payload)
        payload = re.sub(rb"\b[m][0-9a-f]{10}\b", b"MID", payload)
        payload = re.sub(rb"\b[p][0-9a-f]{10}\b", b"PID", payload)
        payload = re.sub(rb"\bC\d+_\d+_[0-9a-f]{10}\b", b"CID", payload)
        return payload
    if ext == "pdf":
        payload = re.sub(rb"/CreationDate \(D:[^)]*\)", b"/CreationDate (X)", payload)
        payload = re.sub(rb"/ModDate \(D:[^)]*\)", b"/ModDate (X)", payload)
        return payload
    return payload


def _figure_comparison(auth_file: Path, fresh_file: Path, ext: str) -> tuple[bool, bool]:
    if not auth_file.is_file() or not fresh_file.is_file():
        return False, False
    raw_equal = _sha(auth_file) == _sha(fresh_file)
    content_equal = _normalized_figure_bytes(auth_file, ext) == _normalized_figure_bytes(fresh_file, ext)
    return raw_equal, content_equal


def _compare_stage(stage: str, fresh_dir: Path, auth_dir: Path, fresh_run_id: str, auth_run_id: str) -> dict[str, Any]:
    auth_csvs = sorted(auth_dir.glob("*.csv"))
    fresh_csvs = sorted(fresh_dir.glob("*.csv"))
    auth_names = [p.name for p in auth_csvs]
    fresh_names = [p.name for p in fresh_csvs]
    equal_csv = []
    differing_csv = []
    for name in auth_names:
        if name not in fresh_names:
            differing_csv.append({"name": name, "reason": "missing_in_fresh"})
            continue
        if _sha(auth_dir / name) == _sha(fresh_dir / name):
            equal_csv.append(name)
        else:
            differing_csv.append({"name": name, "reason": "hash_mismatch"})
    for name in fresh_names:
        if name not in auth_names:
            differing_csv.append({"name": name, "reason": "extra_in_fresh"})
    auth_summary = json.loads((auth_dir / "summary.json").read_text(encoding="utf-8"))
    fresh_summary = json.loads((fresh_dir / "summary.json").read_text(encoding="utf-8"))
    summary_equal = _normalize(auth_summary, fresh_run_id, auth_run_id) == _normalize(fresh_summary, fresh_run_id, auth_run_id)
    figure_equal = []
    figure_normalized_only = []
    figure_raw_equal = []
    figure_differing = []
    for figure in auth_summary.get("figures", []):
        for ext, rel in figure["files"].items():
            auth_file = ROOT / rel
            fresh_rel = rel.replace(f"{stage}-runs/{auth_run_id}", f"{stage}-runs/{fresh_run_id}")
            fresh_file = ROOT / fresh_rel
            entry = f"{figure['name']}.{ext}"
            raw_equal, content_equal = _figure_comparison(auth_file, fresh_file, ext)
            if not auth_file.is_file() or not fresh_file.is_file():
                figure_differing.append({"file": entry, "reason": "missing_file"})
            elif content_equal:
                figure_equal.append(entry)
                if raw_equal:
                    figure_raw_equal.append(entry)
                else:
                    figure_normalized_only.append(entry)
            else:
                figure_differing.append({"file": entry, "reason": "content_mismatch"})
    return {
        "stage": stage,
        "fresh_run_id": fresh_run_id,
        "authority_run_id": auth_run_id,
        "fresh_output_root": fresh_dir.relative_to(ROOT).as_posix(),
        "csv_total": len(auth_names),
        "csv_equal_count": len(equal_csv),
        "csv_differing": differing_csv,
        "figure_files_total": len(figure_equal) + len(figure_differing),
        "figure_files_equal_count": len(figure_equal),
        "figure_files_raw_hash_equal_count": len(figure_raw_equal),
        "figure_files_normalized_only": figure_normalized_only,
        "figure_files_differing": figure_differing,
        "summary_comparable_equal": summary_equal,
    }


def _run_stage(stage: str, module_name: str, function_name: str, kwargs: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    import importlib
    module = importlib.import_module(module_name)
    function = getattr(module, function_name)
    started = time.perf_counter()
    try:
        summary = function(None, **kwargs)
        return summary, None
    except Exception:
        return None, traceback.format_exc(limit=4) + f"\nstage_wall_s={time.perf_counter() - started:.3f}"


def _claim_registry_consistency(
    fresh_registry: dict[str, Any],
    auth_registry: dict[str, Any],
    fresh_dirs: dict[str, Path],
) -> tuple[bool, bool]:
    fresh_claims = list(fresh_registry.get("claims", []))
    auth_claims = list(auth_registry.get("claims", []))
    if len(fresh_claims) != len(auth_claims):
        return False, False
    semantic_keys = (
        "claim_id", "stage", "statement", "evidence_level", "model_identity_sha256",
        "config", "replay_script", "figure_ids", "report_section",
    )
    matched = (
        fresh_registry.get("replay_script") == auth_registry.get("replay_script")
        and fresh_registry.get("model_identity_sha256") == auth_registry.get("model_identity_sha256")
    )
    bound = True
    fresh_summaries = {
        stage: json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        for stage, run_dir in fresh_dirs.items()
    }
    for fresh_claim, auth_claim in zip(fresh_claims, auth_claims, strict=True):
        if any(fresh_claim.get(key) != auth_claim.get(key) for key in semantic_keys):
            matched = False
        if sorted(Path(p).name for p in fresh_claim.get("data_files", [])) != sorted(
            Path(p).name for p in auth_claim.get("data_files", [])
        ):
            matched = False
        stage = str(fresh_claim.get("stage", ""))
        if stage not in fresh_summaries or stage not in AUTHORITATIVE:
            bound = False
            continue
        fresh_summary = fresh_summaries[stage]
        if str(fresh_claim.get("run_id")) != str(fresh_summary.get("run_id")):
            bound = False
        fresh_root = str(fresh_summary.get("output_root", ""))
        if any(not str(path).startswith(fresh_root) for path in fresh_claim.get("data_files", [])):
            bound = False
        if str(auth_claim.get("run_id")) != str(AUTHORITATIVE[stage][0]):
            bound = False
    return matched, bound


def run_replay(replay_id: str | None = None) -> dict[str, Any]:
    replay_id, output_dir = new_run_dir("replay", replay_id)
    started = time.perf_counter()
    stages = [
        ("atm08", "scripts.run_atm08_physics_baseline", "run_audit", {}),
        ("atm09", "scripts.run_atm09_observation_statistics", "run_audit", {"workers": 4}),
        ("atm10", "scripts.run_atm10_reliability_methods", "run_audit", {"workers": 4}),
        ("atm11", "scripts.run_atm11_observation_design", "run_audit", {}),
        ("atm12", "scripts.run_atm12_independent_benchmark", "run_audit", {}),
    ]
    stage_records: list[dict[str, Any]] = []
    fresh_dirs: dict[str, Path] = {}
    failures: list[dict[str, Any]] = []
    unreplayed_reasons: list[str] = []
    for stage, module_name, function_name, kwargs in stages:
        auth_run_id, auth_dir = AUTHORITATIVE[stage]
        summary, error = _run_stage(stage, module_name, function_name, kwargs)
        if error is not None or summary is None:
            failures.append({"checkpoint": f"{stage}.run_audit", "error": error})
            unreplayed_reasons.append(f"{stage} execution failed; downstream comparisons for {stage} not completed")
            stage_records.append({"stage": stage, "status": "failed", "error": error})
            continue
        fresh_run_id = str(summary["run_id"])
        fresh_dir = ROOT / str(summary["output_root"])
        fresh_dirs[stage] = fresh_dir
        comparison = _compare_stage(stage, fresh_dir, auth_dir, fresh_run_id, auth_run_id)
        stage_records.append({
            "stage": stage, "status": "success",
            "fresh_run_id": fresh_run_id,
            "fresh_output_root": summary["output_root"],
            "fresh_elapsed_s": float(summary.get("elapsed_s", 0.0)),
            **comparison,
        })
    convergence_record: dict[str, Any] = {"status": "not_run", "reason": None}
    if all(stage in fresh_dirs for stage, *_ in stages):
        try:
            convergence = build_convergence(None, run_dirs=fresh_dirs, write_tracked_registry=False)
            fresh_conv_dir = ROOT / str(convergence["output_root"])
            auth_conv_dir = AUTHORITATIVE["atm13"][1] if "atm13" in AUTHORITATIVE else ROOT / f"outputs/paper01-atm08-atm13/atm13-runs/{AUTHORITATIVE_ATM13_RUN_ID}"
            auth_conv_dir = ROOT / f"outputs/paper01-atm08-atm13/atm13-runs/{AUTHORITATIVE_ATM13_RUN_ID}"
            auth_summary = json.loads((auth_conv_dir / "summary.json").read_text(encoding="utf-8"))
            fresh_summary = json.loads((fresh_conv_dir / "summary.json").read_text(encoding="utf-8"))
            synthesis_equal = {}
            synthesis_raw_equal = {}
            for ext in ("svg", "pdf", "png"):
                auth_name = Path(auth_summary["figures"][0]["files"][ext]).name
                fresh_name = Path(fresh_summary["figures"][0]["files"][ext]).name
                auth_file = auth_conv_dir / auth_name
                fresh_file = fresh_conv_dir / fresh_name
                raw_equal, content_equal = _figure_comparison(auth_file, fresh_file, ext)
                synthesis_equal[ext] = bool(content_equal)
                synthesis_raw_equal[ext] = bool(raw_equal)
            auth_registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            fresh_registry = json.loads((fresh_conv_dir / "atm13_claim_registry.json").read_text(encoding="utf-8"))
            claim_registry_matches, claim_registry_bound = _claim_registry_consistency(
                fresh_registry, auth_registry, fresh_dirs,
            )
            convergence_record = {
                "status": "success",
                "fresh_run_id": convergence["run_id"],
                "fresh_output_root": convergence["output_root"],
                "fresh_elapsed_s": float(convergence["elapsed_s"]),
                "authority_run_id": AUTHORITATIVE_ATM13_RUN_ID,
                "candidate_figure_count": convergence["candidate_figure_count"],
                "main_figure_count": convergence["main_figure_count"],
                "figure_hash_verified_count": convergence["figure_hash_verified_count"],
                "claim_count": convergence["claim_count"],
                "synthesis_figure_files_equal": synthesis_equal,
                "synthesis_figure_raw_equal": synthesis_raw_equal,
                "claim_registry_matches_tracked": bool(claim_registry_matches),
                "claim_registry_bound_to_actual_replay_runs": bool(claim_registry_bound),
                "claim_registry_fresh_run_ids": {
                    str(claim.get("claim_id")): str(claim.get("run_id"))
                    for claim in fresh_registry.get("claims", [])
                },
                "claim_registry_authority_run_ids": {
                    str(claim.get("claim_id")): str(claim.get("run_id"))
                    for claim in auth_registry.get("claims", [])
                },
                "catalog_matches_authority": _catalog_logically_matches(
                    fresh_conv_dir / "atm13_figure_catalog.csv",
                    auth_conv_dir / "atm13_figure_catalog.csv",
                ),
            }
        except Exception:
            failures.append({"checkpoint": "atm13.build_convergence", "error": traceback.format_exc(limit=4)})
            unreplayed_reasons.append("ATM-13 convergence build failed")
            convergence_record = {"status": "failed", "error": traceback.format_exc(limit=4)}
    else:
        unreplayed_reasons.append("ATM-13 convergence skipped because one or more upstream stages failed")
    all_csv_equal = all(record.get("status") == "success" and not record.get("csv_differing") for record in stage_records)
    all_summary_equal = all(record.get("summary_comparable_equal") for record in stage_records if record.get("status") == "success")
    all_figures_equal = all(not record.get("figure_files_differing") for record in stage_records if record.get("status") == "success")
    overall = (
        not failures
        and all_csv_equal
        and all_summary_equal
        and all_figures_equal
        and convergence_record.get("status") == "success"
        and all(convergence_record.get("synthesis_figure_files_equal", {}).values())
        and bool(convergence_record.get("claim_registry_matches_tracked"))
        and bool(convergence_record.get("claim_registry_bound_to_actual_replay_runs"))
        and bool(convergence_record.get("catalog_matches_authority"))
    )
    summary = {
        "milestone": "ATM-08..ATM-13 evidence replay",
        "replay_id": replay_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": "E3 replay verification; no E4-E6 claims",
        "production_modified": False,
        "overall_passed": bool(overall),
        "stages": stage_records,
        "convergence": convergence_record,
        "failures": failures,
        "failure_checkpoints": [item["checkpoint"] for item in failures],
        "unreplayed_reasons": unreplayed_reasons,
        "consistency": {
            "csv_all_equal": bool(all_csv_equal),
            "summary_comparable_all_equal": bool(all_summary_equal),
            "figure_all_equal": bool(all_figures_equal),
            "figure_consistency_definition": "PNG byte-identical; SVG/PDF compared after normalizing embedded generation timestamp and Matplotlib random SVG element IDs; raw hash differences are recorded separately",
        },
        "note": "Fresh runs use system-issued 12-hex run IDs; authoritative outputs remain untouched. Only outputs/ local artifacts are written.",
    }
    write_json(output_dir / "replay_summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-id", default=None)
    args = parser.parse_args()
    summary = run_replay(args.replay_id)
    print(json.dumps({
        "replay_id": summary["replay_id"],
        "elapsed_s": summary["elapsed_s"],
        "overall_passed": summary["overall_passed"],
        "consistency": summary["consistency"],
        "failure_checkpoints": summary["failure_checkpoints"],
        "unreplayed_reasons": summary["unreplayed_reasons"],
        "convergence": summary["convergence"],
    }, ensure_ascii=False))
    return 0 if summary["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
