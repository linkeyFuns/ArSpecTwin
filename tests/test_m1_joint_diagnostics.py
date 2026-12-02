"""Saved pairing and error arithmetic use explicit nonphysical software fixtures."""

import copy
import json

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_joint_diagnostics as joint


def _fixture():
    rows = [
        dict(
            global_sample_index=i,
            source_physical_group=f"software-group-{i}",
            frozen_split="validation",
            profile_id="software-profile",
            exposure_s=1.0,
            local_eligible_for_model=i < 3,
            local_eligibility_reason="eligible" if i < 3 else "off",
        )
        for i in range(4)
    ]
    truth = np.arange(24, dtype=float).reshape(4, 6) + 1
    arrays = dict(
        targets_SI=truth,
        eligible_for_model=np.array([True, True, True, False]),
        predictions_SI=np.stack([truth + 0.5, truth + 1.0]),
        train_mean_predictions_SI=truth + 2,
        arm_id=np.array(["software-arm-a", "software-arm-b"]),
    )
    fits, pars = [], []
    for i in range(2):
        for arm in ("joint_shapes", "fixed_shapes"):
            slot = f"software-slot-{i}-{arm}"
            fits.append(
                dict(
                    slot_id=slot,
                    source_physical_group=rows[i]["source_physical_group"],
                    source_split="validation",
                    profile_id="software-profile",
                    arm=arm,
                    exposure_s=1.0,
                    fit_status="boundary_limited" if i else "converged",
                    observation_id=f"software-observation-{i}",
                    weighted_residual_rms=1.0,
                    active_bounds=[],
                    numerical_rank=6 if arm == "joint_shapes" else 4,
                )
            )
            for t, (name, unit) in enumerate(
                zip(joint.TARGET_NAMES, joint.TARGET_UNITS, strict=True)
            ):
                pars.append(
                    dict(
                        slot_id=slot,
                        parameter_index=t,
                        parameter_name=name,
                        unit_SI=unit,
                        estimated_value_SI=truth[i, t] + 0.25,
                        is_free=t < (6 if arm == "joint_shapes" else 4),
                        active_bound=None,
                        lower_bound_SI=0,
                        upper_bound_SI=100,
                    )
                )
    return joint.JointInputs(
        rows,
        arrays,
        fits,
        pars,
        {r["slot_id"]: f"software-fingerprint-{i // 2}" for i, r in enumerate(fits)},
        {i: f"software-fingerprint-{i}" for i in range(4)},
        np.ones(6),
    )


def test_exact_identity_not_just_group_profile_and_exposure():
    data = _fixture()
    data.physical_fingerprints[data.fits[0]["slot_id"]] = "different-saved-counts"
    result = joint.build_diagnostics(data)
    assert result["matches"][0]["match_status"] == "native_identity_mismatch"
    assert result["matches"][1]["match_status"] == "matched_exact"
    assert len(result["pairs"]) == 4 * 2 * 6
    assert result["pairs"][0]["truth_SI"] is None


@pytest.mark.parametrize(
    "field",
    [
        "observed_counts",
        "sigma_counts",
        "usable_mask",
        "exposure_s",
        "pixel_centers_m",
        "pixel_edges_m",
    ],
)
def test_fingerprint_changes_on_any_native_identity_field(field):
    obs = dict(
        pixel_centers_m=np.array([1.0, 2.0]),
        pixel_edges_m=np.array([0.5, 1.5, 2.5]),
        observed_counts=np.array([3.0, 4.0]),
        sigma_counts=np.array([1.0, 1.0]),
        usable_mask=np.array([True, True]),
        exposure_s=np.array(1.0),
    )
    modified = copy.deepcopy(obs)
    if field == "usable_mask":
        modified[field][0] = False
    elif field == "exposure_s":
        modified[field] = np.array(2.0)
    else:
        modified[field].flat[0] += 0.25
    assert joint.fingerprint(obs, "air", "software-instrument") != joint.fingerprint(
        modified, "air", "software-instrument"
    )
    assert joint.fingerprint(obs, "air", "software-instrument") != joint.fingerprint(
        obs, "vacuum", "software-instrument"
    )
    assert joint.fingerprint(obs, "air", "software-instrument") != joint.fingerprint(
        obs, "air", "another-software-instrument"
    )


def test_ambiguous_eligible_identity_is_retained_without_arbitrary_pairing():
    data = _fixture()
    data.learning_rows[2].update(source_physical_group="software-group-0")
    data.learner_fingerprints[2] = "software-fingerprint-0"
    result = joint.build_diagnostics(data)
    assert result["matches"][0]["match_status"] == "ambiguous_eligible_identity"
    assert result["matches"][0]["exact_candidate_indexes"] == [0, 2]
    assert len(result["coverage"]) == 4


