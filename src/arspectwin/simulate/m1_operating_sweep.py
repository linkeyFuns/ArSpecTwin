"""Configuration-driven M1 CPU spectra and detector draws; no inverse fitting."""

from __future__ import annotations

import csv
import html
import io
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_joint_response_background import PARAMETER_ORDER, _canonical
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_source_background_noise import sample_m1_detector_counts
from arspectwin.instrument import (
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST
from arspectwin.simulate.m1_simulation_demo import _local_asset, validate_m1_simulation_demo
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_spectrum

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
Evaluator = Callable[[list[float], GeneralSpectrometerModel], tuple[FloatArray, FloatArray]]
MANIFEST_NAME = "m1-operating-sweep.manifest.json"
ARRAYS_NAME = "m1-operating-sweep.npz"
METHOD = "new_cpu_operating_scenarios_with_seeded_detector_draws_without_fitting"
FACTOR_FIELDS = (
    "temperature_factor",
    "column_density_factor",
    "width_factor",
    "background_amplitude_factor",
    "exposure_factor",
)


class M1OperatingScenario(StrictModel):
    scenario_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$", max_length=64)
    group: Literal[
        "reference", "temperature", "column_density", "width", "exposure", "stress", "joint"
    ]
    temperature_factor: float = Field(default=1.0, gt=0.0)
    column_density_factor: float = Field(default=1.0, gt=0.0)
    width_factor: float = Field(default=1.0, gt=0.0)
    background_amplitude_factor: float = Field(default=1.0, ge=0.0)
    exposure_factor: float = Field(default=1.0, gt=0.0)
    response_tilt_fraction: float | None = Field(default=None, gt=-1.0, lt=1.0)
    background_slope_fraction: float | None = Field(default=None, gt=-1.0, lt=1.0)

    @model_validator(mode="after")
    def finite_factors(self) -> M1OperatingScenario:
        if not np.isfinite([getattr(self, key) for key in FACTOR_FIELDS]).all():
            raise ValueError("scenario factors must be finite")
        return self


class M1OperatingSweepConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    sweep_id: str = Field(min_length=1)
    source_demo_directory: Path
    source_case_id: str = Field(min_length=1)
    scenarios: tuple[M1OperatingScenario, ...] = Field(min_length=1, max_length=257)
    random_seed: int = Field(ge=0, le=2**32 - 1)
    noisy_replicates: int = Field(ge=0, le=8)
    grid_relative_tolerance: float = Field(gt=0, le=1e-3)
    plot_wavelength_bounds_m: tuple[float, float]
    focus_wavelength_bounds_m: tuple[float, float]

    @model_validator(mode="after")
    def fixed_reference(self) -> M1OperatingSweepConfig:
        ids = [case.scenario_id for case in self.scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("scenario IDs must be unique")
        first = self.scenarios[0]
        if first.group != "reference" or any(getattr(first, key) != 1.0 for key in FACTOR_FIELDS):
            raise ValueError("first scenario must be an unchanged reference")
        if first.response_tilt_fraction is not None or first.background_slope_fraction is not None:
            raise ValueError("first reference cannot override source shapes")
        lo, hi = self.plot_wavelength_bounds_m
        a, b = self.focus_wavelength_bounds_m
        if not np.isfinite([lo, hi, a, b, self.grid_relative_tolerance]).all():
            raise ValueError("bounds/tolerances must be finite")
        if not 0 < lo <= a < b <= hi or lo == hi:
            raise ValueError("focus window must lie within positive SI plot bounds")
        return self


@dataclass(frozen=True)
class BuiltM1OperatingSweep:
    payload: dict[str, Any]
    arrays: dict[str, Any]


def _physical(base: list[float], scenario: M1OperatingScenario) -> list[float]:
    values = list(base)
    for index, key in enumerate(FACTOR_FIELDS[:4]):
        values[index] *= getattr(scenario, key)
    if scenario.response_tilt_fraction is not None:
        values[4] = scenario.response_tilt_fraction
    if scenario.background_slope_fraction is not None:
        values[5] = scenario.background_slope_fraction
    return values


def _numerics(
    coarse: FloatArray, fine: FloatArray, dark: float, tolerance: float, full_well: float
) -> dict[str, Any]:
    if coarse.shape != fine.shape or not np.isfinite([coarse, fine]).all() or np.any(fine < 0):
        raise ValueError("invalid CPU expected-count arrays")
    signal = fine - dark
    norm = float(np.linalg.norm(signal))
    if norm <= 0 or not np.isfinite(norm):
        raise ValueError("zero or invalid CPU signal norm")
    error = float(np.linalg.norm(coarse - fine) / norm)
    if not np.isfinite(error) or np.any(coarse < 0):
        raise ValueError("invalid coarse-grid count error")
    saturated = int(np.count_nonzero(fine >= full_well))
    return dict(
        status="grid_qc_failed"
        if error > tolerance
        else "saturation_limited"
        if saturated
        else "ready",
        coarse_fine_relative_l2=error,
        saturated_pixel_count=saturated,
        peak_expected_counts=float(fine.max()),
        total_signal_counts=float(signal.sum()),
    )


def run_m1_operating_sweep(
    config: M1OperatingSweepConfig,
    base_physical: list[float],
    model: GeneralSpectrometerModel,
    evaluate: Evaluator,
) -> BuiltM1OperatingSweep:
    """Keep all CPU cases and off/noisy sample slots, including numerical failures."""
    base = np.asarray(base_physical, dtype=float)
    if (
        base.shape != (6,)
        or not np.isfinite(base).all()
        or np.any(base[:3] <= 0)
        or base[3] < 0
        or np.any(np.abs(base[4:]) >= 1)
    ):
        raise ValueError("invalid six-parameter M1 baseline")
    if model.nonlinearity_curvature != 0:
        raise ValueError("current operating sweep requires linear-count electronics")
    for scenario in config.scenarios:
        derived = _physical(base_physical, scenario)
        exposure = model.exposure_s * scenario.exposure_factor
        if (
            not np.isfinite([*derived, exposure]).all()
            or min(derived[:3]) <= 0
            or derived[3] < 0
            or exposure <= 0
        ):
            raise ValueError("derived configuration values overflow/underflow their SI domain")
    pixel = model.pixel_centers_m
    for bounds in (config.plot_wavelength_bounds_m, config.focus_wavelength_bounds_m):
        if not np.any((pixel >= bounds[0]) & (pixel <= bounds[1])):
            raise ValueError("display window contains no pixels")
    n, repeats = len(config.scenarios), 1 + config.noisy_replicates
    arrays: dict[str, Any] = dict(
        pixel_centers_m=pixel.copy(),
        coarse_expected_counts=np.full((n, pixel.size), np.nan),
        cpu_expected_counts=np.full((n, pixel.size), np.nan),
        sampled_counts=np.full((n * repeats, pixel.size), np.nan),
        sigma_counts=np.full((n * repeats, pixel.size), np.nan),
        saturated_mask=np.zeros((n * repeats, pixel.size), dtype=bool),
        usable_mask=np.zeros((n * repeats, pixel.size), dtype=bool),
        sample_case_index=np.repeat(np.arange(n), repeats),
    )
    cases: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    bad = np.zeros(pixel.size, dtype=bool)
    bad[list(model.bad_pixel_indices)] = True
    arrays["bad_pixel_mask"] = bad
    for ci, spec in enumerate(config.scenarios):
        physical = _physical(base_physical, spec)
        current = replace(model, exposure_s=model.exposure_s * spec.exposure_factor)
        row: dict[str, Any] = dict(
            case_index=ci,
            case_id=spec.scenario_id,
            group=spec.group,
            truth_physical=physical,
            exposure_s=current.exposure_s,
            status="model_failed",
            coarse_fine_relative_l2=None,
            saturated_pixel_count=None,
            peak_expected_counts=None,
            total_signal_counts=None,
            error_type=None,
            error_message=None,
        )
        try:
            coarse, fine = evaluate(physical, current)
            if coarse.shape != pixel.shape or fine.shape != pixel.shape:
                raise ValueError("CPU detector pixel shape mismatch")
            stats = _numerics(
                coarse,
                fine,
                current.dark_rate_counts_s * current.exposure_s,
                config.grid_relative_tolerance,
                current.full_well_counts,
            )
            arrays["coarse_expected_counts"][ci] = coarse
            arrays["cpu_expected_counts"][ci] = fine
            row.update(stats)
        except Exception as error:  # Keep the configured slot and explicit failure.
            row.update(error_type=type(error).__name__, error_message=str(error))
        cases.append(row)
        for draw in range(repeats):
            si = ci * repeats + draw
            seed = [config.random_seed, ci, draw]
            mode: Literal["off", "shot_read"] = "off" if draw == 0 else "shot_read"
            sample: dict[str, Any] = dict(
                sample_index=si,
                case_index=ci,
                case_id=spec.scenario_id,
                draw_index=draw,
                noise_mode=mode,
                seed_entropy=seed,
                status="source_failed",
                saturated_pixel_count=None,
                usable_pixel_count=0,
                error_type=None,
                error_message=None,
            )
            if row["status"] in {"ready", "saturation_limited"}:
                try:
                    expected = arrays["cpu_expected_counts"][ci]
                    counts = sample_m1_detector_counts(
                        expected, current, mode, np.random.default_rng(np.random.SeedSequence(seed))
                    )
                    saturated = (expected >= current.full_well_counts) | (
                        counts >= current.full_well_counts
                    )
                    usable = ~saturated & ~bad
                    sigma = detector_count_standard_deviation_counts(counts, current)
                    arrays["sampled_counts"][si] = counts
                    arrays["sigma_counts"][si] = sigma
                    arrays["saturated_mask"][si], arrays["usable_mask"][si] = saturated, usable
                    sample.update(
                        status="saturation_limited" if saturated.any() else "sampled",
                        saturated_pixel_count=int(saturated.sum()),
                        usable_pixel_count=int(usable.sum()),
                    )
                except Exception as error:
                    sample.update(
                        status="sample_failed",
                        error_type=type(error).__name__,
                        error_message=str(error),
                    )
            samples.append(sample)
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        package_version=__version__,
        config=config.model_dump(mode="json"),
        base_physical=base_physical,
        base_exposure_s=model.exposure_s,
        parameter_order=list(PARAMETER_ORDER),
        full_well_counts=model.full_well_counts,
        read_noise_std_counts=model.read_noise_std_counts,
        adc_bits=model.adc_bits,
        dark_rate_counts_s=model.dark_rate_counts_s,
        case_records=cases,
        sample_records=samples,
        source_records=[],
        sample_count=len(samples),
        new_optimizer_attempt_count=0,
        new_noise_draw_count=sum(
            r["noise_mode"] == "shot_read" and r["status"] in {"sampled", "saturation_limited"}
            for r in samples
        ),
        figure_files=["operating-overview.png", "operating-detail.png"],
        scope="selected Ar I M1 lines; simulation assumptions, excitation not electron temperature",
        off_mode="ideal unbounded linear CPU expectation; ADC/read/shot noise disabled",
        shape_comparison="CPU pre-saturation signal including source background, dark subtracted",
    )
    return BuiltM1OperatingSweep(payload, arrays)


def build_m1_operating_sweep(config_path: str | Path) -> BuiltM1OperatingSweep:
    path = Path(config_path).resolve()
    config = M1OperatingSweepConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    return build_m1_operating_sweep_from_config(config, path)


def build_m1_operating_sweep_from_config(
    config: M1OperatingSweepConfig, config_path: str | Path
) -> BuiltM1OperatingSweep:
    """Run explicit derived scenarios using the same provenance-bound CPU context."""
    path = Path(config_path).resolve()
    root = (path.parent / config.source_demo_directory).resolve()
    validate_m1_simulation_demo(root)
    parent = json.loads((root / DEMO_MANIFEST).read_text(encoding="utf-8"))
    matches = [r for r in parent["case_records"] if r["case_id"] == config.source_case_id]
    if len(matches) != 1 or matches[0]["status"] != "ready":
        raise ValueError("selected source case is not uniquely ready")
    inputs = {r["role"]: r for r in parent["source_records"]}
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    transitions = match_line_selection(
        atomic.snapshot, load_line_selection(inputs["line_selection"]["path"])
    )
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("operating sweep must use a declared simulation instrument")
    preview = load_m1_simulation_preview_config(inputs["preview_config"]["path"]).config
    # Use the bound preview grid and one explicit 2x refinement.
    cpu_source = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    coarse_points = preview.source_grid_points
    fine_points = 2 * (coarse_points - 1) + 1
    grids = [
        np.linspace(
            preview.source_wavelength_min_nm * 1e-9, preview.source_wavelength_max_nm * 1e-9, points
        )
        for points in (coarse_points, fine_points)
    ]

    def evaluate(
        physical: list[float], model: GeneralSpectrometerModel
    ) -> tuple[FloatArray, FloatArray]:
        current = response_tilt_model(model, physical[4])
        results = []
        for grid in grids:
            intrinsic = atomic_m1_spectrum(
                atomic.snapshot,
                transitions,
                grid,
                excitation_temperature_eV=physical[0],
                total_upper_column_density_m2=physical[1],
                gaussian_sigma_m=physical[2],
                lorentz_hwhm_m=0.0,
                wavelength_medium=current.wavelength_medium,
            )
            density = intrinsic.spectral_density_W_m2_sr_m + physical[3] * _source_continuum_shape(
                grid, physical[5]
            )
            results.append(
                simulate_general_spectrometer(
                    grid,
                    density,
                    current,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=current.wavelength_medium,
                ).expected_linear_counts
            )
        return results[0], results[1]

    built = run_m1_operating_sweep(config, matches[0]["truth_physical"], instrument.model, evaluate)
    built.payload.update(
        config_path=str(path),
        source_records=[
            dict(role="operating_config", path=str(path), sha256=file_sha256(path)),
            dict(
                role="source_demo_manifest",
                path=str(root / DEMO_MANIFEST),
                sha256=file_sha256(root / DEMO_MANIFEST),
            ),
            *parent["source_records"],
        ],
        atomic_sources=[s.model_dump(mode="json") for s in atomic.snapshot.sources],
        source_grid_points_coarse=coarse_points,
        source_grid_points_fine=fine_points,
        selection_review_status=cpu_source["selection_review_status"],
    )
    return built


def _summary_csv(p: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "case_id",
            "group",
            "status",
            *PARAMETER_ORDER,
            "exposure_s",
            "coarse_fine_relative_l2",
            "peak_expected_counts",
            "saturated_pixel_count",
            "error_message",
        ]
    )
    for row in p["case_records"]:
        writer.writerow(
            [row[k] for k in ("case_id", "group", "status")]
            + row["truth_physical"]
            + [
                row[k]
                for k in (
                    "exposure_s",
                    "coarse_fine_relative_l2",
                    "peak_expected_counts",
                    "saturated_pixel_count",
                    "error_message",
                )
            ]
        )
    return stream.getvalue()


