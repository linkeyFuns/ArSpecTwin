"""Synthetic schema tests for V0.10-F kinetic metadata preparation.

All inputs are original software fixtures; no external atomic data is loaded.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_admission import (
    KineticAdmissionManifest,
    KineticArtifact,
    KineticConversionAssumptions,
    KineticSourceAdmission,
    load_admitted_kinetics,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticLevelMetadata,
    KineticProcess,
    KineticSpecies,
    KineticUncertainty,
)
from arspectwin.kinetics.coupled_cr import build_coupled_cr_system
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _species() -> KineticSpecies:
    return KineticSpecies(
        species_id="synthetic-He", element="He", atomic_number=2, charge=0,
    )


def _snapshot(*, with_transition: bool = False) -> AtomicSnapshot:
    levels = (
        AtomicLevel(
            level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
            display_name="ground", source_id="synthetic",
        ),
        AtomicLevel(
            level_id="e", species="synthetic-He", energy_eV=1.0, degeneracy=3,
            display_name="excited", source_id="synthetic",
        ),
    )
    transitions = (
        Transition(
            transition_id="down", upper_level_id="e", lower_level_id="g",
            einstein_a_s=1.0, source_id="synthetic",
            wavelength_medium=WavelengthMedium.VACUUM, wavelength_nm=1239.841984,
        ),
    ) if with_transition else ()
    return AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-only",
        sources=(SourceRecord(
            source_id="synthetic", source_version="1", access_date=date(2000, 1, 1),
            source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
        ),),
        levels=levels, transitions=transitions,
    )


def _dataset(**overrides: object) -> AtomicKineticDataset:
    payload: dict[str, object] = {
        "schema_version": "atomic-kinetics/1",
        "origin": "synthetic",
        "species": (_species(),),
        "snapshot": _snapshot(),
        "processes": (),
    }
    payload.update(overrides)
    return AtomicKineticDataset.model_validate(payload)


def _process(**overrides: object) -> KineticProcess:
    payload: dict[str, object] = {
        "process_id": "up", "from_level_id": "g", "to_level_id": "e",
        "kind": "excitation", "recombination_mechanism": None,
        "quantity": "maxwellian_rate", "unit": "m3/s",
        "axis": "electron_temperature_eV", "grid_eV": (1.0, 3.0),
        "density_grid_m3": (), "values": (2.0, 4.0), "source_id": "synthetic",
    }
    payload.update(overrides)
    return KineticProcess.model_validate(payload)


@pytest.mark.parametrize(("temperature", "density", "expected_error"), [
    (2.0, 4.0, None),
    (1.5, 2.0, None),
    (2.5, 6.0, None),
    (1.0, 4.0, "temperature"),
    (3.0, 4.0, "temperature"),
    (2.0, 1.0, "density"),
    (2.0, 7.0, "density"),
])
def test_selected_rates_enforce_temperature_and_density_applicability(
    temperature: float, density: float, expected_error: str | None,
) -> None:
    app = KineticApplicability(
        temperature_min_eV=1.5, temperature_max_eV=2.5, density_min_m3=2.0,
        density_max_m3=6.0, electron_distribution="Maxwellian",
    )
    data = _dataset(processes=(_process(applicability=app),))
    conditions = dict(electron_temperature_eV=temperature, electron_density_m3=density)
    if expected_error is None:
        system = build_coupled_cr_system(data, process_ids=("up",), radiative_ids=(), **conditions)
        assert system.system.matrix_s[1, 0] == pytest.approx((temperature + 1.) * density)
    else:
        with pytest.raises(ValueError, match=f"electron {expected_error} outside declared"):
            build_coupled_cr_system(data, process_ids=("up",), radiative_ids=(), **conditions)


@pytest.mark.parametrize(("app", "expected_error"), [
    (None, None),
    (KineticApplicability(note="test-only note"), None),
    (KineticApplicability(electron_distribution="Druyvesteyn"), "must be Maxwellian"),
    (KineticApplicability(electron_distribution="unknown"), "must be Maxwellian"),
    (KineticApplicability(metastable_group="group-1"), "require a grouped model"),
])
def test_state_resolved_solver_preserves_legacy_and_refuses_incompatible_assumptions(
    app: KineticApplicability | None, expected_error: str | None,
) -> None:
    data = _dataset(processes=(_process(applicability=app),))
    options = dict(process_ids=("up",), radiative_ids=(), electron_temperature_eV=1.,
                   electron_density_m3=1.)
    if expected_error is None:
        system = build_coupled_cr_system(data, **options)
        assert system.system.matrix_s[1, 0] == 2.
    else:
        with pytest.raises(ValueError, match=expected_error):
            build_coupled_cr_system(data, **options)


def _manifest(assumptions: KineticConversionAssumptions | None) -> KineticAdmissionManifest:
    entry = KineticSourceAdmission(
        source_id="synthetic", version="1", citation="original synthetic fixture",
        raw=KineticArtifact(path="raw/original.txt", sha256="sha256:" + "b" * 64),
        authorization="approved_local_research", permission_reference="synthetic permission",
        scientific_review_reference="synthetic review",
    )
    return KineticAdmissionManifest(
        schema_version="kinetic-admission/1", sources=(entry,),
        normalized=KineticArtifact(path="processed/kinetic.json", sha256="sha256:" + "c" * 64),
        conversion_reference="synthetic conversion",
        required_process_ids=("up",), required_radiative_ids=("down",),
        conversion_assumptions=assumptions,
    )


def test_level_metadata_structured_fields_and_legacy_compatibility() -> None:
    metadata = (
        KineticLevelMetadata(
            level_id="g", parity="even",
            energy_zero_reference="neutral_ground_state", energy_uncertainty_eV=1e-4,
        ),
        KineticLevelMetadata(level_id="e", parity="odd"),
    )
    dataset = _dataset(level_metadata=metadata)
    dumped = dataset.model_dump(mode="json")
    assert dumped["level_metadata"][0]["energy_zero_reference"] == "neutral_ground_state"
    assert dumped["level_metadata"][0]["energy_uncertainty_eV"] == pytest.approx(1e-4)
    assert AtomicKineticDataset.model_validate(dumped) == dataset

    legacy = {key: value for key, value in dumped.items() if key != "level_metadata"}
    assert AtomicKineticDataset.model_validate(legacy).level_metadata == ()

    with pytest.raises(ValidationError, match="duplicate kinetic level metadata"):
        _dataset(level_metadata=(
            KineticLevelMetadata(level_id="g", parity="even"),
            KineticLevelMetadata(level_id="g", energy_zero_reference="ground"),
        ))
    with pytest.raises(ValidationError, match="unknown level"):
        _dataset(level_metadata=(KineticLevelMetadata(level_id="missing", parity="even"),))
    with pytest.raises(ValidationError, match="at least one structured field"):
        KineticLevelMetadata(level_id="g")
    with pytest.raises(ValidationError):
        KineticLevelMetadata(level_id="g", parity="plus")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        KineticLevelMetadata(level_id="g", energy_uncertainty_eV=-1e-4)
    with pytest.raises(ValidationError):
        KineticLevelMetadata(level_id="g", energy_uncertainty_eV=True)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        KineticLevelMetadata(level_id="g", energy_zero_reference=" ")


def test_process_applicability_and_uncertainty_validation() -> None:
    valid = _process(
        applicability=KineticApplicability(
            temperature_min_eV=1.5, temperature_max_eV=2.5,
            electron_distribution="maxwellian", metastable_group="4s",
        ),
        uncertainty=KineticUncertainty(kind="relative", value=0.1),
    )
    assert KineticProcess.model_validate(valid.model_dump()) == valid
    absolute = _process(uncertainty=KineticUncertainty(kind="absolute", value=0.5, unit="m3/s"))
    assert absolute.uncertainty is not None and absolute.uncertainty.unit == "m3/s"

    with pytest.raises(ValidationError, match="absolute uncertainty requires a unit"):
        KineticUncertainty(kind="absolute", value=0.5)
    with pytest.raises(ValidationError, match="relative uncertainty must not declare a unit"):
        KineticUncertainty(kind="relative", value=0.1, unit="m3/s")
    with pytest.raises(ValidationError, match="absolute uncertainty unit must match"):
        _process(uncertainty=KineticUncertainty(kind="absolute", value=0.5, unit="cm3/s"))
    with pytest.raises(ValidationError):
        KineticUncertainty(kind="relative", value=-0.1)

    with pytest.raises(ValidationError, match="require both min and max"):
        KineticApplicability(temperature_min_eV=1.5)
    with pytest.raises(ValidationError, match="require both min and max"):
        KineticApplicability(density_min_m3=1.0e16)
    with pytest.raises(ValidationError, match="must increase strictly"):
        KineticApplicability(temperature_min_eV=2.0, temperature_max_eV=2.0)
    with pytest.raises(ValidationError, match="must increase strictly"):
        KineticApplicability(density_min_m3=1.0e16, density_max_m3=1.0e16)
    with pytest.raises(ValidationError, match="at least one structured field"):
        KineticApplicability()
    with pytest.raises(ValidationError, match="within the table grid"):
        _process(applicability=KineticApplicability(temperature_min_eV=0.5, temperature_max_eV=2.0))
    with pytest.raises(ValidationError, match="within the table grid"):
        _process(applicability=KineticApplicability(temperature_min_eV=1.5, temperature_max_eV=4.0))
    cross_section = _process(
        quantity="cross_section", unit="cm2", axis="electron_energy_eV",
        grid_eV=(1.0, 3.0),
    )
    with pytest.raises(ValidationError, match="temperature applicability"):
        _process(**{
            **cross_section.model_dump(),
            "applicability": KineticApplicability(
                temperature_min_eV=1.5, temperature_max_eV=2.0,
            ),
        })
    with pytest.raises(ValidationError):
        KineticApplicability(unexpected="value")  # type: ignore[call-arg]

    effective = _process(
        process_id="effective", kind="recombination", recombination_mechanism="effective",
        quantity="effective_cr_rate", density_grid_m3=(1.0e16, 1.0e20),
        values=(1.0, 2.0, 3.0, 4.0),
        applicability=KineticApplicability(
            density_min_m3=5.0e16, density_max_m3=5.0e19, metastable_group="4s",
        ),
    )
    assert effective.applicability is not None
    with pytest.raises(ValidationError, match="within the density grid"):
        _process(
            process_id="effective", kind="recombination", recombination_mechanism="effective",
            quantity="effective_cr_rate", density_grid_m3=(1.0e16, 1.0e20),
            values=(1.0, 2.0, 3.0, 4.0),
            applicability=KineticApplicability(
                density_min_m3=5.0e15, density_max_m3=5.0e19,
            ),
        )


def test_conversion_assumptions_and_manifest_legacy_compatibility() -> None:
    assumptions = KineticConversionAssumptions(
        energy_zero_reference="neutral_ground_state", binding_energy_eV=15.76,
        applicability=KineticApplicability(
            temperature_min_eV=0.5, temperature_max_eV=5.0,
            density_min_m3=0.0, density_max_m3=1.0e21,
            electron_distribution="maxwellian",
        ),
        uncertainty=KineticUncertainty(kind="relative", value=0.15),
    )
    manifest = _manifest(assumptions)
    dumped = manifest.model_dump(mode="json")
    assert dumped["conversion_assumptions"]["binding_energy_eV"] == pytest.approx(15.76)
    assert KineticAdmissionManifest.model_validate(dumped) == manifest

    legacy = {key: value for key, value in dumped.items() if key != "conversion_assumptions"}
    assert KineticAdmissionManifest.model_validate(legacy).conversion_assumptions is None

    with pytest.raises(ValidationError, match="at least one structured field"):
        KineticConversionAssumptions()
    with pytest.raises(ValidationError):
        KineticConversionAssumptions(binding_energy_eV=-1.0)
    with pytest.raises(ValidationError, match="must increase strictly"):
        KineticConversionAssumptions(
            applicability=KineticApplicability(temperature_min_eV=2.0, temperature_max_eV=1.0),
        )


def test_admission_round_trip_with_structured_metadata(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    (tmp_path / "processed").mkdir()
    raw = tmp_path / "raw" / "original.txt"
    raw.write_text("original synthetic fixture", encoding="utf-8")
    dataset = _dataset(
        origin="external",
        snapshot=_snapshot(with_transition=True),
        processes=(_process(
            applicability=KineticApplicability(
                temperature_min_eV=1.5, temperature_max_eV=2.5,
                electron_distribution="maxwellian",
            ),
            uncertainty=KineticUncertainty(kind="relative", value=0.1),
        ),),
        level_metadata=(
            KineticLevelMetadata(
                level_id="g", parity="even", energy_zero_reference="neutral_ground_state",
            ),
        ),
    )
    payload = dataset.model_dump(mode="json")
    payload["snapshot"]["sources"][0]["source_hash"] = file_sha256(raw)
    payload["mappings"] = [
        {"source_id": "synthetic", "source_level_id": f"source-{level_id}",
         "candidates": (level_id,), "evidence": "synthetic fixture identity",
         "review_reference": "synthetic fixture review"}
        for level_id in ("g", "e")
    ]
    data = AtomicKineticDataset.model_validate(payload)
    normalized = tmp_path / "processed" / "kinetic.json"
    normalized.write_bytes(data.model_dump_json().encode("utf-8"))
    manifest = KineticAdmissionManifest(
        schema_version="kinetic-admission/1",
        sources=(KineticSourceAdmission(
            source_id="synthetic", version="1", citation="original synthetic fixture",
            raw=KineticArtifact(path="raw/original.txt", sha256=file_sha256(raw)),
            authorization="approved_local_research", permission_reference="synthetic permission",
            scientific_review_reference="synthetic review",
        ),),
        normalized=KineticArtifact(path="processed/kinetic.json", sha256=file_sha256(normalized)),
        conversion_reference="synthetic conversion",
        required_process_ids=("up",), required_radiative_ids=("down",),
        conversion_assumptions=KineticConversionAssumptions(
            energy_zero_reference="neutral_ground_state",
            applicability=KineticApplicability(electron_distribution="maxwellian"),
        ),
    )
    receipt = tmp_path / "manifest.json"
    receipt.write_bytes(manifest.model_dump_json().encode("utf-8"))
    admitted = load_admitted_kinetics(
        receipt, data_root=tmp_path, expected_manifest_sha256=file_sha256(receipt),
    )
    assert admitted.dataset == data
    assert admitted.dataset.level_metadata[0].parity == "even"
    assert admitted.dataset.processes[0].applicability is not None
