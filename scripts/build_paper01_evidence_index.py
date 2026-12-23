"""Build the unified Paper 1 evidence manifest and result-to-evidence checklist."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    from .paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact
except ImportError:
    from paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact

RUNS = {
    "ATM-03R": ("atm03r-runs", "d2e3f4a5b6c7", "summary.json", "all 26 blind cases verified; new split protocol v0.2.0"),
    "ATM-04": ("atm04-runs", "d4e5f6a7b8c9", "summary.json", "all 26 historical blind + 6 heldout cases with 4 strategies (29-line proxy)"),
    "ATM-05": ("atm05-runs", "e5f6a7b8c9d0", "summary.json", "objective scan, Jacobian/SVD/Fisher, profile, multistart, nuisance sensitivity"),
    "ATM-06": ("atm06-runs", "a7b8c9d0e1f2", "summary.json", "75 design-grid rows, 21 representative instrument configs, 19 perturbations"),
    "ATM-07": ("atm07-runs", "b8c9d0e1f2a3", "summary.json", "control ablation + 4 conditions x 100 Monte Carlo draws"),
    "FIGURES": ("figures", "4567abcd8901", "figures_manifest.json", "15 figures in style v2 (SVG/PDF/PNG 300dpi)"),
}
KEY_FILES = {
    "ATM-03R": ["summary.json", "historical_verification.json", "split_protocol_v0p2.json",
                "truth_isolation_checks.json", "reliability_zero_residual_audit.json",
                "quasineutral_summary.json", "dataset_integrity.json", "signed_bias_audit.csv"],
    "ATM-04": ["summary.json", "atm04_inversion_results.csv", "atm04_strategy_summary.csv"],
    "ATM-05": ["summary.json", "objective_surface.npz", "objective_surface.csv",
               "profile_likelihood.csv", "multistart_candidates.csv",
               "observable_comparison.csv", "nuisance_sensitivity.csv", "jacobian_sensitivity.csv"],
    "ATM-06": ["summary.json", "design_grid.csv", "instrument_information.csv", "perturbation_sensitivity.csv"],
    "ATM-07": ["summary.json", "control_ablation.csv", "monte_carlo_observations.csv", "monte_carlo_summary.csv"],
    "FIGURES": ["figures_manifest.json"],
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_record(milestone: str, base: Path) -> dict[str, Any]:
    folder, run_id, _, note = RUNS[milestone]
    directory = base / folder / run_id
    if not directory.is_dir():
        raise FileNotFoundError(f"missing evidence run: {directory}")
    files = {}
    for name in KEY_FILES[milestone]:
        path = directory / name
        if not path.is_file():
            raise FileNotFoundError(f"missing evidence file: {path}")
        files[name] = {
            "path": str(path.relative_to(ROOT)),
            "bytes": path.stat().st_size,
            "sha256": _sha(path),
        }
    return {
        "milestone": milestone,
        "run_id": run_id,
        "directory": str(directory.relative_to(ROOT)),
        "role": note,
        "files": files,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "evidence-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"evidence index run exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    base = EVIDENCE_ROOT
    runs = {milestone: _run_record(milestone, base) for milestone in RUNS}
    manifest = {
        "paper": "Paper 1: Instrument-aware identifiability and diagnostic limits of OES in low-temperature argon plasmas",
        "evidence_run_id": run_id,
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "release_gates": {
            "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
            "layer_d": "BLOCKED",
            "m2_eedf": "unreviewed",
        },
        "runs": runs,
        "replay_commands": [
            ".venv/Scripts/python.exe scripts/run_atm03r_audit.py --run-id d2e3f4a5b6c7",
            ".venv/Scripts/python.exe scripts/run_atm04_robust_inversion.py --run-id d4e5f6a7b8c9",
            ".venv/Scripts/python.exe scripts/run_atm05_identifiability.py --run-id e5f6a7b8c9d0",
            ".venv/Scripts/python.exe scripts/run_atm06_instrument_limits.py --run-id a7b8c9d0e1f2",
            ".venv/Scripts/python.exe scripts/run_atm07_mismatch_uncertainty.py --run-id b8c9d0e1f2a3 --draws 100",
            ".venv/Scripts/python.exe scripts/build_paper01_figures.py --run-id 4567abcd8901",
            ".venv/Scripts/python.exe scripts/build_paper01_evidence_index.py --run-id 5678abcd9012",
        ],
        "failed_or_superseded_runs": [
            {
                "path": "outputs/p1-instrument-validation-coverage-v0.1.0/runs/e1f2a3b4c5d6",
                "reason": "P1-05 earlier 80-eval instrument EEDF budget exhausted; fixed at 140 budget in later runs",
            },
            {
                "path": "outputs/paper01-instrument-aware-identifiability/atm06-runs/f6a7b8c9d0e1",
                "reason": "ATM-06 first run failed because +/-0.1 nm shifted instrument edges exceeded unshifted source grid; fixed by shifted source spectra",
            },
            {
                "path": "outputs/paper01-instrument-aware-identifiability/atm04-runs/b2c3d4e5f6a7",
                "reason": "ATM-04 early run used too narrow density upper bound and weaker dictionary; superseded by d4e5f6a7b8c9",
            },
        ],
        "recovery_checkpoints": [
            "ATM-04 currently recomputes all 26 historical blind cases and 6 heldout cases using 29-line radiance proxy observations; full 128-pixel historical-instrument pixel-level multistart recomputation remains a compute checkpoint.",
            "ATM-05 objective scan grid 17x17 has only one point within the local 1sigma/95% Delta-chi2 contour at the reference noise; finer adaptive grid around the reference is a planned refinement.",
            "ATM-06 perturbation study uses forwarded expected counts and relative-noise Fisher proxy; calibrated detector Poisson/readout response requires E4 instrument data.",
            "ATM-07 uncertainty sweeps are synthetic parameterized rate/EEDF scenarios, not sourced physical uncertainty distributions; 100 draws per condition were run with MCSE reported.",
        ],
        "result_to_evidence": [
            {"result": "Historical 144/26 blind artifacts reproduced and integrity verified", "evidence": "ATM-03R: historical_verification.json, dataset_integrity.json"},
            {"result": "Physical group/parameter-region/cross-model split protocol v0.2.0 isolates leakage", "evidence": "ATM-03R: split_protocol_v0p2.json/csv"},
            {"result": "Truth isolation and integrity negative tests", "evidence": "ATM-03R: truth_isolation_checks.json, dataset_integrity.json; tests/test_paper01_milestones.py"},
            {"result": "Quasi-neutral vs external electron bath audit", "evidence": "ATM-03R: quasineutral_consistency.csv, quasineutral_summary.json"},
            {"result": "Signed baseline/inversion wrong-direction correction audit", "evidence": "ATM-03R: signed_bias_audit.csv"},
            {"result": "Robust strategy convergence and classification", "evidence": "ATM-04: atm04_strategy_summary.csv, atm04_inversion_results.csv; fig14"},
            {"result": "2D objective surface, local SVD/Fisher, weak direction, profile likelihood, nuisance sensitivity", "evidence": "ATM-05: objective_surface.npz, jacobian_sensitivity.csv, profile_likelihood.csv, nuisance_sensitivity.csv; figs 04-09"},
            {"result": "Instrument FWHM/sampling/SNR/band limits and perturbation sensitivity", "evidence": "ATM-06: design_grid.csv, instrument_information.csv, perturbation_sensitivity.csv; figs 02-03"},
            {"result": "Single-factor mismatch bias and Monte Carlo uncertainty/coverage/reliability rates", "evidence": "ATM-07: control_ablation.csv, monte_carlo_summary.csv; figs 10-13"},
            {"result": "Forward single-factor EEDF/rate/density shape response", "evidence": "P1 baseline audit b1c2d3e4f5a7: single_factor_matrix.csv; fig15"},
        ],
    }
    write_json_artifact(output_dir / "evidence_manifest.json", manifest)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "evidence_run_id": run_id,
        "evidence_level": "E3",
        "source_runs": {key: value["run_id"] for key, value in runs.items()},
    })
    print(json.dumps({
        "evidence_run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "run_count": len(runs),
        "result_to_evidence_count": len(manifest["result_to_evidence"]),
        "replay_command_count": len(manifest["replay_commands"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
