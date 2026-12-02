"""Locked simulated response-prior ablations on saved M1 background-window spectra."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_background_pixels import (
    ARRAYS_NAME as BACKGROUND_ARRAYS_NAME,
)
from arspectwin.infer.m1_background_pixels import (
    MANIFEST_NAME as BACKGROUND_MANIFEST_NAME,
)
from arspectwin.infer.m1_background_pixels import (
    _load_inputs as _load_background_inputs,
)
from arspectwin.infer.m1_background_pixels import (
    summarize_background_pixel_pairs,
    validate_m1_background_pixels,
)
from arspectwin.infer.m1_joint_response_background import (
    _canonical,
    decode_joint_parameters,
    encode_joint_parameters,
    fit_joint_shape_observation,
)
from arspectwin.infer.response_prior import ResponseTiltGaussianPrior
from arspectwin.schemas import StrictModel

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MANIFEST_NAME = "m1-response-prior.manifest.json"
ARRAYS_NAME = "m1-response-prior.npz"
ZH_NAME = "m1-response-prior.zh.md"
EN_NAME = "m1-response-prior.en.md"
FIGURE_NAME = "m1-response-prior.png"
METHOD = "same_saved_background_pixel_spectra_response_only_gaussian_penalty_ablation"


class SimulatedResponsePriorArm(StrictModel):
    arm_id: str = Field(min_length=1)
    mean_fraction: float
    standard_deviation_fraction: float = Field(gt=0.0)
    assumption_notes: str = Field(min_length=1)

    def prior(self) -> ResponseTiltGaussianPrior:
        return ResponseTiltGaussianPrior(self.mean_fraction, self.standard_deviation_fraction)

    @model_validator(mode="after")
    def valid_prior(self) -> SimulatedResponsePriorArm:
        self.prior()
        return self


class M1ResponsePriorConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(min_length=1)
    prior_source_kind: Literal["simulation_assumption"]
    source_background_directory: Path
    arms: tuple[SimulatedResponsePriorArm, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def unique_arms(self) -> M1ResponsePriorConfig:
        names = [arm.arm_id for arm in self.arms]
        if len(set(names)) != len(names) or "no_prior" in names:
            raise ValueError("response prior arm IDs must be unique and not no_prior")
        return self


def load_m1_response_prior_config(path: str | Path) -> M1ResponsePriorConfig:
    return M1ResponsePriorConfig.model_validate(
        yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    )


@dataclass(frozen=True)
class BuiltM1ResponsePrior:
    payload: dict[str, Any]
    arrays: dict[str, Any]


@dataclass(frozen=True)
class WrittenM1ResponsePrior:
    directory: Path
    chinese_path: Path
    english_path: Path
    figure_path: Path


def _load_saved_context(config_file: Path) -> dict[str, Any]:
    config = load_m1_response_prior_config(config_file)
    root = (config_file.parent / config.source_background_directory).resolve()
    validate_m1_background_pixels(root)
    background = json.loads((root / BACKGROUND_MANIFEST_NAME).read_text(encoding="utf-8"))
    source, original, saved, geometry = _load_background_inputs(Path(background["config_path"]))
    with np.load(root / BACKGROUND_ARRAYS_NAME, allow_pickle=False) as arrays:
        baseline_predictions = arrays["fitted_selected_counts"].copy()
    return dict(
        config=config,
        root=root,
        background=background,
        source=source,
        original=original,
        saved=saved,
        geometry=geometry,
        baseline_predictions=baseline_predictions,
    )


def _baseline_row(prior: dict[str, Any]) -> dict[str, Any]:
    return dict(
        prior,
        prior_arm="no_prior",
        prior_chi_square=(None if prior["estimated_physical"] is None else 0.0),
        objective_chi_square=prior["data_chi_square"],
        objective_kind="data_chi_square",
        prior_mean_fraction=None,
        prior_standard_deviation_fraction=None,
        fit_origin="reused_background_window_fit",
    )


def build_m1_response_prior(config_path: str | Path) -> BuiltM1ResponsePrior:
    """Optimize only prior-enabled arms; never set prior means from truth or estimates."""
    config_file = Path(config_path).resolve()
    ctx = _load_saved_context(config_file)
    config, original, saved, geometry = (
        ctx[k] for k in ("config", "original", "saved", "geometry")
    )
    baseline = ctx["background"]["extended_rows"]
    indices, forward = geometry["indices"], geometry["forward"]
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    predictions = np.full((len(baseline), 1 + len(config.arms), indices.size), np.nan)
    predictions[:, 0] = ctx["baseline_predictions"]
    for si, prior_row in enumerate(baseline):
        rows.append(_baseline_row(prior_row))
        for ai, arm in enumerate(config.arms, start=1):
            result = fit_joint_shape_observation(
                saved["sampled_counts"][si, indices],
                saved["sigma_counts"][si, indices],
                forward,
                original["lower_physical"],
                original["upper_physical"],
                original["initial_physical"],
                arm="joint_shapes",
                fixed_shapes=tuple(original["config"]["fixed_shapes"]),
                full_well_counts=ctx["source"].model.full_well_counts,
                relative_solution_tolerance=original["config"]["relative_solution_tolerance"],
                response_prior=arm.prior(),
            )
            row = result["row"]
            row.update(
                sample_index=si,
                case_id=prior_row["case_id"],
                noise_mode=prior_row["noise_mode"],
                prior_arm=arm.arm_id,
                prior_mean_fraction=arm.mean_fraction,
                prior_standard_deviation_fraction=arm.standard_deviation_fraction,
                fit_origin="new_simulated_response_prior_fit",
                relative_error_first_four=None,
                absolute_shape_error_fraction=None,
            )
            estimate = row["estimated_physical"]
            if estimate is not None:
                predictions[si, ai] = forward(encode_joint_parameters(estimate))
                truth = np.asarray(
                    original["case_records"][original["sample_records"][si]["case_index"]][
                        "truth_physical"
                    ]
                )
                row["relative_error_first_four"] = (
                    (np.asarray(estimate[:4]) - truth[:4]) / truth[:4]
                ).tolist()
                row["absolute_shape_error_fraction"] = np.abs(
                    np.asarray(estimate[4:]) - truth[4:]
                ).tolist()
            rows.append(row)
            attempts.extend(
                dict(x, sample_index=si, prior_arm=arm.arm_id) for x in result["attempts"]
            )
    comparisons = {
        arm.arm_id: summarize_background_pixel_pairs(
            baseline, [x for x in rows if x["prior_arm"] == arm.arm_id]
        )
        for arm in config.arms
    }
    by_case = {
        case["case_id"]: {
            arm.arm_id: summarize_background_pixel_pairs(
                [x for x in baseline if x["case_id"] == case["case_id"]],
                [
                    x
                    for x in rows
                    if x["case_id"] == case["case_id"] and x["prior_arm"] == arm.arm_id
                ],
            )
            for arm in config.arms
        }
        for case in original["case_records"]
    }
    root = ctx["root"]
    inputs = [
        dict(
            label="background_manifest",
            path=str(root / BACKGROUND_MANIFEST_NAME),
            sha256=file_sha256(root / BACKGROUND_MANIFEST_NAME),
        ),
        dict(
            label="background_arrays",
            path=str(root / BACKGROUND_ARRAYS_NAME),
            sha256=file_sha256(root / BACKGROUND_ARRAYS_NAME),
        ),
    ]
    payload = dict(
        schema_version="1.0.0",
        validation_status="simulation_assumptions_only",
        method=METHOD,
        config_path=str(config_file),
        config_sha256=file_sha256(config_file),
        config=config.model_dump(mode="json"),
        input_records=inputs,
        prior_source_kind="simulation_assumption",
        prior_means_selected_from_truth=False,
        arm_order=["no_prior", *(arm.arm_id for arm in config.arms)],
        fit_pixel_count=indices.size,
        fit_rows=rows,
        fit_attempts=attempts,
        summary_by_arm=comparisons,
        summary_by_case=by_case,
        backend_audits=ctx["background"]["backend_audits"],
        objective_definition="data_chi_square + ((response_tilt_fraction-mean)/sigma)^2",
    )
    arrays = dict(
        pixel_centers_m=saved["pixel_centers_m"],
        selected_mask=geometry["selected_mask"],
        sampled_counts=saved["sampled_counts"],
        sigma_counts=saved["sigma_counts"],
        fitted_selected_counts=predictions,
    )
    return BuiltM1ResponsePrior(payload, arrays)


def _markdown(payload: dict[str, Any], *, chinese: bool) -> str:
    lines = [
        "# 模拟响应先验：六参数拟合消融"
        if chinese
        else "# Simulated response priors: six-parameter ablation",
        "",
        "先验只约束响应倾斜 r，其他五个参数不加先验；无先验臂直接复用已保存拟合。"
        "各先验的中心和宽度来自固定配置，不从真值或拟合值生成，不是标定观测。"
        if chinese
        else "Only response tilt r is penalized; the other five parameters have no prior. "
        "No-prior fits are reused. Means and widths come from locked configuration, "
        "not truth or estimates, and are not calibration observations.",
        "",
        "| 样本 | 案例 | 噪声 | 先验臂 | 状态 | 温度误差 | 数据 chi² | 先验 chi² | 总目标 |"
        if chinese
        else "| Sample | Case | Noise | Prior arm | Status | T error | Data chi² | "
        "Prior chi² | Total |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in payload["fit_rows"]:
        estimate = row["estimated_physical"]
        values = (
            ["—"] * 4
            if estimate is None
            else [
                f"{100 * row['relative_error_first_four'][0]:+.2f}%",
                f"{row['data_chi_square']:.5g}",
                f"{row['prior_chi_square']:.5g}",
                f"{row['objective_chi_square']:.5g}",
            ]
        )
        lines.append(
            f"| {row['sample_index']} | {row['case_id']} | {row['noise_mode']} | "
            f"{row['prior_arm']} | {row['status']} | {' | '.join(values)} |"
        )
    lines.extend(["", "## 先验配置" if chinese else "## Prior configuration", ""])
    for arm in payload["config"]["arms"]:
        lines.append(
            f"- `{arm['arm_id']}`: mean={arm['mean_fraction']}, "
            f"sigma={arm['standard_deviation_fraction']}; {arm['assumption_notes']}"
        )
    lines.extend(
        [
            "",
            "## 含噪配对汇总" if chinese else "## Noisy paired summary",
            "",
            "```json",
            json.dumps(payload["summary_by_arm"], ensure_ascii=False, indent=2),
            "```",
            "",
            "先验并非新物理过程或实测响应。不同先验强度的总目标不能用来直接判定"
            "物理模型优劣；本小样本不建立总体精度或置信区间覆盖率。激发温度不是电子温度。"
            if chinese
            else "The prior is neither a new physical process nor measured response. Total "
            "objectives with different priors cannot directly rank physical correctness. "
            "This small study establishes neither population accuracy nor interval coverage. "
            "Excitation temperature is not electron temperature.",
            "",
        ]
    )
    return "\n".join(lines)


def _figure(built: BuiltM1ResponsePrior, path: Path) -> None:
    names = built.payload["arm_order"]
    noisy = [x for x in built.payload["fit_rows"] if x["noise_mode"] == "shot_read"]
    samples = sorted({x["sample_index"] for x in noisy})
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), layout="constrained")
    for ax, key, index, scale, label in zip(
        axes,
        (
            "relative_error_first_four",
            "absolute_shape_error_fraction",
            "absolute_shape_error_fraction",
        ),
        (0, 0, 1),
        (100, 1, 1),
        (
            "Absolute excitation-temperature error (%)",
            "Absolute response error (fraction)",
            "Absolute background error (fraction)",
        ),
        strict=True,
    ):
        for si in samples:
            rows = [x for x in noisy if x["sample_index"] == si]
            values = [
                np.nan if x["estimated_physical"] is None else scale * abs(x[key][index])
                for x in rows
            ]
            ax.plot(np.arange(len(names)), values, marker="o", linewidth=1.2, label=f"Sample {si}")
        ax.set_xticks(np.arange(len(names)), names, rotation=15, ha="right")
        ax.set_ylabel(label)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=0.2)
    axes[0].legend(fontsize=7)
    fig.suptitle("Same six noisy spectra; simulated flat-centered response priors, not calibration")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def _check_inputs(payload: dict[str, Any]) -> None:
    if file_sha256(payload["config_path"]) != payload["config_sha256"] or any(
        file_sha256(x["path"]) != x["sha256"] for x in payload["input_records"]
    ):
        raise ValueError("response-prior input hash differs")


def write_m1_response_prior(
    built: BuiltM1ResponsePrior,
    output_directory: str | Path,
) -> WrittenM1ResponsePrior:
    _check_inputs(built.payload)
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite response-prior artifact: {root}")
    root.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / ZH_NAME).write_text(_markdown(built.payload, chinese=True), encoding="utf-8")
    (root / EN_NAME).write_text(_markdown(built.payload, chinese=False), encoding="utf-8")
    _figure(built, root / FIGURE_NAME)
    payload = dict(built.payload)
    payload["output_hashes"] = {
        name: file_sha256(root / name) for name in (ARRAYS_NAME, ZH_NAME, EN_NAME, FIGURE_NAME)
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    (root / MANIFEST_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return WrittenM1ResponsePrior(root, root / ZH_NAME, root / EN_NAME, root / FIGURE_NAME)


def validate_m1_response_prior(directory: str | Path) -> None:
    """Verify saved-prior penalties, predictions and all attempts without optimizing."""
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256")
    if (
        checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or payload["method"] != METHOD
        or payload["schema_version"] != "1.0.0"
        or payload["validation_status"] != "simulation_assumptions_only"
        or payload["prior_source_kind"] != "simulation_assumption"
        or payload["prior_means_selected_from_truth"] is not False
        or set(payload["output_hashes"]) != {ARRAYS_NAME, ZH_NAME, EN_NAME, FIGURE_NAME}
        or any(file_sha256(root / name) != sha for name, sha in payload["output_hashes"].items())
    ):
        raise ValueError("response-prior manifest, scope or output hash differs")
    _check_inputs(payload)
    ctx = _load_saved_context(Path(payload["config_path"]))
    config, original, saved, geometry = (
        ctx[k] for k in ("config", "original", "saved", "geometry")
    )
    names = ["no_prior", *(arm.arm_id for arm in config.arms)]
    baseline = ctx["background"]["extended_rows"]
    if (
        payload["config"] != config.model_dump(mode="json")
        or payload["arm_order"] != names
        or payload["fit_pixel_count"] != geometry["indices"].size
        or [(x["sample_index"], x["prior_arm"]) for x in payload["fit_rows"]]
        != [(si, name) for si in range(len(baseline)) for name in names]
        or [x for x in payload["fit_rows"] if x["prior_arm"] == "no_prior"]
        != [_baseline_row(x) for x in baseline]
        or payload["backend_audits"] != ctx["background"]["backend_audits"]
        or any(
            x["prior_arm"] not in names[1:] or x["sample_index"] not in range(len(baseline))
            for x in payload["fit_attempts"]
        )
    ):
        raise ValueError("response-prior configuration, baseline or inventory differs")
    indices, forward = geometry["indices"], geometry["forward"]
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        expected = dict(
            pixel_centers_m=saved["pixel_centers_m"],
            selected_mask=geometry["selected_mask"],
            sampled_counts=saved["sampled_counts"],
            sigma_counts=saved["sigma_counts"],
        )
        if (
            set(arrays.files) != {*expected, "fitted_selected_counts"}
            or arrays["fitted_selected_counts"].shape != (len(baseline), len(names), indices.size)
            or any(not np.array_equal(arrays[k], v, equal_nan=True) for k, v in expected.items())
            or not np.array_equal(
                arrays["fitted_selected_counts"][:, 0], ctx["baseline_predictions"], equal_nan=True
            )
        ):
            raise ValueError("response-prior observations or array geometry differs")
        for row in payload["fit_rows"]:
            si, ai = row["sample_index"], names.index(row["prior_arm"])
            if ai == 0:
                continue
            arm = config.arms[ai - 1]
            prior = arm.prior()
            if (
                row["case_id"] != baseline[si]["case_id"]
                or row["noise_mode"] != baseline[si]["noise_mode"]
                or row["prior_mean_fraction"] != prior.mean_fraction
                or row["prior_standard_deviation_fraction"] != prior.standard_deviation_fraction
                or row["fit_origin"] != "new_simulated_response_prior_fit"
                or row["arm"] != "joint_shapes"
                or row["objective_kind"] != "data_plus_response_prior_chi_square"
            ):
                raise ValueError("response-prior fit source binding differs")
            row_attempts = [
                x
                for x in payload["fit_attempts"]
                if x["sample_index"] == si and x["prior_arm"] == arm.arm_id
            ]
            skipped = row["status"] in {"sample_failed", "saturated_fit_pixel"}
            if len(row_attempts) != (0 if skipped else len(original["initial_physical"])) or [
                x["attempt_index"] for x in row_attempts
            ] != list(range(len(row_attempts))):
                raise ValueError("response-prior attempt inventory differs")
            obs, sigma = saved["sampled_counts"][si, indices], saved["sigma_counts"][si, indices]
            for attempt in row_attempts:
                start = encode_joint_parameters(
                    original["initial_physical"][attempt["attempt_index"]]
                )
                if attempt["status"] not in {
                    "success",
                    "optimizer_failed",
                    "exception",
                } or not np.array_equal(attempt["initial_encoded_parameters"], start):
                    raise ValueError("response-prior attempt start or status differs")
                encoded = attempt["encoded_parameters"]
                if encoded is None:
                    if attempt["status"] != "exception" or any(
                        attempt[k] is not None
                        for k in ("data_chi_square", "prior_chi_square", "objective_chi_square")
                    ):
                        raise ValueError("response-prior failed attempt differs")
                    continue
                residual = (forward(np.asarray(encoded)) - obs) / sigma
                data, penalty = float(residual @ residual), prior.chi_square(encoded[4])
                if not np.allclose(
                    [data, penalty, data + penalty],
                    [
                        attempt["data_chi_square"],
                        attempt["prior_chi_square"],
                        attempt["objective_chi_square"],
                    ],
                    rtol=1e-10,
                    atol=1e-8,
                ):
                    raise ValueError("response-prior attempt objective replay differs")
            successes = [x for x in row_attempts if x["status"] == "success"]
            if len(successes) != row["successful_attempts"]:
                raise ValueError("response-prior attempt success count differs")
            estimate = row["estimated_physical"]
            if estimate is None:
                if (
                    successes
                    or row["status"] not in {"sample_failed", "saturated_fit_pixel", "fit_failed"}
                    or not np.all(np.isnan(arrays["fitted_selected_counts"][si, ai]))
                ):
                    raise ValueError("response-prior failed fit differs")
                continue
            if not successes:
                raise ValueError("response-prior finite estimate has no successful attempt")
            best = min(successes, key=lambda x: x["objective_chi_square"])
            boundary = bool(any(best["active_bounds"]))
            lo, hi = (
                encode_joint_parameters(original[k]) for k in ("lower_physical", "upper_physical")
            )
            scales = np.r_[np.ones(4), hi[4:] - lo[4:]]
            points = [np.asarray(x["encoded_parameters"]) for x in successes]
            separation = max(float(np.max(np.abs(a - b) / scales)) for a in points for b in points)
            inconsistent = separation > original["config"]["relative_solution_tolerance"]
            status = (
                "boundary_limited"
                if boundary
                else "inconsistent_solutions"
                if inconsistent
                else "converged"
            )
            if (
                row["status"] != status
                or row["best_on_boundary"] != boundary
                or row["inconsistent_solutions"] != inconsistent
                or not np.isclose(row["maximum_scaled_solution_separation"], separation)
                or best["attempt_index"] != row["best_attempt_index"]
                or not np.allclose(
                    decode_joint_parameters(best["encoded_parameters"]),
                    estimate,
                    rtol=1e-12,
                    atol=0,
                )
                or np.any(np.asarray(estimate) < np.asarray(original["lower_physical"]))
                or np.any(np.asarray(estimate) > np.asarray(original["upper_physical"]))
            ):
                raise ValueError("response-prior best attempt, bounds or fit status differs")
            prediction = forward(encode_joint_parameters(estimate))
            residual = (prediction - obs) / sigma
            data, penalty = float(residual @ residual), prior.chi_square(estimate[4])
            if not np.allclose(
                prediction, arrays["fitted_selected_counts"][si, ai], rtol=1e-12, atol=1e-9
            ) or not np.allclose(
                [data, penalty, data + penalty],
                [row["data_chi_square"], row["prior_chi_square"], row["objective_chi_square"]],
                rtol=1e-10,
                atol=1e-8,
            ):
                raise ValueError("response-prior split objective or prediction replay differs")
            truth = np.asarray(
                original["case_records"][original["sample_records"][si]["case_index"]][
                    "truth_physical"
                ]
            )
            if not np.allclose(
                (np.asarray(estimate[:4]) - truth[:4]) / truth[:4],
                row["relative_error_first_four"],
                rtol=1e-10,
                atol=1e-12,
            ) or not np.allclose(
                np.abs(np.asarray(estimate[4:]) - truth[4:]),
                row["absolute_shape_error_fraction"],
                rtol=1e-10,
                atol=1e-12,
            ):
                raise ValueError("response-prior truth error differs")
    expected_summary = {
        arm.arm_id: summarize_background_pixel_pairs(
            baseline, [x for x in payload["fit_rows"] if x["prior_arm"] == arm.arm_id]
        )
        for arm in config.arms
    }
    by_case = {
        case["case_id"]: {
            arm.arm_id: summarize_background_pixel_pairs(
                [x for x in baseline if x["case_id"] == case["case_id"]],
                [
                    x
                    for x in payload["fit_rows"]
                    if x["case_id"] == case["case_id"] and x["prior_arm"] == arm.arm_id
                ],
            )
            for arm in config.arms
        }
        for case in original["case_records"]
    }
    if payload["summary_by_arm"] != expected_summary or payload["summary_by_case"] != by_case:
        raise ValueError("response-prior paired summary replay differs")
