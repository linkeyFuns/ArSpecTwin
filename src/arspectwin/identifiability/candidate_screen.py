"""Nominal M1 line-set ablation with retained candidate and Fisher outcomes.

Only the restricted flat-response, constant-Gaussian CPU-agreement backend is used.
No automatic selection is approved for an experiment: the bright/isolated set is an
assumption-domain comparator against a supplied baseline, not a replacement for review.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.identifiability.line_selection import (
    M1LineSelectionAudit,
    audit_m1_line_selection,
)
from arspectwin.identifiability.m1_grid import (
    M1IdentifiabilityGridPoint,
    SpectralCoverage,
    evaluate_m1_identifiability_grid,
)
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument.fast_lines import GaussianLineInstrumentOperator
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, SourceRecord, StrictModel, Transition
from arspectwin.spectra import atomic_m1_line_radiance

PoolStatus = Literal[
    "selected", "rejected_proximity", "rejected_saturation", "not_selected", "not_evaluated"
]
BuildStatus = Literal["built", "blocked"]
SetStatus = Literal["success", "insufficient_information", "model_failed", "blocked"]


class M1CandidateScreenConfig(StrictModel):
    """Versioned, explicit assumption-domain comparison inputs; no measured values."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    screen_id: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    reference_excitation_temperature_eV: float = Field(gt=0.0)
    total_upper_column_density_m2: float = Field(gt=0.0)
    intrinsic_gaussian_sigma_m: float = Field(gt=0.0)
    coverage_min_nm: float = Field(gt=0.0)
    coverage_max_nm: float = Field(gt=0.0)
    line_window_half_width_m: float = Field(gt=0.0)
    minimum_fit_pixels: int = Field(ge=3)
    minimum_separation_local_fwhm: float = Field(gt=0.0)

    @model_validator(mode="after")
    def finite_coverage(self) -> M1CandidateScreenConfig:
        values = (
            self.reference_excitation_temperature_eV,
            self.total_upper_column_density_m2,
            self.intrinsic_gaussian_sigma_m,
            self.coverage_min_nm,
            self.coverage_max_nm,
            self.line_window_half_width_m,
            self.minimum_separation_local_fwhm,
        )
        if not np.all(np.isfinite(values)):
            raise ValueError("candidate-screen assumptions must be finite")
        if self.coverage_max_nm <= self.coverage_min_nm:
            raise ValueError("coverage maximum must exceed coverage minimum")
        return self


@dataclass(frozen=True)
class LoadedM1CandidateScreenConfig:
    config: M1CandidateScreenConfig
    path: Path
    file_hash: str