def test_fixed_assumptions_are_not_free_six_parameter_recovery():
    result = joint.build_diagnostics(_fixture())
    fixed = [r for r in result["pairs"] if r["physical_arm"] == "fixed_shapes"]
    assert sum(r["parameter_role"] == "fixed_assumption_diagnostic_only" for r in fixed) == 8
    score = result["metrics"]["physics__fixed_shapes"]
    assert score["six_target_score"] is None and score[
        "headline_four_target_score"
    ] == pytest.approx(0.25)
    assert result["metrics"]["learning__software-arm-a"][
        "headline_four_target_score"
    ] == pytest.approx(0.5)
    assert result["summary"]["matched_observation_count"] == 2
    assert result["summary"]["complete_common_group_count"] == 2


def test_failed_fit_predictions_and_unmatched_slots_are_not_deleted():
    data = _fixture()
    for row in data.parameters[:6]:
        row["estimated_value_SI"] = None
    data.fits[0]["fit_status"] = "optimizer_failed"
    data.learning_arrays["predictions_SI"][0, 1, 0] = np.nan
    result = joint.build_diagnostics(data)
    assert len(result["pairs"]) == 48 and len(result["matches"]) == 4
    assert result["summary"]["complete_common_observation_count"] == 0
    assert result["pairs"][0]["comparison_status"] == "physical_estimate_unavailable"
    assert any(r["comparison_status"] == "learning_prediction_unavailable" for r in result["pairs"])
    assert result["coverage"][2]["coverage_status"] == "eligible_not_in_physical_inventory"
    assert result["coverage"][3]["coverage_status"] == "learning_ineligible"


@pytest.mark.parametrize(
    "field,value", [("unit_SI", "wrong-unit"), ("parameter_name", "wrong-target")]
)
def test_parameter_semantics_mismatch_is_rejected(field, value):
    data = _fixture()
    data.parameters[0][field] = value
    with pytest.raises(ValueError, match="parameter"):
        joint.build_diagnostics(data)


def test_saved_export_no_compute_and_corruption_rejected(tmp_path, monkeypatch):
    source = tmp_path / "saved-input.txt"
    source.write_text("explicit software fixture", encoding="utf-8")
    plan = dict(
        method=joint.METHOD,
        source_bindings=[
            dict(path=str(source), role="software_fixture", sha256=file_sha256(source))
        ],
        protected_directories=[str(source.parent / "protected")],
    )
    data = _fixture()
    monkeypatch.setattr(joint, "prepare_joint_diagnostics", lambda *a: (plan, data))
    root = joint.export_joint_diagnostics("software-config", tmp_path / "result")
    joint.verify_joint_diagnostics(root)
    with pytest.raises(FileExistsError):
        joint.export_joint_diagnostics("software-config", root)
    (root / "paired-parameters.csv").write_bytes(b"software corruption")
    with pytest.raises(ValueError, match="hash|inventory"):
        joint.verify_joint_diagnostics(root)


def test_partial_failure_retains_explicit_state(tmp_path, monkeypatch):
    data = _fixture()
    plan = dict(method=joint.METHOD, source_bindings=[], protected_directories=[])
    monkeypatch.setattr(joint, "prepare_joint_diagnostics", lambda *a: (plan, data))
    monkeypatch.setattr(
        joint.report, "plot", lambda *a: (_ for _ in ()).throw(OSError("disk fixture"))
    )
    root = tmp_path / "failed"
    with pytest.raises(OSError, match="disk fixture"):
        joint.export_joint_diagnostics("software-config", root)
    assert json.loads((root / joint.STATE).read_bytes())["status"] == "failed"
    assert (root / "paired-parameters.csv").exists()


def test_source_drift_and_output_overlap_block_before_writing(tmp_path, monkeypatch):
    source = tmp_path / "source.txt"
    source.write_text("software fixture", encoding="utf-8")
    plan = dict(
        method=joint.METHOD,
        source_bindings=[
            dict(path=str(source), role="software_fixture", sha256=file_sha256(source))
        ],
        protected_directories=[str(tmp_path / "protected")],
    )
    monkeypatch.setattr(joint, "prepare_joint_diagnostics", lambda *a: (plan, _fixture()))
    with pytest.raises(ValueError, match="overlap"):
        joint.export_joint_diagnostics("software-config", tmp_path / "protected" / "unsafe")
    source.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        joint.export_joint_diagnostics("software-config", tmp_path / "unsafe")
    assert not (tmp_path / "unsafe").exists()
