"""Explicit wall-flux/recycling accounts and an opt-in frozen linear closure."""

import math
from dataclasses import dataclass

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


def _nonnegative(value: float) -> bool:
    return not isinstance(value, bool) and math.isfinite(value) and value >= 0


@dataclass(frozen=True)
class WallPatchFlux:
    """One area-averaged outward Ar-ion flux and explicit neutral-return branches."""

    patch_id: str
    area_m2: float
    outward_ion_flux_m2_s: float
    recycling_fraction: float
    neutral_branches: tuple[tuple[str, float], ...]
    source_reference: str

    def __post_init__(self) -> None:
        if (
            not self.patch_id.strip()
            or not self.source_reference.strip()
            or not all(
                _nonnegative(x)
                for x in (self.area_m2, self.outward_ion_flux_m2_s, self.recycling_fraction)
            )
            or self.area_m2 <= 0
            or self.recycling_fraction > 1
        ):
            raise ValueError(
                "patch identity,positive area,nonnegative flux and recycling in[0,1] required"
            )
        states = [s for s, _ in self.neutral_branches]
        if len(set(states)) != len(states) or any(not s.strip() for s in states):
            raise ValueError("unique nonempty neutral branch states required")
        if any(not _nonnegative(w) or w > 1 for _, w in self.neutral_branches):
            raise ValueError("finite branch fractions in [0,1] required")
        if self.recycling_fraction > 0 and not self.neutral_branches:
            raise ValueError("explicit neutral branches required for nonzero recycling")
        if self.neutral_branches and not math.isclose(
            math.fsum(w for _, w in self.neutral_branches), 1, rel_tol=1e-12, abs_tol=1e-12
        ):
            raise ValueError("neutral branch fractions must sum to one")


@dataclass(frozen=True)
class WallFluxBudget:
    volume_m3: float
    incident_ions_s: float
    returned_neutrals_s: float
    nonreturned_nuclei_s: float
    ion_loss_m3_s: float
    neutral_sources_m3_s: tuple[tuple[str, float], ...]
    nuclei_derivative_m3_s: float


def wall_flux_budget(volume_m3: float, patches: tuple[WallPatchFlux, ...]) -> WallFluxBudget:
    """Integrate A*Gamma and divide by V; no transport solver or return defaults.

    Gamma is the positive outward ion number flux, m^-2 s^-1, averaged over each
    actual patch area. R is the fraction returning as neutral Ar into THIS volume
    on the modeled timescale,not a surface-neutralization probability alone.
    Every branch is one nucleus. Delayed recycling/molecular products are excluded.
    """
    if (
        not _nonnegative(volume_m3)
        or volume_m3 <= 0
        or not patches
        or len({p.patch_id for p in patches}) != len(patches)
    ):
        raise ValueError("positive finite volume and unique nonempty wall patches required")
    incident, returned, missing = [], [], []
    sources: dict[str, list[float]] = {}
    for patch in patches:
        flux = patch.area_m2 * patch.outward_ion_flux_m2_s
        incident.append(flux)
        returned.append(flux * patch.recycling_fraction)
        missing.append(flux * (1 - patch.recycling_fraction))
        for state, weight in patch.neutral_branches:
            sources.setdefault(state, []).append(
                flux * patch.recycling_fraction * weight / volume_m3
            )
    try:
        total, back, absent = math.fsum(incident), math.fsum(returned), math.fsum(missing)
        neutral = tuple((s, math.fsum(v)) for s, v in sorted(sources.items()))
    except OverflowError as exc:
        raise ValueError("finite wall-flux totals required") from exc
    result = WallFluxBudget(
        volume_m3, total, back, absent, total / volume_m3, neutral, -absent / volume_m3
    )
    if not all(
        math.isfinite(v)
        for v in (
            total,
            back,
            absent,
            result.ion_loss_m3_s,
            result.nuclei_derivative_m3_s,
            *(v for _, v in neutral),
        )
    ):
        raise ValueError("finite wall-flux products and volume rates required")
    return result


def frozen_wall_processes(
    state_ids: tuple[str, ...],
    *,
    ion_state_id: str,
    reference_ion_density_m3: float,
    volume_m3: float,
    patches: tuple[WallPatchFlux, ...],
) -> tuple[RateProcess, ...]:
    """Freeze Gamma/n_ion at a positive reference density,explicitly a linear model.

    Ion→neutral terms cover the recycled fraction; ion→None covers the remainder.
    Do not add another full ion-wall loss alongside these terms. Recompute or
    supply a transport model when Gamma/n_ion cannot be held fixed. No electron
    or energy boundary is included; R=1 is nucleus-conserving instantaneous return.
    """
    wall_flux_budget(volume_m3, patches)
    if (
        ion_state_id not in state_ids
        or not _nonnegative(reference_ion_density_m3)
        or reference_ion_density_m3 <= 0
    ):
        raise ValueError("known ion state and positive reference ion density required")
    if any(s not in state_ids or s == ion_state_id for p in patches for s, _ in p.neutral_branches):
        raise ValueError("branches must target declared neutral states,not the ion pool")
    processes = []
    for p in patches:
        frequency = p.area_m2 * p.outward_ion_flux_m2_s / volume_m3 / reference_ion_density_m3
        for i, (state, weight) in enumerate(p.neutral_branches):
            processes.append(
                RateProcess(
                    f"wall:{p.patch_id}:return:{i}",
                    ion_state_id,
                    state,
                    frequency * p.recycling_fraction * weight,
                    "wall_recycled_neutral",
                    "frozen_wall_flux",
                )
            )
        processes.append(
            RateProcess(
                f"wall:{p.patch_id}:nonreturned",
                ion_state_id,
                None,
                frequency * (1 - p.recycling_fraction),
                "wall_nonreturned_nucleus",
                "frozen_wall_flux",
            )
        )
    assemble_rate_matrix(state_ids, tuple(processes))
    return tuple(processes)
