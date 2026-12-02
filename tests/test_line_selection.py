from __future__ import annotations

from datetime import date

import pytest

from arspectwin.atomic import (
    LineSelectionConfig,
    LineSelectionEntry,
    match_line_selection,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _snapshot() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="lower",
            species="synthetic",
            display_name="lower",
            energy_eV=1.0,
            degeneracy=1,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper",
            species="synthetic",
            display_name="upper",
            energy_eV=2.0,
            degeneracy=3,
            source_id=source.source_id,
        ),
    )
    transition = Transition(
        transition_id="line",
        upper_level_id="upper",
        lower_level_id="lower",
        wavelength_nm=700.0,
        observed_wavelength_nm=700.0,
        wavelength_medium=WavelengthMedium.AIR,
        einstein_a_s=1.0,
        source_id=source.source_id,
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=(transition,),
    )


def test_line_selection_resolves_unique_observed_line() -> None:
    selection = LineSelectionConfig(
        schema_version="1.0.0",
        selection_id="synthetic-selection",
        source_snapshot_id="synthetic-snapshot",
        review_status="test-only",
        nominal_ilsf_fwhm_nm=0.5,
        minimum_separation_fwhm=2.0,
        lines=(
            LineSelectionEntry(
                observed_wavelength_nm=700.0,
                role="test",
                rationale="synthetic unit test",
            ),
        ),
    )
    selected = match_line_selection(_snapshot(), selection)
    assert selected[0].transition_id == "line"


def test_line_selection_rejects_wrong_snapshot() -> None:
    selection = LineSelectionConfig(
        schema_version="1.0.0",
        selection_id="synthetic-selection",
        source_snapshot_id="other-snapshot",
        review_status="test-only",
        nominal_ilsf_fwhm_nm=0.5,
        minimum_separation_fwhm=2.0,
        lines=(
            LineSelectionEntry(
                observed_wavelength_nm=700.0,
                role="test",
                rationale="synthetic unit test",
            ),
        ),
    )
    with pytest.raises(ValueError, match="different atomic snapshot"):
        match_line_selection(_snapshot(), selection)

