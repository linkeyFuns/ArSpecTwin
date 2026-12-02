"""Offline spectrum demo from saved M1 results; no sampling or optimization."""

from __future__ import annotations

import csv
import html
import io
import json
import shutil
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
from arspectwin.infer.m1_background_pixels import FIGURE_NAME as BACKGROUND_FIGURE
from arspectwin.infer.m1_joint_response_background import (
    _canonical,
    _make_forward,
    encode_joint_parameters,
)
from arspectwin.infer.m1_response_prior import (
    ARRAYS_NAME as PRIOR_ARRAYS,
)
from arspectwin.infer.m1_response_prior import (
    FIGURE_NAME as PRIOR_FIGURE,
)
from arspectwin.infer.m1_response_prior import (
    MANIFEST_NAME as PRIOR_MANIFEST,
)
from arspectwin.infer.m1_response_prior import (
    _load_saved_context,
    validate_m1_response_prior,
)
from arspectwin.instrument.bilinear_continuum import BilinearContinuumBasis
from arspectwin.schemas import StrictModel

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MANIFEST_NAME = "m1-simulation-demo.manifest.json"
ARRAYS_NAME = "m1-simulation-demo.npz"
METHOD = "saved_results_full_detector_replay_without_refitting"
REPLAY_RTOL = 1e-12
REPLAY_ATOL_COUNTS = 1e-9
FloatArray = NDArray[np.float64]


class M1SimulationDemoConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    demo_id: str = Field(min_length=1)
    source_response_prior_directory: Path
    displayed_sample_indices: tuple[int, ...] = Field(min_length=1)
    plot_wavelength_bounds_m: tuple[float, float]
    focus_wavelength_bounds_m: tuple[float, float]

    @model_validator(mode="after")
    def check_display(self) -> M1SimulationDemoConfig:
        indices = self.displayed_sample_indices
        if min(indices) < 0 or len(set(indices)) != len(indices):
            raise ValueError("displayed sample indices must be nonnegative and unique")
        lo, hi = self.plot_wavelength_bounds_m
        a, b = self.focus_wavelength_bounds_m
        if not np.isfinite([lo, hi, a, b]).all() or not 0 < lo < hi:
            raise ValueError("plot bounds must be finite increasing SI wavelengths")
        if not lo <= a < b <= hi:
            raise ValueError("focus bounds must lie inside plot bounds")
        return self


def prepare_demo_predictions(
    payload: dict[str, Any],
    pixel_centers_m: FloatArray,
    selected_mask: NDArray[np.bool_],
    saved_selected_counts: FloatArray,
    full_prediction: Callable[[list[float]], FloatArray],
    *,
    sample_count: int,
) -> FloatArray:
    """Retain every sample/arm slot, including failed fits as NaN, without fitting."""
    arms = payload["arm_order"]
    pixel = np.asarray(pixel_centers_m)
    mask = np.asarray(selected_mask)
    if pixel.ndim != 1 or mask.shape != pixel.shape or mask.dtype != np.bool_:
        raise ValueError("invalid detector pixel axis or selected mask")
    if not arms or len(set(arms)) != len(arms):
        raise ValueError("invalid arm inventory")
    expected = [(si, arm) for si in range(sample_count) for arm in arms]
    rows = payload["fit_rows"]
    if [(row["sample_index"], row["prior_arm"]) for row in rows] != expected:
        raise ValueError("fit inventory must contain every sample/arm exactly once in order")
    shape = (sample_count, len(arms), int(mask.sum()))
    if saved_selected_counts.shape != shape:
        raise ValueError("saved fit curve inventory shape mismatch")
    curves = np.full((sample_count, len(arms), pixel.size), np.nan)
    for i, row in enumerate(rows):
        si, ai = divmod(i, len(arms))
        physical = row["estimated_physical"]
        if physical is None:
            if not np.isnan(saved_selected_counts[si, ai]).all():
                raise ValueError("failed fit must retain NaN saved curves")
            continue
        if len(physical) != 6 or not np.isfinite(physical).all():
            raise ValueError("invalid saved physical parameter vector")
        curve = np.asarray(full_prediction(physical), dtype=np.float64)
        if curve.shape != pixel.shape or not np.isfinite(curve).all():
            raise ValueError("full-detector prediction is invalid")
        if not np.allclose(
            curve[mask],
            saved_selected_counts[si, ai],
            rtol=REPLAY_RTOL,
            atol=REPLAY_ATOL_COUNTS,
        ):
            raise ValueError("full-detector replay does not match saved fit pixels")
        curves[si, ai] = curve
    return curves


