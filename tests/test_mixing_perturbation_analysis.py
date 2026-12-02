"""Finite log secants and within-model temperature comparison contracts."""

import numpy as np
import pytest


def api():
    from workflows import analyze_m2_mixing_perturbation

    return analyze_m2_mixing_perturbation


def test_finite_log_secant_recovers_power_law_and_zero_for_constant():
    exponents = np.array([-2.0, 0.0, 0.5, 3.0])
    np.testing.assert_allclose(
        api().finite_log_secant(0.8**exponents, 1.25**exponents), exponents, rtol=1e-14, atol=1e-14
    )


@pytest.mark.parametrize(
    "low,high", [([0.0], [1.0]), ([-1.0], [2.0]), ([1.0], [np.inf]), ([], []), ([1.0], [1.0, 2.0])]
)
def test_invalid_log_secant_inputs_are_rejected(low, high):
    with pytest.raises(ValueError):
        api().finite_log_secant(low, high)


def spectra(query):
    return {
        te: dict(
            line_radiance_W_m2_sr=np.array(value), expected_linear_counts=np.array(value) + 0.02
        )
        for te, value in ((2.25, [1.0, 2.0]), (2.5, query), (2.75, [2.0, 1.0]))
    }


def test_query_is_current_scenario_not_an_external_baseline():
    a = api()
    for query, te in (([1.0, 2.0], 2.25), ([2.0, 1.0], 2.75)):
        rows = a.score_scenario(spectra(query), dark=0.02)
        chosen = [r for r in rows if r["temperature_eV"] == te]
        assert len(rows) == 8 and len(chosen) == 4
        assert all(r["raw_sse"] == pytest.approx(0, abs=1e-28) for r in chosen)
        assert all(r["query_temperature_eV"] == 2.5 for r in rows)


def test_profiled_brightness_scales_signal_not_dark():
    data = spectra([2.0, 4.0])
    rows = api().score_scenario(data, dark=0.02)
    for domain in ("line_radiance", "pixel_counts"):
        r = next(
            r
            for r in rows
            if (r["temperature_eV"], r["domain"], r["mode"]) == (2.25, domain, "profiled")
        )
        assert r["brightness_scale"] == pytest.approx(2.0) and r["raw_sse"] == pytest.approx(
            0, abs=1e-28
        )


def test_missing_or_extra_temperature_is_rejected():
    a = api()
    data = spectra([1.0, 2.0])
    for broken in ({k: v for k, v in data.items() if k != 2.5}, dict(data, other=data[2.5])):
        with pytest.raises(ValueError):
            a.score_scenario(broken, dark=0.02)
