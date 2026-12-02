"""Response-only penalty tests; algebraic fixtures are not physical data."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer import m1_response_prior as study
from arspectwin.infer.m1_joint_response_background import (
    decode_joint_parameters,
    encode_joint_parameters,
    fit_joint_shape_observation,
)
from arspectwin.infer.response_prior import ResponseTiltGaussianPrior


def test_response_only_prior_has_analytic_weighted_solution_and_split_objective() -> None:
    truth = np.array([1.5, 10.0, 2.0, 3.0, -0.1, 0.4])
    lower = [1.0, 5.0, 1.0, 1.0, -0.3, -0.6]
    upper = [2.0, 20.0, 3.0, 5.0, 0.3, 0.6]
    starts = [truth]

    def forward(encoded: np.ndarray) -> np.ndarray:
        return np.r_[20 + decode_joint_parameters(encoded), 100.0]

    prior = ResponseTiltGaussianPrior(mean_fraction=0.1, standard_deviation_fraction=0.5)
    observed = np.r_[20 + truth, 100.0]
    fit = fit_joint_shape_observation(
        observed,
        np.ones(7),
        forward,
        lower,
        upper,
        starts,
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
        response_prior=prior,
    )
    estimate = np.array(fit["row"]["estimated_physical"])
    expected_r = (truth[4] + prior.mean_fraction / prior.standard_deviation_fraction**2) / (
        1 + 1 / prior.standard_deviation_fraction**2
    )
    assert estimate[4] == pytest.approx(expected_r, abs=1e-7)
    np.testing.assert_allclose(estimate[[0, 1, 2, 3, 5]], truth[[0, 1, 2, 3, 5]], atol=1e-7)
    row = fit["row"]
    assert row["data_chi_square"] == pytest.approx((estimate[4] - truth[4]) ** 2)
    assert row["prior_chi_square"] == pytest.approx(prior.chi_square(estimate[4]))
    assert row["objective_chi_square"] == pytest.approx(
        row["data_chi_square"] + row["prior_chi_square"]
    )
    assert fit["attempts"][0]["objective_chi_square"] == pytest.approx(row["objective_chi_square"])


@pytest.mark.parametrize(
    "mean,std", [(0.0, 0.0), (0.0, -1.0), (float("nan"), 0.1), (0.0, float("inf")), (1.0, 0.1)]
)
def test_invalid_response_prior_rejected(mean: float, std: float) -> None:
    with pytest.raises(ValueError):
        ResponseTiltGaussianPrior(mean_fraction=mean, standard_deviation_fraction=std)


def test_prior_fit_preserves_exceptions_and_negative_mean() -> None:
    truth = [1.5, 10.0, 2.0, 3.0, -0.1, 0.4]

    def forward(encoded: np.ndarray) -> np.ndarray:
        values = decode_joint_parameters(encoded)
        if values[0] < 1.3:
            raise ValueError("test-only initial rejection")
        return np.r_[20 + values, 100.0]

    fit = fit_joint_shape_observation(
        np.r_[20 + np.array(truth), 100.0],
        np.ones(7),
        forward,
        [1.0, 5.0, 1.0, 1.0, -0.3, -0.6],
        [2.0, 20.0, 3.0, 5.0, 0.3, 0.6],
        [[1.2, 8.0, 1.5, 2.0, 0.0, 0.0], truth],
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
        response_prior=ResponseTiltGaussianPrior(
            mean_fraction=-0.1, standard_deviation_fraction=0.02
        ),
    )
    assert [a["status"] for a in fit["attempts"]] == ["exception", "success"]
    assert fit["row"]["estimated_physical"][4] == pytest.approx(-0.1)
    assert fit["attempts"][0]["prior_chi_square"] is None


def test_config_priors_are_locked_and_simulation_only() -> None:
    config = study.load_m1_response_prior_config(
        "configs/simulate/ar_i_m1_response_prior_v0.1.0.yaml"
    )
    assert [x.mean_fraction for x in config.arms] == [0.0, 0.0]
    assert [x.standard_deviation_fraction for x in config.arms] == [0.1, 0.02]
    payload = config.model_dump()
    payload["prior_source_kind"] = "measured_calibration"
    with pytest.raises(ValueError):
        type(config).model_validate(payload)
    payload = config.model_dump()
    payload["arms"] = [payload["arms"][0], payload["arms"][0]]
    with pytest.raises(ValueError, match="unique"):
        type(config).model_validate(payload)


def test_software_artifact_roundtrip_penalty_replay_without_optimizer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Algebraic software contract only; no atomic/calibration/experimental values.
    config_path = tmp_path / "config.yaml"
    config_path.write_text("software_fixture: true\n", encoding="utf-8")
    source_root = tmp_path / "source"
    source_root.mkdir()
    (source_root / study.BACKGROUND_MANIFEST_NAME).write_text("fixture", encoding="utf-8")
    (source_root / study.BACKGROUND_ARRAYS_NAME).write_bytes(b"fixture")
    config = study.M1ResponsePriorConfig(
        schema_version="1.0.0",
        study_id="software-only-fixture",
        prior_source_kind="simulation_assumption",
        source_background_directory=source_root,
        arms=(
            study.SimulatedResponsePriorArm(
                arm_id="test-prior",
                mean_fraction=0.0,
                standard_deviation_fraction=0.1,
                assumption_notes="Software fixture, not physical data.",
            ),
        ),
    )
    truth = np.array([1.5, 10.0, 2.0, 3.0, -0.1, 0.4])
    lower, upper = [1.0, 5.0, 1.0, 1.0, -0.3, -0.6], [2.0, 20.0, 3.0, 5.0, 0.3, 0.6]

    def forward(encoded: np.ndarray) -> np.ndarray:
        values = decode_joint_parameters(encoded)
        if values[0] < 1.3:
            raise ValueError("software-fixture rejected start")
        return np.r_[20 + values, 100.0]

    expected = forward(encode_joint_parameters(truth))
    baseline = []
    for si, mode in enumerate(("off", "shot_read")):
        result = fit_joint_shape_observation(
            expected,
            np.ones(7),
            forward,
            lower,
            upper,
            [truth],
            arm="joint_shapes",
            fixed_shapes=(0.0, 0.2),
            full_well_counts=1e9,
        )
        estimate = np.asarray(result["row"]["estimated_physical"])
        baseline.append(
            dict(
                result["row"],
                sample_index=si,
                case_id="fixture",
                noise_mode=mode,
                relative_error_first_four=((estimate[:4] - truth[:4]) / truth[:4]).tolist(),
                absolute_shape_error_fraction=np.abs(estimate[4:] - truth[4:]).tolist(),
            )
        )
    ctx = dict(
        config=config,
        root=source_root,
        background=dict(extended_rows=baseline, backend_audits=[]),
        original=dict(
            lower_physical=lower,
            upper_physical=upper,
            initial_physical=[[1.2, 8.0, 1.5, 2.0, 0.0, 0.0], truth.tolist()],
            config=dict(fixed_shapes=[0.0, 0.2], relative_solution_tolerance=0.1),
            case_records=[dict(case_id="fixture", truth_physical=truth.tolist())],
            sample_records=[dict(case_index=0), dict(case_index=0)],
        ),
        saved=dict(
            pixel_centers_m=np.linspace(650e-9, 950e-9, 7),
            sampled_counts=np.stack([expected, expected]),
            sigma_counts=np.ones((2, 7)),
        ),
        geometry=dict(indices=np.arange(7), forward=forward, selected_mask=np.ones(7, dtype=bool)),
        source=SimpleNamespace(model=SimpleNamespace(full_well_counts=1e9)),
        baseline_predictions=np.stack([expected, expected]),
    )
    monkeypatch.setattr(study, "_load_saved_context", lambda _: ctx)
    built = study.build_m1_response_prior(config_path)
    assert len(built.payload["fit_rows"]) == 4
    assert len(built.payload["fit_attempts"]) == 4
    assert [x["status"] for x in built.payload["fit_attempts"]] == [
        "exception",
        "success",
        "exception",
        "success",
    ]
    assert np.array_equal(built.arrays["sampled_counts"], ctx["saved"]["sampled_counts"])
    written = study.write_m1_response_prior(built, tmp_path / "artifact")

    def forbidden_fit(*args: object, **kwargs: object) -> None:
        pytest.fail("validation must not invoke an optimizer")

    monkeypatch.setattr(study, "fit_joint_shape_observation", forbidden_fit)
    study.validate_m1_response_prior(written.directory)
    with pytest.raises(FileExistsError, match="overwrite"):
        study.write_m1_response_prior(built, written.directory)
    manifest_path = written.directory / study.MANIFEST_NAME
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload.pop("content_sha256")
    payload["fit_attempts"][1]["prior_chi_square"] += 0.1
    payload["content_sha256"] = "sha256:" + hashlib.sha256(study._canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="objective replay"):
        study.validate_m1_response_prior(written.directory)


@pytest.mark.parametrize("command", ["fit-m1-response-prior", "validate-m1-response-prior"])
def test_cli_reports_missing_prior_input(tmp_path: Path, command: str) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    root = tmp_path / "missing-output"
    arguments = ["simulate", command, str(root)]
    if command == "fit-m1-response-prior":
        arguments.append(str(tmp_path / "missing-config.yaml"))
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == 1
    assert "blocked" in result.output or "invalid" in result.output
    assert not root.exists()