@dataclass(frozen=True)
class BuiltM1SimulationDemo:
    payload: dict[str, Any]
    arrays: dict[str, Any]


def build_m1_simulation_demo(config_path: str | Path) -> BuiltM1SimulationDemo:
    config_file = Path(config_path).resolve()
    config = M1SimulationDemoConfig.model_validate(
        yaml.safe_load(config_file.read_text(encoding="utf-8"))
    )
    root = (config_file.parent / config.source_response_prior_directory).resolve()
    validate_m1_response_prior(root)
    prior = json.loads((root / PRIOR_MANIFEST).read_text(encoding="utf-8"))
    ctx = _load_saved_context(Path(prior["config_path"]))
    original, saved = ctx["original"], ctx["saved"]
    with np.load(root / PRIOR_ARRAYS, allow_pickle=False) as npz:
        arrays = {key: npz[key].copy() for key in npz.files}
    if max(config.displayed_sample_indices) >= arrays["sampled_counts"].shape[0]:
        raise ValueError("display sample index outside saved inventory")
    pixels = arrays["pixel_centers_m"]
    for bounds in (config.plot_wavelength_bounds_m, config.focus_wavelength_bounds_m):
        if not np.any((pixels >= bounds[0]) & (pixels <= bounds[1])):
            raise ValueError("display window contains no detector pixels")
    basis = BilinearContinuumBasis(
        tuple(original["config"]["response_bounds"]),
        tuple(original["config"]["background_bounds"]),
        saved["corner_unit_signal_counts"],
    )
    forward = _make_forward(ctx["source"], basis)
    arrays["fitted_counts"] = prepare_demo_predictions(
        prior,
        pixels,
        arrays["selected_mask"],
        arrays["fitted_selected_counts"],
        lambda physical: forward(encode_joint_parameters(physical)),
        sample_count=len(original["sample_records"]),
    )
    arrays["cpu_expected_counts"] = saved["cpu_expected_counts"].copy()
    arrays["sample_case_index"] = np.asarray(
        [row["case_index"] for row in original["sample_records"]], dtype=np.int64
    )
    arrays["background_mask"] = ctx["geometry"]["background_mask"].copy()
    sources = [
        dict(role="demo_config", path=str(config_file), sha256=file_sha256(config_file)),
        dict(
            role="response_prior_manifest",
            path=str(root / PRIOR_MANIFEST),
            sha256=file_sha256(root / PRIOR_MANIFEST),
        ),
        dict(
            role="response_prior_arrays",
            path=str(root / PRIOR_ARRAYS),
            sha256=file_sha256(root / PRIOR_ARRAYS),
        ),
        *[dict(role=role, **record) for role, record in ctx["source"].inputs.items()],
    ]
    ablations = [
        dict(
            file="ablation-background-pixels.png",
            source_path=str(ctx["root"] / BACKGROUND_FIGURE),
            sha256=file_sha256(ctx["root"] / BACKGROUND_FIGURE),
            kind="background_pixels",
        ),
        dict(
            file="ablation-response-prior.png",
            source_path=str(root / PRIOR_FIGURE),
            sha256=file_sha256(root / PRIOR_FIGURE),
            kind="response_prior",
        ),
    ]
    cases = [
        dict(
            file=f"spectrum-{si:03d}.png",
            sample_index=si,
            case_id=original["sample_records"][si]["case_id"],
            sample_status=original["sample_records"][si]["status"],
        )
        for si in config.displayed_sample_indices
    ]
    payload = dict(
        schema_version="1.0.0",
        package_version=__version__,
        method=METHOD,
        demo_id=config.demo_id,
        config_path=str(config_file),
        config=config.model_dump(mode="json"),
        source_records=sources,
        source_response_prior_directory=str(root),
        sample_count=len(original["sample_records"]),
        fit_row_count=len(prior["fit_rows"]),
        detector_pixel_count=pixels.size,
        fit_pixel_count=prior["fit_pixel_count"],
        sample_records=original["sample_records"],
        case_records=original["case_records"],
        fit_rows=prior["fit_rows"],
        fit_attempts=prior["fit_attempts"],
        arm_order=prior["arm_order"],
        summary_by_arm=prior["summary_by_arm"],
        summary_by_case=prior["summary_by_case"],
        backend_audits=prior["backend_audits"],
        case_figures=cases,
        ablation_figures=ablations,
        curve_replay_tolerance=dict(rtol=REPLAY_RTOL, atol_counts=REPLAY_ATOL_COUNTS),
        new_optimizer_attempt_count=0,
        new_noise_draw_count=0,
        scope="saved M1 Ar I selected-line simulation; not a complete plasma OES model",
        display_selection="configuration-fixed sample indices; no fit-quality selection",
    )
    return BuiltM1SimulationDemo(payload, arrays)


