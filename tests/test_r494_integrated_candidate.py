"""Asset-free regression tests for R4.9.4 model policy, assembly, and validation guards."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition
from arspectwin.simulate.cr_model_registry import load_registry
from arspectwin.simulate.cr_research import (
    MCELROY45_MODEL_ID,
    MCELROY45_R494_MODEL_ID,
    MCELROY250_INTERNAL_MODEL_ID,
    MCELROY_MODEL_IDS,
    MCELROY_NODES_WARNING,
    CRResearchRequest,
    list_cr_research_models,
)
from backend.cr_research_archive import _validate_mcelroy_node
from scripts.r494_integrated_candidate import (
    FAC_PREFIX,
    FAC_SOURCE_ID,
    MODEL_ID,
    audit_and_relabel_transitions,
    collect_donor_processes,
    index_raw_fac_transitions,
    merge_calibrated_processes,
)
from scripts.r494_science_validation import (
    load_and_verify_integrated_candidate,
    validate_adf11_axes,
)


def _synthetic_level(
    level_id: str,
    energy_eV: float,
    degeneracy: int,
    *,
    species: str = "ArI",
) -> AtomicLevel:
    return AtomicLevel(
        level_id=level_id,
        species=species,
        display_name=level_id,
        energy_eV=energy_eV,
        degeneracy=degeneracy,
        source_id="syn-src",
    )


def _synthetic_transition(
    transition_id: str,
    upper: str,
    lower: str,
    *,
    wavelength_nm: float = 96.0,
    einstein_a_s: float = 1.0e5,
    source_id: str = "nist-radiative",
) -> Transition:
    return Transition(
        transition_id=transition_id,
        upper_level_id=upper,
        lower_level_id=lower,
        wavelength_nm=wavelength_nm,
        wavelength_medium="vacuum",
        wavelength_kind="ritz",
        einstein_a_s=einstein_a_s,
        source_id=source_id,
    )


def _synthetic_process(
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    *,
    source_id: str = "syn-base",
    values: tuple[float, ...] = (1.0e-15, 2.0e-15),
    kind: str = "excitation",
) -> KineticProcess:
    return KineticProcess(
        process_id=process_id,
        kind=kind,  # type: ignore[arg-type]
        quantity="maxwellian_rate",
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        unit="m3/s",
        axis="electron_temperature_eV",
        grid_eV=(1.0, 2.0),
        values=values,
        source_id=source_id,
    )


def _synthetic_dataset(snapshot_id: str = MODEL_ID) -> AtomicKineticDataset:
    src = SourceRecord(
        source_id="syn-src",
        source_version="v1",
        access_date=date(2027, 1, 1),
        source_hash=f"sha256:{'0' * 64}",
        license_status="unknown",
    )
    levels = (
        _synthetic_level("ArI:T01", 0.0, 1),
        _synthetic_level("ArI:AKD82_F015", 14.0, 5),
    )
    transitions = (
        _synthetic_transition(
            f"{FAC_PREFIX}ArI:AKD82_F015->ArI:T01",
            "ArI:AKD82_F015",
            "ArI:T01",
            source_id="syn-src",
        ),
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=snapshot_id,
        sources=(src,),
        levels=levels,
        transitions=transitions,
    )
    species = (KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),)
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=snap,
        species=species,
        processes=(
            _synthetic_process("exc:1", "ArI:T01", "ArI:AKD82_F015", source_id="syn-src"),
        ),
    )


def _mcelroy_family_ids() -> set[str]:
    registry = load_registry()
    parent_by_id = {
        str(entry["model_id"]): entry.get("derived_from_model_id")
        for entry in registry.get("models", [])
        if entry.get("model_id")
    }
    roots = {MCELROY45_MODEL_ID, MCELROY250_INTERNAL_MODEL_ID}
    family: set[str] = set()
    for model_id in parent_by_id:
        current: str | None = model_id
        visited: set[str] = set()
        while current is not None and current not in visited:
            if current in roots:
                family.add(model_id)
                break
            visited.add(current)
            raw_parent = parent_by_id.get(current)
            current = str(raw_parent) if raw_parent is not None else None
    return family


def test_r494_registered_in_mcelroy_model_ids_and_all_mcelroy_derivatives_covered(
    tmp_path: Path,
) -> None:
    assert MCELROY45_R494_MODEL_ID == MODEL_ID
    assert MCELROY45_R494_MODEL_ID in MCELROY_MODEL_IDS
    expected_family = _mcelroy_family_ids()
    assert expected_family
    assert expected_family.issubset(set(MCELROY_MODEL_IDS))

    catalog = list_cr_research_models(asset_root=tmp_path, verify_hashes=False)
    by_id = {item.model_id: item for item in catalog.models}
    r494 = by_id[MCELROY45_R494_MODEL_ID]
    assert r494.temperature_nodes_eV == [round(1.0 + 0.25 * index, 2) for index in range(15)]
    assert MCELROY_NODES_WARNING in r494.scientific_warnings


def test_index_raw_fac_transitions_rejects_duplicates_and_bad_count() -> None:
    row = {
        "upper_index": 15,
        "upper_two_j": 4,
        "lower_index": 0,
        "lower_two_j": 0,
        "energy_eV": 12.90907,
        "a_s": 1.0e5,
    }
    indexed = index_raw_fac_transitions([row], expected_count=1)
    assert list(indexed) == [f"{FAC_PREFIX}ArI:AKD82_F015->ArI:T01"]
    with pytest.raises(ValueError, match="duplicate AKD-82 FAC transition id"):
        index_raw_fac_transitions([row, row], expected_count=None)
    with pytest.raises(ValueError, match="unexpected AKD-82 raw transition roster"):
        index_raw_fac_transitions([row], expected_count=2)


def test_audit_and_relabel_transitions_records_gap_delta_and_rejects_mismatches() -> None:
    tid = f"{FAC_PREFIX}ArI:AKD82_F015->ArI:T01"
    base_levels = {
        "ArI:T01": _synthetic_level("ArI:T01", 0.0, 1),
        "ArI:AKD82_F015": _synthetic_level("ArI:AKD82_F015", 14.0017046, 5),
    }
    base_transition = _synthetic_transition(
        tid, "ArI:AKD82_F015", "ArI:T01", wavelength_nm=88.54936, einstein_a_s=0.007812617,
    )
    raw_row = {
        "upper_index": 15,
        "upper_two_j": 4,
        "lower_index": 0,
        "lower_two_j": 0,
        "energy_eV": 12.90907,
        "a_s": 0.007812617,
    }
    raw_by_id = {tid: raw_row}
    hist_by_id = {
        tid: {
            "upper_level_id": "ArI:AKD82_F015",
            "lower_level_id": "ArI:T01",
            "einstein_a_s": 0.007812617,
        }
    }
    prov_by_id = {tid: {"process_group": "ArI_radiative_FAC82_high_rydberg"}}

    relabeled, audit_rows, gap_summary = audit_and_relabel_transitions(
        (base_transition,), base_levels, raw_by_id, hist_by_id, prov_by_id,
    )
    assert relabeled[0].source_id == FAC_SOURCE_ID
    assert relabeled[0].einstein_a_s == base_transition.einstein_a_s
    assert relabeled[0].wavelength_nm == base_transition.wavelength_nm
    assert audit_rows[0]["gap_delta_eV"] == pytest.approx(14.0017046 - 12.90907)
    assert audit_rows[0]["candidate_wavelength_nm"] == pytest.approx(88.54936)
    assert gap_summary == {
        "count": 1,
        "max_abs_gap_delta_eV": pytest.approx(14.0017046 - 12.90907),
        "count_abs_delta_gt_0p01_eV": 1,
        "count_abs_delta_gt_0p1_eV": 1,
        "count_abs_delta_gt_1p0_eV": 1,
    }

    with pytest.raises(ValueError, match="duplicate transition id"):
        audit_and_relabel_transitions(
            (base_transition, base_transition), base_levels, raw_by_id, hist_by_id, prov_by_id,
        )
    with pytest.raises(ValueError, match="AKD-82 source mismatch"):
        audit_and_relabel_transitions(
            (base_transition,), base_levels, raw_by_id,
            {tid: {**hist_by_id[tid], "upper_level_id": "ArI:AKD82_F016"}}, prov_by_id,
        )
    with pytest.raises(ValueError, match="AKD-82 source mismatch"):
        audit_and_relabel_transitions(
            (base_transition.model_copy(update={"einstein_a_s": 1.0}),),
            base_levels, raw_by_id, hist_by_id, prov_by_id,
        )
    with pytest.raises(ValueError, match="AKD-82 source mismatch"):
        audit_and_relabel_transitions(
            (base_transition,),
            {**base_levels, "ArI:AKD82_F015": _synthetic_level("ArI:AKD82_F015", 14.0017046, 3)},
            raw_by_id, hist_by_id, prov_by_id,
        )
    with pytest.raises(ValueError, match="AKD-82 source mismatch"):
        audit_and_relabel_transitions(
            (base_transition.model_copy(update={"source_id": "other-source"}),),
            base_levels, raw_by_id, hist_by_id, prov_by_id,
        )
    with pytest.raises(ValueError, match="AKD-82 source mismatch"):
        audit_and_relabel_transitions(
            (base_transition,), base_levels, raw_by_id, hist_by_id,
            {tid: {"process_group": "wrong_group"}},
        )
    extra_tid = f"{FAC_PREFIX}ArI:AKD82_F016->ArI:T01"
    with pytest.raises(ValueError, match="incomplete candidate coverage"):
        audit_and_relabel_transitions(
            (base_transition,), base_levels,
            {**raw_by_id, extra_tid: raw_row}, hist_by_id, prov_by_id,
        )


def test_merge_calibrated_processes_rejects_duplicates_conflicts_and_missing() -> None:
    p1 = _synthetic_process("exc:1", "ArI:T01", "ArI:AKD82_F015", source_id="legacy")
    donor = _synthetic_process(
        "exc:1", "ArI:T01", "ArI:AKD82_F015", source_id="r492-donor", values=(3.0e-15, 4.0e-15),
    )
    merged = merge_calibrated_processes((p1,), {"exc:1": donor})
    assert merged == (donor,)

    with pytest.raises(ValueError, match="duplicate donor process id"):
        collect_donor_processes(
            (donor, donor), source_ids={"r492-donor"}, expected_counts={"r492-donor": 1},
        )
    with pytest.raises(ValueError, match="duplicate process id in parent dataset"):
        merge_calibrated_processes((p1, p1), {})
    with pytest.raises(ValueError, match="conflicting or incompatible rate update"):
        merge_calibrated_processes(
            (p1.model_copy(update={"source_id": "r492-existing"}),), {"exc:1": donor},
        )
    with pytest.raises(ValueError, match="conflicting or incompatible rate update"):
        merge_calibrated_processes(
            (p1.model_copy(update={"source_id": "r493-existing"}),), {"exc:1": donor},
        )
    with pytest.raises(ValueError, match="conflicting or incompatible rate update"):
        merge_calibrated_processes(
            (p1,),
            {"exc:1": donor.model_copy(update={"to_level_id": "ArI:AKD82_F016"})},
        )
    with pytest.raises(ValueError, match="calibrated processes are missing"):
        merge_calibrated_processes(
            (p1,),
            {"exc:missing": _synthetic_process("exc:missing", "ArI:T01", "ArI:AKD82_F015")},
        )


def test_science_validation_rejects_wrong_digest_snapshot_and_adf11_axes(tmp_path: Path) -> None:
    ds_path = tmp_path / "dataset.json"
    ds_path.write_text(_synthetic_dataset(MODEL_ID).model_dump_json() + "\n", encoding="utf-8")
    import hashlib

    digest = hashlib.sha256(ds_path.read_bytes()).hexdigest()
    loaded = load_and_verify_integrated_candidate(ds_path, digest)
    assert loaded.snapshot.snapshot_id == MODEL_ID

    with pytest.raises(ValueError, match="SHA-256"):
        load_and_verify_integrated_candidate(ds_path, "0" * 64)

    wrong_snap = tmp_path / "wrong_snap.json"
    wrong_snap.write_text(
        _synthetic_dataset("other_snapshot").model_dump_json() + "\n", encoding="utf-8",
    )
    wrong_digest = hashlib.sha256(wrong_snap.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="unexpected integrated model snapshot"):
        load_and_verify_integrated_candidate(wrong_snap, wrong_digest)

    te = np.array([1.0, 2.0])
    ne = np.array([1e16, 1e17])
    validate_adf11_axes(te, ne, te.copy(), ne.copy())
    with pytest.raises(ValueError, match="ADF11 grid mismatch"):
        validate_adf11_axes(te, ne, np.array([1.0, 2.5]), ne)


def test_r494_archive_policy_enforces_mcelroy_nodes() -> None:
    _validate_mcelroy_node(CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID, mode="fixed_ne", te_eV=1.5, ne_m3=1e17,
    ))
    with pytest.raises(ValueError, match="McElroy"):
        _validate_mcelroy_node(CRResearchRequest(
            model_id=MCELROY45_R494_MODEL_ID, mode="fixed_ne", te_eV=1.3, ne_m3=1e17,
        ))
    _validate_mcelroy_node(CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="fixed_ne",
        te_eV=1.3,
        ne_m3=1e17,
        temperature_policy="continuous_upsilon_logte_v1",
    ))
