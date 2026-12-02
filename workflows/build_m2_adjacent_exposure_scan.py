"""Scan exposure using saved linear detector means for eight adjacent-Te cases."""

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

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_adjacent_pixel_preview as preview
from workflows import build_m2_ngfsrdw_comparison as tables

ROOT = Path(__file__).resolve().parents[1]
EXPOSURES = (0.01, 0.03, 0.1, 0.3, 1.0)


def scale_mean(mean: np.ndarray, reference_exposure_s: float, exposure_s: float) -> np.ndarray:
    """Scale signal AND dark expectation; read noise is generated afterwards."""
    if (
        not np.isfinite(reference_exposure_s)
        or reference_exposure_s <= 0
        or not np.isfinite(exposure_s)
        or exposure_s <= 0
        or mean.ndim != 2
        or not np.isfinite(mean).all()
        or np.any(mean < 0)
    ):
        raise ValueError("finite nonnegative frame matrix and positive exposures required")
    scaled = mean * (exposure_s / reference_exposure_s)
    if not np.isfinite(scaled).all():
        raise ValueError("scaled detector expectation overflow")
    return scaled


def inspect_preview(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    manifest = read_json(parent / "pixel-preview.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed preview with matching identity required")
    outputs = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat preview inventory required")
        if path.name != "pixel-preview.manifest.json":
            outputs[path.name] = pin(path)["sha256"]
    if outputs != manifest["output_hashes"]:
        raise ValueError("preview inventory mismatch")
    for binding in manifest["source_bindings"]:
        path = Path(binding["path"])
        no_links(path)
        if pin(path)["sha256"] != binding["sha256"]:
            raise ValueError("preview source changed")
    return manifest


def deliver(root: Path, rows: list[dict[str, Any]], frames: list[dict[str, Any]]) -> None:
    pairs = list(dict.fromkeys(row["pair"] for row in rows))
    colors = ("#34576F", "#C47735", "#54836B", "#87629D")
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for ax, pair, color in zip(axes.flat, pairs, colors, strict=True):
        for feature, style in (("two_lines", "--"), ("ten_lines", "-")):
            selected = [r for r in rows if r["pair"] == pair and r["feature_set"] == feature]
            ax.plot(
                EXPOSURES,
                [r["distance_fixed_variance"] for r in selected],
                style,
                marker="o",
                color=color,
                label=feature.replace("_", " "),
            )
        ax.set(
            xscale="log",
            xlabel="Exposure / s",
            ylabel="Fixed-variance residual D",
            title=f"Te {pair} eV",
        )
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    fig.suptitle("Exposure trade-offs: fixed representative pairs; saturation excluded")
    for extension in ("png", "svg"):
        fig.savefig(root / f"exposure-distance.{extension}", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for sample in dict.fromkeys(f["sample_id"] for f in frames):
        selected = [f for f in frames if f["sample_id"] == sample]
        for ax, key in zip(axes, ("peak_snr_diagnostic", "saturated_pixels"), strict=True):
            ax.plot(EXPOSURES, [f[key] for f in selected], marker=".", label=str(sample))
    axes[0].set(yscale="log", ylabel="Peak source / nominal pixel noise")
    axes[1].set(ylabel="Saturated pixels / full frame")
    for ax in axes:
        ax.set(xscale="log", xlabel="Exposure / s")
        ax.grid(alpha=0.2)
    axes[1].legend(title="Sample ID", fontsize=7, ncols=2)
    fig.suptitle("Pre-clipping peak SNR diagnostic and nominal saturation")
    for extension in ("png", "svg"):
        fig.savefig(root / f"exposure-detector.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        intro = (
            "# 相邻Te代表工况曝光扫描\n\n"
            "复用上一轮8个工况的未饱和期望谱，按曝光比例同时缩放源信号和暗计数。"
            "固定光源、增益、响应、0.10 nm仪器FWHM、650–1100 nm/8192像素及线性探测器；"
            "读噪每帧保持3 counts。扫描0.01/0.03/0.1/0.3/1 s。每档、每工况重新抽取一帧"
            "Poisson散粒噪声和高斯读噪，经过零裁剪、满阱饱和与16 bit ADC。"
            "方差和亮度拟合沿用上一轮定义；比较两帧原亮度下的名义方差，亮度拟合后不更新。"
            "0.1 s复现原8项D及可用像素。谱形模型及CR不重算。\n\n"
            "D来自期望谱，不使用随机示例帧拟合。每个曝光的有效像素随饱和而变，D跨曝光的"
            "升降兼含信息丢失；两线/十线像素数不同。D不可直接换算为分类精度或概率。"
            "峰值SNR使用未裁剪源信号除以包含散粒、读噪、ADC的名义标准差，饱和后仅作"
            "诊断；低计数的裁剪/量化分布未用高斯似然认证。单帧示例不提供蒙特卡洛统计。"
            "固定源假设不涵盖曝光期间等离子体波动。响应与转换系数仍为模拟假设。\n\n"
            if lang == "zh"
            else "# Exposure scan of representative adjacent-Te cases\n\n"
            "Scale both source and dark expectations from eight saved pre-saturation means. "
            "Assume a stationary source, fixed gain/response, linear detector, 0.10 nm ILSF FWHM "
            "and 650–1100 nm/8192 pixels. Read noise stays 3 counts per frame. Scan "
            "0.01/0.03/0.1/0.3/1 s, with one Poisson/Gaussian realization per case and exposure, "
            "then zero clipping, full-well saturation and 16-bit ADC. Retain previous nominal "
            "two-frame variance weights and brightness fitting; weights stay fixed after fitting. "
            "The 0.1 s case reproduces eight baseline D/pixel counts. No new CR/source solve.\n\n"
            "D compares expected spectra, not noisy example frames. Saturation changes usable "
            "pixels across exposures; changes in D also reflect lost information. Aperture sizes "
            "differ. D is not classification accuracy or probability. Peak SNR uses unclipped "
            "source signal over nominal shot/read/ADC standard deviation, and is only diagnostic "
            "after saturation. Low-count clipping/quantization is not certified by a Gaussian "
            "likelihood. Single frames do not estimate error rates. Source fluctuations "
            "during exposure are outside scope; response/conversion remain illustrative.\n\n"
        )
        lines = [
            intro,
            "![Exposure residuals](exposure-distance.png)",
            "",
            "![Detector diagnostics](exposure-detector.png)",
            "",
            "| Te/eV | exposure/s | D two | D ten | usable ten | saturated excluded ten |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for pair in pairs:
            for exposure in EXPOSURES:
                a, b = [r for r in rows if r["pair"] == pair and r["exposure_s"] == exposure]
                lines.append(
                    f"| {pair} | {exposure:g} | {a['distance_fixed_variance']:.6g} | "
                    f"{b['distance_fixed_variance']:.6g} | {b['usable_pixels']} | "
                    f"{b['excluded_saturated_pixels']} |"
                )
        lines += [
            "",
            "[Metrics](comparisons.csv) · [Frames/SNR/onset](frames.csv) · "
            "[Saved arrays](exposure-scan.npz) · [Request](request.snapshot.json) · "
            "[Provenance](exposure-scan.manifest.json)",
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
    manifest = inspect_preview(parent)
    request = read_json(parent / "request.snapshot.json")
    model = PopulationSpectrumRequest.model_validate(
        request["spectrum_request"]
    ).instrument.to_model()
    if model.nonlinearity_curvature != 0:
        raise ValueError("exposure scaling requires the saved linear detector model")
    with np.load(parent / "pixel-preview.npz", allow_pickle=False) as saved:
        means = saved["expected"].copy()
        ids = saved["sample_ids"].copy()
        pixels = saved["pixel_centers_m"].copy()
        masks = {
            "two_lines": saved["two_line_mask"].copy(),
            "ten_lines": saved["ten_line_mask"].copy(),
        }
    if (
        means.shape != (8, model.pixel_centers_m.size)
        or not np.array_equal(pixels, model.pixel_centers_m)
        or len(set(ids)) != 8
    ):
        raise ValueError("eight unique frames on the saved instrument grid required")
    pairs = tables._rows(parent / "selected-pairs.csv")
    if len(pairs) != 4:
        raise ValueError("four saved representative pairs required")
    source_paths = [
        *(Path(b["path"]) for b in manifest["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
    ]
    bindings = list({str(p.resolve()): pin(p) for p in source_paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
        scaled_frames=0,
        random_noise_frames=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                parent_request=request,
                exposures_s=EXPOSURES,
                stationary_source=True,
                scaling="unclipped_expected_counts_times_exposure_ratio",
                seed_formula="20261023 + sample_id + 10000 * exposure_index",
                variance="fixed_nominal_independent_two_frame_shot_read_ADC",
                automatic_exposure_selection=False,
            ),
        )
        rows: list[dict[str, Any]] = []
        diagnostics: list[dict[str, Any]] = []
        expected_frames, noise_frames, saturation_frames = [], [], []
        index = {int(s): i for i, s in enumerate(ids)}
        for ei, exposure in enumerate(EXPOSURES):
            current = replace(model, exposure_s=exposure)
            scaled = scale_mean(means, model.exposure_s, exposure)
            expected_frames.append(scaled)
            noisy, saturated = [], []
            for sample, frame in zip(ids, scaled, strict=True):
                seed = preview.SEED + int(sample) + 10000 * ei
                counts, noise_sat = preview.noisy_frame(frame, current, seed)
                noisy.append(counts)
                saturated.append(frame >= current.full_well_counts)
                peak = float(frame.max())
                step = current.full_well_counts / (2**current.adc_bits - 1)
                snr = (peak - current.dark_rate_counts_s * exposure) / np.sqrt(
                    peak + current.read_noise_std_counts**2 + step**2 / 12
                )
                diagnostics.append(
                    dict(
                        exposure_s=exposure,
                        sample_id=int(sample),
                        seed=seed,
                        maximum_expected_counts=peak,
                        peak_snr_diagnostic=float(snr),
                        saturated_pixels=int((frame >= current.full_well_counts).sum()),
                        noisy_saturated_pixels=int(noise_sat.sum()),
                        first_saturation_exposure_s=current.full_well_counts / (peak / exposure),
                    )
                )
            noise_frames.append(np.stack(noisy))
            saturation_frames.append(np.stack(saturated))
            state["scaled_frames"] += len(ids)
            state["random_noise_frames"] += len(ids)
            for pair in pairs:
                q, a = int(pair["closest_query_id"]), int(pair["closest_alternative_id"])
                rows.extend(
                    dict(
                        r,
                        pair=pair["pair"],
                        exposure_s=exposure,
                        query_sample_id=q,
                        alternative_sample_id=a,
                    )
                    for r in preview.compare_counts(
                        scaled[index[q]], scaled[index[a]], current, masks
                    )
                )
        tables._csv(root / "frames.csv", diagnostics)
        tables._csv(root / "comparisons.csv", rows)
        np.savez_compressed(
            root / "exposure-scan.npz",
            exposures_s=np.array(EXPOSURES),
            sample_ids=ids,
            pixel_centers_m=pixels,
            expected=np.stack(expected_frames),
            noisy=np.stack(noise_frames),
            saturated=np.stack(saturation_frames),
            two_line_mask=masks["two_lines"],
            ten_line_mask=masks["ten_lines"],
        )
        deliver(root, rows, diagnostics)
        for binding in bindings:
            if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
                raise ValueError("source changed during exposure scan")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "exposure-scan.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print({key: state[key] for key in ("status", "duration_s", "scaled_frames", "error")})
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
