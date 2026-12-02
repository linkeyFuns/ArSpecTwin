"""Paired six-parameter recovery of saved new operating-scenario observations."""

from __future__ import annotations

import csv
import html
import io
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_joint_backend_audit import (
    ACTIVE_MAX_RELATIVE_TOLERANCE,
    RELATIVE_L2_TOLERANCE,
    _signal_agreement,
)
from arspectwin.infer.m1_joint_response_background import (
    PARAMETER_ORDER,
    _canonical,
    _make_forward,
    encode_joint_parameters,
    fit_joint_shape_observation,
)
from arspectwin.infer.m1_response_prior import _load_saved_context
from arspectwin.infer.response_prior import ResponseTiltGaussianPrior
from arspectwin.instrument.bilinear_continuum import BilinearContinuumBasis
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_operating_sweep import ARRAYS_NAME as SOURCE_ARRAYS
from arspectwin.simulate.m1_operating_sweep import MANIFEST_NAME as SOURCE_MANIFEST
from arspectwin.simulate.m1_operating_sweep import validate_m1_operating_sweep
from arspectwin.simulate.m1_simulation_demo import ARRAYS_NAME as DEMO_ARRAYS
from arspectwin.simulate.m1_simulation_demo import _local_asset

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
SelectedForward = Callable[[FloatArray, NDArray[np.int64]], FloatArray]
MANIFEST_NAME = "m1-operating-recovery.manifest.json"
ARRAYS_NAME = "m1-operating-recovery.npz"
ARMS = ("no_prior", "weak_response_prior")
METHOD = "paired_new_operating_spectra_saturation_masked_six_parameter_multistart_recovery"


class M1OperatingRecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(min_length=1)
    source_operating_directory: Path
    lower_physical: tuple[float, float, float, float, float, float]
    upper_physical: tuple[float, float, float, float, float, float]
    initial_physical: tuple[tuple[float, float, float, float, float, float], ...] = Field(
        min_length=1, max_length=8
    )
    weak_prior_mean_fraction: float
    weak_prior_standard_deviation_fraction: float = Field(gt=0)
    minimum_fit_pixels: int = Field(ge=7)
    relative_solution_tolerance: float = Field(gt=0, lt=1)
    displayed_sample_indices: tuple[int, ...] = Field(min_length=1)
    focus_wavelength_bounds_m: tuple[float, float]

    def prior(self) -> ResponseTiltGaussianPrior:
        return ResponseTiltGaussianPrior(
            self.weak_prior_mean_fraction, self.weak_prior_standard_deviation_fraction
        )

    @model_validator(mode="after")
    def valid_fit_design(self) -> M1OperatingRecoveryConfig:
        lo, hi = (
            encode_joint_parameters(self.lower_physical),
            encode_joint_parameters(self.upper_physical),
        )
        if np.any(lo >= hi) or np.any(
            np.abs(np.r_[self.lower_physical[4:], self.upper_physical[4:]]) >= 1
        ):
            raise ValueError("physical bounds must be ordered with shapes inside (-1,1)")
        for point in self.initial_physical:
            encoded = encode_joint_parameters(point)
            if np.any(encoded <= lo) or np.any(encoded >= hi):
                raise ValueError("initial points must lie strictly inside fixed bounds")
        self.prior()
        if not self.lower_physical[4] <= self.weak_prior_mean_fraction <= self.upper_physical[4]:
            raise ValueError("prior mean outside response bounds")
        indices = self.displayed_sample_indices
        a, b = self.focus_wavelength_bounds_m
        if len(set(indices)) != len(indices) or min(indices) < 0:
            raise ValueError("displayed indices must be nonnegative and unique")
        if not np.isfinite([a, b, self.relative_solution_tolerance]).all() or not 0 < a < b:
            raise ValueError("invalid SI focus window or solution tolerance")
        return self


@dataclass(frozen=True)
class BuiltM1OperatingRecovery:
    payload: dict[str, Any]
    arrays: dict[str, Any]


