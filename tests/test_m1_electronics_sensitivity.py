"""Fixed-grid detector-electronics ablations are one-factor and flux-checked."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_source_background_noise import _config
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_electronics_sensitivity import (
    _changed_electronics,
    _relative_signal_error,
    build_m1_electronics_sensitivity,
    validate_m1_electronics_sensitivity,
    write_m1_electronics_sensitivity,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    write_m1_joint_backend_audit,
)
from arspectwin.infer.m1_source_background_noise import (
    load_m1_source_background_noise_config,
    run_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.instrument import load_general_spectrometer_config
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


def test_one_factor_electronics_switches_and_flux_law(tmp_path: Path) -> None:
    source = _source(tmp_path)
    manifest = json.loads((source / "m1-source-continuum.manifest.json").read_text())
    instrument_path = next(
        item["path"] for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    model = load_general_spectrometer_config(instrument_path).model
    assert _changed_electronics(
        model, replace(model, read_noise_std_counts=model.read_noise_std_counts + 3.0)
    ) == "read_noise"
    assert _changed_electronics(
        model, replace(model, full_well_counts=model.full_well_counts / 2.0)
    ) == "full_well"
    assert _changed_electronics(
        model,
        replace(
            model,
            conversion_counts_m2_sr_per_joule=model.conversion_counts_m2_sr_per_joule / 2.0,
        ),
    ) == "conversion"
    with pytest.raises(ValueError, match="exactly one"):
        _changed_electronics(model, model)
    with pytest.raises(ValueError, match="exactly one"):
        _changed_electronics(
            model,
            replace(model, read_noise_std_counts=9.0, full_well_counts=model.full_well_counts / 2),
        )
    assert _relative_signal_error(np.array([50.0, 100.0]), np.array([100.0, 200.0]), 0.5) == 0.0
    with pytest.raises(ValueError, match="signal ratio"):
        _relative_signal_error(np.array([40.0, 100.0]), np.array([100.0, 200.0]), 0.5)


def test_electronics_summary_rejects_no_change(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path, "off", 1)
    result = run_m1_source_background_noise(
        source, config, source_amplitude_reference_directory=source
    )
    first = write_m1_source_background_noise(result, tmp_path / "first")
    second = write_m1_source_background_noise(result, tmp_path / "second")
    with pytest.raises(ValueError, match="exactly one"):
        build_m1_electronics_sensitivity(first.directory, [second.directory])


def test_electronics_summary_recomputes_independent_read_noise_run(tmp_path: Path) -> None:
    reference_source = _source(tmp_path)
    source_manifest = json.loads(
        (reference_source / "m1-source-continuum.manifest.json").read_text(encoding="utf-8")
    )
    inputs = {item["label"]: Path(item["path"]) for item in source_manifest["input_files"]}
    config_path = _config(tmp_path, "shot_read", 1)
    baseline = write_m1_source_background_noise(
        run_m1_source_background_noise(
            reference_source,
            config_path,
            source_amplitude_reference_directory=reference_source,
        ),
        tmp_path / "baseline-noise",
    )
    instrument = yaml.safe_load(inputs["instrument_config"].read_text(encoding="utf-8"))
    instrument["model_id"] = "synthetic-read-noise-variant-test-only"
    instrument["read_noise_std_counts"] = 5.0
    instrument_path = tmp_path / "read-noise-instrument.yaml"
    instrument_path.write_text(yaml.safe_dump(instrument), encoding="utf-8")
    preview = build_m1_simulation_preview(
        inputs["preview_config"],
        inputs["atomic_snapshot"],
        inputs["line_selection"],
        instrument_path,
    )
    cpu_manifest = json.loads(inputs["cpu_manifest"].read_text(encoding="utf-8"))
    cpu_config_path = tmp_path / "read-noise-scenarios.yaml"
    cpu_config_path.write_text(yaml.safe_dump(cpu_manifest["config"]), encoding="utf-8")
    cpu = run_m1_scenario_sweep(
        preview,
        M1ScenarioSweepConfig.model_validate(cpu_manifest["config"]),
        config_file_sha256=file_sha256(cpu_config_path),
    )
    cpu_dir = write_m1_scenario_sweep(cpu, tmp_path / "read-noise-cpu").directory
    backend = audit_m1_joint_backend(cpu_dir)
    assert all(row.status == "within_tolerance" for row in backend.rows)
    backend_dir = write_m1_joint_backend_audit(backend, tmp_path / "read-noise-backend").directory
    background = run_m1_background_ablation(backend_dir, inputs["ablation_config"])
    background_dir = write_m1_background_ablation(
        background, tmp_path / "read-noise-background"
    ).directory
    source_dir = write_m1_source_continuum(
        build_m1_source_continuum(background_dir), tmp_path / "read-noise-source"
    ).directory
    variant = write_m1_source_background_noise(
        run_m1_source_background_noise(
            source_dir,
            config_path,
            source_amplitude_reference_directory=reference_source,
        ),
        tmp_path / "read-noise-noise",
    )
    summary = build_m1_electronics_sensitivity(baseline.directory, [variant.directory])
    assert [row.factor for row in summary.rows] == ["baseline", "read_noise"]
    assert summary.rows[1].max_relative_line_signal_ratio_error <= 1e-6
    written = write_m1_electronics_sensitivity(summary, tmp_path / "summary")
    assert validate_m1_electronics_sensitivity(written.directory).variant_count == 1
    cli = CliRunner().invoke(app, ["simulate", "validate-m1-electronics", str(written.directory)])
    assert cli.exit_code == 0, cli.output


def test_committed_boundary_points_are_one_factor_and_seeds_are_independent() -> None:
    root = Path(__file__).resolve().parents[1]
    instruments = root / "configs" / "instruments"
    baseline = load_general_spectrometer_config(
        instruments / "generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
    ).model
    cases = {
        "read_noise_10counts": ("read_noise", 10.0),
        "read_noise_20counts": ("read_noise", 20.0),
        "full_well_12000counts": ("full_well", 12000.0),
        "full_well_11000counts": ("full_well", 11000.0),
    }
    for stem, (factor, expected) in cases.items():
        variant = load_general_spectrometer_config(
            instruments / f"generic_silicon_oes_4096px_{stem}_v0.1.0.yaml"
        ).model
        assert _changed_electronics(baseline, variant) == factor
        observed = (
            variant.read_noise_std_counts if factor == "read_noise" else variant.full_well_counts
        )
        assert observed == expected
    configs = root / "configs" / "infer"
    first = load_m1_source_background_noise_config(
        configs / "ar_i_m1_source_background_noise_v0.1.0.yaml"
    )
    second = load_m1_source_background_noise_config(
        configs / "ar_i_m1_source_background_noise_seed_72417_v0.1.0.yaml"
    )
    assert first.seed != second.seed
    assert first.scenario_ids == second.scenario_ids
    assert first.replicates_per_scenario == second.replicates_per_scenario
    assert first.noise_mode == second.noise_mode
