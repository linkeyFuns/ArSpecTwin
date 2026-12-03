from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)

TEST_HASH = "sha256:" + "0" * 64


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize(
    "field",
    [
        "wavelength_nm",
        "observed_wavelength_nm",
        "ritz_wavelength_nm",
        "einstein_a_s",
        "einstein_a_relative_uncertainty",
        "relative_intensity",
    ],
)
def test_transition_rejects_nonfinite_values(field: str, value: float) -> None:
    payload = synthetic_transition().model_dump()
    payload[field] = value
    with pytest.raises(ValidationError):
        Transition.model_validate(payload)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_level_rejects_nonfinite_energy(value: float) -> None:
    payload = synthetic_levels()[0].model_dump()
    payload["energy_eV"] = value
    with pytest.raises(ValidationError):
        AtomicLevel.model_validate(payload)


def test_atomic_snapshot_requires_sources_and_levels() -> None:
    with pytest.raises(ValidationError):
        AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic",
            sources=(),
            levels=synthetic_levels(),
            transitions=(),
        )
    with pytest.raises(ValidationError):
        AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic",
            sources=(synthetic_source(),),
            levels=(),
            transitions=(),
        )


def test_cross_species_transition_is_rejected() -> None:
    lower, upper = synthetic_levels()
    with pytest.raises(ValidationError, match="species"):
        AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic",
            sources=(synthetic_source(),),
            levels=(lower, upper.model_copy(update={"species": "different"})),
            transitions=(synthetic_transition(),),
        )


@pytest.mark.parametrize("field", ["sources", "levels", "transitions"])
def test_duplicate_ids_are_rejected(field: str) -> None:
    payload = dict(
        schema_version="1.0.0",
        snapshot_id="synthetic",
        sources=[synthetic_source()],
        levels=list(synthetic_levels()),
        transitions=[synthetic_transition()],
    )
    payload[field] = payload[field] + [payload[field][0]]
    with pytest.raises(ValidationError, match="duplicate"):
        AtomicSnapshot.model_validate(payload)


def synthetic_source() -> SourceRecord:
    return SourceRecord(
        source_id="synthetic-test-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash=TEST_HASH,
        license_status=LicenseStatus.REVIEWED,
    )


def synthetic_levels() -> tuple[AtomicLevel, AtomicLevel]:
    return (
        AtomicLevel(
            level_id="synthetic-lower",
            species="synthetic Ar-like test system",
            display_name="test lower",
            energy_eV=0.0,
            degeneracy=1,
            source_id="synthetic-test-source",
        ),
        AtomicLevel(
            level_id="synthetic-upper",
            species="synthetic Ar-like test system",
            display_name="test upper",
            energy_eV=1.0,
            degeneracy=3,
            source_id="synthetic-test-source",
        ),
    )


def synthetic_transition() -> Transition:
    return Transition(
        transition_id="synthetic-line",
        upper_level_id="synthetic-upper",
        lower_level_id="synthetic-lower",
        wavelength_nm=1000.0,
        wavelength_medium=WavelengthMedium.VACUUM,
        einstein_a_s=1.0,
        source_id="synthetic-test-source",
    )


def test_atomic_snapshot_accepts_connected_synthetic_records() -> None:
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-test-snapshot",
        sources=(synthetic_source(),),
        levels=synthetic_levels(),
        transitions=(synthetic_transition(),),
    )
    assert snapshot.transitions[0].upper_level_id == "synthetic-upper"


def test_atomic_snapshot_rejects_unknown_level() -> None:
    invalid = synthetic_transition().model_copy(update={"upper_level_id": "missing"})
    with pytest.raises(ValidationError, match="unknown upper level"):
        AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-test-snapshot",
            sources=(synthetic_source(),),
            levels=synthetic_levels(),
            transitions=(invalid,),
        )


def test_transition_rejects_same_upper_and_lower_level() -> None:
    with pytest.raises(ValidationError, match="must differ"):
        Transition(
            transition_id="invalid-synthetic-line",
            upper_level_id="same",
            lower_level_id="same",
            wavelength_nm=1.0,
            wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=1.0,
            source_id="synthetic-test-source",
        )