def _local_asset(value: str) -> str:
    if Path(value).name != value or ":" in value or "/" in value or "\\" in value:
        raise ValueError("demo assets must be local file names")
    return html.escape(value, quote=True)


def render_demo_html(payload: dict[str, Any], *, chinese: bool) -> str:
    """Portable, script-free report with escaped labels and relative local assets."""
    title = "Ar I 光谱模拟演示" if chinese else "Ar I spectrum simulation demo"
    intro = (
        "上图对照 CPU 无噪声期望与含噪观测；中图比较保存参数重建的拟合曲线；"
        "下图仅在实际拟合像素显示 (观测−模型)/sigma。纵轴是探测器计数，不是源端辐亮度。"
        if chinese
        else "Top: CPU noise-off expectation versus noisy observation. Middle: fit curves replayed "
        "from saved parameters. Bottom: (observation−model)/sigma on fitted pixels only. "
        "The ordinate is detector counts, not source radiance."
    )
    scope = (
        "这是选定 Ar I 谱线、假设仪器和背景的 M1 模拟，不是完整等离子体发射谱。"
        "拟合温度为激发温度，不能解释为电子温度。先验是模拟假设，不是标定数据。"
        "峰附近曲线相似不代表参数可唯一确定。"
        if chinese
        else "This M1 simulation uses selected Ar I lines and assumed instrument/background "
        "models, "
        "not a complete plasma emission spectrum. The fitted temperature is excitation "
        "temperature, not electron temperature. Priors are simulation assumptions, not "
        "calibration data. Similar peak fits do not imply unique parameters."
    )
    sections = []
    for case in payload["case_figures"]:
        label = html.escape(
            f"{case['case_id']} · sample {case['sample_index']} · {case['sample_status']}"
        )
        sections.append(
            f'<section><h2>{label}</h2><img src="{_local_asset(case["file"])}" '
            f'alt="{label}" loading="lazy"></section>'
        )
    for ablation in payload["ablation_figures"]:
        label = html.escape(ablation["kind"])
        sections.append(
            f"<section><h2>{label}</h2><img "
            f'src="{_local_asset(ablation["file"])}" alt="{label}"></section>'
        )
    table = []
    for row in payload["fit_rows"]:
        physical = row["estimated_physical"]
        values = [
            row["sample_index"],
            row["case_id"],
            row["prior_arm"],
            row["status"],
            "—" if physical is None else f"{physical[0]:.6g}",
            "—" if physical is None else f"{physical[4]:+.6g}",
            "—" if physical is None else f"{physical[5]:+.6g}",
        ]
        table.append("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in values) + "</tr>")
    other = "index.en.html" if chinese else "index.zh.html"
    summary = "m1-simulation-demo.zh.md" if chinese else "m1-simulation-demo.en.md"
    return f'''<!doctype html>
<html lang="{"zh-CN" if chinese else "en"}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#edf1f5;color:#203244;font:16px/1.7 system-ui,sans-serif}}
main{{max-width:1200px;margin:auto;padding:32px}}section{{background:white;padding:24px;
margin:24px 0;border:1px solid #d6dfe7;border-radius:6px}}img{{width:100%;height:auto}}
h1,h2{{font-weight:600}}h2{{font-size:21px}}a{{color:#14678a}}table{{width:100%;
border-collapse:collapse;font-size:14px}}td,th{{padding:7px;border-bottom:1px solid #d6dfe7;
text-align:left}}.scroll{{overflow-x:auto}}.note{{border-left:4px solid #14678a;padding-left:16px}}
</style></head><body><main><h1>{title}</h1><p>{html.escape(payload["demo_id"])}</p>
<p>{payload["sample_count"]} samples · {payload["fit_row_count"]} fit rows ·
{payload["fit_pixel_count"]} fitted pixels</p><p>{intro}</p><p class="note">{scope}</p>
<p><a href="{other}">{"English" if chinese else "中文"}</a> ·
<a href="{summary}">{"说明" if chinese else "Summary"}</a> ·
<a href="fit-summary.csv">CSV</a> · <a href="{ARRAYS_NAME}">NPZ</a> ·
<a href="{MANIFEST_NAME}">{"来源与状态" if chinese else "Provenance and statuses"}</a></p>
{"".join(sections)}<section><h2>{"完整拟合状态" if chinese else "Complete fit inventory"}</h2>
<div class="scroll"><table><thead><tr><th>Sample</th><th>Case</th><th>Arm</th><th>Status</th>
<th>T_exc / eV</th><th>r / fraction</th><th>b / fraction</th></tr></thead>
<tbody>{"".join(table)}</tbody></table></div></section></main></body></html>'''


def _markdown(payload: dict[str, Any], *, chinese: bool) -> str:
    text = (
        "# 光谱模拟演示包\n\n"
        "打开 `index.zh.html`。图中依次显示无噪声 CPU 期望、含噪观测、拟合曲线与拟合像素残差。"
        "全波段采用对称对数纵轴；局部峰采用线性纵轴。波长显示为 nm，存储为 m。\n\n"
        "展示样本按配置预先指定，不按误差挑选。全部样本、失败状态和全部先验臂均保留。"
        "失败拟合的数组槽为 NaN，状态表说明原因。拟合曲线只重建，不重新拟合或抽样。\n\n"
        "`fit-summary.csv` 保存六参数、状态、数据/先验/总目标；"
        "NPZ 保存完整像素轴、观测、拟合权重 sigma_counts、CPU 期望、掩码、全像素拟合曲线。"
        "sigma_counts 是上游拟合采用的权重，不是参数置信区间。\n\n"
        "模型范围是选定 Ar I 谱线与背景，并非所有物种/谱线的完整 OES。"
        "温度是激发温度，不是电子温度。先验来自模拟配置，不能当作标定证据。"
        "无噪声真值仅用于模拟对照，不进入拟合目标。曲线重合不能替代参数可辨识性判断。\n\n"
        if chinese
        else "# Spectrum simulation demo bundle\n\n"
        "Open `index.en.html`. Panels show CPU noise-off expectations, noisy observations, "
        "replayed fits and residuals on fitted pixels. The overview uses a symmetric-log "
        "ordinate; the local peak panel is linear. "
        "Wavelengths are displayed in nm, stored in m.\n\n"
        "Displayed indices are fixed in configuration, not selected by recovery error. "
        "All samples, failure statuses and prior arms are retained. Failed fits occupy NaN "
        "array slots with explicit status records. No refitting or sampling occurs.\n\n"
        "`fit-summary.csv` retains six parameters, status and data/prior/total objectives. "
        "NPZ retains pixel axes, observations, fitting weights sigma_counts, CPU expectations, "
        "masks and full-pixel fit curves. sigma_counts is the upstream fitting weight, "
        "not a parameter confidence interval.\n\n"
        "The model covers selected Ar I lines and background, not a complete multi-species "
        "OES spectrum. Temperature is excitation temperature, not electron temperature. "
        "Priors are simulation assumptions, not calibration evidence. Noise-off truth is "
        "a simulation reference and is not part of the fitting objective. Curve agreement "
        "does not establish parameter identifiability.\n\n"
    )
    text += f"Samples: {payload['sample_count']}; fit rows: {payload['fit_row_count']}; "
    text += (
        f"detector pixels: {payload['detector_pixel_count']}; "
        f"fit pixels: {payload['fit_pixel_count']}.\n\n"
    )
    text += (
        "```json\n"
        + json.dumps(payload["summary_by_arm"], ensure_ascii=False, indent=2)
        + "\n```\n"
    )
    return text


def _spectrum_figure(built: BuiltM1SimulationDemo, si: int, path: Path) -> None:
    p, a = built.payload, built.arrays
    sample = p["sample_records"][si]
    wavelength_nm = a["pixel_centers_m"] * 1e9
    expected = a["cpu_expected_counts"][sample["case_index"]]
    observed = a["sampled_counts"][si]
    fig, axes = plt.subplots(3, 1, figsize=(12, 9), constrained_layout=True)
    axes[0].plot(wavelength_nm, observed, color="#9babb8", lw=0.7, label="Noisy observation")
    axes[0].plot(wavelength_nm, expected, color="#203e58", lw=1, label="CPU noise-off expectation")
    axes[0].set_yscale("symlog", linthresh=10)
    axes[0].set_xlim(np.asarray(p["config"]["plot_wavelength_bounds_m"]) * 1e9)
    axes[0].set_ylabel("Detector counts (symlog)")
    axes[0].legend(loc="upper right", fontsize=9)
    axes[1].plot(wavelength_nm, expected, color="#203e58", lw=2, label="CPU noise-off")
    axes[1].plot(wavelength_nm, observed, ".", color="#8596a5", ms=2, label="Observation")
    focus = np.asarray(p["config"]["focus_wavelength_bounds_m"]) * 1e9
    axes[1].set_xlim(focus)
    in_focus = (wavelength_nm >= focus[0]) & (wavelength_nm <= focus[1])
    finite = np.concatenate([expected[in_focus], observed[in_focus]])
    finite = finite[np.isfinite(finite)]
    if finite.size:
        axes[1].set_ylim(min(0.0, float(finite.min())), float(finite.max()) * 1.1 + 1)
    mask = a["selected_mask"]
    colors = ("#008078", "#ac7137", "#795eaa", "#b45064")
    for ai, arm in enumerate(p["arm_order"]):
        curve = a["fitted_counts"][si, ai]
        if not np.isfinite(curve).any():
            continue
        color = colors[ai % len(colors)]
        axes[1].plot(
            wavelength_nm,
            curve,
            color=color,
            lw=1.2,
            linestyle=("-", "--", ":", "-.")[ai % 4],
            label=arm,
        )
        residual = (observed[mask] - curve[mask]) / a["sigma_counts"][si, mask]
        axes[2].plot(wavelength_nm[mask], residual, ".", ms=3, color=color, label=arm)
    axes[1].set_ylabel("Detector counts (linear)")
    axes[1].legend(loc="upper right", fontsize=9)
    axes[2].axhline(0, color="#203e58", lw=0.7)
    axes[2].set_xlim(axes[0].get_xlim())
    axes[2].set_ylabel("(Observation - fit) / sigma")
    axes[2].legend(loc="upper right", fontsize=9)
    for ax in axes:
        ax.set_xlabel("Wavelength / nm")
        ax.grid(alpha=0.15)
    truth = p["case_records"][sample["case_index"]]["truth_physical"]
    fig.suptitle(
        f"Ar I M1 | {sample['case_id']} | sample {si} | {sample['noise_mode']}\n"
        f"T_exc = {truth[0]:.4g} eV, r = {truth[4]:+.3f}, b = {truth[5]:+.3f} "
        "(simulation truth)",
        fontsize=13,
    )
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _fit_csv(payload: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    names = [
        "sample_index",
        "case_id",
        "noise_mode",
        "prior_arm",
        "status",
        "T_exc_eV",
        "upper_column_density_m2",
        "intrinsic_sigma_m",
        "continuum_W_m2_sr_m",
        "response_tilt_fraction",
        "background_slope_fraction",
        "data_chi_square",
        "prior_chi_square",
        "objective_chi_square",
    ]
    writer = csv.writer(stream)
    writer.writerow(names)
    for row in payload["fit_rows"]:
        physical = row["estimated_physical"]
        writer.writerow(
            [row[k] for k in names[:5]]
            + ([""] * 6 if physical is None else physical)
            + [row[k] for k in names[-3:]]
        )
    return stream.getvalue()


def write_m1_simulation_demo(built: BuiltM1SimulationDemo, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("demo output directory already exists; use a new directory")
    p = built.payload
    for source in [*p["source_records"], *p["ablation_figures"]]:
        if file_sha256(source.get("path", source.get("source_path"))) != source["sha256"]:
            raise ValueError("demo source changed after build")
    root.mkdir(parents=True)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / "fit-summary.csv").write_text(_fit_csv(p), encoding="utf-8-sig", newline="")
    for case in p["case_figures"]:
        _spectrum_figure(built, case["sample_index"], root / case["file"])
    for ablation in p["ablation_figures"]:
        shutil.copyfile(ablation["source_path"], root / ablation["file"])
    for language, chinese in (("zh", True), ("en", False)):
        (root / f"index.{language}.html").write_text(
            render_demo_html(p, chinese=chinese), encoding="utf-8"
        )
        (root / f"m1-simulation-demo.{language}.md").write_text(
            _markdown(p, chinese=chinese), encoding="utf-8"
        )
    manifest = dict(
        p,
        output_hashes={
            path.name: file_sha256(path) for path in sorted(root.iterdir()) if path.is_file()
        },
    )
    (root / MANIFEST_NAME).write_bytes(_canonical(manifest) + b"\n")
    return root


def validate_m1_simulation_demo(directory: str | Path) -> None:
    """Check saved bundle and replay its curves; never call an optimizer or draw noise."""
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    expected = build_m1_simulation_demo(payload["config_path"])
    hashes = payload.pop("output_hashes")
    if payload != expected.payload:
        raise ValueError("demo manifest differs from source inventory")
    required = {
        ARRAYS_NAME,
        "fit-summary.csv",
        "index.zh.html",
        "index.en.html",
        "m1-simulation-demo.zh.md",
        "m1-simulation-demo.en.md",
        *[r["file"] for r in payload["case_figures"]],
        *[r["file"] for r in payload["ablation_figures"]],
    }
    if set(hashes) != required:
        raise ValueError("demo output inventory mismatch")
    if any(file_sha256(root / _local_asset(name)) != digest for name, digest in hashes.items()):
        raise ValueError("demo output hash mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        if set(arrays.files) != set(expected.arrays):
            raise ValueError("demo array inventory mismatch")
        for name, value in expected.arrays.items():
            if not np.array_equal(arrays[name], value, equal_nan=True):
                raise ValueError(f"demo saved array mismatch: {name}")
    for language, chinese in (("zh", True), ("en", False)):
        if (root / f"index.{language}.html").read_text(encoding="utf-8") != render_demo_html(
            payload, chinese=chinese
        ):
            raise ValueError("demo HTML content mismatch")
        if (root / f"m1-simulation-demo.{language}.md").read_text(encoding="utf-8") != _markdown(
            expected.payload, chinese=chinese
        ):
            raise ValueError("demo Markdown content mismatch")
    with (root / "fit-summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        if stream.read() != _fit_csv(payload):
            raise ValueError("demo CSV content mismatch")
    for ablation in payload["ablation_figures"]:
        if file_sha256(root / ablation["file"]) != ablation["sha256"]:
            raise ValueError("copied ablation figure differs from source")