def _markdown(p: dict[str, Any], chinese: bool) -> str:
    text = (
        "# 新工况 CPU 光谱模拟\n\n逐项改变温度、柱密度、线宽和曝光；不执行反演拟合。"
        "首案例为固定基准，所有声明工况和失败样本保留。噪声关闭记录是未截断的线性 CPU 期望；"
        "含噪记录采用散粒/读出噪声及 ADC 截断。饱和像素和坏像素通过掩码排除。"
        "sigma_counts 是计数权重，不是参数置信区间。温度是激发温度，不是电子温度。"
        "源背景固定时，柱密度只改变谱线部分；曝光改变谱线、背景和暗计数。"
        "线宽变化不自动对应气体温度变化；仅是本征高斯宽度假设。\n\n"
        if chinese
        else "# New operating-scenario CPU spectra\n\n"
        "Vary temperature, column density, width and exposure without inverse fitting. "
        "The first case is the fixed reference; all declared cases and failures are retained. "
        "Noise-off rows are unbounded linear CPU expectations. Noisy rows include shot/read noise "
        "and clipped ADC quantization. Masks exclude saturation and bad pixels. "
        "sigma_counts contains count weights, not parameter confidence intervals. "
        "Temperature is excitation temperature, not electron temperature. With fixed source "
        "background, column density changes lines only; exposure changes lines, background and "
        "dark counts. Intrinsic Gaussian width assumptions are not automatically "
        "gas temperatures.\n\n"
    )
    if "joint_design" in p:
        joint = p["joint_design"]
        text = (
            "# 六参数联合 CPU 模拟\n\n六个源端参数与曝光联合变化；范围为模拟假设，"
            "不是实验分布或标定。首工况是独立的固定参考；每工况保留一条理想观测及"
            "预设含噪重复，包括失败槽。温度为激发温度，不是电子温度。\n\n"
            if chinese
            else "# Joint six-parameter CPU simulation\n\n"
            "Six source parameters and exposure vary jointly within simulation-assumption ranges, "
            "not an experimental distribution or calibration. The first case is a separate fixed "
            "reference. Every case retains an ideal observation and predefined noisy repeats, "
            "including failed slots. Excitation temperature is not electron temperature.\n\n"
        )
        text += f"Design: {joint['config']['design_method']}; "
        text += f"joint points: {joint['config']['sample_count']}; model training: none.\n\n"
        text += "| Parameter | Lower | Upper | Scale |\n| --- | ---: | ---: | --- |\n"
        for spec in joint["config"]["parameter_ranges"]:
            text += f"| {spec['name']} | {spec['lower']} | {spec['upper']} | {spec['scale']} |\n"
        text += (
            "\n分区在计算前固定；参考项属于训练区。\n\n"
            if chinese
            else "\nPartitions fixed before evaluation; reference stays in train.\n\n"
        )
    text += f"Cases: {len(p['case_records'])}; samples: {p['sample_count']}; "
    text += f"new noise draws: {p['new_noise_draw_count']}; optimizer attempts: 0.\n\n"
    text += (
        "| Case | Group | Status | T_exc / eV | Sigma / nm | Exposure / s | "
        "Grid relative L2 | Saturated pixels |\n"
    )
    text += "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |\n"
    for r in p["case_records"]:
        text += (
            f"| {r['case_id']} | {r['group']} | {r['status']} | {r['truth_physical'][0]:.4g} | "
            f"{r['truth_physical'][2] * 1e9:.4g} | {r['exposure_s']:.4g} | "
            f"{r['coarse_fine_relative_l2']} | {r['saturated_pixel_count']} |\n"
        )
    if "joint_design" in p:
        text += "\n| Case | Split |\n| --- | --- |\n"
        for case, split in sorted(p["joint_design"]["case_splits"].items()):
            text += f"| {case} | {split} |\n"
    return text


