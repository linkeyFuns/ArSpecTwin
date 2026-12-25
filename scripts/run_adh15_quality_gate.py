# ruff: noqa: E501
"""ADH-15: scientific quality gate acceptance on actual CR datasets and negative rejection cases."""

from __future__ import annotations

import argparse
import csv
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.models import FileIdentity, QualityReport
from arspectwin.atomic.data_hub.quality import evaluate_cr_dataset
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED_SUMMARY = ROOT / "docs/ADH_15_QUALITY_GATE_SUMMARY.json"
ADH13_SUMMARY = ROOT / "docs/ADH_13_DATASET_BINDING_SUMMARY.json"


def _load_provenance(path: Path, scenario: str) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return [row for row in csv.DictReader(stream) if row.get("scenario") == scenario]


def _bad_asset_tests(workbench: DataWorkbench) -> dict[str, Any]:
    asset = workbench.registry.get("nist_ar_i_vacuum")
    bundle = parse_asset(ROOT, asset)
    missing_file = FileIdentity(path="data/raw/does-not-exist.tsv", role="raw_source", bytes=None, sha256=None, exists=False, layer="raw_source")
    hash_file = FileIdentity(path=asset.files[0].path, role="raw_source", bytes=123, sha256="bad-hash", exists=False, layer="raw_source")
    missing_asset = replace(asset, files=(missing_file,))
    hash_asset = replace(asset, files=(hash_file,))
    forbidden_asset = replace(asset, license_status="forbidden_test", authorization_class="prohibited_test")
    reports = {
        "missing_file": workbench.gate.evaluate(missing_asset, bundle),
        "hash_mismatch": workbench.gate.evaluate(hash_asset, bundle),
        "forbidden_license": workbench.gate.evaluate(forbidden_asset, bundle),
    }
    return {
        name: {
            "state": report.state,
            "passed": report.passed,
            "failed_checks": [c.to_dict() for c in report.checks if not c.passed],
        }
        for name, report in reports.items()
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh15", run_id)
    workbench = DataWorkbench(ROOT)
    adh13 = json.loads(ADH13_SUMMARY.read_text(encoding="utf-8"))
    provenance_path = ROOT / adh13["output_root"] / "adh13_process_provenance.csv"
    dataset_reports: dict[str, Any] = {}
    scenario_rows = {row["scenario"]: row for row in adh13["scenario_rows"]}
    pending_asset_map = {
        "baseline": ["baseline_ar_i_ii_53state_cr_dataset"],
        "aladdin_ar1_ground": ["baseline_ar_i_ii_53state_cr_dataset", "nifs_aladdin_ar_ionization"],
        "ieej_ar1_ground": ["baseline_ar_i_ii_53state_cr_dataset", "nifs_ieej_ar_cross_sections"],
    }
    for scenario, row in scenario_rows.items():
        dataset = AtomicKineticDataset.model_validate_json((ROOT / row["dataset_path"]).read_text(encoding="utf-8"))
        provenance = _load_provenance(provenance_path, scenario)
        asset_reports = {}
        for asset_id in pending_asset_map.get(scenario, []):
            asset = workbench.registry.get(asset_id)
            bundle = parse_asset(ROOT, asset)
            asset_reports[asset_id] = workbench.gate.evaluate(asset, bundle)
        strict = evaluate_cr_dataset(workbench.gate, dataset, policy="strict", provenance_rows=provenance, asset_reports=asset_reports)
        research = evaluate_cr_dataset(workbench.gate, dataset, policy="research_scenario", provenance_rows=provenance, asset_reports=asset_reports)
        dataset_reports[scenario] = {
            "strict": strict.to_dict(),
            "research_scenario": research.to_dict(),
        }

    # Negative dataset tests: effective coefficient mixing and missing provenance.
    baseline_dataset = AtomicKineticDataset.model_validate_json((ROOT / scenario_rows["baseline"]["dataset_path"]).read_text(encoding="utf-8"))
    baseline_provenance = _load_provenance(provenance_path, "baseline")
    first_level = baseline_dataset.snapshot.levels[0].level_id
    second_level = baseline_dataset.snapshot.levels[1].level_id
    effective_process = KineticProcess(
        process_id="effective:test-mixed",
        from_level_id=first_level,
        to_level_id=second_level,
        kind="ionization",
        recombination_mechanism=None,
        quantity="effective_cr_rate",
        unit="cm3/s",
        axis="electron_temperature_eV",
        grid_eV=(1.0, 2.0),
        density_grid_m3=(1.0e16, 1.0e17),
        values=(1.0e-12, 1.0e-12, 2.0e-12, 2.0e-12),
        source_id="openadas-adf07",
    )
    mixed_dataset = baseline_dataset.model_copy(update={"processes": (*baseline_dataset.processes, effective_process)})
    mixed_report = evaluate_cr_dataset(workbench.gate, mixed_dataset, policy="research_scenario", provenance_rows=baseline_provenance)
    missing_provenance_report = evaluate_cr_dataset(workbench.gate, baseline_dataset, policy="research_scenario", provenance_rows=[])
    rejected_asset_report = evaluate_cr_dataset(
        workbench.gate,
        baseline_dataset,
        policy="research_scenario",
        provenance_rows=baseline_provenance,
        asset_reports={"synthetic_rejected": QualityReport(
            asset_id="synthetic_rejected", state="rejected_conflict", checks=(), quality_grade="rejected",
            license_status="forbidden", redistribution_allowed=False,
        )},
    )
    bad_assets = _bad_asset_tests(workbench)

    checks = {
        "baseline_research_scenario_accepted_with_warnings": dataset_reports["baseline"]["research_scenario"]["accepted"] and dataset_reports["baseline"]["research_scenario"]["state"] == "research_scenario_usable_with_explicit_warnings",
        "baseline_strict_rejected": not dataset_reports["baseline"]["strict"]["accepted"] and dataset_reports["baseline"]["strict"]["state"].startswith("rejected"),
        "aladdin_research_scenario_accepted_with_warnings": dataset_reports["aladdin_ar1_ground"]["research_scenario"]["accepted"],
        "aladdin_strict_rejected": not dataset_reports["aladdin_ar1_ground"]["strict"]["accepted"],
        "ieej_research_scenario_accepted_with_warnings": dataset_reports["ieej_ar1_ground"]["research_scenario"]["accepted"],
        "ieej_strict_rejected": not dataset_reports["ieej_ar1_ground"]["strict"]["accepted"],
        "effective_mixed_dataset_rejected": (not mixed_report.accepted) and mixed_report.metrics["effective_mixed_count"] == 1,
        "missing_provenance_dataset_rejected": (not missing_provenance_report.accepted) and missing_provenance_report.metrics["error_count"] > 0,
        "rejected_asset_dataset_rejected": not rejected_asset_report.accepted,
        "missing_file_asset_rejected": bad_assets["missing_file"]["state"] == "rejected_conflict" and not bad_assets["missing_file"]["passed"],
        "hash_mismatch_asset_rejected": bad_assets["hash_mismatch"]["state"] == "rejected_conflict" and not bad_assets["hash_mismatch"]["passed"],
        "forbidden_license_asset_rejected": bad_assets["forbidden_license"]["state"] == "rejected_conflict" and not bad_assets["forbidden_license"]["passed"],
    }
    summary = {
        "milestone": "ADH-15 scientific quality gate on source-bound CR datasets",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "dataset_reports": dataset_reports,
        "negative_tests": {
            "effective_mixed": mixed_report.to_dict(),
            "missing_provenance": missing_provenance_report.to_dict(),
            "rejected_asset": rejected_asset_report.to_dict(),
            "bad_assets": bad_assets,
        },
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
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
        "status": summary["status"],
        "checks": summary["checks"],
        "baseline_metrics": summary["dataset_reports"]["baseline"]["research_scenario"]["metrics"],
        "aladdin_metrics": summary["dataset_reports"]["aladdin_ar1_ground"]["research_scenario"]["metrics"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
