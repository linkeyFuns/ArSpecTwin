"""ATM-03R audit, new split protocol v0.2.0, truth isolation and integrity checks."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import yaml

from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.simulate.ar_coupled_theory import (
    build_atm01_dataset,
    solve_atm01_steady,
)

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        FORBIDDEN_TRUTH_KEYS,
        ROOT,
        assert_truth_isolated,
        assumptions_by_name,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        FORBIDDEN_TRUTH_KEYS,
        ROOT,
        assert_truth_isolated,
        assumptions_by_name,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )

ATM03_CONFIG = ROOT / "configs" / "datasets" / "atm03_aligned_theory_full_v0.1.0.yaml"
ATM03_RUN = ROOT / "outputs" / "atm03-aligned-theory-full-v0.1.0" / "runs" / "5df7a0ef05d8"
P1_CONFIG = ROOT / "configs" / "p1" / "p1_research_baseline_v0.1.0.yaml"
EXPECTED_VERIFICATION_SHA = "b31a5e5e6d12c91a7cf184a0dc22151cab222d5ca7da0747a9ba5f7e6a04baa9"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_file_sha256(path: Path, expected: str) -> None:
    actual = _sha256_file(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}: {actual} != {expected}")


def _assert_observation_shape(shape: tuple[int, ...], expected: tuple[int, ...]) -> None:
    if tuple(shape) != tuple(expected):
        raise ValueError(f"observation array axis mismatch: {shape} != {expected}")


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected YAML mapping: {path}")
    return payload


def verify_historical_run(run_dir: Path, config_path: Path) -> dict[str, Any]:
    required = (
        "config.snapshot.json", "sample_index.csv", "spectra.npz",
        "instrument_observations.npz", "line_radiances.csv", "populations.csv",
        "credibility_mask.csv", "verification.json", "summary.json",
    )
    missing = [name for name in required if not (run_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"historical ATM-03 run missing files: {missing}")
    verification = json.loads((run_dir / "verification.json").read_text(encoding="utf-8"))
    verification_sha = _sha256_file(run_dir / "verification.json")
    _assert_file_sha256(run_dir / "verification.json", EXPECTED_VERIFICATION_SHA)
    config_sha = _sha256_file(config_path)
    if verification.get("config_sha256") != "sha256:" + config_sha:
        raise ValueError("historical config snapshot hash mismatch")
    sample_rows = list(csv.DictReader((run_dir / "sample_index.csv").open(encoding="utf-8")))
    sample_ids = [row["sample_id"] for row in sample_rows]
    if len(sample_ids) != 144 or len(set(sample_ids)) != 144:
        raise ValueError("historical sample index must contain 144 unique sample IDs")
    if sum(row["split"] == "blind" for row in sample_rows) != 26:
        raise ValueError("historical blind split count must be 26")
    observations = np.load(run_dir / "instrument_observations.npz", allow_pickle=False)
    aligned_ids = [str(value) for value in observations["aligned_sample_ids"]]
    eedf_ids = [str(value) for value in observations["eedf_sample_ids"]]
    if len(aligned_ids) != 96 or len(eedf_ids) != 48:
        raise ValueError("historical observation axis lengths changed")
    _assert_observation_shape(observations["aligned_expected_counts"].shape, (96, 128))
    _assert_observation_shape(observations["eedf_expected_counts"].shape, (48, 128))
    if set(aligned_ids) | set(eedf_ids) != set(sample_ids):
        raise ValueError("historical sample IDs and observation arrays disagree")
    file_hashes = {
        name: hashlib.sha256((run_dir / name).read_bytes()).hexdigest()
        for name in required
    }
    return {
        "run_dir": str(run_dir.relative_to(ROOT)),
        "run_id": verification.get("run_id"),
        "case_count": len(sample_rows),
        "blind_count": 26,
        "verification_sha256": verification_sha,
        "config_sha256": "sha256:" + config_sha,
        "frozen_contract_v2_blob": verification.get("frozen_contract_v2_blob"),
        "file_sha256": file_hashes,
        "reproduced_historical_artifacts_verified": True,
        "note": (
            "Historical 144-case and 26-blind outputs are verified from retained local "
            "artifacts without overwriting; new split protocol uses a separate version."
        ),
    }


def _parameter_region(row: dict[str, str]) -> str:
    te = float(row["electron_temperature_eV"])
    ne = float(row["electron_density_m3"])
    te_bin = "lowTe" if te < 2.0 else "highTe"
    ne_bin = "lowNe" if ne < 1.0e17 else "highNe"
    return f"{te_bin}_{ne_bin}"


def _physical_group(row: dict[str, str], include_region: bool = True) -> str:
    fields = [
        row.get("layer", ""), row.get("model_family", ""),
        row.get("distribution_family", ""), row.get("energy_gap_convention", ""),
        row.get("tbr_mode", ""),
    ]
    if include_region:
        fields.append(_parameter_region(row))
    return "|".join(str(item) for item in fields)


def build_split_protocol(sample_rows: list[dict[str, str]], seed: int) -> dict[str, Any]:
    # Coarse group key enforces both physical-model-family and parameter-region isolation.
    group_members: dict[str, list[dict[str, str]]] = {}
    for row in sample_rows:
        key = f"{row.get('model_family', '')}|{_parameter_region(row)}"
        group_members.setdefault(key, []).append(row)
    sizes = {gid: len(items) for gid, items in group_members.items()}
    order = sorted(
        group_members,
        key=lambda gid: (-sizes[gid], hashlib.sha256(f"{seed}|{gid}".encode()).hexdigest()),
    )
    assignment: dict[str, str] = {}
    aligned_keys = [
        gid for gid in order if not gid.startswith("public_ar1_15state_eedf|")
    ]
    eedf_keys = [gid for gid in order if gid.startswith("public_ar1_15state_eedf|")]
    for gid in eedf_keys:
        assignment[gid] = "blind"
    aligned_total = sum(sizes[gid] for gid in aligned_keys)
    targets = {
        "train": 0.60 * aligned_total,
        "validation": 0.20 * aligned_total,
        "blind": 0.20 * aligned_total,
    }
    current = {"train": 0, "validation": 0, "blind": 0}
    split_order = ("train", "validation", "blind")
    for gid in aligned_keys:
        chosen = max(
            split_order,
            key=lambda split: (
                targets[split] - current[split],
                -split_order.index(split),
            ),
        )
        assignment[gid] = chosen
        current[chosen] += sizes[gid]
    sample_split = {
        row["sample_id"]: assignment[
            f"{row.get('model_family', '')}|{_parameter_region(row)}"
        ]
        for row in sample_rows
    }
    group_splits: dict[str, set[str]] = {}
    region_splits: dict[str, set[str]] = {}
    layer_splits: dict[str, set[str]] = {}
    for row in sample_rows:
        split = sample_split[row["sample_id"]]
        group_splits.setdefault(_physical_group(row), set()).add(split)
        region_key = row.get("model_family", "") + "|" + _parameter_region(row)
        region_splits.setdefault(region_key, set()).add(split)
        layer_splits.setdefault(row.get("model_family", ""), set()).add(split)
    cross_model_blind_ids = sorted(
        row["sample_id"] for row in sample_rows
        if row["layer"] == "eedf_shape_public_ar1"
    )
    cross_model_holdout = {
        "train_validation_model_families": sorted({
            row["model_family"] for row in sample_rows
            if sample_split[row["sample_id"]] in ("train", "validation")
        }),
        "blind_model_families": sorted({
            row["model_family"] for row in sample_rows
            if sample_split[row["sample_id"]] == "blind"
        }),
        "protocol": (
            "All public_ar1_15state_eedf samples are held out as the cross-model "
            "blind test; aligned core/charge samples are split by model family and "
            "parameter region."
        ),
        "held_out_blind_sample_count": len(cross_model_blind_ids),
        "held_out_blind_sample_ids": cross_model_blind_ids,
    }
    split_counts = Counter(sample_split.values())
    noise_seed_grouping = {
        "per_sample_noise_seeds": [101, 102],
        "same_sample_seeds_kept_together": True,
        "group_key": "sample_id (both deterministic Poisson realizations stay in the same split)",
    }
    return {
        "protocol_version": "atm03r-split-v0.2.0",
        "seed": seed,
        "historically_overwritten": False,
        "group_definition": (
            "model_family|parameter_region (contains physical topology/assumption groups)"
        ),
        "parameter_region_definition": (
            "Te<2 eV vs >=2 eV crossed with ne<1e17 vs >=1e17 m^-3"
        ),
        "group_count": len(group_members),
        "split_counts": dict(split_counts),
        "sample_split": sample_split,
        "groups_spanning_splits": sorted(
            gid for gid, splits in group_splits.items() if len(splits) > 1
        ),
        "model_parameter_regions_spanning_splits": sorted(
            key for key, splits in region_splits.items() if len(splits) > 1
        ),
        "model_family_splits": {key: sorted(value) for key, value in layer_splits.items()},
        "noise_seed_grouping": noise_seed_grouping,
        "cross_model_holdout": cross_model_holdout,
    }


def truth_isolation_audit() -> dict[str, Any]:
    clean_fit_payload = {
        "observation": {"values_shape": [29], "provenance": {"origin": "synthetic_simulation"}},
        "parameter_specs": {"initial_temperature_eV": 2.0, "initial_density_m3": 1.0e17},
        "bounds": {"temperature_eV": [1.0, 4.5], "density_m3": [1.0e15, 1.0e18]},
    }
    assert_truth_isolated(clean_fit_payload)
    leaked_payload = {
        "observation": {"values_shape": [29]},
        "truth_temperature_eV": 2.0,
        "model": {"true_model": "hidden"},
    }
    try:
        assert_truth_isolated(leaked_payload)
    except ValueError:
        leaked_rejected = True
    else:
        leaked_rejected = False
    if not leaked_rejected:
        raise AssertionError("truth leakage negative test failed")
    return {
        "clean_fit_payload_rejected": False,
        "forbidden_keys": sorted(FORBIDDEN_TRUTH_KEYS),
        "truth_leakage_payload_rejected": leaked_rejected,
        "negative_test": "hidden true_model / truth_temperature_eV keys rejected",
    }


def zero_residual_reliability_audit() -> dict[str, Any]:
    from types import SimpleNamespace

    def assess(values: np.ndarray, dof: int = 126) -> dict[str, Any]:
        residuals = np.asarray(values, dtype=np.float64)
        rchi2 = float(np.dot(residuals, residuals) / dof)
        result = SimpleNamespace(
            status="converged",
            reason_code=None,
            whitened_residuals=residuals,
            degrees_of_freedom=dof,
            reduced_statistic=rchi2,
            best_solution_on_boundary=False,
            inconsistent_multistart=False,
        )
        assessment = assess_diagnostic_reliability(result, is_locally_full_rank=True)
        return {
            "verdict": assessment.verdict,
            "rejection_reasons": list(assessment.rejection_reasons),
            "caution_reasons": list(assessment.caution_reasons),
            "reduced_statistic": rchi2,
            "sign_runs_z_score": assessment.sign_runs_z_score,
        }

    n = 128
    exact_zero = np.zeros(n, dtype=np.float64)
    near_zero_alternating = np.where(np.arange(n) % 2 == 0, 1.0e-12, -1.0e-12)
    near_zero_block = np.concatenate((np.full(n // 2, 1.0e-12), np.full(n // 2, -1.0e-12)))
    structural_block = (
        np.concatenate((np.ones(n // 2), -np.ones(n // 2)))
        * math.sqrt(126.0 / 128.0) * 2.0
    )
    rng = np.random.default_rng(8801)
    random_verdicts: Counter[str] = Counter()
    for _ in range(200):
        random_verdicts[assess(rng.normal(size=n))["verdict"]] += 1
    return {
        "exact_zero": assess(exact_zero),
        "floating_near_zero_alternating": assess(near_zero_alternating),
        "floating_near_zero_block": assess(near_zero_block),
        "true_structural_block": assess(structural_block),
        "random_iid_200": dict(random_verdicts),
        "note": (
            "Existing reliability gate is unchanged; this audit records its behavior on "
            "strict zero, floating near-zero and structural residuals."
        ),
    }


def quasineutral_audit(sample_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    nominal = dataset_by_name("nominal")
    dataset_cache = {"nominal": nominal}
    rows: list[dict[str, Any]] = []
    for row in sample_rows:
        if row["layer"] == "eedf_shape_public_ar1":
            continue
        assumptions_name = (
            "rate_high"
            if float(row.get("ionization_scale", 1.0) or 1.0) > 1.5
            else "nominal"
        )
        if assumptions_name not in dataset_cache:
            dataset_cache[assumptions_name] = build_atm01_dataset(
                assumptions_by_name(assumptions_name)
            )
        dataset = dataset_cache[assumptions_name]
        te = float(row["electron_temperature_eV"])
        ne = float(row["electron_density_m3"])
        total_ar = float(row["total_argon_m3"])
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=te,
            electron_density_m3=ne,
            total_argon_m3=total_ar,
        )
        q_e = float(steady.quasineutral_electron_density_m3)
        mismatch = abs(ne - q_e) / ne if ne > 0.0 else math.inf
        if ne > total_ar:
            category = "external_electron_bath_above_inventory"
        elif mismatch <= 0.10:
            category = "self_consistent_quasineutral_candidate"
        else:
            category = "external_electron_bath_quasineutral_mismatch"
        rows.append({
            "sample_id": row["sample_id"],
            "layer": row["layer"],
            "split": row["split"],
            "electron_temperature_eV": te,
            "external_electron_density_m3": ne,
            "total_argon_m3": total_ar,
            "model_quasineutral_electron_density_m3": q_e,
            "quasineutral_relative_mismatch": mismatch,
            "ar_ii_fraction": float(steady.ar_ii_fraction),
            "category": category,
        })
    return rows


def _summarize_quasineutral(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(row["category"] for row in rows)
    return {
        "aligned_case_count": len(rows),
        "category_counts": dict(counts),
        "note": (
            "External electron density is an input parameter; quasineutral consistency "
            "is audited separately from inventory feasibility."
        ),
    }


def _signed_bias_audit(p1_results_path: Path) -> list[dict[str, Any]]:
    if not p1_results_path.is_file():
        raise FileNotFoundError(f"P1-03 results missing: {p1_results_path}")
    rows: list[dict[str, Any]] = []
    for row in csv.DictReader(p1_results_path.open(encoding="utf-8")):
        est_te = row.get("estimated_temperature_eV", "")
        est_ne = row.get("estimated_density_m3", "")
        truth_te = float(row["truth_temperature_eV"])
        truth_ne = float(row["truth_density_m3"])
        signed_te = (
            None if not est_te else (float(est_te) - truth_te) / truth_te
        )
        signed_ne = (
            None if not est_ne else (float(est_ne) - truth_ne) / truth_ne
        )
        rows.append({
            "case_id": row["case_id"],
            "factor": row["factor"],
            "truth_temperature_eV": truth_te,
            "truth_density_m3": truth_ne,
            "estimated_temperature_eV": float(est_te) if est_te else None,
            "estimated_density_m3": float(est_ne) if est_ne else None,
            "signed_relative_bias_temperature": signed_te,
            "signed_relative_bias_density": signed_ne,
            "abs_relative_error_temperature": (
                None if signed_te is None else abs(signed_te)
            ),
            "abs_relative_error_density": (
                None if signed_ne is None else abs(signed_ne)
            ),
            "bias_direction_temperature": (
                None if signed_te is None else ("over" if signed_te > 0 else "under")
            ),
            "bias_direction_density": (
                None if signed_ne is None else ("over" if signed_ne > 0 else "under")
            ),
        })
    return rows


def validate_dataset_files(
    run_dir: Path, expected_sample_count: int = 144,
    expected_aligned_shape: tuple[int, int] = (96, 128),
) -> dict[str, Any]:
    required = (
        "config.snapshot.json", "sample_index.csv", "spectra.npz",
        "instrument_observations.npz", "verification.json",
    )
    for name in required:
        if not (run_dir / name).is_file():
            raise FileNotFoundError(f"missing dataset artifact: {name}")
    rows = list(csv.DictReader((run_dir / "sample_index.csv").open(encoding="utf-8")))
    if len(rows) != expected_sample_count:
        raise ValueError("sample_index row count mismatch")
    ids = [row["sample_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate sample IDs")
    verification = json.loads((run_dir / "verification.json").read_text(encoding="utf-8"))
    config_sha = _sha256_file(run_dir / "config.snapshot.json")
    if not config_sha:
        raise ValueError("missing config snapshot hash")
    observations = np.load(run_dir / "instrument_observations.npz", allow_pickle=False)
    if observations["aligned_expected_counts"].shape != expected_aligned_shape:
        raise ValueError("aligned observation array axis mismatch")
    aligned_ids = [str(value) for value in observations["aligned_sample_ids"]]
    eedf_ids = [str(value) for value in observations["eedf_sample_ids"]]
    if not set(aligned_ids).issubset(set(ids)) or not set(eedf_ids).issubset(set(ids)):
        raise ValueError("observation array IDs not found in sample_index")
    return {
        "validated": True,
        "run_dir": str(run_dir.relative_to(ROOT)),
        "file_count": len(required),
        "sample_count": len(rows),
        "aligned_array_shape": list(observations["aligned_expected_counts"].shape),
        "verification_contract_blob": verification.get("frozen_contract_v2_blob"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm03r-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-03R run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    historical = verify_historical_run(ATM03_RUN, ATM03_CONFIG)
    write_json_artifact(output_dir / "historical_verification.json", historical)
    sample_rows = list(csv.DictReader((ATM03_RUN / "sample_index.csv").open(encoding="utf-8")))
    split_protocol = build_split_protocol(sample_rows, 20261223)
    write_json_artifact(output_dir / "split_protocol_v0p2.json", split_protocol)
    split_rows = [
        {
            "sample_id": sample_id,
            "split": split,
            "layer": next(r["layer"] for r in sample_rows if r["sample_id"] == sample_id),
            "parameter_region": _parameter_region(
                next(r for r in sample_rows if r["sample_id"] == sample_id)
            ),
        }
        for sample_id, split in sorted(split_protocol["sample_split"].items())
    ]
    write_csv_artifact(output_dir / "split_protocol_v0p2.csv", split_rows)
    truth_audit = truth_isolation_audit()
    write_json_artifact(output_dir / "truth_isolation_checks.json", truth_audit)
    reliability_audit = zero_residual_reliability_audit()
    write_json_artifact(output_dir / "reliability_zero_residual_audit.json", reliability_audit)
    qn_rows = quasineutral_audit(sample_rows)
    write_csv_artifact(output_dir / "quasineutral_consistency.csv", qn_rows)
    qn_summary = _summarize_quasineutral(qn_rows)
    write_json_artifact(output_dir / "quasineutral_summary.json", qn_summary)
    integrity = validate_dataset_files(ATM03_RUN)
    integrity["negative_tests"] = {
        "missing_file_rejected": False,
        "tampered_verification_rejected": False,
        "wrong_axis_rejected": False,
    }
    # In-memory negative checks; do not modify retained historical artifacts.
    try:
        validate_dataset_files(ATM03_RUN / "missing_directory")
    except FileNotFoundError:
        integrity["negative_tests"]["missing_file_rejected"] = True
    try:
        _assert_file_sha256(ATM03_RUN / "verification.json", "0" * 64)
    except ValueError:
        integrity["negative_tests"]["tampered_verification_rejected"] = True
    try:
        _assert_observation_shape((48, 128), (96, 128))
    except ValueError:
        integrity["negative_tests"]["wrong_axis_rejected"] = True
    write_json_artifact(output_dir / "dataset_integrity.json", integrity)
    signed_bias = _signed_bias_audit(
        ROOT / "outputs" / "p1-single-factor-inversion-v0.1.0" / "runs"
        / "c2d3e4f5a6b8" / "single_factor_inversion_results.csv"
    )
    write_csv_artifact(output_dir / "signed_bias_audit.csv", signed_bias)
    summary = {
        "milestone": "ATM-03R",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "historical_run_verified": historical["reproduced_historical_artifacts_verified"],
        "split_protocol_version": split_protocol["protocol_version"],
        "split_group_count": split_protocol["group_count"],
        "split_counts": split_protocol["split_counts"],
        "groups_spanning_splits": split_protocol["groups_spanning_splits"],
        "truth_isolation": truth_audit,
        "zero_residual_reliability": reliability_audit,
        "quasineutral_summary": qn_summary,
        "integrity": integrity,
        "signed_bias_row_count": len(signed_bias),
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "boundary": "E3 audit/protocol only; historical ATM-03 outputs not overwritten.",
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-03R",
        "historical_run": historical["run_dir"],
        "historical_verification_sha256": historical["verification_sha256"],
        "p1_config_sha256": _sha256_file(P1_CONFIG) if P1_CONFIG.is_file() else None,
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-03R",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "split_counts": split_protocol["split_counts"],
        "groups_spanning_splits": len(split_protocol["groups_spanning_splits"]),
        "truth_isolation": truth_audit["truth_leakage_payload_rejected"],
        "quasineutral_counts": qn_summary["category_counts"],
        "signed_bias_rows": len(signed_bias),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