def _html(p: dict[str, Any], chinese: bool) -> str:
    title = "Ar I 新工况模拟" if chinese else "Ar I operating-scenario simulation"
    if "joint_design" in p:
        title = "Ar I 六参数联合模拟" if chinese else "Ar I joint-parameter simulation"
    caption = (
        "CPU 正演与新含噪观测；没有拟合曲线。全部状态见下表和 manifest。"
        if chinese
        else "CPU forward spectra and new noisy observations; no fit curves. "
        "All statuses appear below and in the manifest."
    )
    rows = [
        "<tr>"
        + "".join(
            f"<td>{html.escape(str(v))}</td>"
            for v in [
                r["case_id"],
                r["group"],
                r["status"],
                r["truth_physical"][0],
                r["truth_physical"][2] * 1e9,
                r["exposure_s"],
                r["saturated_pixel_count"],
            ]
        )
        + "</tr>"
        for r in p["case_records"]
    ]
    figures = "".join(
        f'<section><img src="{_local_asset(name)}" alt="CPU spectrum comparison"></section>'
        for name in p["figure_files"]
    )
    language = "zh" if chinese else "en"
    other = "en" if chinese else "zh"
    return f'''<!doctype html><html lang="{"zh-CN" if chinese else "en"}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{margin:0;background:#edf1f5;color:#203244;
font:16px/1.7 system-ui,sans-serif}}main{{max-width:1200px;margin:auto;padding:32px}}
section{{background:white;padding:24px;margin:24px 0;border:1px solid #d6dfe7}}
img{{width:100%;height:auto}}a{{color:#14678a}}table{{border-collapse:collapse;width:100%}}
td,th{{text-align:left;padding:7px;border-bottom:1px solid #d6dfe7}}.scroll{{overflow:auto}}
</style></head><body><main><h1>{title}</h1><p>{html.escape(p["config"]["sweep_id"])}</p>
<p>{caption}</p><p>{
        "激发温度不等于电子温度；选定 Ar I 谱线与假设仪器模型。"
        if chinese
        else "Excitation temperature is not electron temperature; selected Ar I lines "
        "and an assumed instrument."
    }</p>
<a href="index.{other}.html">{"English" if chinese else "中文"}</a> ·
<a href="m1-operating-sweep.{language}.md">{"说明" if chinese else "Summary"}</a> ·
<a href="scenario-summary.csv">CSV</a> · <a href="{ARRAYS_NAME}">NPZ</a> ·
<a href="{MANIFEST_NAME}">Manifest</a>{figures}<section class="scroll"><table>
<tr><th>Case</th><th>Group</th><th>Status</th><th>T_exc / eV</th><th>Sigma / nm</th>
<th>Exposure / s</th><th>Saturated pixels</th></tr>{
        "".join(rows)
    }</table></section></main></body></html>'''


