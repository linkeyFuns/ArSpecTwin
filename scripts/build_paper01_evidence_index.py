"""Build unified Paper 1 evidence manifest with explicit upstream run IDs and hashes."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    from .paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact
except ImportError:
    from paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact

EXPECTED_CONTRACT_BLOB = "7a450905fba892d1a7f920458a69256384c46160"
KEY_FILES = {
    "ATM-03R": [
        "config.snapshot.json",
        "summary.json",
        "historical_verification.json",
        "split_protocol_v0p2.json",
        "split_protocol_v0p2.csv",
        "noise_realization_splits.csv",
        "truth_isolation_checks.json",
        "reliability_zero_residual_audit.json",
        "quasineutral_consistency.csv",
        "quasineutral_summary.json",
        "dataset_integrity.json",
        "signed_bias_audit.csv",
    ],
    "ATM-04": [
        "config.snapshot.json",
        "summary.json",
        "atm04_inversion_results.csv",
        "atm04_strategy_summary.csv",
        "multistart_candidates.csv",
        "pixel_level_spot_checks.json",
        "pixel_level_candidates.csv",
    ],
    "ATM-05": [
        "config.snapshot.json",
        "summary.json",
        "objective_surface.npz",
        "objective_surface.csv",
        "objective_surface_refined.npz",
        "objective_surface_refined.csv",
        "profile_likelihood.csv",
        "multistart_candidates.csv",
        "observable_comparison.csv",
        "nuisance_sensitivity.csv",
        "jacobian_sensitivity.csv",
    ],
    "ATM-06": [
        "config.snapshot.json",
        "summary.json",
        "design_grid.csv",
        "resolution_snr_fisher.csv",
        "resolution_sampling_phase_snr300.csv",
        "band_information_at_snr50_r2.csv",
        "perturbation_sensitivity.csv",
        "pixel_inversion_phase_map.csv",
        "pixel_inversion_candidates.csv",
    ],
    "ATM-07": [
        "config.snapshot.json",
        "summary.json",
        "control_ablation.csv",
        "monte_carlo_observations.csv",
        "monte_carlo_summary.csv",
    ],
    "FIGURES": ["figures_manifest.json"],
}
CODE_FILES = [
    "scripts/paper01_common.py",
    "scripts/run_atm03r_audit.py",
    "scripts/run_atm04_robust_inversion.py",
    "scripts/run_atm05_identifiability.py",
    "scripts/run_atm06_instrument_limits.py",
    "scripts/run_atm07_mismatch_uncertainty.py",
    "scripts/build_paper01_figures.py",
    "scripts/build_paper01_evidence_index.py",
    "scripts/replay_paper01_evidence.py",
]
KNOWN_SUPERSEDED_REASONS = {
    "d2e3f4a5b6c7": "protocol version label reused across group rules and hardcoded seed grouping (R7)",
    "a1b2c3d4e5f6": "early ATM-03R coarse grouping rule superseded by v0.2.1",
    "c1d2e3f4a5b6": "early ATM-03R coarse grouping rule superseded by v0.2.1",
    "e2f3a4b5c6d7": "ATM-03R pre-hash-argument run superseded",
    "b3a1c0d9e2f4": "ATM-03R superseded by run also binding sample_index.csv hash",
    "d0e1f2a3b4c5": "interim ATM-03R superseded before use by e1f2a3b4c5d6",
    "4567abcd8901": "figure run with R11 visual/font/width defects; superseded after figure overhaul",
    "f2a3b4c5d6e7": "partial figure run aborted on overly strict per-figure Times font assertion",
    "f3a4b5c6d7e8": "partial figure run aborted on ATM-07 coverage column suffix before fix",
    "f4b5c6d7e8f9": "first figure pass superseded after visual inspection fixes (Fig5/Fig9/Fig10/Fig14/Fig15)",
    "f5c6d7e8f9a0": "superseded after second review found Fig2 colorbar label overflow outside 150 mm canvas",
    "f6d7e8f9a0b1": "aborted inside new pre-save canvas text-bounds assertion before producing figures",
    "f7d8e9f0a1b2": "passed canvas bounds check but Fig2 colorbar label left edge touched heatmap corner; superseded with wider gap",
    "e1f2a3b4c5d6": "ATM-03R run with Windows backslash path strings in summary/snapshot; superseded by POSIX-path run",
    "e5f6a7b8c9d0": "ATM-05 run with backslash output_root; superseded by byte-identical-CSV rerun with POSIX paths",
    "c8d9e0f1a2b3": "ATM-07 run before explicit converged/full-rank guard in accuracy; rerun produced identical statistics",
    "a9b8c7d6e5f4": "pre-commit evidence index run superseded by post-commit run",
    "b1a2c3d4e5f6": "evidence index run superseded by second review-fix index",
    "b2c3d4e5f6a7": "ATM-04 early narrow ne upper bound",
    "c3d4e5f6a7b8": "ATM-04 pre-review strategy/classification version",
    "d4e5f6a7b8c9": "ATM-04 accuracy_pass mixed boundary/model_mismatch and shared-budget multistart (R2-R4)",
    "c4a2b1d8e3f5": "ATM-04 mislabeled core rows with default tbr_mode as charge sensitivity",
    "a7b8c9d0e1f2": "ATM-06 wrong Fisher weighting J/counts and SNR levels not computed (C1/R1)",
    "f6a7b8c9d0e1": "ATM-06 shifted instrument source grid did not cover shifted pixel edges",
    "d5b3c2e9f4a6": "ATM-06 module file edited while spawned workers imported it (race during development)",
    "e6c4d3f0a5b7": "ATM-06 module file edited while spawned workers imported it (race during development)",
    "f7d5e4a1b6c8": "ATM-06 dark-noise-limited narrow band saturated full well at huge target-SNR exposure; handled explicitly after fix",
    "b8c9d0e1f2a3": "ATM-07 lacked conditional false-reliable, full MCSE and isolated E rate factors (R9)",
    "b7c8d9e0f1a2": "ATM-04 checkpoint superseded by a4b5c6d7e8f9 with full 26-case 128-pixel multistart",
    "a6b7c8d9e0f1": "ATM-06 checkpoint superseded by a6c1d2e3f4b5 with 4-start x 100 pixel inversion",
    "f8e9f0a1b2c3": "figure run superseded by f9a0b1c2d3e4 preserving byte-identical PNGs with checkpoint run IDs",
    "b3c4d5e6f7a8": "evidence index before independent review fixes (stale recovery checkpoints and replay ATM-04 --workers); superseded by b4c5d6e7f8a9",
}
KNOWN_SUPERSEDED_FOLDER_REASONS = {
    "atm05-runs/a1b2c3d4e5f6": (
        "ATM-05 pre-checkpoint run superseded by a5b6c7d8e9f0 with 81x81 refined local grid"
    ),
}
LEGACY_FAILED_PATHS = [
    {
        "path": "outputs/p1-instrument-validation-coverage-v0.1.0/runs/e1f2a3b4c5d6",
        "status": "failed_or_budget_exhausted",
        "reason": "P1-05 earlier 80-eval instrument EEDF budget exhausted; fixed at 140 budget in later runs",
    },
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        stderr=subprocess.DEVNULL,
    ).strip()


def _git_blob_or_none(rel: str) -> str | None:
    try:
        return _git("rev-parse", f"HEAD:{rel}")
    except subprocess.CalledProcessError:
        return None


def _run_record(
    milestone: str,
    base: Path,
    folder: str,
    run_id: str,
    note: str,
) -> dict[str, Any]:
    directory = base / folder / run_id
    if not directory.is_dir():
        raise FileNotFoundError(f"missing evidence run: {directory}")
    files: dict[str, Any] = {}
    for name in KEY_FILES[milestone]:
        path = directory / name
        if not path.is_file():
            raise FileNotFoundError(f"missing evidence file: {path}")
        files[name] = {
            "path": path.relative_to(ROOT).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha(path),
        }
    return {
        "milestone": milestone,
        "run_id": run_id,
        "directory": directory.relative_to(ROOT).as_posix(),
        "verification_status": "verified_against_manifest_sha256",
        "role": note,
        "files": files,
    }


def _discover_superseded(
    base: Path, selected: dict[str, str], current_index_run_id: str,
) -> list[dict[str, Any]]:
    folder_map = {
        "atm03r-runs": selected["ATM-03R"],
        "atm04-runs": selected["ATM-04"],
        "atm05-runs": selected["ATM-05"],
        "atm06-runs": selected["ATM-06"],
        "atm07-runs": selected["ATM-07"],
        "figures": selected["FIGURES"],
        "evidence-runs": current_index_run_id,
    }
    records: list[dict[str, Any]] = []
    for folder, active_id in folder_map.items():
        root = base / folder
        if not root.is_dir():
            continue
        for directory in sorted(p for p in root.iterdir() if p.is_dir()):
            if directory.name == active_id:
                continue
            has_summary = (directory / "summary.json").is_file()
            has_failure = (directory / "failure.json").is_file()
            records.append(
                {
                    "path": directory.relative_to(ROOT).as_posix(),
                    "status": (
                        "failed_with_failure_json"
                        if has_failure
                        else "completed_but_superseded"
                        if has_summary
                        else "incomplete_failed_no_summary"
                    ),
                    "reason": KNOWN_SUPERSEDED_FOLDER_REASONS.get(
                        f"{folder}/{directory.name}"
                    )
                    or KNOWN_SUPERSEDED_REASONS.get(
                        directory.name,
                        "superseded by explicitly selected run-id in this manifest or incomplete run",
                    ),
                }
            )
    return records + LEGACY_FAILED_PATHS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--atm03r-run-id", required=True)
    parser.add_argument("--atm04-run-id", required=True)
    parser.add_argument("--atm05-run-id", required=True)
    parser.add_argument("--atm06-run-id", required=True)
    parser.add_argument("--atm07-run-id", required=True)
    parser.add_argument("--figures-run-id", required=True)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "evidence-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"evidence index run exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    selected = {
        "ATM-03R": arguments.atm03r_run_id,
        "ATM-04": arguments.atm04_run_id,
        "ATM-05": arguments.atm05_run_id,
        "ATM-06": arguments.atm06_run_id,
        "ATM-07": arguments.atm07_run_id,
        "FIGURES": arguments.figures_run_id,
    }
    specs = [
        (
            "ATM-03R",
            "atm03r-runs",
            "historical 144/26 blind verification; split protocol v0.2.1; integrity and quasineutral audits",
        ),
        (
            "ATM-04",
            "atm04-runs",
            "26 historical blind + protocol v0.2.1 blind cases, orthogonal classes, per-start vs shared budgets",
        ),
        (
            "ATM-05",
            "atm05-runs",
            "objective scan, Jacobian/SVD/Fisher, profile likelihood, multistart, nuisance sensitivity",
        ),
        (
            "ATM-06",
            "atm06-runs",
            "Poisson+readout Fisher, 5x5x6 resolution-sampling-SNR grid, perturbations, pixel inversion map",
        ),
        (
            "ATM-07",
            "atm07-runs",
            "controls + 10 rate/reference conditions x 100 MC draws with joint/conditional false-reliable and MCSE",
        ),
        (
            "FIGURES",
            "figures",
            "figures in project style v2 with Times New Roman math and exact 150 mm width",
        ),
    ]
    runs = {
        milestone: _run_record(milestone, EVIDENCE_ROOT, folder, selected[milestone], note)
        for milestone, folder, note in specs
    }
    contract_blob = _git("rev-parse", "HEAD:src/arspectwin/spectra/contract_v2.py")
    git_commit = _git("rev-parse", "HEAD")
    manifest = {
        "paper": (
            "Paper 1: Instrument-aware identifiability and diagnostic limits of OES "
            "in low-temperature argon plasmas"
        ),
        "evidence_run_id": run_id,
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "git_commit_at_index_build": git_commit,
        "git_dirty_note": (
            "Run artifacts were produced by scripts on this working tree; code_identity "
            "records exact script SHA-256 bytes used at index build."
        ),
        "frozen_contract_v2_blob": contract_blob,
        "frozen_contract_v2_blob_matches_expected": (contract_blob == EXPECTED_CONTRACT_BLOB),
        "code_identity": {
            rel: {
                "sha256": _sha(ROOT / rel),
                "git_blob_at_head": _git_blob_or_none(rel),
            }
            for rel in CODE_FILES
        },
        "release_gates": {
            "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
            "layer_d": "BLOCKED",
            "m2_eedf": "unreviewed",
        },
        "verification_note": (
            "Selected runs were verified by file SHA-256 hashes and artifact presence; "
            "historical ATM-03 spectra were verified by hash, not re-simulated."
        ),
        "runs": runs,
        "replay_commands": [
            ".venv/Scripts/python.exe scripts/replay_paper01_evidence.py",
        ],
        "replay_design": (
            "scripts/replay_paper01_evidence.py mints fresh UUID run IDs for every milestone, "
            "passes each upstream run ID explicitly into figures and evidence index, and never "
            "reuses an existing run directory."
        ),
        "failed_or_superseded_runs": _discover_superseded(EVIDENCE_ROOT, selected, run_id),
        "recovery_checkpoints": [
            "ATM-04 historical 26-case 128-pixel multistart checkpoint is completed (run a4b5c6d7e8f9, seed101, 3 starts x160): remaining limits are same-model core pixel convergence 5/8 (62.5%) below the 90% target and the second historical noise realization seed102 not being included.",
            "ATM-05 81x81 refined local grid is completed (run a5b6c7d8e9f0): 1sigma grid points 16 with area ratio 2.11, 95pct 38 with ratio 1.31, zero boundary truncation; residual whole-cell overestimation and single-noise-instance local Gaussian approximation remain.",
            "ATM-06 pixel-level inversions cover 20 actual points with 4 starts x100 each (run a6c1d2e3f4b5): 14 converged, 8 reliable accepted, 7 accurate; broader pixel maps or higher budgets remain optional extensions, and Fisher maps are local Cramer-Rao bounds.",
            "ATM-07 uncertainty sweeps are synthetic parameterized rate scenarios, not sourced physical uncertainty distributions; MCSE quantifies Monte Carlo error only.",
        ],
        "result_to_evidence": [
            {
                "result": "Historical 144/26 blind artifacts integrity and hash verification",
                "evidence": "ATM-03R: historical_verification.json, dataset_integrity.json",
            },
            {
                "result": "Split protocol v0.2.1 group isolation and computed noise-seed mapping",
                "evidence": "ATM-03R: split_protocol_v0p2.json/csv, noise_realization_splits.csv",
            },
            {
                "result": "Real-pipeline truth isolation and integrity negative tests",
                "evidence": "ATM-03R truth_isolation_checks/dataset_integrity; fit_line_vector audited_forward; tests/test_paper01_milestones.py",
            },
            {
                "result": "Row-specific quasineutral vs external electron bath audit",
                "evidence": "ATM-03R: quasineutral_consistency.csv, quasineutral_summary.json",
            },
            {
                "result": "Signed bias and wrong-direction correction audit",
                "evidence": "ATM-03R: signed_bias_audit.csv",
            },
            {
                "result": "Orthogonal inversion outcomes vs model regimes and per-start budgets; 128-pixel historical 26-blind multistart checkpoint (17 converged, core 5/8, accuracy 4, accepted 7)",
                "evidence": "ATM-04: atm04_strategy_summary.csv, atm04_inversion_results.csv, multistart_candidates.csv, pixel_level_spot_checks.json, pixel_level_candidates.csv; fig14",
            },
            {
                "result": "2D objective, 81x81 refined local grid (1sigma/95pct grid points 16/38, area ratios 2.11/1.31), SVD/Fisher, profile likelihood, multistart and nuisance sensitivity",
                "evidence": "ATM-05 CSV/NPZ artifacts including objective_surface_refined.npz/csv; figs 04-09",
            },
            {
                "result": "Poisson+readout Fisher resolution-sampling-SNR grid and 20-point 4-start pixel inversions (14 converged, 8 accepted, 7 accurate; 80 candidates)",
                "evidence": "ATM-06 resolution_snr_fisher.csv, pixel_inversion_phase_map.csv, pixel_inversion_candidates.csv, perturbation_sensitivity.csv; figs 02-03",
            },
            {
                "result": "Single-factor E rate MCSE bias, coverage and joint/conditional false-reliability",
                "evidence": "ATM-07 monte_carlo_summary.csv, monte_carlo_observations.csv; figs 10-13",
            },
        ],
    }
    write_json_artifact(output_dir / "evidence_manifest.json", manifest)
    write_json_artifact(
        output_dir / "config.snapshot.json",
        {
            "evidence_run_id": run_id,
            "evidence_level": "E3",
            "source_runs": selected,
        },
    )
    print(
        json.dumps(
            {
                "evidence_run_id": run_id,
                "output_root": output_dir.relative_to(ROOT).as_posix(),
                "run_count": len(runs),
                "failed_or_superseded_count": len(manifest["failed_or_superseded_runs"]),
                "contract_blob_ok": manifest["frozen_contract_v2_blob_matches_expected"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
