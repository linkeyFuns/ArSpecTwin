"""Saved M1 brightness-profile residuals localized to pixels and line neighborhoods."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_scenario_noise_exposure import _artifact
from test_m1_scenario_sweep import _config
from test_simulation_preview import _inputs
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_noise_exposure import (
    compare_m1_scenario_noise_exposures,
    write_m1_scenario_noise_exposure_report,
)
from arspectwin.simulate.m1_scenario_shape_atlas import (
    _assign_line_regions,
    build_m1_scenario_shape_atlas,
    validate_m1_scenario_shape_atlas,
    write_m1_scenario_shape_atlas,
)
from arspectwin.simulate.m1_scenario_sweep import (
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)


def _report(tmp_path: Path, exposures: tuple[float, ...]) -> tuple[Path, Path, Path]:
    scenario_dir, instrument_path, _ = _artifact(tmp_path)
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, instrument_path, exposures_s=exposures
    )
    report_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "noise.json")
    return report_path, scenario_dir, instrument_path


def test_line_regions_are_exclusive_and_leave_far_pixels_outside() -> None:
    pixel = np.array([659.0, 659.8, 660.2, 661.0, 662.0, 663.0]) * 1e-9
    center = np.array([660.0, 662.0]) * 1e-9
    fwhm = np.array([0.5, 0.5]) * 1e-9
    assigned = _assign_line_regions(pixel, center, fwhm, window_fwhm=1.0)
    assert assigned.tolist() == [-1, 0, 0, -1, 1, -1]


def test_shape_atlas_conserves_profiled_distance_and_retains_saturation(tmp_path: Path) -> None:
    scenario_dir, instrument_path, expected = _artifact(tmp_path)
    high_s = 0.2 * 60000.0 / float(np.max(expected[1])) * 2.0
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, instrument_path, exposures_s=(0.2, high_s)
    )
    report_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "noise.json")
    atlas = build_m1_scenario_shape_atlas(
        report_path, scenario_dir, instrument_path, exposure_s=high_s
    )
    assert len(atlas.rows) == 2
    alt = atlas.rows[1]
    assert alt.status in {"profiled", "saturation_limited"}
    assert alt.saturated_pixel_count > 0
    assert np.isnan(atlas.squared_contribution[1, atlas.saturated_mask[1]]).all()
    assert np.sum(atlas.squared_contribution[1, atlas.usable_mask[1]]) == pytest.approx(
        report.rows[3].profiled_aggregate_standardized_distance**2, rel=1e-10, abs=1e-10
    )
    region_total = sum(
        row.squared_contribution for row in atlas.region_rows
        if row.scenario_id == alt.scenario_id
    )
    assert region_total == pytest.approx(
        alt.squared_distance, rel=1e-10, abs=1e-10
    )
    assert np.count_nonzero(atlas.line_region_index == -1) > 0


def test_shape_atlas_writes_checked_nonoverwriting_figure_and_rows(tmp_path: Path) -> None:
    report_path, scenario_dir, instrument_path = _report(tmp_path, (0.1, 0.2))
    atlas = build_m1_scenario_shape_atlas(
        report_path, scenario_dir, instrument_path, exposure_s=0.2
    )
    written = write_m1_scenario_shape_atlas(atlas, tmp_path / "atlas")
    assert written.figure_path.is_file()
    assert validate_m1_scenario_shape_atlas(written.directory).scenario_count == 2
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["validation_status"] == "simulation_assumptions_only"
    assert manifest["region_policy"] == "nearest_line_center_within_3_ilsf_fwhm"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_scenario_shape_atlas(atlas, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_scenario_shape_atlas(written.directory)


def test_shape_atlas_cli_uses_saved_profiled_report(tmp_path: Path) -> None:
    report_path, scenario_dir, instrument_path = _report(tmp_path, (0.1, 0.2))
    output = tmp_path / "cli-atlas"
    result = CliRunner().invoke(app, [
        "simulate", "map-m1-scenario-shape", str(report_path), str(scenario_dir),
        str(instrument_path), str(output), "--exposure-s", "0.2",
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_scenario_shape_atlas(output).scenario_count == 2


def test_shape_atlas_retains_unavailable_reference_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from arspectwin.simulate import m1_scenario_sweep as module

    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    original = module.atomic_m1_spectrum
    calls = 0

    def fail_first(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("synthetic reference failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "atomic_m1_spectrum", fail_first)
    sweep = run_m1_scenario_sweep(
        preview, _config(), config_file_sha256="sha256:" + "f" * 64
    )
    scenario_dir = write_m1_scenario_sweep(sweep, tmp_path / "failed").directory
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, paths[3], exposures_s=(0.2,)
    )
    report_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "failed-noise.json")
    atlas = build_m1_scenario_shape_atlas(
        report_path, scenario_dir, paths[3], exposure_s=0.2
    )
    assert [row.status for row in atlas.rows] == ["unavailable", "unavailable"]
    assert np.isnan(atlas.signed_standardized_residual).all()
    written = write_m1_scenario_shape_atlas(atlas, tmp_path / "failed-atlas")
    assert validate_m1_scenario_shape_atlas(written.directory).profiled_count == 0


def test_shape_atlas_validator_rejects_reassigned_region_after_rehash(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    baseline = _config().scenarios[0]
    broad = baseline.model_copy(update={
        "scenario_id": "broader-line", "intrinsic_gaussian_sigma_m": 0.5e-9,
    })
    config = _config().model_copy(update={"scenarios": (baseline, broad)})
    sweep = run_m1_scenario_sweep(
        preview, config, config_file_sha256="sha256:" + "f" * 64
    )
    scenario_dir = write_m1_scenario_sweep(sweep, tmp_path / "shape-scenarios").directory
    instrument_path = paths[3]
    report = compare_m1_scenario_noise_exposures(
        scenario_dir, instrument_path, exposures_s=(0.2,)
    )
    report_path = write_m1_scenario_noise_exposure_report(report, tmp_path / "shape-noise.json")
    atlas = build_m1_scenario_shape_atlas(
        report_path, scenario_dir, instrument_path, exposure_s=0.2
    )
    assert atlas.rows[1].squared_distance is not None
    assert atlas.rows[1].squared_distance > 0.0
    written = write_m1_scenario_shape_atlas(atlas, tmp_path / "tampered-atlas")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    for field in ("squared_contribution", "fraction_of_scenario_distance2"):
        payload["region_rows"][2][field], payload["region_rows"][3][field] = (
            payload["region_rows"][3][field], payload["region_rows"][2][field]
        )
    payload.pop("content_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    payload["content_sha256"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="region contribution"):
        validate_m1_scenario_shape_atlas(written.directory)
