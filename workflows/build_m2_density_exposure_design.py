"""Exposure-design diagnostics on saved fixed-beta density candidates, without new CR."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import ArrayLike

from arspectwin.infer.m1_counts import BoolArray, detector_count_fit_mask
from arspectwin.infer.m2_continuous_refinement import FloatArray
from arspectwin.infer.m2_multiexposure_library import CountLibraryRanking, rank_multiexposure_counts
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables

ROOT = Path(__file__).resolve().parents[1]
BUDGETS = (1.01, 10.1, 101.0)


def evaluate_design(
    source_rate: FloatArray,
    candidate_rates: FloatArray,
    ids: tuple[str, ...],
    exposures_s: ArrayLike,
    model: GeneralSpectrometerModel,
    aperture: BoolArray,
) -> tuple[FloatArray, CountLibraryRanking, dict[str, Any]]:
    """Pre-clipping expected frames with per-frame noise and observation-only masks.

    No random draws or ADC rounding: ADC variance remains the existing scoring
    approximation. Pre-clipping means at/above full well are excluded, not fitted.
    """
    source, times = np.asarray(source_rate, dtype=float), np.asarray(exposures_s, dtype=float)
    if (
        source.shape != model.pixel_centers_m.shape
        or not np.isfinite(source).all()
        or np.any(source < 0)
        or not np.any(source > 0)
        or times.ndim != 1
        or times.size not in (1, 2)
        or not np.isfinite(times).all()
        or np.any(times <= 0)
    ):
        raise ValueError("finite source pixel rates and one or two positive exposures required")
    expected = times[:, None] * (source[None, :] + model.dark_rate_counts_s)
    ranking = rank_multiexposure_counts(expected, times, candidate_rates, ids, model, aperture)
    usable = np.stack([detector_count_fit_mask(f, model) for f in expected]) & aperture[None, :]
    saturated = expected >= model.full_well_counts
    adc_step = model.full_well_counts / (2**model.adc_bits - 1)
    variance = expected + model.read_noise_std_counts**2 + adc_step**2 / 12
    short_only = 0
    if times.size == 2:
        short, long = np.argsort(times)
        short_only = int(np.sum(usable[short] & ~usable[long]))
    return (
        expected,
        ranking,
        dict(
            total_exposure_s=float(times.sum()),
            frames=int(times.size),
            usable_measurements=ranking.usable_measurements,
            unique_usable_pixels=ranking.unique_usable_pixels,
            short_only_pixels=short_only,
            saturated_window_measurements=int(saturated[:, aperture].sum()),
            saturated_full_frame_measurements=int(saturated.sum()),
            read_variance_per_pixel=float(times.size * model.read_noise_std_counts**2),
            preclipping_peak_snr_diagnostic=float(
                np.max(times[:, None] * source / np.sqrt(variance))
            ),
            nominal_first_saturation_s=float(
                model.full_well_counts / np.max(source + model.dark_rate_counts_s)
            ),
        ),
    )


def saved_density_candidates(
    library: dict[str, Any], case_id: str
) -> tuple[FloatArray, FloatArray, list[dict[str, Any]]]:
    """Select rates AND coordinates by full saved case identity, never node index alone."""
    indices = np.flatnonzero(library["case_ids"] == case_id)
    if indices.size != 1:
        raise ValueError("one exact saved candidate case identity required")
    index = int(indices[0])
    rates, nodes = library["source_signal_rates"][index], library["log_ne"][index]
    labels: list[dict[str, Any]] = [
        dict(candidate_id=f"node-{i:02}-{p}", onset_policy=p, log_ne=float(value))
        for p in ("zero_onset", "clipped_table")
        for i, value in enumerate(nodes)
    ]
    return rates, nodes, labels


def inspect_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    manifest = read_json(parent / "fixed-beta.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed fixed-beta identity required")
    inventory = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat fixed-beta inventory required")
        if path.name != "fixed-beta.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"]:
        raise ValueError("fixed-beta outputs changed")
    for binding in manifest["source_bindings"]:
        no_links(Path(binding["path"]))
        if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
            raise ValueError("fixed-beta source changed")
    return manifest


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_fixed_beta_control_20261024_v0.1.0"
    heldout = ROOT / "reports/m2_heldout_retrieval_20261023_v0.1.0"
    spec_path = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0/request.snapshot.json"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, heldout, spec_path.parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = inspect_parent(parent)
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "tests/test_density_exposure_design.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    request = PopulationSpectrumRequest.model_validate(read_json(spec_path)["spectrum_request"])
    model = request.instrument.to_model()
    with np.load(heldout / "observations.npz", allow_pickle=False) as saved:
        obs = {k: saved[k].copy() for k in saved.files}
    with np.load(parent / "fixed-signals.npz", allow_pickle=False) as saved:
        library = {k: saved[k].copy() for k in saved.files}
    queries = tables._rows(heldout / "queries.csv")
    k_candidates = tables._rows(parent / "fixed-candidates.csv")
    old_scores = {(r["case_id"], r["candidate_id"]): float(r["weighted_sse"]) for r in k_candidates}
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        CR_evaluations=0,
        new_rate_averages=0,
        random_noise_frames=0,
        new_nonlinear_optimizations=0,
        candidate_scores=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                query_ids=["heldout-10", "heldout-18"],
                total_exposure_s=list(BUDGETS),
                strategies={"single_equal_time": "[T]", "joint_short_long": "[0.01,T-0.01]"},
                betas="known synthetic truth",
                Te="known query Te=1/5 eV",
                brightness="free shared",
                observation_kind="preclipping expected means; no random noise or ADC rounding",
                source_stationary=True,
                full_well_counts=model.full_well_counts,
                readout_overhead_included=False,
                confidence_cutoff=None,
            ),
        )
        summaries: list[dict[str, Any]] = []
        candidates: list[dict[str, Any]] = []
        profiles: list[dict[str, Any]] = []
        checks: list[dict[str, Any]] = []
        arrays: dict[str, Any] = {
            "wavelength_nm": model.pixel_centers_m * 1e9,
            "aperture_mask": obs["ten_line_mask"],
        }
        for qid in ("heldout-10", "heldout-18"):
            qi = next(i for i, q in enumerate(queries) if q["query_id"] == qid)
            truth = queries[qi]
            source = obs["expected"][qi, 0] / obs["exposures_s"][0] - model.dark_rate_counts_s
            if not np.isfinite(source).all() or np.any(source < 0):
                raise ValueError("saved preclipping source rate invalid")
            arrays[f"{qid}_source_rate"] = source
            for budget in BUDGETS:
                for strategy, times in (
                    ("single_equal_time", [budget]),
                    ("joint_short_long", [0.01, budget - 0.01]),
                ):
                    anchor_case = f"mean_control-{strategy}-ten_lines-{qid}"
                    rates, nodes, labels = saved_density_candidates(library, anchor_case)
                    by_id = {r["candidate_id"]: r for r in labels}
                    design_id = f"design-{len(summaries):02}"
                    expected, ranking, metrics = evaluate_design(
                        source, rates, tuple(by_id), times, model, obs["ten_line_mask"]
                    )
                    arrays[f"{design_id}_expected"] = expected
                    arrays[f"{design_id}_exposures_s"] = np.array(times)
                    local: list[dict[str, Any]] = [
                        dict(
                            design_id=design_id,
                            query_id=qid,
                            source_case_id=anchor_case,
                            **by_id[fit.candidate_id],
                            weighted_sse=fit.weighted_sse,
                            brightness_scale=fit.brightness_scale,
                            saturation_limited=fit.saturation_limited,
                        )
                        for fit in ranking.candidates
                    ]
                    candidates.extend(local)
                    node_rows: list[dict[str, Any]] = []
                    for value in nodes:
                        winner = min(
                            (r for r in local if r["log_ne"] == value),
                            key=lambda r: (r["weighted_sse"], r["candidate_id"]),
                        )
                        node_rows.append(dict(winner))
                    minimum = min(r["weighted_sse"] for r in node_rows)
                    profiles.extend(
                        dict(r, delta_sse=r["weighted_sse"] - minimum) for r in node_rows
                    )
                    summaries.append(
                        dict(
                            design_id=design_id,
                            query_id=qid,
                            strategy=strategy,
                            temperature_eV=float(truth["temperature_eV"]),
                            beta_1s4=float(truth["beta_1s4"]),
                            beta_1s2=float(truth["beta_1s2"]),
                            **metrics,
                            sampled_min_sse=minimum,
                            density_sse_span=max(r["weighted_sse"] for r in node_rows) - minimum,
                        )
                    )
                    if budget == BUDGETS[0]:
                        previous_case = f"mean_control-{strategy}-ten_lines-{qid}"
                        for row in local:
                            old = old_scores[previous_case, row["candidate_id"]]
                            np.testing.assert_allclose(
                                row["weighted_sse"], old, rtol=1e-8, atol=1e-12
                            )
                            checks.append(
                                dict(
                                    design_id=design_id,
                                    candidate_id=row["candidate_id"],
                                    previous_sse=old,
                                    current_sse=row["weighted_sse"],
                                    absolute_difference=abs(row["weighted_sse"] - old),
                                )
                            )
                    state["candidate_scores"] = len(candidates)
                    atomic_json(
                        root / "checkpoint.json",
                        dict(
                            completed_designs=len(summaries),
                            summary=summaries,
                            candidates=candidates,
                            density_profiles=profiles,
                        ),
                    )
        np.savez_compressed(root / "designs.npz", **arrays)
        tables._csv(root / "summary.csv", summaries)
        tables._csv(root / "candidates.csv", candidates)
        tables._csv(root / "density-profiles.csv", profiles)
        tables._csv(root / "baseline-checks.csv", checks)
        deliver(root, summaries, profiles, arrays)
        for binding in bindings:
            if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
                raise ValueError("source changed during exposure design")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "exposure-design.manifest.json", state)
    return state


def deliver(
    root: Path,
    summary: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    arrays: dict[str, Any],
) -> None:
    colors = {"single_equal_time": "#34576F", "joint_short_long": "#C47735"}
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for row, qid in enumerate(("heldout-10", "heldout-18")):
        for strategy, color in colors.items():
            selected = [s for s in summary if s["query_id"] == qid and s["strategy"] == strategy]
            for column, (key, label) in enumerate(
                (
                    ("density_sse_span", "Sampled density SSE span (known betas)"),
                    ("unique_usable_pixels", "Usable independent wavelength pixels"),
                )
            ):
                axes[row, column].plot(
                    BUDGETS, [s[key] for s in selected], ".-", color=color, label=strategy
                )
                axes[row, column].set(
                    xscale="log", xlabel="Total integration / s", ylabel=label, title=qid
                )
                axes[row, column].grid(alpha=0.2)
                axes[row, column].legend(fontsize=7)
        axes[row, 0].set_yscale("log")
    fig.suptitle("Expected-count conditional information; NOT confidence or recovery rate")
    save_figure(fig, root, "exposure-information")
    fig, axes = plt.subplots(2, 3, figsize=(12, 7), layout="constrained")
    for row, qid in enumerate(("heldout-10", "heldout-18")):
        for column, budget in enumerate(BUDGETS):
            ax = axes[row, column]
            for strategy, color in colors.items():
                s = next(
                    s
                    for s in summary
                    if s["query_id"] == qid
                    and s["strategy"] == strategy
                    and np.isclose(s["total_exposure_s"], budget)
                )
                points = [p for p in profiles if p["design_id"] == s["design_id"]]
                ax.plot(
                    [p["log_ne"] for p in points],
                    [p["delta_sse"] for p in points],
                    ".-",
                    color=color,
                    label=strategy,
                )
            ax.axvline(15.5, color="#555555", ls=":")
            ax.set(
                xlabel="log10(ne / m^-3)",
                ylabel="SSE - own sampled minimum",
                title=f"{qid}; integration={budget:g} s",
            )
            ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0), useOffset=False)
            ax.grid(alpha=0.2)
            if column == 0:
                ax.legend(fontsize=7)
    fig.suptitle("Density curves with ideal known betas; different linear y scales")
    save_figure(fig, root, "density-exposure-profiles")
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for row, qid in enumerate(("heldout-10", "heldout-18")):
        s = next(
            s
            for s in summary
            if s["query_id"] == qid
            and s["strategy"] == "joint_short_long"
            and np.isclose(s["total_exposure_s"], BUDGETS[-1])
        )
        times = arrays[f"{s['design_id']}_exposures_s"]
        frames = arrays[f"{s['design_id']}_expected"]
        fullwell = read_json(root / "request.snapshot.json")["full_well_counts"]
        for column, (time, frame) in enumerate(zip(times, frames, strict=True)):
            ax = axes[row, column]
            ax.plot(
                arrays["wavelength_nm"], frame, "--", color="#C47735", label="Pre-clipping mean"
            )
            ax.plot(
                arrays["wavelength_nm"],
                np.minimum(frame, fullwell),
                color="#34576F",
                label="Clipped mean illustration",
            )
            ax.axhline(fullwell, color="#555555", ls=":", label="Full well")
            ax.set(
                yscale="log",
                xlabel="Air wavelength / nm",
                ylabel="Expected counts including dark",
                title=f"{qid}; frame exposure={time:g} s",
            )
            ax.legend(fontsize=7)
    fig.suptitle("Simulated detector spectra; no random noise or ADC rounding")
    save_figure(fig, root, "detector-spectra")
    write_results(root, summary)


def save_figure(fig: Any, root: Path, name: str) -> None:
    for extension in ("png", "svg"):
        fig.savefig(root / f"{name}.{extension}", dpi=160)
    plt.close(fig)


def write_results(root: Path, summary: list[dict[str, Any]]) -> None:
    for lang in ("zh", "en"):
        text = (
            "# 弱谱曝光设计：信息增益与饱和\n\n"
            "复用heldout-10（Te1弱谱）与heldout-18（Te5亮谱参考）的源计数率及K候选。"
            "固定两个β为合成查询真值、Te为已知1/5 eV；这只是理想条件信息对照，非盲反演。"
            "各策略分别复用K对应19个ne节点，17个基础节点相同，2个附加节点可不同；"
            "不以node编号混用坐标。两政策逐节点择优，亮度仍自由。"
            "总积分1.01/10.1/101 s，各比较单帧[T]与双帧[0.01,T-0.01]，不含读出耗时。"
            "12设计、18帧期望、456评分；0新CR/速率/优化/随机帧。\n\n"
            "源信号及暗计数按曝光缩放，读噪每帧3 counts，方差仍包含散粒/读噪/ADC近似。"
            "保存未裁剪均值；达到满阱的观测像素按帧排除，不因候选过亮而删点。"
            "光谱图的裁剪曲线仅示意，不等于含噪ADC输出。SNR为裁剪前峰值诊断，"
            "饱和后不代表可用信息。短帧补回数相对其配对长帧，不等于相对同总时单帧的增益。\n\n"
            "密度SSE跨度不是置信区间或精度；每条ΔSSE减自己的采样最小值。"
            "不同曝光的掩码与权重都变化，不把旧SSE乘曝光比例。假定积分期间等离子体稳定，"
            "未考虑漂移、宇宙射线、读出时延或暗计数标定误差。长积分只是模拟设计，"
            "不据单一案例推荐最优曝光或认证密度可恢复性。1.01 s全部分数与K期望控制对照保存。\n\n"
            if lang == "zh"
            else "# Weak-spectrum exposure design: information versus saturation\n\n"
            "Reuse saved source rates/K candidates for weak heldout-10 (known Te1) and bright "
            "heldout-18 (known Te5 reference). Fix betas to synthetic truth as an IDEAL "
            "conditional control, NOT blind retrieval. Reuse each strategy's 19 density nodes "
            "(17 base nodes match; two extra anchors may differ). Never conflate node indices. "
            "both policies and free brightness. "
            "Compare total integrations 1.01/10.1/101 s: single [T] versus joint [0.01,T-0.01], "
            "excluding readout time. 12 designs, 18 expected frames, 456 scores; no new CR, rates, "
            "optimization or random frames.\n\n"
            "Scale source/dark counts, retain per-frame read noise and shot/read/ADC variance. "
            "Save pre-clipping means and exclude observed saturation per frame, independent of "
            "candidate brightness. Clipped spectra are illustrative means, not noisy ADC outputs. "
            "Peak SNR is pre-clipping diagnostic only. Short-only recovery is relative to the "
            "paired long frame, not the equal-total single exposure.\n\n"
            "SSE spans are not confidence or accuracy; each delta curve uses its own "
            "sampled minimum. Masks/weights change with exposure: never rescale old SSE "
            "directly. Assume a stationary "
            "plasma, ignoring drift, cosmic rays, readout overhead and dark-calibration error. "
            "Long integrations are design simulations, not optimal-exposure or density-recovery "
            "certification. All 1.01 s scores are checked against K mean controls.\n\n"
        )
        text += (
            "| query | total/s | strategy | density SSE span | usable wavelengths | "
            "short-only | saturated window measurements |\n"
            "|---|---:|---|---:|---:|---:|---:|\n"
        )
        for s in summary:
            text += (
                f"| {s['query_id']} | {s['total_exposure_s']:g} | {s['strategy']} | "
                f"{s['density_sse_span']:.8g} | {s['unique_usable_pixels']} | "
                f"{s['short_only_pixels']} | {s['saturated_window_measurements']} |\n"
            )
        for name in ("exposure-information", "density-exposure-profiles", "detector-spectra"):
            text += f"\n![{name}]({name}.png)\n"
        text += (
            "\n[Summary](summary.csv) · [Candidate scores](candidates.csv) · "
            "[Density profiles](density-profiles.csv) · [Arrays](designs.npz) · "
            "[Baseline checks](baseline-checks.csv) · [Provenance](exposure-design.manifest.json)\n"
        )
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print({k: state[k] for k in ("status", "duration_s", "candidate_scores", "error")})
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
