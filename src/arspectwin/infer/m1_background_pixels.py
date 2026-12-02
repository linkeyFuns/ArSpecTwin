"""Add geometry-selected continuum pixels to existing noisy six-parameter M1 fits."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_joint_backend_audit import (
    ACTIVE_MAX_RELATIVE_TOLERANCE,
    RELATIVE_L2_TOLERANCE,
    _signal_agreement,
)
from arspectwin.infer.m1_joint_response_background import (
    ARRAYS_NAME as SOURCE_ARRAYS_NAME,
)
from arspectwin.infer.m1_joint_response_background import (
    MANIFEST_NAME as SOURCE_MANIFEST_NAME,
)
from arspectwin.infer.m1_joint_response_background import (
    _canonical,
    _make_forward,
    decode_joint_parameters,
    encode_joint_parameters,
    fit_joint_shape_observation,
    validate_m1_joint_response_background,
)
from arspectwin.infer.m1_systematic_mismatch import _load_source
from arspectwin.instrument.bilinear_continuum import BilinearContinuumBasis
from arspectwin.schemas import StrictModel

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BoolArray = NDArray[np.bool_]
MANIFEST_NAME = "m1-background-pixels.manifest.json"
ARRAYS_NAME = "m1-background-pixels.npz"
ZH_NAME = "m1-background-pixels.zh.md"
EN_NAME = "m1-background-pixels.en.md"
FIGURE_NAME = "m1-background-pixels.png"
METHOD = "saved_spectra_geometry_only_background_pixels_vs_saved_line_window_joint_fits"


def select_background_pixel_mask(
    pixel_edges_m: ArrayLike,
    line_mask: ArrayLike,
    line_centers_m: ArrayLike,
    *,
    wavelength_bounds_m: tuple[float, float],
    line_clearance_m: float,
    detector_edge_margin_m: float,
    background_pixel_count: int,
    bad_pixel_indices: tuple[int, ...] = (),
    enabled: bool = True,
) -> BoolArray:
    """Select uniformly spaced candidate ranks using geometry, never observed counts.

    Entire pixels must lie in the wavelength interval and outside clearance
    bands of all modeled lines. 'Background' does not assert real-world line freedom.
    Disabled mode is the exact line-window ablation. Insufficient candidates fail.
    """
    edges = np.asarray(pixel_edges_m, dtype=np.float64)
    mask = np.asarray(line_mask, dtype=np.bool_)
    centers = np.asarray(line_centers_m, dtype=np.float64)
    if (
        edges.ndim != 1
        or edges.size < 3
        or mask.shape != (edges.size - 1,)
        or not np.all(np.isfinite(edges))
        or np.any(np.diff(edges) <= 0)
        or centers.ndim != 1
        or centers.size == 0
        or not np.all(np.isfinite(centers))
        or not np.all(np.isfinite(wavelength_bounds_m))
        or not 0 < wavelength_bounds_m[0] < wavelength_bounds_m[1]
        or not np.isfinite(line_clearance_m)
        or line_clearance_m <= 0
        or not np.isfinite(detector_edge_margin_m)
        or detector_edge_margin_m < 0
        or background_pixel_count < 1
        or int(background_pixel_count) != background_pixel_count
        or any(i < 0 or i >= mask.size for i in bad_pixel_indices)
    ):
        raise ValueError("invalid background-pixel geometry or count")
    if not enabled:
        return np.zeros_like(mask)
    lo = max(wavelength_bounds_m[0], edges[0] + detector_edge_margin_m)
    hi = min(wavelength_bounds_m[1], edges[-1] - detector_edge_margin_m)
    eligible = (edges[:-1] >= lo) & (edges[1:] <= hi) & ~mask
    for center in centers:
        eligible &= (edges[1:] <= center - line_clearance_m) | (
            edges[:-1] >= center + line_clearance_m
        )
    if bad_pixel_indices:
        eligible[np.asarray(bad_pixel_indices)] = False
    candidates = np.flatnonzero(eligible)
    if candidates.size < background_pixel_count:
        raise ValueError("insufficient background candidate pixels; count will not be reduced")
    ranks = np.rint(np.linspace(0, candidates.size - 1, background_pixel_count)).astype(np.int64)
    result = np.zeros_like(mask)
    result[candidates[ranks]] = True
    return result


def summarize_background_pixel_pairs(
    baseline_rows: list[dict[str, Any]],
    extended_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Use identical sample IDs; error summaries explicitly state eligible pair count."""
    ids = [x["sample_index"] for x in baseline_rows]
    if ids != [x["sample_index"] for x in extended_rows] or len(set(ids)) != len(ids):
        raise ValueError("background comparison pair topology differs")
    pairs = [
        (a, b)
        for a, b in zip(baseline_rows, extended_rows, strict=True)
        if a["noise_mode"] == "shot_read"
    ]
    if any(
        a["noise_mode"] != b["noise_mode"]
        for a, b in zip(baseline_rows, extended_rows, strict=True)
    ):
        raise ValueError("background comparison pair noise mode differs")
    available = [
        (a, b)
        for a, b in pairs
        if a["estimated_physical"] is not None and b["estimated_physical"] is not None
    ]
    summary: dict[str, Any] = {
        "noisy_pair_count": len(pairs),
        "both_have_estimate_count": len(available),
        "baseline_boundary_count": sum(a["status"] == "boundary_limited" for a, _ in pairs),
        "extended_boundary_count": sum(b["status"] == "boundary_limited" for _, b in pairs),
        "baseline_status_counts": {
            s: sum(a["status"] == s for a, _ in pairs)
            for s in sorted({a["status"] for a, _ in pairs})
        },
        "extended_status_counts": {
            s: sum(b["status"] == s for _, b in pairs)
            for s in sorted({b["status"] for _, b in pairs})
        },
    }
    for name, key, index in (
        ("absolute_temperature_relative_error", "relative_error_first_four", 0),
        ("absolute_response_error_fraction", "absolute_shape_error_fraction", 0),
        ("absolute_background_error_fraction", "absolute_shape_error_fraction", 1),
    ):
        for arm, position in (("baseline", 0), ("extended", 1)):
            summary[f"median_{name}_{arm}"] = (
                None
                if not available
                else float(np.median([abs(pair[position][key][index]) for pair in available]))
            )
    return summary


