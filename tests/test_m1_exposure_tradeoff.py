"""Exposure planning on software-only M1 spectra, not measured acquisition settings."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.simulate import (
    build_m1_exposure_tradeoff,
    build_m1_simulation_preview,
    write_m1_exposure_tradeoff,
)


def test_exposure_sweep_changes_line_status_and_matches_cpu_forward(tmp_path: Path) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    model = preview.instrument.model
    peak_signal = float(np.max(preview.detector.expected_linear_counts))
    mid_exposure_s = model.exposure_s * model.full_well_counts / (2.0 * peak_signal)
    exposures_s = (model.exposure_s * 1e-8, mid_exposure_s,
                   model.exposure_s * model.full_well_counts / peak_signal * 2.0)
    tradeoff = build_m1_exposure_tradeoff(preview, exposures_s=exposures_s)
    assert tuple(row.status for row in tradeoff.line_rows) == (
        "below_snr", "usable", "peak_saturated",
    )
    assert tradeoff.expected_linear_counts.shape == (3, 30)
    direct = simulate_general_spectrometer(
        preview.intrinsic.wavelength_m,
        preview.intrinsic.spectral_density_W_m2_sr_m,
        replace(model, exposure_s=mid_exposure_s),
        wavelength_medium=replace(model, exposure_s=mid_exposure_s).wavelength_medium,
    )
    np.testing.assert_allclose(
        tradeoff.expected_linear_counts[1], direct.expected_linear_counts,
        rtol=1e-10, atol=1e-10,
    )
    assert tradeoff.scenario_rows[1].saturated_pixel_count == 0
    written = write_m1_exposure_tradeoff(tradeoff, tmp_path / "exposure-tradeoff")
    assert written.figure_path.stat().st_size > 1000
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["atomic_snapshot_file_sha256"] == file_sha256(preview.atomic.path)
    assert manifest["arrays_file_sha256"] == file_sha256(written.arrays_path)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_exposure_tradeoff(tradeoff, written.directory)


def test_exposure_sweep_retains_numeric_failure_and_later_exposure(tmp_path: Path) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    tradeoff = build_m1_exposure_tradeoff(
        preview, exposures_s=(preview.instrument.model.exposure_s, 1e308),
    )
    assert tradeoff.scenario_rows[0].status == "success"
    assert tradeoff.scenario_rows[1].status == "model_failed"
    assert tradeoff.line_rows[1].status == "model_failed"
    assert np.all(np.isnan(tradeoff.expected_linear_counts[1]))
    written = write_m1_exposure_tradeoff(tradeoff, tmp_path / "retained-failure")
    with np.load(written.arrays_path) as arrays:
        assert arrays["scenario_success_mask"].tolist() == [True, False]


def test_exposure_cli_rejects_invalid_axis_before_output(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    output = tmp_path / "blocked"
    result = CliRunner().invoke(app, [
        "simulate", "map-m1-exposure", *(str(path) for path in paths), str(output),
        "--exposures-s", "0.1,0.1",
    ])
    assert result.exit_code == 1
    assert "strictly increasing" in result.output
    assert not output.exists()
