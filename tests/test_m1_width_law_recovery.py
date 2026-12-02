"""Numerical software probes, not fabricated atomic or experimental observations."""

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.identifiability.m1_observation_sensitivity import encode_support
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain, fit_width_law_observation


def domain(mode="constant_velocity", starts=(0.25, 0.5, 0.75)):
    lo, hi = [14000, 5e9, 6000, 15000, -0.15, -0.25], [21000, 2e10, 12000, 45000, 0.15, 0.35]
    if mode == "constant_wavelength":
        lo[2], hi[2] = 2e-11, 3.5e-11
    return WidthLawFitDomain(
        mode=mode,
        lower_parameters_SI=lo,
        upper_parameters_SI=hi,
        initial_support_fractions=starts,
        boundary_coordinate_tolerance=1e-4,
        inter_start_coordinate_tolerance=0.1,
    )


def probe(dom, target=None):
    # Deterministic orthogonal geometry gives a full-rank six-coordinate software test.
    design = np.linalg.qr(np.random.default_rng(731).normal(size=(18, 6)))[0] * 30
    calls = []

    def forward(p, exposure_s):
        q = encode_support(p, dom.lower_parameters_SI, dom.upper_parameters_SI)
        calls.append(p.copy())
        return exposure_s * (200 + design @ q)

    q = np.array([0.4, 0.6, 0.45, 0.55, 0.3, 0.65]) if target is None else np.asarray(target)
    counts = 0.2 * (200 + design @ q)
    return forward, counts, calls, q


@pytest.mark.parametrize("mode", ["constant_velocity", "constant_wavelength"])
def test_interior_recovery_named_units_mask_and_counted_endpoints(mode):
    dom = domain(mode)
    forward, y, calls, q = probe(dom)
    mask = np.ones(y.shape, dtype=bool)
    mask[-2:] = False
    y[~mask] = np.nan
    result = fit_width_law_observation(
        forward, y, np.ones(y.shape), mask, 0.2, dom, max_nfev=80, max_forward_calls_per_attempt=256
    )
    assert result["status"] == "converged" and result["converged_attempts"] == 3
    assert (
        result["forward_calls"] == len(calls) == sum(a["forward_calls"] for a in result["attempts"])
    )
    assert all(a["forward_calls"] > a["optimizer_nfev"] for a in result["attempts"])
    np.testing.assert_allclose(
        encode_support(result["parameters_SI"], dom.lower_parameters_SI, dom.upper_parameters_SI),
        q,
        atol=1e-6,
    )
    assert np.isnan(result["weighted_residuals"][~mask]).all()
    assert result["parameter_names"][2] == (
        "line_of_sight_velocity_sigma_m_s"
        if mode == "constant_velocity"
        else "intrinsic_gaussian_sigma_m"
    )
    assert result["parameter_units_SI"][2] == ("m s^-1" if mode == "constant_velocity" else "m")


def test_lower_width_boundary_is_reported_not_hidden():
    dom = domain()
    forward, y, calls, _ = probe(dom, [0.4, 0.6, 0, 0.55, 0.3, 0.65])
    result = fit_width_law_observation(
        forward,
        y,
        np.ones(y.shape),
        np.ones(y.shape, bool),
        0.2,
        dom,
        max_nfev=100,
        max_forward_calls_per_attempt=400,
    )
    assert result["status"] == "boundary_limited" and 2 in result["boundary_indices"]
    assert result["forward_calls"] == len(calls)


def test_actual_budget_includes_jacobian_and_retains_nonconverged_candidate():
    dom = domain(starts=(0.5,))
    forward, y, calls, _ = probe(dom)
    result = fit_width_law_observation(
        forward,
        y,
        np.ones(y.shape),
        np.ones(y.shape, bool),
        0.2,
        dom,
        max_nfev=80,
        max_forward_calls_per_attempt=3,
    )
    assert len(calls) == result["forward_calls"] == 3
    assert result["status"] == "forward_budget_exhausted" and result["converged_attempts"] == 0
    assert result["parameters_SI"] is not None and result["attempts"][0]["error"]


def test_all_failed_attempts_kept_with_null_fit_not_fallback_convergence():
    dom = domain()

    def failing(*args):
        raise RuntimeError("deliberate software failure")

    result = fit_width_law_observation(
        failing,
        np.ones(12),
        np.ones(12),
        np.ones(12, bool),
        0.2,
        dom,
        max_nfev=80,
        max_forward_calls_per_attempt=256,
    )
    assert result["status"] == "fit_failed" and result["parameters_SI"] is None
    assert len(result["attempts"]) == result["forward_calls"] == 3
    assert all(a["status"] == "numerical_failed" and a["error"] for a in result["attempts"])


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "thermal_temperature"},
        {"initial_support_fractions": [0, 0.5]},
        {"initial_support_fractions": [0.5, 0.5]},
        {"boundary_coordinate_tolerance": 0.2},
        {"lower_parameters_SI": [14000, 5e9, 6000, 15000, -0.15, 0.4]},
        {"upper_parameters_SI": [21000, 2e10, 3e8, 45000, 0.15, 0.35]},
    ],
)
def test_invalid_domain_rejected(change):
    with pytest.raises(ValidationError):
        WidthLawFitDomain.model_validate(domain().model_dump() | change)


@pytest.mark.parametrize("bad", ["sigma", "negative_y", "mask", "exposure"])
def test_invalid_active_observation_rejected_before_forward(bad):
    dom = domain()
    forward, y, calls, _ = probe(dom)
    sigma, mask, exposure = np.ones(y.shape), np.ones(y.shape, bool), 0.2
    if bad == "sigma":
        sigma[0] = 0
    elif bad == "negative_y":
        y[0] = -1
    elif bad == "mask":
        mask = np.ones(y.shape, dtype=int)
    else:
        exposure = 0
    with pytest.raises(ValueError):
        fit_width_law_observation(
            forward, y, sigma, mask, exposure, dom, max_nfev=80, max_forward_calls_per_attempt=256
        )
    assert not calls
