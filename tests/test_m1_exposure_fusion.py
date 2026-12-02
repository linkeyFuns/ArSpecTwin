"""Deterministic multi-exposure fusion on synthetic, test-only M1 spectra."""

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
from arspectwin.simulate import (
    build_m1_exposure_fusion,
    build_m1_simulation_preview,
    write_m1_exposure_fusion,
)


def test_fusion_uses_short_frame_at_saturated_peak_and_both_elsewhere(tmp_path: Path) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    model = preview.instrument.model
    peak_index = int(np.argmax(preview.detector.expected_linear_counts))
    peak_counts = float(preview.detector.expected_linear_counts[peak_index])
    short_s = model.exposure_s * model.full_well_counts / (4.0 * peak_counts)
    long_s = model.exposure_s * model.full_well_counts / peak_counts * 2.0
    fusion = build_m1_exposure_fusion(preview, exposures_s=(short_s, long_s))
    assert fusion.frame_rows[0].status == fusion.frame_rows[1].status == "success"
    assert fusion.saturated_mask[1, peak_index]
    assert fusion.valid_frame_count[peak_index] == 1
    assert fusion.normalized_weights[0, peak_index] == pytest.approx(1.0)
    assert fusion.normalized_weights[1, peak_index] == pytest.approx(0.0)
    assert fusion.fused_signal_rate_counts_s[peak_index] == pytest.approx(
        (fusion.frame_counts[0, peak_index] - model.dark_rate_counts_s * short_s) / short_s
    )
    two_frame_pixels = np.flatnonzero(fusion.valid_frame_count == 2)
    assert two_frame_pixels.size > 0
    assert np.allclose(np.sum(fusion.normalized_weights[:, two_frame_pixels], axis=0), 1.0)
    assert all(row.status in {"combined", "unobserved"} for row in fusion.pixel_rows)
    written = write_m1_exposure_fusion(fusion, tmp_path / "fusion")
    assert written.figure_path.stat().st_size > 1000
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["atomic_snapshot_file_sha256"] == file_sha256(preview.atomic.path)
    assert manifest["arrays_file_sha256"] == file_sha256(written.arrays_path)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_exposure_fusion(fusion, written.directory)


def test_fusion_retains_all_saturated_pixels_without_fabricating_rate(tmp_path: Path) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    model = preview.instrument.model
    peak = float(np.max(preview.detector.expected_linear_counts))
    exposure_s = model.exposure_s * model.full_well_counts / peak * 2.0
    fusion = build_m1_exposure_fusion(preview, exposures_s=(exposure_s,))
    peak_index = int(np.argmax(preview.detector.expected_linear_counts))
    assert fusion.valid_frame_count[peak_index] == 0
    assert fusion.pixel_rows[peak_index].status == "unobserved"
    assert np.isnan(fusion.fused_signal_rate_counts_s[peak_index])
    assert fusion.normalized_weights[0, peak_index] == 0.0


def test_fusion_cli_rejects_duplicate_exposures_before_output(tmp_path: Path) -> None:
    output = tmp_path / "blocked"
    result = CliRunner().invoke(app, [
        "simulate", "fuse-m1-exposures", *(str(path) for path in _inputs(tmp_path)),
        str(output), "--exposures-s", "0.1,0.1",
    ])
    assert result.exit_code == 1
    assert "strictly increasing" in result.output
    assert not output.exists()


def test_fusion_retains_failed_frames_and_blocks_uncorrected_nonlinearity(
    tmp_path: Path,
) -> None:
    preview = build_m1_simulation_preview(*_inputs(tmp_path))
    nonlinear = replace(
        preview,
        instrument=replace(
            preview.instrument,
            model=replace(preview.instrument.model, nonlinearity_curvature=0.1),
        ),
    )
    with pytest.raises(ValueError, match="zero detector nonlinearity"):
        build_m1_exposure_fusion(nonlinear, exposures_s=(0.1,))
    invalid_source = replace(
        preview,
        intrinsic=replace(
            preview.intrinsic,
            spectral_density_W_m2_sr_m=np.full_like(
                preview.intrinsic.spectral_density_W_m2_sr_m, np.nan
            ),
        ),
    )
    fusion = build_m1_exposure_fusion(invalid_source, exposures_s=(0.1, 0.2))
    assert [row.status for row in fusion.frame_rows] == ["model_failed", "model_failed"]
    assert fusion.pixel_status_counts == {"combined": 0, "unobserved": 30}