class M1BackgroundPixelsConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(min_length=1)
    source_joint_directory: Path
    background_pixels_enabled: bool
    background_wavelength_bounds_m: tuple[float, float]
    line_clearance_m: float = Field(gt=0.0)
    detector_edge_margin_m: float = Field(ge=0.0)
    background_pixel_count: int = Field(ge=1)

    @model_validator(mode="after")
    def finite_geometry(self) -> M1BackgroundPixelsConfig:
        lo, hi = self.background_wavelength_bounds_m
        if not np.all(np.isfinite([lo, hi, self.line_clearance_m, self.detector_edge_margin_m])):
            raise ValueError("background geometry must be finite")
        if not 0 < lo < hi:
            raise ValueError("background wavelength bounds must be positive and ordered")
        return self


def load_m1_background_pixels_config(path: str | Path) -> M1BackgroundPixelsConfig:
    return M1BackgroundPixelsConfig.model_validate(
        yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    )


@dataclass(frozen=True)
class BuiltM1BackgroundPixels:
    payload: dict[str, Any]
    arrays: dict[str, Any]


@dataclass(frozen=True)
class WrittenM1BackgroundPixels:
    directory: Path
    chinese_path: Path
    english_path: Path
    figure_path: Path


def _load_inputs(config_file: Path) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    config = load_m1_background_pixels_config(config_file)
    root = (config_file.parent / config.source_joint_directory).resolve()
    validate_m1_joint_response_background(root)
    payload = json.loads((root / SOURCE_MANIFEST_NAME).read_text(encoding="utf-8"))
    source = _load_source(payload["source_directory"])
    with np.load(root / SOURCE_ARRAYS_NAME, allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    atomic = load_atomic_snapshot(source.inputs["atomic_snapshot"]["path"])
    lines = match_line_selection(
        atomic.snapshot, load_line_selection(source.inputs["line_selection"]["path"])
    )
    centers = np.asarray([x.wavelength_nm * 1e-9 for x in lines])
    background = select_background_pixel_mask(
        source.model.pixel_edges_m,
        arrays["fit_mask"],
        centers,
        wavelength_bounds_m=config.background_wavelength_bounds_m,
        line_clearance_m=config.line_clearance_m,
        detector_edge_margin_m=config.detector_edge_margin_m,
        background_pixel_count=config.background_pixel_count,
        bad_pixel_indices=source.model.bad_pixel_indices,
        enabled=config.background_pixels_enabled,
    )
    selected = arrays["fit_mask"] | background
    indices = np.flatnonzero(selected)
    basis = BilinearContinuumBasis(
        tuple(payload["config"]["response_bounds"]),
        tuple(payload["config"]["background_bounds"]),
        arrays["corner_unit_signal_counts"][:, indices],
    )
    geometry = dict(
        config=config,
        root=root,
        background_mask=background,
        selected_mask=selected,
        indices=indices,
        forward=_make_forward(source, basis, pixel_indices=indices),
    )
    return source, payload, arrays, geometry


def build_m1_background_pixels(config_path: str | Path) -> BuiltM1BackgroundPixels:
    """Reuse every saved draw and baseline fit; fit only the declared extra-pixel arm."""
    config_file = Path(config_path).resolve()
    source, original, saved, geometry = _load_inputs(config_file)
    config, root, indices = geometry["config"], geometry["root"], geometry["indices"]
    forward = geometry["forward"]
    baseline = [dict(x) for x in original["fit_rows"] if x["arm"] == "joint_shapes"]
    extended: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    predictions = np.full((len(baseline), indices.size), np.nan)
    audits: list[dict[str, Any]] = []
    dark = source.model.dark_rate_counts_s * source.model.exposure_s
    for ci, record in enumerate(original["case_records"]):
        if record["status"] != "ready":
            audits.append(dict(case_id=record["case_id"], status="source_failed"))
            continue
        fast = forward(encode_joint_parameters(record["truth_physical"]))
        l2, active = _signal_agreement(
            saved["cpu_expected_counts"][ci, indices] - dark, fast - dark
        )
        if l2 > RELATIVE_L2_TOLERANCE or active > ACTIVE_MAX_RELATIVE_TOLERANCE:
            raise ValueError("selected-pixel backend exceeds recorded CPU golden tolerance")
        audits.append(
            dict(
                case_id=record["case_id"],
                status="within_tolerance",
                relative_l2=l2,
                active_max_relative=active,
                full_slice_max_absolute_difference_counts=float(
                    np.max(np.abs(fast - saved["fast_truth_counts"][ci, indices]))
                ),
            )
        )
    for si, prior in enumerate(baseline):
        if config.background_pixels_enabled:
            result = fit_joint_shape_observation(
                saved["sampled_counts"][si, indices],
                saved["sigma_counts"][si, indices],
                forward,
                original["lower_physical"],
                original["upper_physical"],
                original["initial_physical"],
                arm="joint_shapes",
                fixed_shapes=tuple(original["config"]["fixed_shapes"]),
                full_well_counts=source.model.full_well_counts,
                relative_solution_tolerance=original["config"]["relative_solution_tolerance"],
            )
            row = result["row"]
            row.update(
                sample_index=si,
                case_id=prior["case_id"],
                noise_mode=prior["noise_mode"],
                fit_origin="new_background_pixel_fit",
            )
            attempts.extend(dict(x, sample_index=si) for x in result["attempts"])
        else:
            row = dict(prior, fit_origin="reused_source_fit_background_disabled")
        truth = np.asarray(
            original["case_records"][original["sample_records"][si]["case_index"]]["truth_physical"]
        )
        estimate = row["estimated_physical"]
        row.update(
            relative_error_first_four=None,
            absolute_shape_error_fraction=None,
            line_window_chi_square=None,
            background_pixel_chi_square=None,
        )
        if estimate is not None:
            prediction = forward(encode_joint_parameters(estimate))
            predictions[si] = prediction
            row["relative_error_first_four"] = (
                (np.asarray(estimate[:4]) - truth[:4]) / truth[:4]
            ).tolist()
            row["absolute_shape_error_fraction"] = np.abs(
                np.asarray(estimate[4:]) - truth[4:]
            ).tolist()
            residual = (saved["sampled_counts"][si, indices] - prediction) / saved["sigma_counts"][
                si, indices
            ]
            on_line = saved["fit_mask"][indices]
            row["line_window_chi_square"] = float(residual[on_line] @ residual[on_line])
            row["background_pixel_chi_square"] = float(residual[~on_line] @ residual[~on_line])
        extended.append(row)
    inputs = [
        dict(
            label="source_joint_manifest",
            path=str(root / SOURCE_MANIFEST_NAME),
            sha256=file_sha256(root / SOURCE_MANIFEST_NAME),
        ),
        dict(
            label="source_joint_arrays",
            path=str(root / SOURCE_ARRAYS_NAME),
            sha256=file_sha256(root / SOURCE_ARRAYS_NAME),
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
        line_pixel_count=int(np.count_nonzero(saved["fit_mask"])),
        background_pixel_count=int(np.count_nonzero(geometry["background_mask"])),
        extended_pixel_count=indices.size,
        baseline_rows=baseline,
        extended_rows=extended,
        fit_attempts=attempts,
        backend_audits=audits,
        cpu_relative_l2_tolerance=RELATIVE_L2_TOLERANCE,
        cpu_active_max_relative_tolerance=ACTIVE_MAX_RELATIVE_TOLERANCE,
        summary=summarize_background_pixel_pairs(baseline, extended),
    )
    arrays = dict(
        pixel_centers_m=saved["pixel_centers_m"],
        line_mask=saved["fit_mask"],
        background_mask=geometry["background_mask"],
        selected_mask=geometry["selected_mask"],
        sampled_counts=saved["sampled_counts"],
        sigma_counts=saved["sigma_counts"],
        fitted_selected_counts=predictions,
    )
    return BuiltM1BackgroundPixels(payload, arrays)


def _markdown(payload: dict[str, Any], *, chinese: bool) -> str:
    lines = [
        "# 背景区像素对六参数联合拟合的影响"
        if chinese
        else "# Background-region pixels in six-parameter joint recovery",
        "",
        "复用上一轮全部谱图、噪声和谱线窗口拟合，只新增固定几何背景像素的联合拟合。"
        if chinese
        else "Reuse all saved spectra, noise draws and line-window fits; only the "
        "geometry-selected background-pixel arm is newly optimized.",
        "",
        f"{payload['line_pixel_count']} + {payload['background_pixel_count']} = "
        f"{payload['extended_pixel_count']} " + ("拟合像素。" if chinese else "fit pixels."),
        "背景开关关闭时直接复用原拟合，不新增优化。"
        if chinese
        else "When the background switch is off, reuse baseline fits without optimization.",
        "",
        "| 样本 | 案例 | 噪声 | 原状态 | 新状态 | 原温度误差 | 新温度误差 |"
        if chinese
        else "| Sample | Case | Noise | Baseline status | Extended status | Baseline T error | "
        "Extended T error |",
        "| --- | --- | --- | --- | --- | ---: | ---: |",
    ]
    for a, b in zip(payload["baseline_rows"], payload["extended_rows"], strict=True):
        ea = (
            "—"
            if a["estimated_physical"] is None
            else f"{100 * a['relative_error_first_four'][0]:+.2f}%"
        )
        eb = (
            "—"
            if b["estimated_physical"] is None
            else f"{100 * b['relative_error_first_four'][0]:+.2f}%"
        )
        lines.append(
            f"| {a['sample_index']} | {a['case_id']} | {a['noise_mode']} | "
            f"{a['status']} | {b['status']} | {ea} | {eb} |"
        )
    lines.extend(
        [
            "",
            "## 配对汇总" if chinese else "## Paired summary",
            "",
            "```json",
            json.dumps(payload["summary"], ensure_ascii=False, indent=2),
            "```",
            "",
            "不同像素集合的总 chi² 不直接比较。汇总保留所有状态，并仅在两臂均有估计的"
            "含噪配对中比较真值误差，明确报告其数量。像素选择不使用观察值或真值参数。"
            "背景区只远离已建模谱线，不保证真实光谱无杂线；六条含噪谱不支持总体精度结论。"
            "激发温度不是电子温度。"
            if chinese
            else "Total chi-square is not compared across unequal pixel sets. Every status is "
            "retained; truth-error summaries report the number of noisy pairs with estimates "
            "in both arms. Selection uses no observations or truth parameters. Background "
            "regions exclude modeled lines, not all possible real lines. Six noisy spectra "
            "do not establish population accuracy. Excitation temperature is not electron "
            "temperature.",
            "",
        ]
    )
    return "\n".join(lines)


def _figure(built: BuiltM1BackgroundPixels, path: Path) -> None:
    rows = [
        (a, b)
        for a, b in zip(built.payload["baseline_rows"], built.payload["extended_rows"], strict=True)
        if a["noise_mode"] == "shot_read"
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout="constrained")
    for ax, key, index, title, scale in zip(
        axes,
        (
            "relative_error_first_four",
            "absolute_shape_error_fraction",
            "absolute_shape_error_fraction",
        ),
        (0, 0, 1),
        (
            "Excitation-temperature error (%)",
            "Response error (fraction)",
            "Background error (fraction)",
        ),
        (100, 1, 1),
        strict=True,
    ):
        for a, b in rows:
            if a["estimated_physical"] is None or b["estimated_physical"] is None:
                continue
            ax.plot(
                [0, 1],
                [scale * abs(a[key][index]), scale * abs(b[key][index])],
                marker="o",
                linewidth=1.2,
                alpha=0.85,
                label=f"Sample {a['sample_index']}",
            )
        ax.set_xticks([0, 1], ["Line windows", "+ Background"])
        ax.set_ylabel(title)
        ax.grid(alpha=0.2)
        ax.set_xlim(-0.15, 1.15)
    axes[0].legend(fontsize=7)
    fig.suptitle("Same six noisy simulated spectra; paired errors, including boundary estimates")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def _check_inputs(payload: dict[str, Any]) -> None:
    if file_sha256(payload["config_path"]) != payload["config_sha256"] or any(
        file_sha256(x["path"]) != x["sha256"] for x in payload["input_records"]
    ):
        raise ValueError("background-pixel artifact input hash differs")


def write_m1_background_pixels(
    built: BuiltM1BackgroundPixels,
    output_directory: str | Path,
) -> WrittenM1BackgroundPixels:
    _check_inputs(built.payload)
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite background-pixel artifact: {root}")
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
    return WrittenM1BackgroundPixels(root, root / ZH_NAME, root / EN_NAME, root / FIGURE_NAME)


def validate_m1_background_pixels(directory: str | Path) -> None:
    """Replay geometry and predictions; never regenerate exposures or rerun optimizers."""
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256")
    if (
        checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or payload["method"] != METHOD
        or payload["schema_version"] != "1.0.0"
        or payload["validation_status"] != "simulation_assumptions_only"
        or set(payload["output_hashes"]) != {ARRAYS_NAME, ZH_NAME, EN_NAME, FIGURE_NAME}
        or any(file_sha256(root / name) != sha for name, sha in payload["output_hashes"].items())
    ):
        raise ValueError("background-pixel manifest or output hash differs")
    _check_inputs(payload)
    source, original, saved, geometry = _load_inputs(Path(payload["config_path"]))
    config, indices, forward = geometry["config"], geometry["indices"], geometry["forward"]
    baseline = [x for x in original["fit_rows"] if x["arm"] == "joint_shapes"]
    if (
        payload["config"] != config.model_dump(mode="json")
        or payload["baseline_rows"] != baseline
        or [x["sample_index"] for x in payload["extended_rows"]]
        != [x["sample_index"] for x in baseline]
        or payload["summary"]
        != summarize_background_pixel_pairs(baseline, payload["extended_rows"])
        or payload["line_pixel_count"] != int(np.count_nonzero(saved["fit_mask"]))
        or payload["background_pixel_count"] != int(np.count_nonzero(geometry["background_mask"]))
        or payload["extended_pixel_count"] != indices.size
    ):
        raise ValueError("background-pixel source rows or paired summary differs")
    dark = source.model.dark_rate_counts_s * source.model.exposure_s
    if len(payload["backend_audits"]) != len(original["case_records"]):
        raise ValueError("background-pixel backend inventory differs")
    for ci, (record, audit) in enumerate(
        zip(original["case_records"], payload["backend_audits"], strict=True)
    ):
        if record["status"] != "ready":
            if audit != dict(case_id=record["case_id"], status="source_failed"):
                raise ValueError("background-pixel failed source audit differs")
            continue
        fast = forward(encode_joint_parameters(record["truth_physical"]))
        l2, active = _signal_agreement(
            saved["cpu_expected_counts"][ci, indices] - dark, fast - dark
        )
        difference = float(np.max(np.abs(fast - saved["fast_truth_counts"][ci, indices])))
        if (
            audit["case_id"] != record["case_id"]
            or audit["status"] != "within_tolerance"
            or l2 > RELATIVE_L2_TOLERANCE
            or active > ACTIVE_MAX_RELATIVE_TOLERANCE
            or difference > 1e-9
            or not np.allclose(
                [l2, active, difference],
                [
                    audit["relative_l2"],
                    audit["active_max_relative"],
                    audit["full_slice_max_absolute_difference_counts"],
                ],
                rtol=1e-10,
                atol=1e-12,
            )
        ):
            raise ValueError("background-pixel CPU or full-slice audit differs")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        expected = dict(
            pixel_centers_m=saved["pixel_centers_m"],
            line_mask=saved["fit_mask"],
            background_mask=geometry["background_mask"],
            selected_mask=geometry["selected_mask"],
            sampled_counts=saved["sampled_counts"],
            sigma_counts=saved["sigma_counts"],
        )
        if (
            set(arrays.files) != {*expected, "fitted_selected_counts"}
            or arrays["fitted_selected_counts"].shape != (len(baseline), indices.size)
            or any(not np.array_equal(arrays[k], v, equal_nan=True) for k, v in expected.items())
        ):
            raise ValueError("background-pixel geometry or reused observation differs")
        for row in payload["extended_rows"]:
            si = row["sample_index"]
            prior = baseline[si]
            if (
                row["case_id"] != prior["case_id"]
                or row["noise_mode"] != prior["noise_mode"]
                or row["arm"] != "joint_shapes"
            ):
                raise ValueError("background-pixel fit source binding differs")
            row_attempts = [x for x in payload["fit_attempts"] if x["sample_index"] == si]
            if config.background_pixels_enabled:
                skipped = row["status"] in {"sample_failed", "saturated_fit_pixel"}
                if (
                    row["fit_origin"] != "new_background_pixel_fit"
                    or len(row_attempts) != (0 if skipped else len(original["initial_physical"]))
                    or [x["attempt_index"] for x in row_attempts] != list(range(len(row_attempts)))
                ):
                    raise ValueError("background-pixel optimizer attempt inventory differs")
                successes = [x for x in row_attempts if x["status"] == "success"]
                if len(successes) != row["successful_attempts"]:
                    raise ValueError("background-pixel success count differs")
                if successes:
                    best = min(successes, key=lambda x: x["data_chi_square"])
                    boundary = bool(any(best["active_bounds"]))
                    solutions = [np.asarray(x["encoded_parameters"]) for x in successes]
                    lo = encode_joint_parameters(original["lower_physical"])
                    hi = encode_joint_parameters(original["upper_physical"])
                    scales = np.r_[np.ones(4), hi[4:] - lo[4:]]
                    separation = max(
                        (
                            float(np.max(np.abs(a - b) / scales))
                            for a in solutions
                            for b in solutions
                        ),
                        default=0.0,
                    )
                    inconsistent = separation > original["config"]["relative_solution_tolerance"]
                    status = (
                        "boundary_limited"
                        if boundary
                        else "inconsistent_solutions"
                        if inconsistent
                        else "converged"
                    )
                    if (
                        best["attempt_index"] != row["best_attempt_index"]
                        or row["status"] != status
                        or row["best_on_boundary"] != boundary
                        or row["inconsistent_solutions"] != inconsistent
                        or not np.isclose(separation, row["maximum_scaled_solution_separation"])
                        or not np.allclose(
                            decode_joint_parameters(best["encoded_parameters"]),
                            row["estimated_physical"],
                            rtol=1e-12,
                            atol=0.0,
                        )
                    ):
                        raise ValueError("background-pixel best attempt or fit status differs")
            elif (
                row_attempts
                or row["fit_origin"] != "reused_source_fit_background_disabled"
                or row["estimated_physical"] != prior["estimated_physical"]
                or row["status"] != prior["status"]
            ):
                raise ValueError("disabled background-pixel arm must reuse baseline")
            estimate = row["estimated_physical"]
            if estimate is None:
                if row["status"] not in {
                    "sample_failed",
                    "saturated_fit_pixel",
                    "fit_failed",
                } or not np.all(np.isnan(arrays["fitted_selected_counts"][si])):
                    raise ValueError("failed background-pixel fit has finite prediction")
                continue
            truth = np.asarray(
                original["case_records"][original["sample_records"][si]["case_index"]][
                    "truth_physical"
                ]
            )
            if (
                np.any(np.asarray(estimate) < np.asarray(original["lower_physical"]))
                or np.any(np.asarray(estimate) > np.asarray(original["upper_physical"]))
                or not np.allclose(
                    (np.asarray(estimate[:4]) - truth[:4]) / truth[:4],
                    row["relative_error_first_four"],
                    rtol=1e-10,
                    atol=1e-12,
                )
                or not np.allclose(
                    np.abs(np.asarray(estimate[4:]) - truth[4:]),
                    row["absolute_shape_error_fraction"],
                    rtol=1e-10,
                    atol=1e-12,
                )
            ):
                raise ValueError("background-pixel truth error or bounds differs")
            prediction = forward(encode_joint_parameters(estimate))
            residual = (saved["sampled_counts"][si, indices] - prediction) / saved["sigma_counts"][
                si, indices
            ]
            on_line = saved["fit_mask"][indices]
            chi_values = (
                float(residual @ residual),
                float(residual[on_line] @ residual[on_line]),
                float(residual[~on_line] @ residual[~on_line]),
            )
            if not np.allclose(
                prediction, arrays["fitted_selected_counts"][si], rtol=1e-12, atol=1e-9
            ) or not np.allclose(
                chi_values,
                [
                    row["data_chi_square"],
                    row["line_window_chi_square"],
                    row["background_pixel_chi_square"],
                ],
                rtol=1e-10,
                atol=1e-8,
            ):
                raise ValueError("background-pixel prediction or chi-square replay differs")