def load_m1_candidate_screen_config(path: str | Path) -> LoadedM1CandidateScreenConfig:
    """Read an explicit screen config and record its actual file hash."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 candidate-screen config must be a YAML mapping")
    return LoadedM1CandidateScreenConfig(
        config=M1CandidateScreenConfig.model_validate(payload),
        path=file_path,
        file_hash=file_sha256(file_path),
    )


@dataclass(frozen=True)
class M1NominalPoolRecord:
    transition_id: str
    upper_level_id: str
    status: PoolStatus
    nominal_isolated_peak_signal_to_noise: float | None
    conflicting_transition_id: str | None = None


@dataclass(frozen=True)
class M1NominalCandidateBuild:
    status: BuildStatus
    reason_code: str | None
    selected_transitions: tuple[Transition, ...]
    pool_records: tuple[M1NominalPoolRecord, ...]


@dataclass(frozen=True)
class M1ScreenedSetRecord:
    set_id: Literal["baseline", "nominal_bright_isolated"]
    status: SetStatus
    selected_transition_ids: tuple[str, ...]
    energy_audit: M1LineSelectionAudit | None
    fisher_point: M1IdentifiabilityGridPoint | None
    reason_code: str | None = None


@dataclass(frozen=True)
class M1LineCandidateScreen:
    status: Literal["evaluated", "blocked"]
    reason_code: str | None
    source_records: tuple[SourceRecord, ...]
    candidate_build: M1NominalCandidateBuild
    set_records: tuple[M1ScreenedSetRecord, M1ScreenedSetRecord]


def _proximity_conflict(
    line: Transition,
    chosen: list[Transition],
    model: GeneralSpectrometerModel,
    minimum_separation_local_fwhm: float,
) -> str | None:
    line_m = line.wavelength_nm * 1e-9
    for selected in chosen:
        selected_m = selected.wavelength_nm * 1e-9
        midpoint_m = 0.5 * (line_m + selected_m)
        local_fwhm_m = float(np.interp(
            midpoint_m, model.ilsf_wavelength_m, model.ilsf_fwhm_m
        ))
        if abs(line_m - selected_m) < minimum_separation_local_fwhm * local_fwhm_m:
            return selected.transition_id
    return None


def _build_nominal_candidate(
    snapshot: AtomicSnapshot,
    pool: tuple[Transition, ...],
    instrument: GeneralSpectrometerModel,
    *,
    target_line_count: int,
    reference_excitation_temperature_eV: float,
    total_upper_column_density_m2: float,
    intrinsic_gaussian_sigma_m: float,
    minimum_separation_local_fwhm: float,
) -> M1NominalCandidateBuild:
    pool_records = tuple(M1NominalPoolRecord(
        transition_id=line.transition_id,
        upper_level_id=line.upper_level_id,
        status="not_evaluated",
        nominal_isolated_peak_signal_to_noise=None,
    ) for line in pool)
    try:
        operator = GaussianLineInstrumentOperator.from_model(
            instrument,
            [line.wavelength_nm * 1e-9 for line in pool],
        )
    except ValueError:
        return M1NominalCandidateBuild(
            status="blocked", reason_code="unsupported_instrument_backend",
            selected_transitions=(), pool_records=pool_records,
        )
    lines = atomic_m1_line_radiance(
        snapshot, pool,
        total_upper_column_density_m2=total_upper_column_density_m2,
        excitation_temperature_eV=reference_excitation_temperature_eV,
    )
    dark_counts = instrument.dark_rate_counts_s * instrument.exposure_s
    scores: dict[str, float] = {}
    saturated: set[str] = set()
    for index, line in enumerate(pool):
        isolated = np.zeros(len(pool), dtype=np.float64)
        isolated[index] = lines.integrated_line_radiance_W_m2_sr[index]
        expected = operator.expected_linear_counts(isolated, intrinsic_gaussian_sigma_m)
        signal = expected - dark_counts
        peak_index = int(np.argmax(signal))
        scores[line.transition_id] = float(
            signal[peak_index]
            / detector_count_standard_deviation_counts(expected, instrument)[peak_index]
        )
        if np.any(expected >= instrument.full_well_counts):
            saturated.add(line.transition_id)

    groups: dict[str, list[Transition]] = {}
    for line in pool:
        groups.setdefault(line.upper_level_id, []).append(line)
    def priority(line: Transition) -> tuple[float, str]:
        return (-scores[line.transition_id], line.transition_id)
    ordered_groups = sorted(
        groups.values(),
        key=lambda group: min(priority(line) for line in group),
    )
    chosen: list[Transition] = []
    reason: str | None = None
    for group in ordered_groups:
        option = next((
            line for line in sorted(group, key=priority)
            if line.transition_id not in saturated
            and _proximity_conflict(
                line, chosen, instrument, minimum_separation_local_fwhm
            ) is None
        ), None)
        if option is None:
            reason = "upper_group_no_isolated_line"
            break
        chosen.append(option)
    if reason is None:
        for line in sorted(pool, key=priority):
            if len(chosen) >= target_line_count:
                break
            if (
                line.transition_id not in saturated
                and line not in chosen
                and _proximity_conflict(
                    line, chosen, instrument, minimum_separation_local_fwhm
                ) is None
            ):
                chosen.append(line)
        if len(chosen) != target_line_count:
            reason = "insufficient_isolated_lines"
    selected_ids = {line.transition_id for line in chosen}
    records = tuple(M1NominalPoolRecord(
        transition_id=line.transition_id,
        upper_level_id=line.upper_level_id,
        status=(
            "selected" if line.transition_id in selected_ids
            else "rejected_saturation" if line.transition_id in saturated
            else "rejected_proximity" if _proximity_conflict(
                line, chosen, instrument, minimum_separation_local_fwhm
            ) is not None else "not_selected"
        ),
        nominal_isolated_peak_signal_to_noise=scores[line.transition_id],
        conflicting_transition_id=(
            None if line.transition_id in selected_ids or line.transition_id in saturated
            else _proximity_conflict(
                line, chosen, instrument, minimum_separation_local_fwhm
            )
        ),
    ) for line in pool)
    return M1NominalCandidateBuild(
        status="built" if reason is None else "blocked",
        reason_code=reason,
        selected_transitions=tuple(sorted(
            chosen, key=lambda line: (line.wavelength_nm, line.transition_id)
        )),
        pool_records=records,
    )


def _blocked_set(
    set_id: Literal["baseline", "nominal_bright_isolated"],
    lines: tuple[Transition, ...],
    reason_code: str,
) -> M1ScreenedSetRecord:
    return M1ScreenedSetRecord(
        set_id=set_id, status="blocked",
        selected_transition_ids=tuple(line.transition_id for line in lines),
        energy_audit=None, fisher_point=None, reason_code=reason_code,
    )


def screen_m1_line_candidates(
    snapshot: AtomicSnapshot,
    baseline: tuple[Transition, ...],
    pool: tuple[Transition, ...],
    instrument: GeneralSpectrometerModel,
    *,
    reference_excitation_temperature_eV: float,
    total_upper_column_density_m2: float,
    intrinsic_gaussian_sigma_m: float,
    coverage_min_m: float,
    coverage_max_m: float,
    line_window_half_width_m: float,
    minimum_fit_pixels: int,
    minimum_separation_local_fwhm: float,
) -> M1LineCandidateScreen:
    """Compare equal upper-state sets under explicit Asimov detector assumptions.

    The alternate set keeps one line per pool upper level, then adds nominally bright,
    sufficiently separated branches until it matches the baseline line count. Every pool
    line and both Fisher attempts are retained, including blocked outcomes. No winner is
    selected and no measured-spectrum precision is inferred.
    """

    positive = (
        reference_excitation_temperature_eV, total_upper_column_density_m2,
        intrinsic_gaussian_sigma_m, coverage_min_m, coverage_max_m,
        line_window_half_width_m, minimum_separation_local_fwhm,
    )
    if any(not np.isfinite(value) or value <= 0.0 for value in positive):
        raise ValueError("M1 candidate-screen assumptions must be positive and finite")
    if coverage_max_m <= coverage_min_m or minimum_fit_pixels < 3:
        raise ValueError("M1 candidate-screen coverage and fit-pixel assumptions are invalid")
    if not baseline or not pool:
        raise ValueError("M1 candidate screen requires baseline and pool transitions")
    audit_m1_line_selection(
        snapshot, baseline, instrument,
        reference_excitation_temperature_eV=reference_excitation_temperature_eV,
    )
    audit_m1_line_selection(
        snapshot, pool, instrument,
        reference_excitation_temperature_eV=reference_excitation_temperature_eV,
    )
    if any(
        not (coverage_min_m <= line.wavelength_nm * 1e-9 <= coverage_max_m)
        for line in baseline + pool
    ):
        raise ValueError("candidate-screen coverage must include every baseline and pool line")

    candidate = _build_nominal_candidate(
        snapshot, pool, instrument,
        target_line_count=len(baseline),
        reference_excitation_temperature_eV=reference_excitation_temperature_eV,
        total_upper_column_density_m2=total_upper_column_density_m2,
        intrinsic_gaussian_sigma_m=intrinsic_gaussian_sigma_m,
        minimum_separation_local_fwhm=minimum_separation_local_fwhm,
    )
    set_ids: tuple[Literal["baseline", "nominal_bright_isolated"], ...] = (
        "baseline", "nominal_bright_isolated"
    )
    sets = (baseline, candidate.selected_transitions)
    pool_upper = {line.upper_level_id for line in pool}
    if {line.upper_level_id for line in baseline} != pool_upper:
        blocked = tuple(_blocked_set(set_id, lines, "upper_level_set_mismatch")
                        for set_id, lines in zip(set_ids, sets, strict=True))
        return M1LineCandidateScreen(
            status="blocked", reason_code="upper_level_set_mismatch",
            source_records=snapshot.sources, candidate_build=candidate,
            set_records=(blocked[0], blocked[1]),
        )

    evaluations: list[M1ScreenedSetRecord] = []
    for set_id, lines in zip(set_ids, sets, strict=True):
        if set_id == "nominal_bright_isolated" and candidate.status == "blocked":
            evaluations.append(_blocked_set(
                set_id, lines, candidate.reason_code or "candidate_build_blocked"
            ))
            continue
        try:
            audit = audit_m1_line_selection(
                snapshot, lines, instrument,
                reference_excitation_temperature_eV=reference_excitation_temperature_eV,
            )
            grid = evaluate_m1_identifiability_grid(
                snapshot, lines, instrument,
                coverages=(SpectralCoverage(
                    coverage_id="candidate_screen_full_window",
                    wavelength_min_m=coverage_min_m, wavelength_max_m=coverage_max_m,
                ),),
                ilsf_fwhm_m=(float(instrument.ilsf_fwhm_m[0]),),
                total_upper_column_density_m2=(total_upper_column_density_m2,),
                excitation_temperature_eV=reference_excitation_temperature_eV,
                intrinsic_gaussian_sigma_m=intrinsic_gaussian_sigma_m,
                line_window_half_width_m=line_window_half_width_m,
                minimum_fit_pixels=minimum_fit_pixels,
            )
            point = grid.records[0]
            evaluations.append(M1ScreenedSetRecord(
                set_id=set_id, status=point.status,
                selected_transition_ids=tuple(line.transition_id for line in lines),
                energy_audit=audit, fisher_point=point,
                reason_code=point.error_message if point.status != "success" else None,
            ))
        except Exception as error:  # noqa: BLE001 - both failed set attempts remain visible.
            evaluations.append(M1ScreenedSetRecord(
                set_id=set_id, status="model_failed",
                selected_transition_ids=tuple(line.transition_id for line in lines),
                energy_audit=None, fisher_point=None,
                reason_code=f"{type(error).__name__}: {error}",
            ))
    completed = candidate.status == "built" and all(
        record.status == "success" for record in evaluations
    )
    return M1LineCandidateScreen(
        status="evaluated" if completed else "blocked",
        reason_code=None if completed else candidate.reason_code or "set_evaluation_failed",
        source_records=snapshot.sources, candidate_build=candidate,
        set_records=(evaluations[0], evaluations[1]),
    )
