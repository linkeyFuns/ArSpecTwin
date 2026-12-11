"""Source-grid smooth continuum through the CPU spectrometer and count-template ablation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from test_m1_background_ablation import _inputs
from test_simulation_preview import _inputs as _preview_inputs
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.instrument import load_general_spectrometer_config, simulate_general_spectrometer
from arspectwin.simulate.m1_source_continuum import (
    _source_continuum_shape,
    build_m1_source_continuum,
    validate_m1_source_continuum,
    write_m1_source_continuum,
)


def _artifact(tmp_path: Path, *, enabled: bool = True) -> Path:
    backend_dir, config_path = _inputs(tmp_path, enabled=enabled)
    ablation = run_m1_background_ablation(backend_dir, config_path)
    return write_m1_background_ablation(ablation, tmp_path / "background").directory


def test_source_continuum_shape_is_positive_and_in_si_wavelength() -> None:
    wavelength_m = np.array([500e-9, 600e-9, 700e-9])
    np.testing.assert_allclose(_source_continuum_shape(wavelength_m, 0.2), [0.8, 1.0, 1.2])
    with pytest.raises(ValueError, match="source continuum"):
        _source_continuum_shape(wavelength_m, 1.0)


def test_expected_counts_are_linear_in_source_continuum_before_saturation(tmp_path: Path) -> None:
    paths = _preview_inputs(tmp_path)
    instrument = load_general_spectrometer_config(paths[3]).model
    wavelength = np.linspace(645e-9, 675e-9, 3001)
    first = np.ones_like(wavelength)
    second = _source_continuum_shape(wavelength, 0.2)
    dark = instrument.dark_rate_counts_s * instrument.exposure_s
    a = simulate_general_spectrometer(
        wavelength, first, instrument, wavelength_medium=instrument.wavelength_medium
    ).expected_linear_counts
    b = simulate_general_spectrometer(
        wavelength, second, instrument, wavelength_medium=instrument.wavelength_medium
    ).expected_linear_counts
    combined = simulate_general_spectrometer(
        wavelength, first + second, instrument,
        wavelength_medium=instrument.wavelength_medium,
    ).expected_linear_counts
    np.testing.assert_allclose(combined - dark, (a - dark) + (b - dark), rtol=1e-11, atol=1e-10)


def test_source_continuum_compares_with_detector_template_and_retains_hashes(
    tmp_path: Path,
) -> None:
    background_dir = _artifact(tmp_path)
    result = build_m1_source_continuum(background_dir)
    assert len(result.rows) == 9
    assert all(row.status == "compared" for row in result.rows)
    assert result.grid_relative_l1 is not None
    assert result.grid_relative_l1 <= result.grid_relative_tolerance
    assert all(row.source_amplitude_W_m2_sr_m is not None for row in result.rows)
    written = write_m1_source_continuum(result, tmp_path / "source-continuum")
    assert validate_m1_source_continuum(written.directory).compared_count == 9
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_source_continuum(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_source_continuum(written.directory)


def test_source_continuum_switch_off_retains_disabled_rows(tmp_path: Path) -> None:
    background_dir = _artifact(tmp_path, enabled=False)
    result = build_m1_source_continuum(background_dir)
    assert len(result.rows) == 9
    assert all(row.status == "disabled" for row in result.rows)
    assert np.all(result.source_background_counts == 0.0)
    written = write_m1_source_continuum(result, tmp_path / "off-continuum")
    assert validate_m1_source_continuum(written.directory).compared_count == 0


def test_source_continuum_cli(tmp_path: Path) -> None:
    background_dir = _artifact(tmp_path)
    output = tmp_path / "cli-source"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "compare-m1-source-continuum",
            str(background_dir),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    assert validate_m1_source_continuum(output).row_count == 9
