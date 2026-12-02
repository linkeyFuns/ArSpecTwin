"""Joint-design contracts; algebraic evaluators are not atomic/experimental data."""

import json

import numpy as np
import pytest
from scipy.constants import Boltzmann, elementary_charge
from test_m1_operating_sweep import _model
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate.m1_joint_design import (
    M1JointDesignConfig,
    make_joint_operating_config,
    sample_m1_joint_design,
    validate_m1_joint_design,
)
from arspectwin.simulate.m1_operating_sweep import (
    M1OperatingScenario,
    run_m1_operating_sweep,
    write_m1_operating_sweep,
)


def _config(**updates):
    payload = dict(
        schema_version="1.0.0",
        design_id="software-joint-fixture",
        source_demo_directory="fixture",
        source_case_id="control",
        sample_count=8,
        design_method="sobol",
        design_seed=17,
        noise_seed=29,
        partition_seed=31,
        train_count=4,
        validation_count=2,
        test_count=2,
        noisy_replicates=2,
        grid_relative_tolerance=1e-3,
        plot_wavelength_bounds_m=[550e-9, 560e-9],
        focus_wavelength_bounds_m=[552e-9, 558e-9],
        parameter_ranges=[
            dict(name=name, lower=lo, upper=hi, scale=scale)
            for name, lo, hi, scale in [
                ("excitation_temperature_K", 12000.0, 24000.0, "linear"),
                ("total_upper_column_density_m2", 1e9, 2e10, "log"),
                ("intrinsic_gaussian_sigma_m", 1e-11, 4e-11, "log"),
                ("source_background_amplitude_W_m2_sr_m", 2e4, 4e4, "log"),
                ("response_tilt_fraction", -0.15, 0.15, "linear"),
                ("background_slope_fraction", -0.25, 0.35, "linear"),
                ("exposure_s", 0.06, 0.16, "log"),
            ]
        ],
    )
    payload.update(updates)
    return M1JointDesignConfig.model_validate(payload)


def test_design_is_reproducible_in_si_and_all_columns_vary():
    config = _config()
    design = sample_m1_joint_design(config)
    assert design.values.shape == (8, 7)
    np.testing.assert_array_equal(design.values, sample_m1_joint_design(config).values)
    assert np.all(np.ptp(design.values, axis=0) > 0)
    for i, bounds in enumerate(config.parameter_ranges):
        assert np.all((design.values[:, i] >= bounds.lower) & (design.values[:, i] <= bounds.upper))
    assert not np.array_equal(design.values, sample_m1_joint_design(_config(design_seed=18)).values)


@pytest.mark.parametrize(
    "change",
    [
        dict(sample_count=7, train_count=3),
        dict(test_count=1),
        dict(noisy_replicates=0),
    ],
)
def test_invalid_design_and_partition_are_rejected(change):
    with pytest.raises(ValueError):
        _config(**change)


def test_range_order_shape_limits_and_overflow_are_rejected():
    p = _config().model_dump(mode="json")
    p["parameter_ranges"][0], p["parameter_ranges"][1] = (
        p["parameter_ranges"][1],
        p["parameter_ranges"][0],
    )
    with pytest.raises(ValueError, match="order"):
        M1JointDesignConfig.model_validate(p)
    p = _config().model_dump(mode="json")
    p["parameter_ranges"][4]["upper"] = 1.0
    with pytest.raises(ValueError, match="fraction"):
        M1JointDesignConfig.model_validate(p)
    p = _config().model_dump(mode="json")
    p["parameter_ranges"][0]["upper"] = float("inf")
    with pytest.raises(ValueError):
        M1JointDesignConfig.model_validate(p)


def _built():
    config = _config()
    design = sample_m1_joint_design(config)
    base = [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2]
    operating, metadata = make_joint_operating_config(config, design, base, 0.1)

    def evaluate(physical, model):
        if physical[4] < 0:
            raise ValueError("deliberate algebraic fixture failure")
        return np.full(8, 20.0), np.full(8, 20.0)

    built = run_m1_operating_sweep(operating, base, _model(), evaluate)
    built.payload["joint_design"] = metadata
    return config, design, built


def test_joint_truth_shapes_exposure_and_group_partitions_are_bound():
    config, design, built = _built()
    assert len(built.payload["case_records"]) == 9
    assert built.arrays["sampled_counts"].shape == (27, 8)
    for i, row in enumerate(built.payload["case_records"][1:]):
        np.testing.assert_allclose(
            row["truth_physical"][0], design.values[i, 0] * Boltzmann / elementary_charge
        )
        np.testing.assert_allclose(row["truth_physical"][1:], design.values[i, 1:6], rtol=1e-15)
        assert row["exposure_s"] == pytest.approx(design.values[i, 6])
    splits = built.payload["joint_design"]["case_splits"]
    assert splits["reference"] == "train"
    assert list(splits.values()).count("train") == config.train_count + 1
    assert list(splits.values()).count("validation") == config.validation_count
    assert list(splits.values()).count("test") == config.test_count
    failed = [r for r in built.payload["case_records"] if r["status"] == "model_failed"]
    assert failed and all(r["case_id"] in splits for r in failed)
    assert built.payload["new_optimizer_attempt_count"] == 0


def test_reference_cannot_override_shapes_and_nonfinite_shapes_fail():
    config, design, _ = _built()
    operating, _ = make_joint_operating_config(
        config, design, [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2], 0.1
    )
    p = operating.model_dump(mode="json")
    p["scenarios"][0]["response_tilt_fraction"] = 0.0
    with pytest.raises(ValueError, match="reference"):
        type(operating).model_validate(p)
    with pytest.raises(ValueError):
        M1OperatingScenario(scenario_id="bad", group="joint", response_tilt_fraction=float("nan"))


def test_joint_bundle_and_cli_validate_without_new_physics(tmp_path):
    _, _, built = _built()
    root = write_m1_operating_sweep(built, tmp_path / "joint")
    validate_m1_joint_design(root)
    result = CliRunner().invoke(app, ["simulate", "validate-m1-joint-design", str(root)])
    assert result.exit_code == 0, result.output
    assert (root / "index.zh.html").exists() and (root / "index.en.html").exists()
    path = root / "m1-operating-sweep.manifest.json"
    p = json.loads(path.read_text(encoding="utf-8"))
    p["joint_design"]["case_splits"]["joint-0000"] = "test"
    path.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="design"):
        validate_m1_joint_design(root)


def test_lhs_supports_non_power_of_two_and_existing_directory_is_rejected(tmp_path):
    config = _config(design_method="lhs", sample_count=7, train_count=3)
    assert sample_m1_joint_design(config).values.shape == (7, 7)
    _, _, built = _built()
    with pytest.raises(ValueError, match="exists"):
        write_m1_operating_sweep(built, tmp_path)


def test_joint_builder_rejects_design_that_does_not_match_its_config():
    config = _config()
    changed = sample_m1_joint_design(_config(design_seed=99))
    with pytest.raises(ValueError, match="design"):
        make_joint_operating_config(config, changed, [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2], 0.1)


def test_generation_cli_checks_existing_output_before_reading_or_running(tmp_path):
    result = CliRunner().invoke(
        app,
        ["simulate", "generate-m1-joint-design", str(tmp_path), str(tmp_path / "missing.yaml")],
    )
    assert result.exit_code == 1
    assert "output directory already exists" in result.output
    assert not list(tmp_path.iterdir())