def summarize_operating_recovery(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Conditional errors always accompanied by total/estimate/failure denominators."""
    summary = {}
    for arm in ARMS:
        selected = [r for r in rows if r["prior_arm"] == arm and r["noise_mode"] != "off"]
        estimated = [r for r in selected if r["estimated_physical"] is not None]
        summary[arm] = dict(
            noisy_row_count=len(selected),
            estimated_row_count=len(estimated),
            missing_estimate_count=len(selected) - len(estimated),
            status_counts=dict(Counter(r["status"] for r in selected)),
            boundary_count=sum(r.get("best_on_boundary") is True for r in selected),
            inconsistent_count=sum(r.get("inconsistent_solutions") is True for r in selected),
            median_absolute_relative_error_first_four=(
                None
                if not estimated
                else np.median(
                    np.abs([r["relative_error_first_four"] for r in estimated]), axis=0
                ).tolist()
            ),
            median_absolute_shape_error_fraction=(
                None
                if not estimated
                else np.median(
                    [r["absolute_shape_error_fraction"] for r in estimated], axis=0
                ).tolist()
            ),
        )
    return summary


def run_m1_operating_recovery(
    config: M1OperatingRecoveryConfig,
    source: dict[str, Any],
    saved: dict[str, Any],
    selected_mask: NDArray[np.bool_],
    forward: SelectedForward,
) -> BuiltM1OperatingRecovery:
    """Fit both arms on identical sample-specific masks, without noise regeneration."""
    pixel = saved["pixel_centers_m"]
    mask = np.asarray(selected_mask)
    if (
        mask.dtype != np.bool_
        or mask.shape != pixel.shape
        or mask.sum() < config.minimum_fit_pixels
    ):
        raise ValueError("selected fitting mask is invalid or insufficient")
    samples, cases = source["sample_records"], source["case_records"]
    if max(config.displayed_sample_indices) >= len(samples):
        raise ValueError("display sample index outside inventory")
    full_indices = np.arange(pixel.size, dtype=np.int64)
    masks = (
        saved["usable_mask"]
        & mask[None, :]
        & np.isfinite(saved["sampled_counts"])
        & np.isfinite(saved["sigma_counts"])
        & (saved["sigma_counts"] > 0)
    )
    arrays = dict(
        pixel_centers_m=pixel.copy(),
        selected_mask=mask.copy(),
        fit_masks=masks,
        sampled_counts=saved["sampled_counts"].copy(),
        sigma_counts=saved["sigma_counts"].copy(),
        cpu_expected_counts=saved["cpu_expected_counts"].copy(),
        fast_truth_counts=np.full_like(saved["cpu_expected_counts"], np.nan),
        fitted_counts=np.full((len(samples), 2, pixel.size), np.nan),
    )
    audits = []
    for ci, case in enumerate(cases):
        audit = dict(
            case_index=ci,
            case_id=case["case_id"],
            status="source_unavailable",
            relative_l2=None,
            active_max_relative=None,
            error_type=None,
            error_message=None,
        )
        if case["status"] in {"ready", "saturation_limited"}:
            try:
                factor = case["exposure_s"] / source["base_exposure_s"]
                fast = factor * forward(
                    encode_joint_parameters(case["truth_physical"]), full_indices
                )
                arrays["fast_truth_counts"][ci] = fast
                dark = source["dark_rate_counts_s"] * case["exposure_s"]
                l2, active = _signal_agreement(saved["cpu_expected_counts"][ci] - dark, fast - dark)
                audit.update(
                    status="within_tolerance"
                    if l2 <= RELATIVE_L2_TOLERANCE and active <= ACTIVE_MAX_RELATIVE_TOLERANCE
                    else "outside_tolerance",
                    relative_l2=l2,
                    active_max_relative=active,
                )
            except Exception as error:
                audit.update(
                    status="numerical_failed",
                    error_type=type(error).__name__,
                    error_message=str(error),
                )
        audits.append(audit)
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for si, sample in enumerate(samples):
        ci = sample["case_index"]
        case = cases[ci]
        indices = np.flatnonzero(masks[si])
        factor = case["exposure_s"] / source["base_exposure_s"]
        for ai, arm in enumerate(ARMS):
            prior = None if ai == 0 else config.prior()
            row: dict[str, Any] = dict(
                sample_index=si,
                case_id=case["case_id"],
                case_index=ci,
                group=case["group"],
                noise_mode=sample["noise_mode"],
                source_sample_status=sample["status"],
                prior_arm=arm,
                exposure_s=case["exposure_s"],
                fit_pixel_count=indices.size,
                excluded_selected_pixel_count=int(mask.sum() - indices.size),
                status="source_unavailable",
                estimated_physical=None,
                relative_error_first_four=None,
                absolute_shape_error_fraction=None,
                data_chi_square=None,
                prior_chi_square=None,
                objective_chi_square=None,
                best_on_boundary=None,
                inconsistent_solutions=None,
                error_type=None,
                error_message=None,
            )
            if sample["status"] not in {"sampled", "saturation_limited"}:
                rows.append(row)
                continue
            if audits[ci]["status"] != "within_tolerance":
                row["status"] = "backend_qc_failed"
                rows.append(row)
                continue
            if indices.size < config.minimum_fit_pixels:
                row["status"] = "insufficient_pixels"
                rows.append(row)
                continue
            result: dict[str, Any] | None = None

            def sample_forward(
                encoded: FloatArray,
                exposure_factor: float = factor,
                pixel_indices: NDArray[np.int64] = indices,
            ) -> FloatArray:
                return exposure_factor * forward(encoded, pixel_indices)

            try:
                result = fit_joint_shape_observation(
                    saved["sampled_counts"][si, indices],
                    saved["sigma_counts"][si, indices],
                    sample_forward,
                    config.lower_physical,
                    config.upper_physical,
                    config.initial_physical,
                    arm="joint_shapes",
                    fixed_shapes=(0.0, 0.0),
                    full_well_counts=source["full_well_counts"],
                    relative_solution_tolerance=config.relative_solution_tolerance,
                    response_prior=prior,
                )
                row.update(result["row"])
                attempts.extend(
                    dict(r, sample_index=si, case_id=case["case_id"], prior_arm=arm)
                    for r in result["attempts"]
                )
                if row["estimated_physical"] is not None:
                    physical = row["estimated_physical"]
                    prediction = factor * forward(encode_joint_parameters(physical), full_indices)
                    if prediction.shape != pixel.shape or not np.isfinite(prediction).all():
                        raise ValueError("invalid full-pixel fitted prediction")
                    arrays["fitted_counts"][si, ai] = prediction
                    truth = np.asarray(case["truth_physical"])
                    row["relative_error_first_four"] = (
                        (np.asarray(physical[:4]) - truth[:4]) / truth[:4]
                    ).tolist()
                    row["absolute_shape_error_fraction"] = np.abs(
                        np.asarray(physical[4:]) - truth[4:]
                    ).tolist()
                    row["prior_chi_square"] = (
                        0.0 if prior is None else prior.chi_square(physical[4])
                    )
                    row["objective_chi_square"] = row["data_chi_square"] + row["prior_chi_square"]
            except Exception as error:
                row.update(
                    status="fit_exception",
                    error_type=type(error).__name__,
                    error_message=str(error),
                    original_optimizer_row=result["row"] if result is not None else None,
                    estimated_physical=None,
                    relative_error_first_four=None,
                    absolute_shape_error_fraction=None,
                    data_chi_square=None,
                    prior_chi_square=None,
                    objective_chi_square=None,
                )
                arrays["fitted_counts"][si, ai] = np.nan
            rows.append(row)
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        package_version=__version__,
        config=config.model_dump(mode="json"),
        arm_order=list(ARMS),
        parameter_order=list(PARAMETER_ORDER),
        case_records=cases,
        sample_records=samples,
        backend_audits=audits,
        fit_rows=rows,
        fit_attempts=attempts,
        summary_by_arm=summarize_operating_recovery(rows),
        summary_by_group={
            group: summarize_operating_recovery([r for r in rows if r["group"] == group])
            for group in dict.fromkeys(r["group"] for r in rows)
        },
        cpu_relative_l2_tolerance=RELATIVE_L2_TOLERANCE,
        cpu_active_max_relative_tolerance=ACTIVE_MAX_RELATIVE_TOLERANCE,
        dark_rate_counts_s=source["dark_rate_counts_s"],
        full_well_counts=source["full_well_counts"],
        sample_count=len(samples),
        selected_pixel_count=int(mask.sum()),
        new_noise_draw_count=0,
        optimizer_attempt_count=len(attempts),
        source_records=[],
        prior_source_kind="simulation_assumption",
        initial_points_selected_from_case_truth=False,
        scope="known exposure and ILSF; six free M1 parameters; not electron-temperature inference",
        figure_files=[
            "operating-recovery-errors.png",
            *[f"fit-{si:03d}.png" for si in config.displayed_sample_indices],
        ],
    )
    return BuiltM1OperatingRecovery(payload, arrays)


def build_m1_operating_recovery(config_path: str | Path) -> BuiltM1OperatingRecovery:
    path = Path(config_path).resolve()
    config = M1OperatingRecoveryConfig.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )
    root = (path.parent / config.source_operating_directory).resolve()
    validate_m1_operating_sweep(root)
    source = json.loads((root / SOURCE_MANIFEST).read_text(encoding="utf-8"))
    with np.load(root / SOURCE_ARRAYS, allow_pickle=False) as npz:
        saved = {k: npz[k].copy() for k in npz.files}
    inputs = {r["role"]: r for r in source["source_records"]}
    demo = json.loads(Path(inputs["source_demo_manifest"]["path"]).read_text(encoding="utf-8"))
    prior_root = Path(demo["source_response_prior_directory"])
    prior = json.loads((prior_root / "m1-response-prior.manifest.json").read_text(encoding="utf-8"))
    ctx = _load_saved_context(Path(prior["config_path"]))
    original, source_model = ctx["original"], ctx["source"]
    corners = ctx["saved"]["corner_unit_signal_counts"]
    if source_model.model.exposure_s != source["base_exposure_s"]:
        raise ValueError("recovery nominal exposure differs from operating baseline")
    if not np.array_equal(source_model.pixel, saved["pixel_centers_m"]):
        raise ValueError("recovery pixel axis differs from operating spectra")
    if tuple(config.lower_physical[4:]) != (
        original["config"]["response_bounds"][0],
        original["config"]["background_bounds"][0],
    ) or tuple(config.upper_physical[4:]) != (
        original["config"]["response_bounds"][1],
        original["config"]["background_bounds"][1],
    ):
        raise ValueError("recovery shape bounds must match saved CPU continuum basis")
    cache: dict[bytes, Any] = {}

    def forward(encoded: FloatArray, indices: NDArray[np.int64]) -> FloatArray:
        key = indices.tobytes()
        if key not in cache:
            basis = BilinearContinuumBasis(
                tuple(original["config"]["response_bounds"]),
                tuple(original["config"]["background_bounds"]),
                corners[:, indices],
            )
            cache[key] = _make_forward(source_model, basis, pixel_indices=indices)
        return np.asarray(cache[key](encoded), dtype=np.float64)

    demo_root = Path(inputs["source_demo_manifest"]["path"]).parent
    with np.load(demo_root / DEMO_ARRAYS, allow_pickle=False) as npz:
        mask = npz["selected_mask"].copy()
    built = run_m1_operating_recovery(config, source, saved, mask, forward)
    built.payload.update(
        config_path=str(path),
        source_records=[
            dict(role="recovery_config", path=str(path), sha256=file_sha256(path)),
            dict(
                role="operating_manifest",
                path=str(root / SOURCE_MANIFEST),
                sha256=file_sha256(root / SOURCE_MANIFEST),
            ),
            dict(
                role="operating_arrays",
                path=str(root / SOURCE_ARRAYS),
                sha256=file_sha256(root / SOURCE_ARRAYS),
            ),
            dict(
                role="demo_arrays",
                path=str(demo_root / DEMO_ARRAYS),
                sha256=file_sha256(demo_root / DEMO_ARRAYS),
            ),
            *source["source_records"],
            dict(
                role="joint_manifest",
                path=str(ctx["geometry"]["root"] / "m1-joint-response-background.manifest.json"),
                sha256=file_sha256(
                    ctx["geometry"]["root"] / "m1-joint-response-background.manifest.json"
                ),
            ),
            dict(
                role="joint_arrays",
                path=str(ctx["geometry"]["root"] / "m1-joint-response-background.npz"),
                sha256=file_sha256(ctx["geometry"]["root"] / "m1-joint-response-background.npz"),
            ),
        ],
        atomic_sources=source.get("atomic_sources", []),
        selection_review_status=source.get("selection_review_status"),
    )
    return built


def _csv(p: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "sample_index",
            "case_id",
            "noise_mode",
            "prior_arm",
            "status",
            "fit_pixel_count",
            *PARAMETER_ORDER,
            "T_exc_relative_error",
            "column_relative_error",
            "sigma_relative_error",
            "amplitude_relative_error",
            "response_absolute_error_fraction",
            "background_absolute_error_fraction",
            "data_chi_square",
            "prior_chi_square",
            "objective_chi_square",
            "best_on_boundary",
            "inconsistent_solutions",
        ]
    )
    for r in p["fit_rows"]:
        writer.writerow(
            [
                r[k]
                for k in (
                    "sample_index",
                    "case_id",
                    "noise_mode",
                    "prior_arm",
                    "status",
                    "fit_pixel_count",
                )
            ]
            + ([""] * 6 if r["estimated_physical"] is None else r["estimated_physical"])
            + (
                [""] * 4
                if r["relative_error_first_four"] is None
                else r["relative_error_first_four"]
            )
            + (
                [""] * 2
                if r["absolute_shape_error_fraction"] is None
                else r["absolute_shape_error_fraction"]
            )
            + [
                r[k]
                for k in (
                    "data_chi_square",
                    "prior_chi_square",
                    "objective_chi_square",
                    "best_on_boundary",
                    "inconsistent_solutions",
                )
            ]
        )
    return stream.getvalue()


def _markdown(p: dict[str, Any], chinese: bool) -> str:
    text = (
        "# 新工况六参数批量恢复\n\n两臂使用完全相同的观测、权重、有效像素、参数范围和初值。"
        "仅弱先验臂惩罚响应倾斜；先验来自预设模拟假设，不来自各案例真值。曝光与 ILSF 已知且固定。"
        "所有拟合状态与优化尝试保留；拟合前逐工况对照 CPU 计数。饱和/坏像素不进入目标。"
        "参数触边或多初值不一致不等于准确恢复。温度是激发温度，不是电子温度。\n\n"
        if chinese
        else "# Batch six-parameter recovery of new operating spectra\n\n"
        "Both arms use identical observations, weights, usable pixels, bounds and starts. "
        "Only the weak-prior arm penalizes response tilt, using fixed simulation assumptions, "
        "not case truth. Exposure and ILSF are known and fixed. All statuses and attempts are "
        "retained. Each case is checked against CPU counts before fitting; saturated/bad pixels "
        "are excluded. Boundaries and inconsistent starts are not accurate recovery. "
        "Temperature is excitation temperature, not electron temperature.\n\n"
    )
    text += (
        f"Samples: {p['sample_count']}; fits: {len(p['fit_rows'])}; "
        f"attempts: {p['optimizer_attempt_count']}; new noise draws: 0.\n\n"
    )
    text += (
        "| Arm | Noisy rows | Estimates | Missing | Boundaries | Inconsistent | "
        "Median abs T error | Median abs width error |\n"
    )
    text += "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |\n"
    for arm, r in p["summary_by_arm"].items():
        errors = r["median_absolute_relative_error_first_four"]
        t, w = (
            ("—", "—") if errors is None else (f"{100 * errors[0]:.2f}%", f"{100 * errors[2]:.2f}%")
        )
        text += (
            f"| {arm} | {r['noisy_row_count']} | {r['estimated_row_count']} | "
            f"{r['missing_estimate_count']} | "
            f"{r['boundary_count']} | {r['inconsistent_count']} | {t} | {w} |\n"
        )
    return text


def _html(p: dict[str, Any], chinese: bool) -> str:
    title = "新工况参数恢复" if chinese else "New operating-scenario recovery"
    language, other = ("zh", "en") if chinese else ("en", "zh")
    intro = (
        "六参数联合反演；两臂观测与掩码一致。先验是模拟假设。温度是激发温度。"
        if chinese
        else "Six-parameter joint inversion with identical arm observations/masks. "
        "Priors are simulation assumptions; temperature is excitation temperature."
    )
    rows = []
    for r in p["fit_rows"]:
        error = (
            "—"
            if r["relative_error_first_four"] is None
            else f"{100 * r['relative_error_first_four'][0]:+.2f}%"
        )
        values = [
            r["sample_index"],
            r["case_id"],
            r["noise_mode"],
            r["prior_arm"],
            r["status"],
            r["fit_pixel_count"],
            error,
        ]
        rows.append("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in values) + "</tr>")
    figures = "".join(
        f'<section><img src="{_local_asset(name)}" alt="Recovery result"></section>'
        for name in p["figure_files"]
    )
    return f'''<!doctype html><html lang="{"zh-CN" if chinese else "en"}"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#edf1f5;color:#203244;font:16px/1.7 system-ui,sans-serif}}
main{{max-width:1200px;margin:auto;padding:32px}}
section{{background:white;padding:24px;margin:24px 0;border:1px solid #d6dfe7}}
img{{width:100%;height:auto}}a{{color:#14678a}}table{{width:100%;border-collapse:collapse}}
td,th{{text-align:left;padding:7px;border-bottom:1px solid #d6dfe7}}.scroll{{overflow:auto}}</style>
</head><body><main><h1>{title}</h1><p>{intro}</p><p>{p["sample_count"]} samples ·
{len(p["fit_rows"])} fits · {p["optimizer_attempt_count"]} attempts</p>
<a href="index.{other}.html">{"English" if chinese else "中文"}</a> ·
<a href="m1-operating-recovery.{language}.md">Summary</a> · <a href="fit-summary.csv">CSV</a> ·
<a href="{ARRAYS_NAME}">NPZ</a> · <a href="{MANIFEST_NAME}">Manifest</a>{figures}
<section class="scroll"><table><tr><th>Sample</th><th>Case</th><th>Noise</th>
<th>Arm</th><th>Status</th>
<th>Fit pixels</th><th>T error</th></tr>{"".join(rows)}</table></section></main></body></html>'''


def _figures(built: BuiltM1OperatingRecovery, root: Path) -> None:
    p, a = built.payload, built.arrays
    colors = ("#008078", "#ac7137")
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True)
    for ax, pi in zip(axes.flat, range(4), strict=True):
        for ai, arm in enumerate(ARMS):
            for row in p["fit_rows"]:
                if row["prior_arm"] != arm or row["estimated_physical"] is None:
                    continue
                ci = row["case_index"]
                marker = (
                    "x"
                    if row["best_on_boundary"] or row["inconsistent_solutions"]
                    else ("s" if row["noise_mode"] == "off" else "o")
                )
                ax.scatter(
                    ci + (ai - 0.5) * 0.2,
                    100 * row["relative_error_first_four"][pi],
                    color=colors[ai],
                    marker=marker,
                    s=25,
                    alpha=0.8,
                )
            ax.plot([], [], color=colors[ai], label=arm)
        ax.axhline(0, color="#203e58", lw=0.8)
        ax.set_xticks(
            range(len(p["case_records"])),
            [r["case_id"] for r in p["case_records"]],
            rotation=40,
            ha="right",
            fontsize=8,
        )
        ax.set_ylabel(
            ["T_exc", "Upper column", "Intrinsic sigma", "Continuum amplitude"][pi] + " error / %"
        )
        ax.grid(alpha=0.15)
        ax.legend(fontsize=8)
    fig.suptitle(
        "New operating spectra | signed recovery errors\n"
        "square = noise-off, circle = noisy, x = boundary or inconsistent"
    )
    fig.savefig(root / p["figure_files"][0], dpi=150)
    plt.close(fig)
    wavelength = a["pixel_centers_m"] * 1e9
    for si in p["config"]["displayed_sample_indices"]:
        sample = p["sample_records"][si]
        mask = a["fit_masks"][si]
        fig, axes = plt.subplots(2, 1, figsize=(12, 6), constrained_layout=True)
        axes[0].plot(
            wavelength, a["sampled_counts"][si], ".", color="#8596a5", ms=3, label="Observation"
        )
        axes[0].plot(
            wavelength,
            a["cpu_expected_counts"][sample["case_index"]],
            color="#203e58",
            lw=1.8,
            label="CPU expectation",
        )
        for ai, arm in enumerate(ARMS):
            curve = a["fitted_counts"][si, ai]
            if not np.isfinite(curve).any():
                continue
            axes[0].plot(
                wavelength, curve, color=colors[ai], lw=1.2, ls="-" if ai == 0 else "--", label=arm
            )
            axes[1].plot(
                wavelength[mask],
                (a["sampled_counts"][si, mask] - curve[mask]) / a["sigma_counts"][si, mask],
                ".",
                ms=3,
                color=colors[ai],
                label=arm,
            )
        bounds = np.asarray(p["config"]["focus_wavelength_bounds_m"]) * 1e9
        axes[0].set_xlim(bounds)
        inside = (wavelength >= bounds[0]) & (wavelength <= bounds[1])
        finite = a["sampled_counts"][si, inside]
        finite = finite[np.isfinite(finite)]
        if finite.size:
            axes[0].set_ylim(0, finite.max() * 1.15 + 1)
        axes[0].set_ylabel("Detector counts")
        axes[1].axhline(0, color="#203e58", lw=0.7)
        axes[1].set_ylabel("(Observation - fit) / sigma")
        for ax in axes:
            ax.set_xlabel("Wavelength / nm")
            ax.grid(alpha=0.15)
            if ax.lines:
                ax.legend(fontsize=8)
        fig.suptitle(
            f"{sample['case_id']} | sample {si} | {sample['noise_mode']} | identical masked pixels"
        )
        fig.savefig(root / f"fit-{si:03d}.png", dpi=150)
        plt.close(fig)


def write_m1_operating_recovery(built: BuiltM1OperatingRecovery, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("output directory already exists")
    for r in built.payload["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("recovery source changed after fit")
    root.mkdir(parents=True)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / "fit-summary.csv").write_text(_csv(built.payload), encoding="utf-8-sig", newline="")
    _figures(built, root)
    for language, chinese in (("zh", True), ("en", False)):
        (root / f"index.{language}.html").write_text(
            _html(built.payload, chinese), encoding="utf-8"
        )
        (root / f"m1-operating-recovery.{language}.md").write_text(
            _markdown(built.payload, chinese), encoding="utf-8"
        )
    p = dict(built.payload, output_hashes={path.name: file_sha256(path) for path in root.iterdir()})
    (root / MANIFEST_NAME).write_bytes(_canonical(p) + b"\n")
    return root


def validate_m1_operating_recovery(directory: str | Path) -> None:
    """Check saved mask/objective/status contracts without optimizing or drawing noise."""
    root = Path(directory).resolve()
    p = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    config = M1OperatingRecoveryConfig.model_validate(p["config"])
    if p["method"] != METHOD or p["arm_order"] != list(ARMS) or p["new_noise_draw_count"] != 0:
        raise ValueError("recovery method mismatch")
    for r in p["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("source hash mismatch")
    required = {
        ARRAYS_NAME,
        "fit-summary.csv",
        "index.zh.html",
        "index.en.html",
        "m1-operating-recovery.zh.md",
        "m1-operating-recovery.en.md",
        *p["figure_files"],
    }
    if set(p["output_hashes"]) != required or any(
        file_sha256(root / _local_asset(k)) != v for k, v in p["output_hashes"].items()
    ):
        raise ValueError("output inventory/hash mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as npz:
        a = {k: npz[k] for k in npz.files}
    count = p["sample_count"]
    if (
        count != len(p["sample_records"])
        or p["cpu_relative_l2_tolerance"] != RELATIVE_L2_TOLERANCE
        or p["cpu_active_max_relative_tolerance"] != ACTIVE_MAX_RELATIVE_TOLERANCE
    ):
        raise ValueError("source inventory/backend tolerance mismatch")
    if len(p["backend_audits"]) != len(p["case_records"]):
        raise ValueError("backend audit inventory mismatch")
    for ci, case in enumerate(p["case_records"]):
        audit = p["backend_audits"][ci]
        if audit["case_index"] != ci or audit["case_id"] != case["case_id"]:
            raise ValueError("backend case identity mismatch")
        if audit["status"] in {"within_tolerance", "outside_tolerance"}:
            dark = p["dark_rate_counts_s"] * case["exposure_s"]
            l2, active = _signal_agreement(
                a["cpu_expected_counts"][ci] - dark, a["fast_truth_counts"][ci] - dark
            )
            status = (
                "within_tolerance"
                if l2 <= RELATIVE_L2_TOLERANCE and active <= ACTIVE_MAX_RELATIVE_TOLERANCE
                else "outside_tolerance"
            )
            if (
                audit["relative_l2"] != l2
                or audit["active_max_relative"] != active
                or audit["status"] != status
            ):
                raise ValueError("backend agreement replay mismatch")
    records = {r["role"]: r for r in p["source_records"]}
    if "recovery_config" in records:
        bound_config = M1OperatingRecoveryConfig.model_validate(
            yaml.safe_load(Path(records["recovery_config"]["path"]).read_text(encoding="utf-8"))
        )
        if bound_config != config:
            raise ValueError("bound recovery configuration mismatch")
    if "demo_arrays" in records:
        with np.load(records["demo_arrays"]["path"], allow_pickle=False) as demo_arrays:
            if not np.array_equal(a["selected_mask"], demo_arrays["selected_mask"]):
                raise ValueError("candidate mask differs from bound geometry")
    if "operating_arrays" in records:
        source = json.loads(Path(records["operating_manifest"]["path"]).read_text(encoding="utf-8"))
        if (
            p["case_records"] != source["case_records"]
            or p["sample_records"] != source["sample_records"]
        ):
            raise ValueError("source case/sample records mismatch")
        with np.load(records["operating_arrays"]["path"], allow_pickle=False) as upstream:
            for name in (
                "pixel_centers_m",
                "sampled_counts",
                "sigma_counts",
                "cpu_expected_counts",
            ):
                if not np.array_equal(a[name], upstream[name], equal_nan=True):
                    raise ValueError("copied source array mismatch")
            expected_masks = (
                upstream["usable_mask"]
                & a["selected_mask"][None, :]
                & np.isfinite(upstream["sampled_counts"])
                & np.isfinite(upstream["sigma_counts"])
                & (upstream["sigma_counts"] > 0)
            )
            if not np.array_equal(a["fit_masks"], expected_masks):
                raise ValueError("source saturation/usable mask mismatch")
    expected = [(si, arm) for si in range(count) for arm in ARMS]
    if [(r["sample_index"], r["prior_arm"]) for r in p["fit_rows"]] != expected:
        raise ValueError("fit inventory mismatch")
    if a["fitted_counts"].shape != (count, 2, a["pixel_centers_m"].size):
        raise ValueError("prediction array inventory mismatch")
    for i, r in enumerate(p["fit_rows"]):
        si, ai = divmod(i, 2)
        mask = a["fit_masks"][si]
        if int(mask.sum()) != r["fit_pixel_count"] or np.any(mask & ~a["selected_mask"]):
            raise ValueError("fit mask mismatch")
        physical = r["estimated_physical"]
        if physical is None:
            if not np.isnan(a["fitted_counts"][si, ai]).all():
                raise ValueError("failed fit prediction not preserved")
            continue
        sample = p["sample_records"][si]
        case = p["case_records"][sample["case_index"]]
        if (
            r["case_index"] != sample["case_index"]
            or r["case_id"] != sample["case_id"]
            or r["noise_mode"] != sample["noise_mode"]
            or r["exposure_s"] != case["exposure_s"]
            or p["backend_audits"][sample["case_index"]]["status"] != "within_tolerance"
        ):
            raise ValueError("fitted row source/backend mismatch")
        if mask.sum() < config.minimum_fit_pixels or np.any(
            a["sampled_counts"][si, mask] >= p["full_well_counts"]
        ):
            raise ValueError("insufficient/saturated fit pixels")
        residual = (a["sampled_counts"][si, mask] - a["fitted_counts"][si, ai, mask]) / a[
            "sigma_counts"
        ][si, mask]
        chi = float(residual @ residual)
        prior_chi = 0.0 if ai == 0 else config.prior().chi_square(physical[4])
        if not np.isclose(r["data_chi_square"], chi, rtol=1e-9, atol=1e-8) or not np.isclose(
            r["prior_chi_square"], prior_chi, rtol=1e-12, atol=1e-12
        ):
            raise ValueError("split objective replay mismatch")
        if not np.isclose(r["objective_chi_square"], chi + prior_chi, rtol=1e-9, atol=1e-8):
            raise ValueError("total objective mismatch")
        truth = np.asarray(p["case_records"][r["case_index"]]["truth_physical"])
        if not np.array_equal(
            r["relative_error_first_four"], (np.asarray(physical[:4]) - truth[:4]) / truth[:4]
        ) or not np.array_equal(
            r["absolute_shape_error_fraction"], np.abs(np.asarray(physical[4:]) - truth[4:])
        ):
            raise ValueError("truth-comparison error mismatch")
    if p["summary_by_arm"] != summarize_operating_recovery(p["fit_rows"]):
        raise ValueError("summary mismatch")
    by_group = {
        group: summarize_operating_recovery([r for r in p["fit_rows"] if r["group"] == group])
        for group in dict.fromkeys(r["group"] for r in p["fit_rows"])
    }
    if p["summary_by_group"] != by_group:
        raise ValueError("group summary mismatch")
    if p["optimizer_attempt_count"] != len(p["fit_attempts"]):
        raise ValueError("attempt inventory mismatch")
    if any((r["sample_index"], r["prior_arm"]) not in expected for r in p["fit_attempts"]):
        raise ValueError("optimization attempt has no sample/arm slot")
    for row in p["fit_rows"]:
        attempts = [
            r
            for r in p["fit_attempts"]
            if (r["sample_index"], r["prior_arm"]) == (row["sample_index"], row["prior_arm"])
        ]
        if attempts:
            if len(attempts) != len(config.initial_physical) or [
                r["attempt_index"] for r in attempts
            ] != list(range(len(attempts))):
                raise ValueError("multi-start inventory mismatch")
            for attempt, initial in zip(attempts, config.initial_physical, strict=True):
                if not np.array_equal(
                    attempt["initial_encoded_parameters"], encode_joint_parameters(initial)
                ):
                    raise ValueError("fixed initial-point replay mismatch")
            if row["estimated_physical"] is not None:
                best = attempts[row["best_attempt_index"]]
                if (
                    best["status"] != "success"
                    or not np.allclose(
                        best["encoded_parameters"],
                        encode_joint_parameters(row["estimated_physical"]),
                        rtol=1e-12,
                        atol=1e-12,
                    )
                    or row["successful_attempts"] != sum(r["status"] == "success" for r in attempts)
                ):
                    raise ValueError("best-attempt replay mismatch")
        elif row["estimated_physical"] is not None:
            raise ValueError("fit estimate has no optimization attempts")
    with (root / "fit-summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        if stream.read() != _csv(p):
            raise ValueError("CSV mismatch")
    for language, chinese in (("zh", True), ("en", False)):
        if (root / f"index.{language}.html").read_text(encoding="utf-8") != _html(p, chinese):
            raise ValueError("HTML mismatch")
        if (root / f"m1-operating-recovery.{language}.md").read_text(encoding="utf-8") != _markdown(
            p, chinese
        ):
            raise ValueError("Markdown mismatch")
