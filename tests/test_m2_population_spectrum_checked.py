"""Per-branch checks must not be defeated by summed-area cancellation."""

from importlib import import_module

import numpy as np
import pytest
from test_m2_population_spectrum import settings
from test_reduced_cr import _atomic_snapshot


def run(checked=True, request=None, snapshot=None, fractions=(0.7, 0.2, 0.1)):
    name = "m2_population_spectrum_checked" if checked else "m2_population_spectrum"
    return import_module(f"arspectwin.simulate.{name}").simulate_population_spectrum(
        snapshot=snapshot or _atomic_snapshot(),
        state_ids=("ground", "4s", "4p"),
        population_fraction=np.array(fractions),
        request=request or settings(),
    )


def test_two_bad_branch_integrals_cannot_cancel_into_acceptance():
    atomic = _atomic_snapshot()
    first = atomic.transitions[0]
    second = first.model_copy(
        update={
            "transition_id": "offset-line",
            "wavelength_nm": 1000.05,
            "einstein_a_s": first.einstein_a_s * 1.206142561825059,
        }
    )
    atomic = atomic.model_copy(update={"transitions": (first, second)})
    request = settings(source_step_nm=0.1)
    legacy = run(False, request, atomic)
    assert legacy.diagnostics["relative_line_integral_error"] < 1e-5
    with pytest.raises(ValueError, match="branch integral"):
        run(True, request, atomic)


@pytest.mark.parametrize("change", [{"gaussian_sigma_nm": 0.00001}, {"lorentz_hwhm_nm": 0.02}])
def test_individual_underresolution_and_window_loss_rejected(change):
    with pytest.raises(ValueError, match="branch integral"):
        run(request=settings(**change))


def test_resolved_reference_keeps_original_arrays_and_reports_branch_error():
    old, new = run(False), run()
    assert np.array_equal(
        old.source_spectral_density_W_m2_sr_m, new.source_spectral_density_W_m2_sr_m
    )
    assert np.array_equal(
        old.observation.expected_linear_counts, new.observation.expected_linear_counts
    )
    assert new.diagnostics["checked_profile_branches"] == 1
    assert new.diagnostics["max_relative_branch_integral_error"] < 1e-10


def test_zero_signal_on_resolved_grid_is_still_valid():
    result = run(fractions=(1.0, 0.0, 0.0))
    assert np.all(result.source_spectral_density_W_m2_sr_m == 0)
    assert result.diagnostics["checked_profile_branches"] == 1
