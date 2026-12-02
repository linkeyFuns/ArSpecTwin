"""Expansion evidence tests use algebraic fixtures, not atomic or experimental data."""

import json
from copy import deepcopy

import numpy as np
import pytest
import yaml
from test_m1_shared_design import _backend, _fixture

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as bands
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_shared_design as shared
from workflows.audit_shared_expansion import admit
from workflows.report_shared_expansion import _references, normalized_coverage, report


def test_coverage_uses_declared_linear_and_log_coordinates_not_minmax_scaling():
    plan = dict(
        case_design=[dict(case_id="reference", split="train", targets_SI=[2.0, 10.0])],
        profiles=[dict(cases=[dict(exposure_s=0.1)])],
        joint_design=dict(
            parameter_order=["linear", "log", "exposure_s"],
            parameter_units=["1", "1", "s"],
            config=dict(
                parameter_ranges=[
                    dict(name="linear", lower=0.0, upper=4.0, scale="linear"),
                    dict(name="log", lower=1.0, upper=100.0, scale="log"),
                    dict(name="exposure_s", lower=0.01, upper=1.0, scale="log"),
                ]
            ),
        ),
    )
    result, ranges = normalized_coverage(plan)
    np.testing.assert_allclose(result, [[0.5, 0.5, 0.5]], rtol=1e-14)
    assert ranges[1]["observed_min_SI"] == ranges[1]["observed_max_SI"] == 10.0
    assert ranges[1]["declared_upper_SI"] == 100.0


def _saved_reference():
    return dict(
        sample_records=[
            dict(
                profile_id="software-profile",
                source_physical_group="software-group",
                noise_mode="off",
                status="sampled",
                sample_index=0,
                domain_row_index=0,
                exposure_s=0.1,
            )
        ]
    ), {
        "software-profile": dict(
            pixel_edges_m=np.array([1.0, 2.0]),
            targets_SI=np.array([[3.0]]),
            cpu_expected_counts=np.array([[4.0]]),
            spectra_counts=np.array([[4.0]]),
        )
    }


@pytest.mark.parametrize("change", ["expected_counts", "truth", "exposure", "group"])
def test_reference_drift_and_case_alias_without_group_match_are_rejected(change):
    old, old_arrays = _saved_reference()
    new, new_arrays = deepcopy(old), deepcopy(old_arrays)
    if change == "expected_counts":
        new_arrays["software-profile"]["cpu_expected_counts"][0, 0] += 1.0
    elif change == "truth":
        new_arrays["software-profile"]["targets_SI"][0, 0] += 1.0
    elif change == "exposure":
        new["sample_records"][0]["exposure_s"] = 0.2
    else:
        new["sample_records"][0]["source_physical_group"] = "different-group"
    with pytest.raises(ValueError, match="reference"):
        _references(old, new, old_arrays, new_arrays, "software-group", ["software-profile"])


def _completed(tmp_path, monkeypatch, *, failed=False):
    source = _fixture(tmp_path, monkeypatch)
    template = yaml.safe_load(source.read_bytes())
    joint = json.loads((tmp_path / "joint.json").read_text("utf-8"))
    _backend(monkeypatch)
    paths = []
    for name, count, seed in (("old", 4, 17), ("new", 8, 18)):
        local = deepcopy(joint)
        local.update(
            sample_count=count,
            design_seed=seed,
            noise_seed=seed + 100,
            partition_seed=seed + 200,
            train_count=count // 2,
            validation_count=count // 4,
            test_count=count // 4,
        )
        design = tmp_path / f"{name}-joint.json"
        design.write_text(json.dumps(local), encoding="utf-8")
        config = tmp_path / f"{name}-shared.yaml"
        config.write_text(
            yaml.safe_dump(dict(template, plan_id=name, joint_design_config=design.name)),
            encoding="utf-8",
        )
        paths.append(shared.prepare_shared_design(config, tmp_path / name))
        if name == "old":
            shared.run_shared_design(paths[-1])
    admission = tmp_path / "admission"
    admit(*paths, admission)
    if failed:
        _backend(monkeypatch, failed_profile="resolution-2048")
    shared.run_shared_design(paths[1])
    config = tmp_path / "bands.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                export_id="software-expansion",
                source_plan_directory=str(paths[1]),
                wavelength_medium="air",
                band_edges_m=[650e-9, 750e-9, 850e-9, 950e-9],
                projection_mode="fractional_overlap",
                write_whole_pixel_ablation=True,
                pixel_covariance_policy="independent_native_pixels_conditional_on_stored_sigma",
            )
        ),
        encoding="utf-8",
    )
    features = bands.export_common_bands(config, tmp_path / "features")
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("report ran CPU"))
    return *paths, features, admission


@pytest.mark.parametrize("failed", [False, True])
def test_report_retains_failures_and_all_slots_without_generation(tmp_path, monkeypatch, failed):
    old, new, features, admission = _completed(tmp_path, monkeypatch, failed=failed)
    before = {p: file_sha256(p / shared.STATE) for p in (old, new)}
    result = report(old, new, features, admission, tmp_path / "figures")
    assert result["comparison"]["combined_physical_group_count"] == 13
    assert result["cumulative_inventory"]["raw_slot_count"] == 56
    assert result["feature_summary"]["sample_count"] == 36
    assert result["feature_summary"]["eligible_row_count"] == (9 if failed else 18)
    assert len(result["output_hashes"]) == 4
    assert result["preview_case_ids"] == ["reference", "joint-0000", "joint-0004"]
    assert result["new_cpu_propagation_count"] == result["new_noise_draw_count"] == 0
    assert len(result["failed_case_records"]) == (9 if failed else 0)
    assert result["reference_comparisons"][0]["comparison_status"] == "exact_match"
    assert result["reference_comparisons"][1]["comparison_status"] == (
        "upstream_failed" if failed else "exact_match"
    )
    assert {p: file_sha256(p / shared.STATE) for p in (old, new)} == before
    for row in result["band_summaries"]:
        error = row["conservation_max_relative_error"]
        if failed and row["profile_id"] == "resolution-2048":
            assert error is None and row["complete_slot_count"] == 0
        else:
            assert error < 1e-12
    with pytest.raises(FileExistsError):
        report(old, new, features, admission, tmp_path / "figures")
    with pytest.raises(ValueError, match="overlap"):
        report(old, new, features, admission, new / "unsafe")


def test_tampered_pre_cpu_admission_is_rejected_before_plotting(tmp_path, monkeypatch):
    old, new, features, admission = _completed(tmp_path, monkeypatch)
    checkpoint = admission / "prepared-state-checkpoint.json"
    checkpoint.write_bytes(checkpoint.read_bytes() + b"\n ")
    with pytest.raises(ValueError, match="checkpoint"):
        report(old, new, features, admission, tmp_path / "figures")
    assert not (tmp_path / "figures").exists()
