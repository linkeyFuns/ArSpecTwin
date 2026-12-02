"""Propagate four saved adjacent-Te pairs through the existing OES model."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument.detector import apply_saturation, sample_detector
from arspectwin.instrument.general import GeneralSpectrometerModel, _quantize
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_scenario_noise_exposure import _profile_brightness_distance
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows import build_m2_temperature_populations as populations

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261023
FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


def window_masks(
    pixels_nm: FloatArray,
    centers_nm: FloatArray,
    pair_indices: list[int],
    half_width_nm: float = 0.5,
) -> dict[str, BoolArray]:
    """Use disjoint nearest-line apertures; two-line pixels are a strict subset."""
    if (
        pixels_nm.ndim != 1
        or centers_nm.shape != (10,)
        or not np.all(np.isfinite(pixels_nm))
        or not np.all(np.isfinite(centers_nm))
        or len(set(centers_nm)) != 10
        or len(pair_indices) != 2
        or len(set(pair_indices)) != 2
        or any(i < 0 or i >= 10 for i in pair_indices)
        or not np.isfinite(half_width_nm)
        or half_width_nm <= 0
    ):
        raise ValueError("finite pixels, ten distinct centers and two valid line indices required")
    distances = abs(pixels_nm[:, None] - centers_nm[None, :])
    assignment = distances.argmin(axis=1)
    keep = distances.min(axis=1) <= half_width_nm
    if any(not np.any(keep & (assignment == i)) for i in range(10)):
        raise ValueError("every representative line must have sampled aperture pixels")
    return {"two_lines": keep & np.isin(assignment, pair_indices), "ten_lines": keep}


def compare_counts(
    query: FloatArray,
    alternative: FloatArray,
    model: GeneralSpectrometerModel,
    masks: dict[str, BoolArray],
) -> list[dict[str, Any]]:
    """Profile alternative brightness with fixed nominal independent-frame variance."""
    if model.nonlinearity_curvature != 0:
        raise ValueError("linear detector required for the inherited variance approximation")
    if (
        query.shape != model.pixel_centers_m.shape
        or alternative.shape != query.shape
        or not np.all(np.isfinite(query))
        or not np.all(np.isfinite(alternative))
        or np.any(query < 0)
        or np.any(alternative < 0)
    ):
        raise ValueError("finite nonnegative counts on the model pixel grid required")
    if (
        set(masks) != {"two_lines", "ten_lines"}
        or any(m.shape != query.shape or m.dtype != bool for m in masks.values())
        or np.any(masks["two_lines"] & ~masks["ten_lines"])
    ):
        raise ValueError("nested boolean apertures required")
    variance = (
        detector_count_standard_deviation_counts(query, model) ** 2
        + detector_count_standard_deviation_counts(alternative, model) ** 2
    )
    saturated = (query >= model.full_well_counts) | (alternative >= model.full_well_counts)
    bad = np.zeros(query.shape, dtype=bool)
    bad[list(model.bad_pixel_indices)] = True
    dark = model.dark_rate_counts_s * model.exposure_s
    rows: list[dict[str, Any]] = []
    for feature, aperture in masks.items():
        usable = aperture & ~saturated & ~bad
        row: dict[str, Any] = dict(
            feature_set=feature,
            status="no_usable_pixels",
            aperture_pixels=int(aperture.sum()),
            usable_pixels=int(usable.sum()),
            excluded_saturated_pixels=int((aperture & saturated).sum()),
            excluded_bad_pixels=int((aperture & bad).sum()),
            scale_alternative_to_query=None,
            distance_fixed_variance=None,
            brightness_saturation_limited=None,
        )
        if usable.any():
            reference = np.maximum(alternative[usable] - dark, 0)
            if np.any(reference > 0):
                scale, distance, limited = _profile_brightness_distance(
                    reference,
                    np.maximum(query[usable] - dark, 0),
                    variance[usable],
                    np.full(int(usable.sum()), model.full_well_counts - dark),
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


def noisy_frame(
    mean: FloatArray, model: GeneralSpectrometerModel, seed: int
) -> tuple[FloatArray, BoolArray]:
    """One illustrative shot/read realization with clipping and the existing ADC helper."""
    if model.nonlinearity_curvature != 0:
        raise ValueError("linear detector required")
    sampled = np.maximum(
        sample_detector(mean, model.read_noise_std_counts, np.random.default_rng(seed)), 0
    )
    saturated = apply_saturation(sampled, model.full_well_counts)
    result = _quantize(saturated.counts, model.full_well_counts, model.adc_bits)
    result[list(model.bad_pixel_indices)] = 0
    return result, saturated.saturated_mask


def inspect_analysis(directory: Path) -> dict[str, Any]:
    no_links(directory.absolute())
    m = read_json(directory / "adjacent-confusion.manifest.json")
    if m["status"] != "completed" or m["content_sha256"] != digest(
        {k: v for k, v in m.items() if k != "content_sha256"}
    ):
        raise ValueError("completed source analysis with matching identity required")
    actual = {}
    for path in directory.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat analysis inventory required")
        if path.name != "adjacent-confusion.manifest.json":
            actual[path.name] = pin(path)["sha256"]
    if actual != m["output_hashes"]:
        raise ValueError("analysis output inventory mismatch")
    for b in m["source_bindings"]:
        no_links(Path(b["path"]))
        if pin(Path(b["path"]))["sha256"] != b["sha256"]:
            raise ValueError("analysis source changed")
    return m


def plots(
    root: Path,
    rows: list[dict[str, Any]],
    frames: dict[int, dict[str, Any]],
    pairs: list[dict[str, Any]],
    masks: dict[str, BoolArray],
    pixels: FloatArray,
    dark: float,
) -> None:
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), layout="constrained", sharex=True)
    for ax, pair in zip(axes, pairs, strict=True):
        q, a = int(pair["closest_query_id"]), int(pair["closest_alternative_id"])
        result = next(
            r for r in rows if r["pair"] == pair["pair"] and r["feature_set"] == "ten_lines"
        )
        scale = result["scale_alternative_to_query"]
        keep = masks["ten_lines"]
        query = frames[q]["expected"] - dark
        norm = max(float(query[keep].max()), 1.0)
        ax.plot(pixels[keep], query[keep] / norm, color="#34576F", lw=1, label="query mean")
        if scale is not None:
            ax.plot(
                pixels[keep],
                scale * (frames[a]["expected"][keep] - dark) / norm,
                color="#C47735",
                lw=1,
                ls="--",
                label="alternative mean, profiled brightness",
            )
        ax.scatter(
            pixels[keep],
            (frames[q]["noisy"][keep] - dark) / norm,
            color="#34576F",
            s=5,
            alpha=0.4,
            label="one query shot/read/ADC frame",
        )
        ax.set(
            title=f"Te pair {pair['pair']} eV; query sample {q}, alternative {a}",
            ylabel="Relative counts",
        )
        ax.grid(alpha=0.2)
        ax.legend(fontsize=7, loc="upper right")
    axes[-1].set_xlabel("Air wavelength / nm; representative-line apertures only")
    fig.suptitle("Representative adjacent-Te pairs through the inherited instrument")
    for extension in ("png", "svg"):
        fig.savefig(root / f"pixel-spectra.{extension}", dpi=180)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    for offset, feature, color in ((-0.18, "two_lines", "#34576F"), (0.18, "ten_lines", "#C47735")):
        values = [
            r["distance_fixed_variance"] if r["status"] == "compared" else np.nan
            for r in rows
            if r["feature_set"] == feature
        ]
        ax.bar(
            np.arange(4) + offset, values, width=0.36, color=color, label=feature.replace("_", " ")
        )
    ax.set(
        xticks=np.arange(4),
        xticklabels=[p["pair"] for p in pairs],
        xlabel="Selected adjacent Te pair / eV",
        ylabel="Fixed-variance profiled residual norm D",
        title="Same selected pairs; shot + read + ADC weights; no classification threshold",
    )
    ax.legend()
    for extension in ("png", "svg"):
        fig.savefig(root / f"pixel-distance.{extension}", dpi=180)
    plt.close(fig)


def results(root: Path, rows: list[dict[str, Any]]) -> None:
    for lang in ("zh", "en"):
        title = (
            "相邻Te代表谱形对：仪器与噪声预览"
            if lang == "zh"
            else "Adjacent-Te representative pairs: instrument/noise preview"
        )
        text = (
            "每组取T4正β、ne未知、十线最小失配的一对，保留原工况亮度。复用Maxwellian条件CR布居；"
            "全部29线经过原有源谱、响应、ILSF和像素积分。仪器继承T3：650–1100 nm、8192像素、"
            "0.10 nm高斯ILSF FWHM、0.1秒曝光、3 counts读噪；响应和转换系数为假设，非实测标定。"
            "每条代表线使用中心±0.5 nm窗口，重叠按最近线独占分配，两线窗口是十线子集。"
            "窗口包含所有29条支线的可能污染，不能当作纯单线强度。"
            "D在剔除任一名义帧饱和/坏像素后，以名义两帧方差之和为固定权重拟合非负整体亮度；"
            "方差包含散粒、读出与ADC量化项，未随拟合亮度更新；饱和约束和剔除数逐项保留。"
            "含噪帧仅为固定种子的示例，无蒙特卡洛误判率。此处不做全库像素最近邻搜索，"
            "D不是T4的百分比失配，也不是分类显著性、实验测温精度或概率。"
            if lang == "zh"
            else "For each adjacent Te pair, select T4's closest ten-line pair with positive betas "
            "and unknown ne. Keep original brightness. All 29 branches propagate through the "
            "existing source/response/ILSF/pixel model. Inherited assumptions: 650–1100 nm, "
            "8192 pixels, Gaussian ILSF FWHM 0.10 nm, exposure 0.1 s, read noise 3 counts; "
            "response/conversion are uncalibrated. Each representative line uses a +/-0.5 nm "
            "nearest-line aperture; two-line pixels are a subset. All-branch contamination is "
            "retained. Profile nonnegative alternative brightness using fixed nominal independent "
            "frame shot/read/ADC variance, excluding saturation/bad pixels. Variance is not "
            "updated after scaling. Report saturation constraints explicitly. Seeded noisy frames "
            "are illustrations, not Monte Carlo error rates. No full-library pixel search is "
            "performed. D is neither T4's percentage mismatch nor a significance, "
            "probability or experimental temperature accuracy."
        )
        lines = [
            f"# {title}",
            "",
            text,
            "",
            "![Pixel spectra](pixel-spectra.png)",
            "",
            "![Residual norms](pixel-distance.png)",
            "",
            "| Te/eV | aperture | status | usable pixels | saturated excluded | "
            "scale alt→query | D |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
        for r in rows:
            lines.append(
                f"| {r['pair']} | {r['feature_set']} | {r['status']} | {r['usable_pixels']} | "
                f"{r['excluded_saturated_pixels']} | {r['scale_alternative_to_query']} | "
                f"{r['distance_fixed_variance']} |"
            )
        lines += [
            "",
            "[Pair selection](selected-pairs.csv) · [Metrics](pixel-comparisons.csv) · "
            "[Frame diagnostics](frames.csv) · [Arrays](pixel-preview.npz) · "
            "[Provenance](pixel-preview.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    analysis = ROOT / "reports/m2_adjacent_temperature_confusion_20261023_v0.1.0"
    parent = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [analysis, parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    am = inspect_analysis(analysis)
    parent_manifest = parent / populations.MANIFEST
    if pin(parent_manifest) not in am["source_bindings"]:
        raise ValueError("T4 must bind the supplied T3 manifest")
    request_snapshot = read_json(parent / "request.snapshot.json")
    atomic_path = Path(request_snapshot["atomic_path"])
    z = populations.load_grid(parent, atomic_path)
    atomic = load_atomic_snapshot(atomic_path).snapshot
    if [t.transition_id for t in atomic.transitions] != list(z["transition_ids"]):
        raise ValueError("atomic branch order mismatch")
    request = PopulationSpectrumRequest.model_validate(request_snapshot["spectrum_request"])
    model = request.instrument.to_model()
    reference = read_json(analysis / "analysis-reference.json")
    all_ids = list(z["transition_ids"])
    ids = reference["selected_transition_ids"]
    centers = z["line_centers_m"][[all_ids.index(t) for t in ids]] * 1e9
    masks = window_masks(
        model.pixel_centers_m * 1e9,
        centers,
        [ids.index(t) for t in reference["policy"]["pair_transition_ids"]],
    )
    pairs: list[dict[str, Any]] = []
    for row in tables._rows(analysis / "comparisons.csv"):
        if (
            row["domain"] == "positive_beta_only"
            and row["density_mode"] == "unknown"
            and row["feature_set"] == "ten_lines"
        ):
            pairs.append(
                dict(
                    row,
                    pair=f"{float(row['temperature_a_eV']):g}/{float(row['temperature_b_eV']):g}",
                )
            )
    if [(float(p["temperature_a_eV"]), float(p["temperature_b_eV"])) for p in pairs] != [
        (1, 2),
        (2, 3),
        (3, 4),
        (4, 5),
    ]:
        raise ValueError("four ordered adjacent pairs required")
    sample_ids = sorted(
        {int(p[k]) for p in pairs for k in ("closest_query_id", "closest_alternative_id")}
    )
    source_paths = [
        *(Path(b["path"]) for b in am["source_bindings"]),
        *analysis.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/simulate/m2_population_spectrum_checked.py",
        ROOT / "src/arspectwin/simulate/m2_population_spectrum.py",
        ROOT / "src/arspectwin/instrument/general.py",
        ROOT / "src/arspectwin/instrument/detector.py",
        ROOT / "src/arspectwin/infer/m1_counts.py",
        ROOT / "src/arspectwin/simulate/m1_scenario_noise_exposure.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in source_paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
        random_noise_frames=0,
        brightness_profiles=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                spectrum_request=request.model_dump(mode="json"),
                aperture_half_width_nm=0.5,
                noise_seed_base=SEED,
                selection="T4_positive_beta_unknown_ne_ten_line_minimum",
                distance="nonnegative_brightness_fixed_nominal_independent_frame_variance",
                full_pixel_library_search=False,
                physical_model_assumptions=read_json(parent / "population-reference.json"),
            ),
        )
        samples = tables._rows(analysis / "samples.csv")
        selections = [
            dict(
                p,
                **{f"query_{k}": v for k, v in samples[int(p["closest_query_id"])].items()},
                **{
                    f"alternative_{k}": v
                    for k, v in samples[int(p["closest_alternative_id"])].items()
                },
            )
            for p in pairs
        ]
        tables._csv(root / "selected-pairs.csv", selections)
        frames: dict[int, dict[str, Any]] = {}
        diagnostics = []
        source = np.empty(0)
        for sample in sample_ids:
            index = np.unravel_index(sample, (2, 15, 6, 6))
            manifest["source_forwards"] += 1
            result = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=tuple(z["state_ids"]),
                population_fraction=z["population_fraction"][index],
                request=request,
            )
            manifest["instrument_forwards"] += 1
            observation = result.observation
            noisy, noise_sat = noisy_frame(observation.expected_linear_counts, model, SEED + sample)
            manifest["random_noise_frames"] += 1
            source = result.source_wavelength_m
            frames[sample] = dict(
                expected=observation.expected_linear_counts,
                adc=observation.counts,
                noisy=noisy,
                noisy_saturated=noise_sat,
                saturated=observation.saturated_mask,
                source=result.source_spectral_density_W_m2_sr_m,
            )
            previous = z["line_radiance_W_m2_sr"][index]
            diagnostics.append(
                dict(
                    sample_id=sample,
                    seed=SEED + sample,
                    maximum_expected_counts=float(observation.expected_linear_counts.max()),
                    saturated_pixels=int(observation.saturated_mask.sum()),
                    noisy_saturated_pixels=int(noise_sat.sum()),
                    max_relative_T3_line_difference=float(
                        np.max(abs(result.integrated_line_radiance_W_m2_sr / previous - 1))
                    ),
                    max_branch_integral_error=result.diagnostics[
                        "max_relative_branch_integral_error"
                    ],
                )
            )
        rows: list[dict[str, Any]] = []
        for p in pairs:
            q, a = int(p["closest_query_id"]), int(p["closest_alternative_id"])
            compared = compare_counts(frames[q]["expected"], frames[a]["expected"], model, masks)
            rows.extend(
                dict(
                    r,
                    pair=p["pair"],
                    query_sample_id=q,
                    alternative_sample_id=a,
                    source_ten_line_log_minimax=float(p["minimum_log_distance"]),
                )
                for r in compared
            )
            manifest["brightness_profiles"] += sum(r["status"] == "compared" for r in compared)
        tables._csv(root / "frames.csv", diagnostics)
        tables._csv(root / "pixel-comparisons.csv", rows)
        arrays: dict[str, Any] = dict(
            sample_ids=np.array(sample_ids),
            pixel_centers_m=model.pixel_centers_m,
            source_wavelength_m=source,
            two_line_mask=masks["two_lines"],
            ten_line_mask=masks["ten_lines"],
            **{
                key: np.stack([frames[s][key] for s in sample_ids]) for key in frames[sample_ids[0]]
            },
        )
        np.savez_compressed(root / "pixel-preview.npz", **arrays)
        plots(
            root,
            rows,
            frames,
            pairs,
            masks,
            model.pixel_centers_m * 1e9,
            model.dark_rate_counts_s * model.exposure_s,
        )
        results(root, rows)
        for b in bindings:
            if pin(Path(b["path"]))["sha256"] != b["sha256"]:
                raise ValueError("source changed during preview")
        manifest["status"] = "completed"
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    manifest["duration_s"] = perf_counter() - started
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "pixel-preview.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print({k: result[k] for k in ("status", "duration_s", "source_forwards", "error")})
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
