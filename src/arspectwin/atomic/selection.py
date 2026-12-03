"""Auditable selection of spectral lines from a validated atomic snapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import numpy as np
import yaml
from pydantic import ConfigDict, Field, model_validator

from arspectwin.schemas import AtomicSnapshot, StrictModel, Transition, WavelengthMedium


class LineSelectionEntry(StrictModel):
    model_config = ConfigDict(allow_inf_nan=False)

    observed_wavelength_nm: float = Field(gt=0.0)
    role: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class LineSelectionConfig(StrictModel):
    model_config = ConfigDict(allow_inf_nan=False)

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    selection_id: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    nominal_ilsf_fwhm_nm: float = Field(gt=0.0)
    minimum_separation_fwhm: float = Field(gt=0.0)
    notes: tuple[str, ...] = ()
    lines: tuple[LineSelectionEntry, ...]

    @model_validator(mode="after")
    def unique_and_separated(self) -> LineSelectionConfig:
        if not self.lines:
            raise ValueError("line selection must contain at least one line")
        wavelength = np.sort([line.observed_wavelength_nm for line in self.lines])
        if len(set(wavelength)) != len(wavelength):
            raise ValueError("line selection contains duplicate wavelengths")
        minimum = self.nominal_ilsf_fwhm_nm * self.minimum_separation_fwhm
        if wavelength.size > 1 and np.any(np.diff(wavelength) < minimum):
            raise ValueError("selected lines violate the nominal minimum separation")
        return self


def load_line_selection(path: str | Path) -> LineSelectionConfig:
    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("line selection must be a YAML mapping")
    return LineSelectionConfig.model_validate(payload)


def match_line_selection(
    snapshot: AtomicSnapshot,
    selection: LineSelectionConfig,
    *,
    tolerance_nm: float = 0.01,
    wavelength_medium: WavelengthMedium | None = None,
) -> tuple[Transition, ...]:
    """Match observed wavelengths without implicit air/vacuum conversion."""

    if snapshot.snapshot_id != selection.source_snapshot_id:
        raise ValueError("line selection references a different atomic snapshot")
    if not np.isfinite(tolerance_nm) or tolerance_nm <= 0.0:
        raise ValueError("wavelength tolerance must be positive and finite")
    observed = [
        transition
        for transition in snapshot.transitions
        if transition.observed_wavelength_nm is not None
    ]
    if wavelength_medium is not None:
        medium = WavelengthMedium(wavelength_medium)
        observed = [transition for transition in observed if transition.wavelength_medium == medium]
    elif len({transition.wavelength_medium for transition in observed}) > 1:
        raise ValueError("mixed wavelength media require an explicit wavelength_medium")
    selected: list[Transition] = []
    used_ids: set[str] = set()
    for entry in selection.lines:
        candidates = [
            transition
            for transition in observed
            if abs(cast(float, transition.observed_wavelength_nm) - entry.observed_wavelength_nm)
            <= tolerance_nm
        ]
        if len(candidates) != 1:
            raise ValueError(
                f"expected one transition near {entry.observed_wavelength_nm} nm, "
                f"found {len(candidates)}"
            )
        transition = candidates[0]
        if transition.transition_id in used_ids:
            raise ValueError("multiple selection entries resolve to the same transition")
        selected.append(transition)
        used_ids.add(transition.transition_id)
    return tuple(selected)
