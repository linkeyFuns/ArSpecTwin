"""Compare shared-brightness short/long exposures at equal integration time."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_scenario_noise_exposure import _profile_brightness_distance
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_adjacent_exposure_scan as scan
from workflows import build_m2_adjacent_pixel_preview as preview
from workflows import build_m2_ngfsrdw_comparison as tables

EXPOSURES = (0.01, 1.0, 1.01)
STRATEGIES = {"joint_short_long": (0, 1), "single_equal_time": (2,)}
ROOT = Path(__file__).resolve().parents[1]


def compare_joint(
    query: np.ndarray,
    alternative: np.ndarray,
    model: GeneralSpectrometerModel,
    exposures_s: tuple[float, ...],
    masks: dict[str, np.ndarray],
) -> list[dict[str, Any]]:
    """One scale for stacked frame/pixel observations at fixed nominal variance."""
    if (
        not exposures_s
        or not np.isfinite(exposures_s).all()
        or min(exposures_s) <= 0
        or model.nonlinearity_curvature != 0
        or query.shape != (len(exposures_s), model.pixel_centers_m.size)
        or alternative.shape != query.shape
        or not np.isfinite(query).all()
        or not np.isfinite(alternative).all()
        or np.any(query < 0)
        or np.any(alternative < 0)
    ):
        raise ValueError(
            "finite nonnegative linear frames and matching positive exposures required"
        )
    if (
        set(masks) != {"two_lines", "ten_lines"}
        or any(m.shape != model.pixel_centers_m.shape or m.dtype != bool for m in masks.values())
        or np.any(masks["two_lines"] & ~masks["ten_lines"])
    ):
        raise ValueError("nested boolean apertures required")
    dark = model.dark_rate_counts_s * np.array(exposures_s)[:, None]
    if np.any(dark >= model.full_well_counts):
        raise ValueError("dark expectation exceeds detector headroom")
    variance = (
        detector_count_standard_deviation_counts(query.ravel(), model) ** 2
        + detector_count_standard_deviation_counts(alternative.ravel(), model) ** 2
    ).reshape(query.shape)
    saturated = (query >= model.full_well_counts) | (alternative >= model.full_well_counts)
    bad = np.zeros(model.pixel_centers_m.shape, dtype=bool)
    bad[list(model.bad_pixel_indices)] = True
    rows: list[dict[str, Any]] = []
    for feature, aperture in masks.items():
        usable = aperture[None, :] & ~saturated & ~bad[None, :]
        row = dict(
            feature_set=feature,
            status="no_usable_pixels",
            frame_count=len(exposures_s),
            total_exposure_s=sum(exposures_s),
            usable_measurements=int(usable.sum()),
            unique_usable_pixels=int(usable.any(axis=0).sum()),
            first_frame_only_pixels=int((usable[0] & ~usable[1:].any(axis=0)).sum())
            if len(exposures_s) > 1
            else 0,
            excluded_saturated_measurements=int((aperture[None, :] & saturated).sum()),
            excluded_bad_measurements=int((aperture & bad).sum()) * len(exposures_s),
            scale_alternative_to_query=None,
            distance_fixed_variance=None,
            brightness_saturation_limited=None,
        )
        if usable.any():
            x = np.maximum(alternative - dark, 0)[usable]
            y = np.maximum(query - dark, 0)[usable]
            if np.any(x > 0):
                scale, distance, limited = _profile_brightness_distance(
                    x,
                    y,
                    variance[usable],
                    np.broadcast_to(model.full_well_counts - dark, query.shape)[usable],
                )
                row.update(
                    status="compared",
                    scale_alternative_to_query=scale,
                    distance_fixed_variance=distance,
                    brightness_saturation_limited=limited,
                )
            else:
                row["status"] = "zero_alternative_signal"
        rows.append(row)
    return rows


def deliver(root: Path, rows: list[dict[str, Any]]) -> None:
    pairs = list(dict.fromkeys(r["pair"] for r in rows))
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, feature in zip(axes, ("two_lines", "ten_lines"), strict=True):
        for offset, strategy, label, color in (
            (-0.18, "single_equal_time", "Single 1.01 s", "#34576F"),
            (0.18, "joint_short_long", "Joint 0.01 + 1 s", "#C47735"),
        ):
            selected = [
                r for r in rows if r["feature_set"] == feature and r["strategy"] == strategy
            ]
            ax.bar(
                np.arange(4) + offset,
                [r["distance_fixed_variance"] for r in selected],
                width=0.36,
                label=label,
                color=color,
            )
        ax.set(
            xticks=np.arange(4),
            xticklabels=pairs,
            xlabel="Adjacent Te / eV",
            ylabel="Fixed-variance residual D",
            title=feature.replace("_", " "),
        )
        ax.legend(fontsize=8)
    fig.suptitle("Equal integration time; one shared brightness per strategy")
    for extension in ("png", "svg"):
        fig.savefig(root / f"joint-comparison.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        intro = (
            "# 短长曝光联合与等积分时间单帧对照\n\n"
            "沿用原4对代表工况和两线/十线窗口。联合方案0.01+1 s、对照单帧1.01 s，"
            "每个样品的总积分时间均为1.01 s；未计读出/切换耗时，亦未分配两倍光子预算。"
            "固定源、增益、仪器响应及光谱形状；每帧独立散粒和3 counts读噪。"
            "按帧剔除任一工况的名义饱和/坏像素，然后拼接残差，只拟合一个跨帧共享的非负"
            "亮度系数。各帧暗计数分别扣除，方差固定使用两工况原亮度的散粒、读噪和ADC项；"
            "拟合后不更新方差。亮度尺度受每个有效像素的满阱余量约束。\n\n"
            "D为下式最小值的平方根；f是帧、p是可用像素，y/x是扣暗后的查询/替代期望谱。"
            "原始期望谱为q/a，V=q+a+2σ_read²+Δ_ADC²/6。\n\n"
            "`D² = min_(b≥0) Σ_(f,p) (y_fp - b*x_fp)² / V_fp`\n\n"
            "D比较期望谱；保存的24帧随机示例不参与拟合。结果仅为4对案例和固定名义方差诊断，"
            "不提供统计显著性或反演准确率。有效测量数含重复采样，同一波长两帧分别计数；"
            "独立像素数只计波长一次，short-only为仅短帧保留下来的像素。联合方案的额外读噪"
            "代价和饱和恢复共同影响D。模拟响应/转换系数未标定；源在两次曝光间波动未建模。\n\n"
            if lang == "zh"
            else "# Joint short/long exposures versus equal-time single frame\n\n"
            "Use the same four representative pairs and two-/ten-line apertures. Joint0.01+1s "
            "and single1.01s both integrate for1.01s per sample;readout overhead excluded. "
            "Source,gain,response and shape are fixed;shot and3counts read noise are independent "
            "per frame.Exclude saturation in either case and bad pixels per frame,then stack "
            "residuals with one shared nonnegative brightness scale.Subtract frame-specific dark. "
            "Weights use original-brightness nominal shot/read/ADC variance and remain fixed "
            "after fitting;each usable pixel constrains scaled brightness below full well.\n\n"
            "For dark-subtracted query/alternative means y/x and original means q/a, "
            "V=q+a+2σ_read²+Δ_ADC²/6;f indexes frames and p usable pixels:\n\n"
            "`D² = min_(b≥0) Σ_(f,p) (y_fp - b*x_fp)² / V_fp`\n\n"
            "D uses expectations;24seeded example frames do not enter fits.Four-pair diagnostics "
            "are not significance or inversion accuracy.Measurements count repeated wavelength "
            "samples;unique pixels count each wavelength once.Short-only means retained only "
            "by the short frame.Extra read noise and saturation recovery both affect D. "
            "Response/conversion are uncalibrated;between-frame fluctuations are excluded.\n\n"
        )
        lines = [
            intro,
            "![Joint comparison](joint-comparison.png)",
            "",
            "| Te/eV | aperture | D single | D joint | joint/single | unique single/joint | "
            "short-only | measurements joint |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for pair in pairs:
            for feature in ("two_lines", "ten_lines"):
                j, s = [r for r in rows if r["pair"] == pair and r["feature_set"] == feature]
                ratio = j["distance_fixed_variance"] / s["distance_fixed_variance"]
                lines.append(
                    f"| {pair} | {feature} | {s['distance_fixed_variance']:.6g} | "
                    f"{j['distance_fixed_variance']:.6g} | {ratio:.6g} | "
                    f"{s['unique_usable_pixels']}/{j['unique_usable_pixels']} | "
                    f"{j['first_frame_only_pixels']} | {j['usable_measurements']} |"
                )
        lines += [
            "",
            "[Metrics](comparisons.csv) · [Frames](frames.csv) · "
            "[Arrays](joint-exposure.npz) · [Request](request.snapshot.json) · "
            "[Provenance](joint-exposure.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_adjacent_pixel_preview_20261023_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = scan.inspect_preview(parent)
    request = read_json(parent / "request.snapshot.json")
    model = PopulationSpectrumRequest.model_validate(
        request["spectrum_request"]
    ).instrument.to_model()
    if model.nonlinearity_curvature != 0:
        raise ValueError("saved linear detector required")
    with np.load(parent / "pixel-preview.npz", allow_pickle=False) as saved:
        means, ids, pixels = (
            saved[k].copy() for k in ("expected", "sample_ids", "pixel_centers_m")
        )
        masks = {
            "two_lines": saved["two_line_mask"].copy(),
            "ten_lines": saved["ten_line_mask"].copy(),
        }
    if (
        means.shape != (8, model.pixel_centers_m.size)
        or len(set(ids)) != 8
        or not np.array_equal(pixels, model.pixel_centers_m)
    ):
        raise ValueError("eight unique saved instrument-grid frames required")
    pairs = tables._rows(parent / "selected-pairs.csv")
    if len(pairs) != 4:
        raise ValueError("four saved pairs required")
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        ROOT / "workflows/build_m2_adjacent_exposure_scan.py",
        Path(__file__),
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        scaled_frames=0,
        random_noise_frames=0,
        population_solves=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                parent_request=request,
                exposures_s=EXPOSURES,
                strategies=STRATEGIES,
                total_integration_s=1.01,
                readout_overhead_included=False,
                shared_brightness=True,
                seed_formula="20261023 + sample_id + 100000 * exposure_index",
                weights="fixed_original_brightness_two_frame_variance",
            ),
        )
        expected = np.stack([scan.scale_mean(means, model.exposure_s, t) for t in EXPOSURES])
        noisy, diagnostic = [], []
        for ei, exposure in enumerate(EXPOSURES):
            current = replace(model, exposure_s=exposure)
            frames = []
            for sample, frame in zip(ids, expected[ei], strict=True):
                seed = preview.SEED + int(sample) + 100000 * ei
                counts, sat = preview.noisy_frame(frame, current, seed)
                frames.append(counts)
                diagnostic.append(
                    dict(
                        sample_id=int(sample),
                        exposure_s=exposure,
                        seed=seed,
                        nominal_saturated_pixels=int((frame >= model.full_well_counts).sum()),
                        noisy_saturated_pixels=int(sat.sum()),
                    )
                )
            noisy.append(np.stack(frames))
            state["scaled_frames"] += len(ids)
            state["random_noise_frames"] += len(ids)
        index = {int(s): i for i, s in enumerate(ids)}
        rows: list[dict[str, Any]] = []
        for pair in pairs:
            q, a = int(pair["closest_query_id"]), int(pair["closest_alternative_id"])
            for strategy, selected in STRATEGIES.items():
                rows.extend(
                    dict(
                        r,
                        pair=pair["pair"],
                        strategy=strategy,
                        query_sample_id=q,
                        alternative_sample_id=a,
                    )
                    for r in compare_joint(
                        expected[list(selected), index[q]],
                        expected[list(selected), index[a]],
                        model,
                        tuple(EXPOSURES[i] for i in selected),
                        masks,
                    )
                )
        tables._csv(root / "comparisons.csv", rows)
        tables._csv(root / "frames.csv", diagnostic)
        np.savez_compressed(
            root / "joint-exposure.npz",
            exposures_s=np.array(EXPOSURES),
            sample_ids=ids,
            pixel_centers_m=pixels,
            expected=expected,
            noisy=np.stack(noisy),
            saturated=expected >= model.full_well_counts,
            two_line_mask=masks["two_lines"],
            ten_line_mask=masks["ten_lines"],
        )
        deliver(root, rows)
        for binding in bindings:
            if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
                raise ValueError("source changed during joint comparison")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "joint-exposure.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print({k: state[k] for k in ("status", "duration_s", "scaled_frames", "error")})
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