def _figures(built: BuiltM1OperatingSweep, root: Path) -> None:
    p, a = built.payload, built.arrays
    if "joint_design" in p:
        from arspectwin.simulate.m1_joint_design import plot_joint_design

        plot_joint_design(built, root)
        return
    wavelength = a["pixel_centers_m"] * 1e9
    groups = ("temperature", "column_density", "width", "exposure")
    for detail in (False, True):
        fig, axes = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True)
        for ax, group in zip(axes.flat, groups, strict=True):
            for ci, case in enumerate(p["case_records"]):
                if ci != 0 and case["group"] != group:
                    continue
                if case["status"] not in {"ready", "saturation_limited"}:
                    continue
                ax.plot(wavelength, a["cpu_expected_counts"][ci], lw=1.2, label=case["case_id"])
                if detail and p["config"]["noisy_replicates"]:
                    si = ci * (1 + p["config"]["noisy_replicates"]) + 1
                    ax.plot(wavelength, a["sampled_counts"][si], ".", ms=2, alpha=0.4)
            bounds = p["config"][
                "focus_wavelength_bounds_m" if detail else "plot_wavelength_bounds_m"
            ]
            ax.set_xlim(np.asarray(bounds) * 1e9)
            if not detail:
                ax.set_yscale("symlog", linthresh=10)
            else:
                mask = (wavelength >= bounds[0] * 1e9) & (wavelength <= bounds[1] * 1e9)
                indices = [
                    i
                    for i, r in enumerate(p["case_records"])
                    if (i == 0 or r["group"] == group)
                    and r["status"] in {"ready", "saturation_limited"}
                ]
                if indices:
                    ax.set_ylim(
                        0, float(np.nanmax(a["cpu_expected_counts"][indices][:, mask])) * 1.15 + 1
                    )
            ax.set_title(group.replace("_", " "))
            ax.set_xlabel("Wavelength / nm")
            ax.set_ylabel("Detector counts" + (" (symlog)" if not detail else " (linear)"))
            ax.grid(alpha=0.15)
            if ax.lines:
                ax.legend(fontsize=8)
        fig.suptitle(
            "Ar I M1 | new CPU spectra | "
            + (
                "local detail; dots = first noisy draw"
                if detail
                else "fixed-reference operating comparisons"
            )
        )
        fig.savefig(
            root / ("operating-detail.png" if detail else "operating-overview.png"), dpi=150
        )
        plt.close(fig)


