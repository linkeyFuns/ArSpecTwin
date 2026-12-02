"""Noiseless self-versus-nominal forward mismatch preserves explicit statuses."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from test_m1_source_background_recovery import _source

from arspectwin.infer.m1_systematic_mismatch import (
    _classify_mismatch,
    build_m1_systematic_mismatch,
    validate_m1_systematic_mismatch,
    write_m1_systematic_mismatch,
)
from arspectwin.instrument import load_general_spectrometer_config


def test_mismatch_switch_is_one_factor(tmp_path: Path) -> None:
    source = _source(tmp_path)
    manifest = json.loads((source / "m1-source-continuum.manifest.json").read_text())
    instrument_path = next(
        item["path"] for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    model = load_general_spectrometer_config(instrument_path).model
    assert _classify_mismatch(model, model, 0.2, 0.2) == "control"
    assert _classify_mismatch(model, model, 0.2, 0.0) == "background_slope"
    ilsf = replace(model, ilsf_fwhm_m=model.ilsf_fwhm_m * 1.1)
    assert _classify_mismatch(model, ilsf, 0.2, 0.2) == "ilsf_fwhm"
    with pytest.raises(ValueError, match="exactly one"):
        _classify_mismatch(model, ilsf, 0.2, 0.0)
    with pytest.raises(ValueError, match="beyond"):
        _classify_mismatch(model, replace(model, read_noise_std_counts=5.0), 0.2, 0.2)


def test_control_self_and_nominal_fits_agree_and_artifact_replays(tmp_path: Path) -> None:
    source = _source(tmp_path)
    result = build_m1_systematic_mismatch(source, source, [source], scenario_ids=("baseline",))
    assert len(result.rows) == 2
    assert [row.arm for row in result.rows] == ["self_consistent", "nominal_assumption"]
    assert result.rows[0].status == result.rows[1].status
    assert result.rows[0].relative_error == result.rows[1].relative_error
    written = write_m1_systematic_mismatch(result, tmp_path / "control")
    assert validate_m1_systematic_mismatch(written.directory).row_count == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_systematic_mismatch(result, written.directory)
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    manifest["rows"][0]["status"] = "fit_failed"
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="identity is invalid"):
        validate_m1_systematic_mismatch(written.directory)
