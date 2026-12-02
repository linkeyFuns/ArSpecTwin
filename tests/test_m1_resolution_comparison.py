"""A resolution screen requires both interior fits and accurate intrinsic width."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_m1_source_background_noise import _config
from test_m1_source_background_recovery import _source

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    write_m1_joint_backend_audit,
)
from arspectwin.infer.m1_resolution_comparison import (
    _pilot_status,
    build_m1_resolution_comparison,
    validate_m1_resolution_comparison,
    write_m1_resolution_comparison,
)
from arspectwin.infer.m1_source_background_noise import (
    run_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSweepConfig,
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)
from arspectwin.simulate.m1_source_continuum import (
    build_m1_source_continuum,
    write_m1_source_continuum,
)


def test_pilot_screen_requires_both_interior_and_width_accuracy() -> None:
    assert _pilot_status(34, 25, 36, 0, 0.9, 0.9) == "interior_only"
    assert _pilot_status(34, 33, 36, 0, 0.9, 0.9) == "pilot_pass"
    assert _pilot_status(20, 18, 36, 0, 0.9, 0.9) == "pilot_fail"
    assert _pilot_status(34, 33, 36, 1, 0.9, 0.9) == "saturated"


def test_resolution_summary_rejects_duplicate_instrument_width(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path, "off", 1)
    result = run_m1_source_background_noise(source, config)
    first = write_m1_source_background_noise(result, tmp_path / "first")
    second = write_m1_source_background_noise(result, tmp_path / "second")
    with pytest.raises(ValueError, match="duplicate ILSF"):
        build_m1_resolution_comparison([first.directory, second.directory])


def test_resolution_summary_accepts_independently_recomputed_cpu_source(
    tmp_path: Path,
) -> None:
    original_source = _source(tmp_path)
    source_manifest = json.loads(
        (original_source / "m1-source-continuum.manifest.json").read_text(encoding="utf-8")
    )
    inputs = {item["label"]: Path(item["path"]) for item in source_manifest["input_files"]}
    config_path = _config(tmp_path, "off", 1)
    original_noise = write_m1_source_background_noise(
        run_m1_source_background_noise(original_source, config_path),
        tmp_path / "original-noise",
    )
    instrument = yaml.safe_load(inputs["instrument_config"].read_text(encoding="utf-8"))
    instrument["model_id"] = "synthetic-narrow-ilsf-test-only"
    instrument["ilsf_fwhm_nm"] = [0.25, 0.25]
    narrow_instrument = tmp_path / "narrow-instrument.yaml"
    narrow_instrument.write_text(yaml.safe_dump(instrument), encoding="utf-8")
    preview = build_m1_simulation_preview(
        inputs["preview_config"],
        inputs["atomic_snapshot"],
        inputs["line_selection"],
        narrow_instrument,
    )
    original_cpu = json.loads(inputs["cpu_manifest"].read_text(encoding="utf-8"))
    cpu_config = M1ScenarioSweepConfig.model_validate(original_cpu["config"])
    cpu_config_path = tmp_path / "narrow-scenarios.yaml"
    cpu_config_path.write_text(yaml.safe_dump(original_cpu["config"]), encoding="utf-8")
    cpu = run_m1_scenario_sweep(
        preview, cpu_config, config_file_sha256=file_sha256(cpu_config_path)
    )
    cpu_dir = write_m1_scenario_sweep(cpu, tmp_path / "narrow-cpu").directory
    backend = audit_m1_joint_backend(cpu_dir)
    assert all(row.status == "within_tolerance" for row in backend.rows)
    backend_dir = write_m1_joint_backend_audit(backend, tmp_path / "narrow-backend").directory
    background = run_m1_background_ablation(backend_dir, inputs["ablation_config"])
    background_dir = write_m1_background_ablation(
        background, tmp_path / "narrow-background"
    ).directory
    narrow_source = build_m1_source_continuum(background_dir)
    narrow_source_dir = write_m1_source_continuum(
        narrow_source, tmp_path / "narrow-source"
    ).directory
    narrow_noise = write_m1_source_background_noise(
        run_m1_source_background_noise(narrow_source_dir, config_path),
        tmp_path / "narrow-noise",
    )
    summary = build_m1_resolution_comparison(
        [
            original_noise.directory,
            narrow_noise.directory,
        ]
    )
    assert [row.ilsf_fwhm_nm for row in summary.rows] == [0.25, 0.5]
    written = write_m1_resolution_comparison(summary, tmp_path / "summary")
    assert validate_m1_resolution_comparison(written.directory).resolution_count == 2