def write_m1_operating_sweep(built: BuiltM1OperatingSweep, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("output directory already exists")
    for record in built.payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("source changed after generation")
    root.mkdir(parents=True)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / "scenario-summary.csv").write_text(
        _summary_csv(built.payload), encoding="utf-8-sig", newline=""
    )
    _figures(built, root)
    for language, chinese in (("zh", True), ("en", False)):
        (root / f"index.{language}.html").write_text(
            _html(built.payload, chinese), encoding="utf-8"
        )
        (root / f"m1-operating-sweep.{language}.md").write_text(
            _markdown(built.payload, chinese), encoding="utf-8"
        )
    payload = dict(
        built.payload, output_hashes={path.name: file_sha256(path) for path in root.iterdir()}
    )
    (root / MANIFEST_NAME).write_bytes(_canonical(payload) + b"\n")
    return root


def validate_m1_operating_sweep(directory: str | Path) -> None:
    """Read-only inventory/QC checks; no CPU spectrum generation, draws or fitting."""
    root = Path(directory).resolve()
    p = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    config = M1OperatingSweepConfig.model_validate(p["config"])
    if p["method"] != METHOD or p["new_optimizer_attempt_count"] != 0:
        raise ValueError("operating-sweep method mismatch")
    for record in p["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("source hash mismatch")
    required = {
        ARRAYS_NAME,
        "scenario-summary.csv",
        "index.zh.html",
        "index.en.html",
        "m1-operating-sweep.zh.md",
        "m1-operating-sweep.en.md",
        *p["figure_files"],
    }
    if set(p["output_hashes"]) != required or any(
        file_sha256(root / _local_asset(name)) != digest
        for name, digest in p["output_hashes"].items()
    ):
        raise ValueError("output inventory/hash mismatch")
    n, repeats = len(config.scenarios), 1 + config.noisy_replicates
    if (
        len(p["case_records"]) != n
        or len(p["sample_records"]) != n * repeats
        or p["sample_count"] != n * repeats
    ):
        raise ValueError("case/sample inventory mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as saved:
        a = {k: saved[k] for k in saved.files}
    size = a["pixel_centers_m"].size
    required_arrays = {
        "pixel_centers_m",
        "coarse_expected_counts",
        "cpu_expected_counts",
        "sampled_counts",
        "sigma_counts",
        "saturated_mask",
        "usable_mask",
        "bad_pixel_mask",
        "sample_case_index",
    }
    if (
        set(a) != required_arrays
        or a["bad_pixel_mask"].shape != (size,)
        or not np.array_equal(a["sample_case_index"], np.repeat(np.arange(n), repeats))
        or not np.isfinite(a["pixel_centers_m"]).all()
        or np.any(np.diff(a["pixel_centers_m"]) <= 0)
    ):
        raise ValueError("pixel/mapping array inventory mismatch")
    for name in ("coarse_expected_counts", "cpu_expected_counts"):
        if a[name].shape != (n, size):
            raise ValueError("CPU array inventory mismatch")
    for name in ("sampled_counts", "sigma_counts", "saturated_mask", "usable_mask"):
        if a[name].shape != (n * repeats, size):
            raise ValueError("sample array inventory mismatch")
    for ci, spec in enumerate(config.scenarios):
        row = p["case_records"][ci]
        if (
            row["case_index"] != ci
            or row["case_id"] != spec.scenario_id
            or row["group"] != spec.group
            or row["truth_physical"] != _physical(p["base_physical"], spec)
            or row["exposure_s"] != p["base_exposure_s"] * spec.exposure_factor
        ):
            raise ValueError("configured physical scenario mismatch")
        if row["status"] == "model_failed":
            if not np.isnan(a["cpu_expected_counts"][ci]).all() or not row["error_type"]:
                raise ValueError("failed CPU case not preserved")
        else:
            stats = _numerics(
                a["coarse_expected_counts"][ci],
                a["cpu_expected_counts"][ci],
                p["dark_rate_counts_s"] * row["exposure_s"],
                config.grid_relative_tolerance,
                p["full_well_counts"],
            )
            if any(row[k] != value for k, value in stats.items()):
                raise ValueError("CPU numerical diagnostic mismatch")
        for draw in range(repeats):
            si = ci * repeats + draw
            r = p["sample_records"][si]
            if (
                r["sample_index"] != si
                or r["case_index"] != ci
                or r["case_id"] != spec.scenario_id
                or r["draw_index"] != draw
                or r["seed_entropy"] != [config.random_seed, ci, draw]
                or r["noise_mode"] != ("off" if draw == 0 else "shot_read")
            ):
                raise ValueError("sample identity mismatch")
            if r["status"] in {"source_failed", "sample_failed"}:
                if (
                    not np.isnan(a["sampled_counts"][si]).all()
                    or not np.isnan(a["sigma_counts"][si]).all()
                    or a["saturated_mask"][si].any()
                    or a["usable_mask"][si].any()
                ):
                    raise ValueError("failed sample not preserved")
                if r["status"] == "source_failed" and row["status"] not in {
                    "model_failed",
                    "grid_qc_failed",
                }:
                    raise ValueError("sample failure/source status mismatch")
                if r["status"] == "sample_failed" and not r["error_type"]:
                    raise ValueError("failed sample reason missing")
                continue
            counts = a["sampled_counts"][si]
            expected = a["cpu_expected_counts"][ci]
            saturated = (expected >= p["full_well_counts"]) | (counts >= p["full_well_counts"])
            usable = ~saturated & ~a["bad_pixel_mask"]
            variance = (
                counts
                + p["read_noise_std_counts"] ** 2
                + (p["full_well_counts"] / (2 ** p["adc_bits"] - 1)) ** 2 / 12
            )
            if (
                not np.isfinite(counts).all()
                or np.any(counts < 0)
                or not np.array_equal(a["saturated_mask"][si], saturated)
                or not np.array_equal(a["usable_mask"][si], usable)
                or not np.array_equal(a["sigma_counts"][si], np.sqrt(variance))
                or r["saturated_pixel_count"] != int(saturated.sum())
                or r["usable_pixel_count"] != int(usable.sum())
                or r["status"] != ("saturation_limited" if saturated.any() else "sampled")
                or row["status"] not in {"ready", "saturation_limited"}
            ):
                raise ValueError("sample count/weight/mask mismatch")
            if draw == 0 and not np.array_equal(counts, expected):
                raise ValueError("noise-off ablation mismatch")
            if draw and np.any(counts > p["full_well_counts"]):
                raise ValueError("ADC clipping mismatch")
    actual_draws = sum(
        r["noise_mode"] == "shot_read" and r["status"] in {"sampled", "saturation_limited"}
        for r in p["sample_records"]
    )
    if p["new_noise_draw_count"] != actual_draws:
        raise ValueError("noise draw count mismatch")
    with (root / "scenario-summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        if stream.read() != _summary_csv(p):
            raise ValueError("CSV contents mismatch")
    for language, chinese in (("zh", True), ("en", False)):
        if (root / f"index.{language}.html").read_text(encoding="utf-8") != _html(p, chinese):
            raise ValueError("HTML contents mismatch")
        if (root / f"m1-operating-sweep.{language}.md").read_text(encoding="utf-8") != _markdown(
            p, chinese
        ):
            raise ValueError("Markdown contents mismatch")
