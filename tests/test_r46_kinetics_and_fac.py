"""Asset-free numerical and attribution tests for R4.6 kinetics and FAC quality gates."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.special import erfc

from arspectwin.atomic.data_hub.fac_backend import rr_maxwellian_rates
from scripts.r46_cross_charge_assembly import fac_config_for_mc2024
from scripts.r46_fac_convergence import classify_block
from scripts.r46_keyline_excitation_audit import solve_source_decomposition


def _constant_sv_block() -> tuple[dict, float]:
    """sigma * v = C constant above E0; match analytic Maxwellian tail integral."""
    e0_ev = 0.1
    constant_sv = 1.5e-15  # m^3/s
    charge = 1.602176634e-19
    mass = 9.1093837015e-31
    energies = np.geomspace(e0_ev, 40.0, 400)
    sigma_printed = []
    for energy in energies:
        e_j = energy * charge
        velocity = math.sqrt(2.0 * e_j / mass)
        sigma_m2 = constant_sv / velocity
        sigma_printed.append(sigma_m2 / 1.0e-24)
    rows = [
        [float(e), float(s), float(s), 1.0]
        for e, s in zip(energies, sigma_printed, strict=True)
    ]
    return {
        "lower_index": 0,
        "upper_index": 1,
        "threshold_eV": e0_ev,
        "rows": rows,
    }, constant_sv


def test_rr_analytic_maxwellian_tail_integral() -> None:
    block, constant_sv = _constant_sv_block()
    temp_ev = 2.0
    x0 = 0.1 / temp_ev
    expected = constant_sv * (
        erfc(math.sqrt(x0)) + (2.0 / math.sqrt(math.pi)) * math.sqrt(x0) * math.exp(-x0)
    )
    result = rr_maxwellian_rates([block], [temp_ev])[0]
    rate = result["rate_coefficients_m3_s"][0]
    assert rate == pytest.approx(expected, rel=2e-3)
    quality = result["quality"]
    assert quality["status"] == "computed_positive"
    assert quality["admissible"] is True
    diag = quality["temperatures"][0]
    assert diag["quadrature_relative_difference"] <= 0.05
    assert diag["tail_fraction_bound"] <= 1.0e-4


def test_rr_strict_gate_rejects_negative_and_nonmonotonic() -> None:
    block, _ = _constant_sv_block()
    negative = {
        **block,
        "rows": [[row[0], -row[1] if k == 10 else row[1], row[2], row[3]]
                 for k, row in enumerate(block["rows"])],
    }
    with pytest.raises(ValueError, match="negative rows; clipping is forbidden"):
        rr_maxwellian_rates([negative], [2.0])
    reversed_grid = {**block, "rows": list(reversed(block["rows"]))}
    with pytest.raises(ValueError, match="strictly increasing"):
        rr_maxwellian_rates([reversed_grid], [2.0])
    duplicate = {**block, "rows": [block["rows"][0], block["rows"][0], *block["rows"][2:]]}
    with pytest.raises(ValueError, match="strictly increasing"):
        rr_maxwellian_rates([duplicate], [2.0])


def test_rr_zero_cross_section_is_classified_not_rejected() -> None:
    block, _ = _constant_sv_block()
    zero_rows = [[row[0], 0.0, 0.0, 0.0] for row in block["rows"]]
    result = rr_maxwellian_rates([{**block, "rows": zero_rows}], [2.0])[0]
    assert result["quality"]["status"] == "computed_zero"
    assert result["quality"]["admissible"] is False
    assert result["rate_coefficients_m3_s"] == [0.0]


def test_tagged_source_decomposition_matches_analytic_two_state_chain() -> None:
    matrix = np.array([[-2.0, 3.0], [0.0, -5.0]])
    tagged, total = solve_source_decomposition(
        matrix, {"a": np.array([1.0, 0.0]), "b": np.array([0.0, 1.0])},
    )
    assert tagged["a"] == pytest.approx(np.array([0.5, 0.0]))
    assert tagged["b"] == pytest.approx(np.array([0.3, 0.2]))
    assert total == pytest.approx(np.array([0.8, 0.2]))
    assert float(total.min()) >= 0.0


def test_fac_process_status_taxonomy_distinguishes_absent_and_printed_zero() -> None:
    assert classify_block(None) == "uncomputed_no_FAC_block"
    assert classify_block({"rows": []}) == "uncomputed_empty_block"
    assert classify_block({"rows": [[1.0, 0.0, 0.0, 0.0]]}) == "computed_zero_printed"
    assert classify_block({"rows": [[1.0, 1.0e-3, 1.0e-3, 1.0]]}) == "computed_positive"
    assert classify_block({"rows": [[1.0, -1.0e-3, 0.0, 0.0]]}) == (
        "rejected_negative_cross_section"
    )


def test_mcelroy_configuration_maps_to_fac_shell_configuration() -> None:
    assert fac_config_for_mc2024("3s23p43d(2P)") == "3p4.3d1"
    assert fac_config_for_mc2024("3s23p44p(2F)") == "3p4.4p1"
    assert fac_config_for_mc2024("3s23p46p") is None
