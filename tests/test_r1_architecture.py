# ruff: noqa: E501
"""R1 architecture guards and scientific invariants for the unified CR research path."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.atomic.state_roles import (
    StateRole,
    high_state_ids,
    low_state_ids,
    role_map_from_manifest,
    validate_state_role_lists,
)
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.cr_metrics import (
    compute_cr_metrics,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    match_condition,
    model_state_roles,
    resolve_model_path,
    resolve_model_asset,
    verify_model_dataset,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "synthetic-r1"


def _load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _process(
    process_id: str,
    source: str,
    target: str,
    kind: str,
    value: float,
    *,
    mechanism: str | None = None,
) -> KineticProcess:
    return KineticProcess.model_validate({
        "process_id": process_id,
        "from_level_id": source,
        "to_level_id": target,
        "kind": kind,
        "recombination_mechanism": mechanism,
        "quantity": "maxwellian_rate",
        "unit": "m3/s",
        "axis": "electron_temperature_eV",
        "grid_eV": (1.0, 2.0),
        "density_grid_m3": (),
        "values": (value, value),
        "source_id": SOURCE_ID,
        "applicability": None,
        "uncertainty": None,
    })


def _synthetic_dataset(high_ids: tuple[str, str, str]) -> AtomicKineticDataset:
    ar1_low = ("ArI:T02", "ArI:T05")
    ar1_high = high_ids
    ar2 = ("ArII:T01", "ArII:T08", "ArII:T24", "ArII:T27")
    energies = {
        "ArI:T02": 0.0, "ArI:T05": 1.5, ar1_high[0]: 2.5, ar1_high[1]: 3.5, ar1_high[2]: 4.5,
        "ArII:T01": 0.0, "ArII:T08": 2.0, "ArII:T24": 4.0, "ArII:T27": 4.5,
    }
    species = {
        **{sid: "ArI" for sid in (*ar1_low, *ar1_high)},
        **{sid: "ArII" for sid in ar2},
    }
    levels = tuple(
        AtomicLevel(
            level_id=sid, species=sp, energy_eV=energies[sid], degeneracy=3,
            display_name=sid, source_id=SOURCE_ID,
        )
        for sid, sp in species.items()
    )
    transitions = (
        ("rad:ArI:T07->ArI:T02", "ArI:T02", ar1_high[0], 811.7542),
        ("rad:ArI:T15->ArI:T05", "ArI:T05", ar1_high[1], 750.5934),
        ("rad:ArI:T15->ArI:T07", ar1_high[0], ar1_high[1], 450.0),
        ("rad:ArII:T24->ArII:T08", "ArII:T08", "ArII:T24", 480.7363),
        ("rad:ArII:T27->ArII:T08", "ArII:T08", "ArII:T27", 434.9286),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-r1",
        sources=(SourceRecord(
            source_id=SOURCE_ID, source_version="1", access_date=date(2026, 12, 25),
            source_hash="sha256:" + "b" * 64, license_status=LicenseStatus.REVIEWED,
        ),),
        levels=levels,
        transitions=tuple(
            Transition(
                transition_id=tid, upper_level_id=upper, lower_level_id=lower,
                wavelength_medium=WavelengthMedium.VACUUM, wavelength_nm=wavelength,
                einstein_a_s=1.0e8, einstein_a_relative_uncertainty=None, source_id=SOURCE_ID,
            )
            for tid, lower, upper, wavelength in transitions
        ),
    )
    processes = (
        _process("rr_to_high0", "ArII:T01", ar1_high[0], "recombination", 1.0e-15, mechanism="radiative"),
        _process("rr_to_high1", "ArII:T01", ar1_high[1], "recombination", 2.0e-15, mechanism="radiative"),
        _process("rr_to_synth", "ArII:T01", ar1_high[2], "recombination", 3.0e-15, mechanism="radiative"),
        _process("exc_low_high", "ArI:T02", ar1_high[0], "excitation", 1.0e-14),
        _process("deexc_high_low", ar1_high[0], "ArI:T02", "deexcitation", 1.0e-14),
        _process("ion_high", ar1_high[0], "ArII:T01", "ionization", 1.0e-16),
        _process("sync_high", ar1_high[2], "ArI:T05", "deexcitation", 1.0e-13),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
        snapshot=snapshot,
        processes=processes,
    )


def _synthetic_solution(dataset: AtomicKineticDataset) -> dict[str, Any]:
    ids = [lv.level_id for lv in dataset.snapshot.levels]
    n = len(ids)
    pops = np.full(n, 1.0e16, dtype=np.float64)
    pops[0] = 1.0e18
    matrix = np.zeros((n, n), dtype=np.float64)
    idx = {sid: i for i, sid in enumerate(ids)}
    high = [sid for sid in ids if sid.startswith("ArI:") and sid not in ("ArI:T02", "ArI:T05")]
    low = [idx["ArI:T02"], idx["ArI:T05"]]
    ar2 = [idx[sid] for sid in ids if sid.startswith("ArII:")]
    for sid in high:
        h = idx[sid]
        matrix[h, h] = -1.0
        for i in low:
            matrix[i, h] = 0.25
        for i in ar2:
            matrix[i, h] = 0.125
    return {
        "population_array_m3": pops,
        "matrix": matrix,
        "te_eV": 2.0,
        "ne_m3": 1.0e17,
        "total_ar_m3": float(pops.sum()),
        "relative_residual": 0.0,
        "finite_nonnegative": True,
        "mode": "fixed_ne",
        "solver_path": "synthetic",
        "charge_neutrality_relative_error": None,
    }


def test_synthetic_state_role_label_invariance() -> None:
    crv_names = ("ArI:CRV11_0001", "ArI:CRV11_0002", "ArI:CRV11_0003")
    arbitrary_names = ("ArI:ALPHA", "ArI:BETA", "ArI:GAMMA")
    ds_a = _synthetic_dataset(crv_names)
    ds_b = _synthetic_dataset(arbitrary_names)
    manifest_a = {
        "low_state_ids": ["ArI:T02", "ArI:T05"],
        "explicit_high_state_ids": list(crv_names[:2]),
        "high_superlevel_state_ids": [crv_names[2]],
    }
    manifest_b = {
        "low_state_ids": ["ArI:T02", "ArI:T05"],
        "explicit_high_state_ids": list(arbitrary_names[:2]),
        "high_superlevel_state_ids": [arbitrary_names[2]],
    }
    roles_a = role_map_from_manifest(ds_a, manifest_a)
    roles_b = role_map_from_manifest(ds_b, manifest_b)
    assert set(high_state_ids(roles_a)) == set(manifest_a["explicit_high_state_ids"] + manifest_a["high_superlevel_state_ids"])
    assert set(low_state_ids(roles_b)) == {"ArI:T02", "ArI:T05"}
    metrics_a = compute_cr_metrics(ds_a, _synthetic_solution(ds_a), roles_a)
    metrics_b = compute_cr_metrics(ds_b, _synthetic_solution(ds_b), roles_b)
    assert metrics_a["high_state_population_fraction"] == metrics_b["high_state_population_fraction"]
    assert metrics_a["tagged_RR_cascade_survival"]["total"]["survival_probability"] == pytest.approx(
        metrics_b["tagged_RR_cascade_survival"]["total"]["survival_probability"], rel=1e-12
    )
    assert metrics_a["channel_fluxes_m-3_s-1"]["RR_to_high"] == metrics_b["channel_fluxes_m-3_s-1"]["RR_to_high"]
    assert metrics_a["tagged_RR_cascade_survival"]["total"]["survival_probability"] == pytest.approx(0.5, rel=1e-9)
    assert metrics_a["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"] > 0


def test_state_role_validation_rejects_missing_duplicate_or_unknown() -> None:
    ds = _synthetic_dataset(("ArI:X1", "ArI:X2", "ArI:X3"))
    levels = list(ds.snapshot.levels)
    with pytest.raises(ValueError):
        validate_state_role_lists(
            levels,
            low_state_ids=["ArI:T02"],
            explicit_high_state_ids=["ArI:X1", "ArI:X2"],
            high_superlevel_state_ids=["ArI:X3"],
        )
    with pytest.raises(ValueError):
        validate_state_role_lists(
            levels,
            low_state_ids=["ArI:T02", "ArI:T05", "ArI:X1"],
            explicit_high_state_ids=["ArI:X1", "ArI:X2"],
            high_superlevel_state_ids=["ArI:X3"],
        )
    with pytest.raises(ValueError):
        validate_state_role_lists(
            levels,
            low_state_ids=["ArI:T02", "ArI:T05"],
            explicit_high_state_ids=["ArI:X1", "ArI:X2", "ArI:NOPE"],
            high_superlevel_state_ids=["ArI:X3"],
        )


def test_registry_structured_matching_and_variant_no_inheritance() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    assert entry["role"] == "current_research_candidate"
    assert entry["evidence_summary"] == "docs/CRV12_CONVERGENCE_SUMMARY.json"
    primary = match_condition(entry, mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    assert primary["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
    assert primary["in_primary_applicability_domain"] is True
    restricted = match_condition(entry, mode="fixed_ne", te_eV=1.5, ne_m3=1e18, total_ar_m3=1e18)
    assert restricted["applicability_status"] == "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
    assert restricted["in_primary_applicability_domain"] is False
    assert restricted["error_bounds"]["failed_criteria"]
    outside = match_condition(entry, mode="fixed_ne", te_eV=3.0, ne_m3=1e17, total_ar_m3=1e18)
    assert outside["applicability_status"] == "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"
    assert outside["scanned_condition"] is False and outside["error_bounds"] is None
    variant = get_model_entry(registry, "crv12_306state_C_n10")
    inherited = match_condition(variant, mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    assert inherited["applicability_status"] == "VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE"
    assert inherited["in_primary_applicability_domain"] is False
    assert inherited["condition_match"] == "NO_EVIDENCE_BOUND"


def test_registry_identity_and_corrected_convergence_evidence() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    resolved_ds = resolve_model_path(entry)
    if not resolved_ds.is_file():
        pytest.skip("local CR v1.2 dataset outputs not present in fresh clone")
    dataset = verify_model_dataset(entry)
    assert len(dataset.snapshot.levels) == 306
    ds_path = resolve_model_path(entry)
    assert hashlib.sha256(ds_path.read_bytes()).hexdigest() == entry["dataset_sha256"]
    roles = model_state_roles(entry, dataset)
    assert len(roles) == 256
    assert sum(1 for role in roles.values() if role is StateRole.EXPLICIT_HIGH_RYDBERG) == 230
    assert sum(1 for sid, role in roles.items() if role is StateRole.EXPLICIT_HIGH_RYDBERG and sid.startswith("ArI:CRV11_")) == 144
    conv = _load("docs/CRV12_CONVERGENCE_SUMMARY.json")
    assert conv["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(conv["checks"].values())
    assert conv["converged_condition_count"] == 6
    assert len(conv["failed_conditions"]) == 6
    assert conv["model_identity"]["dataset_sha256"] == entry["dataset_sha256"]
    assert conv["role_manifest_statistics"]["B_full306"]["explicit_high_includes_crv11_144"] is True
    role_ids = entry["state_roles"]
    all_roles = role_ids["low_state_ids"] + role_ids["explicit_high_state_ids"] + role_ids["high_superlevel_state_ids"]
    assert len(all_roles) == len(set(all_roles)) == 256
    assert set(all_roles) == {lv.level_id for lv in dataset.snapshot.levels if lv.species == "ArI"}


def test_release_summary_bound_to_registry_and_corrected_payload() -> None:
    s = _load("docs/CRV12_MODEL_SUMMARY.json")
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE_CRV12"
    assert all(s["checks"].values())
    assert s["model_hash"]["atomic_dataset_sha256"] == entry["dataset_sha256"]
    assert s["model_hash"]["version_sha256"] == "e384313722a50f5ce2f0159f4f21b229845abfeb4025f32c4d0803c3a8e6d4e3"
    assert s["registry_model"]["model_id"] == "crv12_306state"
    assert s["applicability_domain"]["converged_conditions"] == _load("docs/CRV12_CONVERGENCE_SUMMARY.json")["converged_conditions"]
    assert s["runnable_entry"]["default_model_id"] == "crv12_306state"
    assert "--manifest" not in s["runnable_entry"]["command"]
    assert s["model_hash"]["version_payload"]["role_manifest"]["explicit_high_includes_crv11_144"] is True
    assert "historical_baseline_shift_before_r1_correction" in s


def test_core_solver_fixed_and_quasineutral_invariants_if_data_present() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv1_164state")
    ds_path = resolve_model_path(entry)
    if not ds_path.is_file():
        pytest.skip("local CR v1 dataset outputs not present in fresh clone")
    dataset = verify_model_dataset(entry)
    roles = model_state_roles(entry, dataset)
    fixed = solve_and_measure(dataset, roles=roles, mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    assert fixed["finite_nonnegative"] is True
    assert fixed["total_density_relative_error"] < 1e-10
    assert sum(fixed["fractions"].values()) == pytest.approx(1.0, abs=1e-10)
    assert abs(fixed["ne_m3"] - 1e17) <= 1e-9 * 1e17
    quasi_summary = _load("docs/CRV12_CONVERGENCE_SUMMARY.json")
    by_cond = {row["condition"]: row for row in quasi_summary["domain_rows"]}
    assert by_cond["quasineutral_Te1"]["converged"] is True
    assert all(row["tagged_survival_probability_B"] is not None for row in quasi_summary["domain_rows"])


def test_historical_release_scripts_import_compatibility() -> None:
    import scripts.run_crv1_release as legacy_v1_release
    from scripts.crv1_run import run_model

    assert callable(legacy_v1_release.run_study)
    assert callable(run_model)


def test_cli_default_model_is_fixed_current_candidate() -> None:
    from scripts.crv1_run import DEFAULT_MODEL_ID, run_condition

    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    if not resolve_model_path(entry).is_file():
        pytest.skip("local CR v1.2 dataset outputs not present in fresh clone")
    assert DEFAULT_MODEL_ID == "crv12_306state"
    out = run_condition(te_eV=2.0, ne_m3=1e17, mode="fixed_ne")
    assert out["model_id"] == DEFAULT_MODEL_ID
    assert out["dataset_sha256"] == entry["dataset_sha256"]
    assert out["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
    assert out["research_only"] is True and out["production_admission"] is False
    assert isinstance(out["populations_m3"], dict) and len(out["populations_m3"]) == 306


def test_corrected_metrics_change_only_classification_band_if_data_present() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    resolved_ds = resolve_model_path(entry)
    if not resolved_ds.is_file():
        pytest.skip("local CR v1.2 dataset outputs not present in fresh clone")
    dataset = verify_model_dataset(entry)
    roles = model_state_roles(entry, dataset)
    solved = solve_cr_condition(dataset, mode="fixed_ne", te_eV=2.0, total_ar_m3=1e18, ne_m3=1e17)
    corrected = compute_cr_metrics(dataset, solved, roles)
    low_ids = set(entry["state_roles"]["low_state_ids"])
    omitted_crv11_roles = {
        lv.level_id: (
            StateRole.LOW_STATE
            if lv.level_id in low_ids or lv.level_id.startswith("ArI:CRV11_")
            else StateRole.EXPLICIT_HIGH_RYDBERG
        )
        for lv in dataset.snapshot.levels
        if lv.species == "ArI"
    }
    historical = compute_cr_metrics(dataset, solved, omitted_crv11_roles)
    assert corrected["fractions"] == historical["fractions"]
    assert corrected["visible_NIR_300_900_line_sum_W_m2_sr"] == historical["visible_NIR_300_900_line_sum_W_m2_sr"]
    assert corrected["high_state_population_fraction"] > historical["high_state_population_fraction"]
    assert corrected["channel_fluxes_m-3_s-1"]["RR_to_high"] > historical["channel_fluxes_m-3_s-1"]["RR_to_high"]
    assert corrected["tagged_RR_cascade_survival"]["total"]["survival_probability"] != historical["tagged_RR_cascade_survival"]["total"]["survival_probability"]
