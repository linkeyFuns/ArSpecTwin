"""Per-branch validated successor to the frozen stage154 spectrum adapter.

The original module remains byte-identical for its saved scientific bundle.
Every declared profile is checked, including zero-population branches, so the
request's sampling contract is independent of the particular population vector.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.m2_population_spectrum import (
    PopulationSpectrumRequest as PopulationSpectrumRequest,
)
from arspectwin.simulate.m2_population_spectrum import (
    PopulationSpectrumResult as PopulationSpectrumResult,
)
from arspectwin.simulate.m2_population_spectrum import (
    simulate_population_spectrum as _frozen_simulate,
)
from arspectwin.spectra.lines import voigt_profile


def simulate_population_spectrum(
    *,
    snapshot: AtomicSnapshot,
    state_ids: tuple[str, ...],
    population_fraction: ArrayLike,
    request: PopulationSpectrumRequest,
) -> PopulationSpectrumResult:
    """Reject each materially truncated/underresolved branch before propagation.

    Unit profile areas are tested independently; signed errors cannot cancel
    between branches. Passing the area check is not a bound on line-shape error.
    No renormalization or extra kinetic solve is introduced.
    """
    request = PopulationSpectrumRequest.model_validate(request.model_dump())
    snapshot = AtomicSnapshot.model_validate(snapshot.model_dump())
    intervals = int(
        np.ceil((request.source_max_nm - request.source_min_nm) / request.source_step_nm)
    )
    wavelength = np.linspace(request.source_min_nm, request.source_max_nm, intervals + 1) * 1e-9
    errors = []
    for transition in snapshot.transitions:
        profile = voigt_profile(
            wavelength,
            transition.wavelength_nm * 1e-9,
            request.gaussian_sigma_nm * 1e-9,
            request.lorentz_hwhm_nm * 1e-9,
        )
        error = abs(float(np.trapezoid(profile, wavelength)) - 1.0)
        if not np.isfinite(error) or error > request.max_relative_line_integral_error:
            raise ValueError(
                f"branch integral mismatch for {transition.transition_id}: "
                "finite source grid loss or underresolution"
            )
        errors.append(error)
    result = _frozen_simulate(
        snapshot=snapshot,
        state_ids=state_ids,
        population_fraction=population_fraction,
        request=request,
    )
    return replace(
        result,
        diagnostics=dict(
            result.diagnostics,
            checked_profile_branches=len(errors),
            max_relative_branch_integral_error=max(errors, default=0.0),
        ),
    )
