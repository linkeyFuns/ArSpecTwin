"""Small scalar/operator contracts; do not repeat the production source scan."""

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.simulate import m1_velocity_instrument_scan as study
from arspectwin.simulate.m1_velocity_instrument_scan import (
    ScanConfig,
    isolated_density,
    pair_diagnostics,
)


def test_rank_one_shared_variance() -> None:
    x = np.linspace(-1, 1, 31)
    result = pair_diagnostics(np.column_stack([x, 3 * x]), np.ones((31, 1)), 1e-10)
    assert result["projected_width_rank"] == 1
    assert result["projected_column_correlation"] == pytest.approx(1)
    assert result["normalized_singular_ratio"] < 1e-12


def test_projection_and_column_scaling() -> None:
    x = np.linspace(-1, 1, 31)
    j = np.column_stack([x + 3, x**2 + 2])
    a = np.ones((31, 1))
    original = pair_diagnostics(j, a, 1e-10)
    scaled = pair_diagnostics(j * [100, 0.01], a * 200, 1e-10)
    assert original["projected_width_rank"] == 2
    assert original["projected_column_correlation"] == pytest.approx(
        scaled["projected_column_correlation"], abs=1e-12)
    assert original["normalized_singular_ratio"] == pytest.approx(
        scaled["normalized_singular_ratio"], abs=1e-12)


def test_vanishing_column_is_not_precise_estimate() -> None:
    j = np.ones((10, 2))
    result = pair_diagnostics(j, j[:, :1], 1e-10)
    assert result["status"] == "vanishing_width_column"
    assert result["projected_column_correlation"] is None


@pytest.mark.parametrize("bad", [np.ones((5, 3)), np.full((5, 2), np.nan)])
def test_reject_invalid_jacobian(bad: np.ndarray) -> None:
    with pytest.raises(ValueError):
        pair_diagnostics(bad, np.ones((5, 1)), 1e-10)


def test_affine_convolution_conserves_area_and_first_moment() -> None:
    x = np.linspace(-2e-9, 2e-9, 20001)
    sigma, inst, radiance, response, slope = 0.03e-9, 0.1e-9, 2.0, 1.1, 1e8
    density = isolated_density(x, sigma, inst, radiance, response, slope)
    assert np.trapezoid(density, x) == pytest.approx(radiance * response, rel=1e-12)
    assert np.trapezoid(x * density, x) == pytest.approx(radiance * slope * sigma**2,
                                                      rel=1e-10, abs=1e-24)


def test_intrinsic_limit() -> None:
    x = np.linspace(-1e-10, 1e-10, 101)
    actual = isolated_density(x, 0.03e-9, 0, 2, 1.1, 1e8)
    expected = 2 * (1.1 + 1e8 * x) * np.exp(-0.5 * (x / 0.03e-9)**2)
    expected /= np.sqrt(2 * np.pi) * 0.03e-9
    np.testing.assert_allclose(actual, expected, rtol=1e-14)


def test_config_refuses_repeated_widths_and_negative_cpu_index() -> None:
    value = dict(schema_version="1.0.0", study_id="unit", source_directory="source",
                 source_inputs_sha256="sha256:" + "0" * 64,
                 source_state_sha256="sha256:" + "0" * 64,
                 ilsf_fwhm_nm=[0.1, 0.1], log_steps=[0.001, 0.0005], CPU_point_indices=[0],
                 maximum_relative_column_change=0.01, rank_relative_tolerance=1e-10)
    with pytest.raises(ValidationError):
        ScanConfig.model_validate(value)
    value.update(ilsf_fwhm_nm=[0.1, 0.2], CPU_point_indices=[-1])
    with pytest.raises(ValidationError):
        ScanConfig.model_validate(value)


def test_gaussian_width_leverage_not_constant_wavelength_degeneracy() -> None:
    wavelengths = np.array([696e-9, 912e-9])
    v, inst = 9000.0, 0.1e-9 / (2 * np.sqrt(2 * np.log(2)))
    from scipy.constants import c

    # Derivatives of combined variance with respect to log(v), log(inst).
    matrix = np.column_stack([2 * (wavelengths * v / c)**2, np.full(2, 2 * inst**2)])
    assert np.linalg.matrix_rank(matrix / np.linalg.norm(matrix, axis=0)) == 2
    matrix[:, 0] = matrix[0, 0]
    assert np.linalg.matrix_rank(matrix / np.linalg.norm(matrix, axis=0)) == 1


@pytest.mark.parametrize("status,claimed", [("completed", False), ("failed", False),
                                           ("prepared", True)])
def test_run_refuses_replay_before_science(tmp_path, monkeypatch, status, claimed) -> None:
    monkeypatch.setattr(study, "inspect", lambda directory: {"status": status})
    if claimed:
        (tmp_path / "runner.claim.json").touch()
    monkeypatch.setattr(study.parent, "check_sources", lambda records: pytest.fail("science gate"))
    with pytest.raises(ValueError, match="runs once"):
        study.run(tmp_path)
