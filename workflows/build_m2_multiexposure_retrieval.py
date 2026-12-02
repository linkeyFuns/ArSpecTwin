"""Demonstrate observed-only multi-exposure ranking of eight saved CR spectra."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables

ROOT = Path(__file__).resolve().parents[1]
STRATEGIES = {"joint_short_long": (0, 1), "single_equal_time": (2,)}


def inspect_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    m = read_json(parent / "joint-exposure.manifest.json")
    if m["status"] != "completed" or m["content_sha256"] != digest(
        {k: v for k, v in m.items() if k != "content_sha256"}
    ):
        raise ValueError("completed joint-exposure source identity required")
    output = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat source inventory required")
        if path.name != "joint-exposure.manifest.json":
            output[path.name] = pin(path)["sha256"]
    if output != m["output_hashes"]:
        raise ValueError("parent inventory changed")
    for binding in m["source_bindings"]:
        path = Path(binding["path"])
        no_links(path)
        if pin(path)["sha256"] != binding["sha256"]:
            raise ValueError("parent source changed")
    return m


def deliver(root: Path, cases: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(9, 7), layout="constrained")
    for ax, (strategy, feature) in zip(
        axes.flat, [(s, f) for s in STRATEGIES for f in ("two_lines", "ten_lines")], strict=True
    ):
        matrix = np.zeros((5, 5), dtype=int)
        for c in cases:
            if (
                c["input_kind"] == "noisy"
                and c["strategy"] == strategy
                and c["feature_set"] == feature
            ):
                matrix[int(c["true_Te_eV"]) - 1, int(c["predicted_Te_eV"]) - 1] += 1
        ax.imshow(matrix, vmin=0, vmax=2, cmap="Blues")
        for i in range(5):
            for j in range(5):
                ax.text(
                    j,
                    i,
                    str(matrix[i, j]),
                    ha="center",
                    va="center",
                    color="white" if matrix[i, j] == 2 else "black",
                )
        ax.set(
            xticks=range(5),
            yticks=range(5),
            xticklabels=range(1, 6),
            yticklabels=range(1, 6),
            xlabel="Top-ranked Te / eV",
            ylabel="Synthetic truth Te / eV",
            title=f"{strategy.replace('_', ' ')}; {feature.replace('_', ' ')}",
        )
    fig.suptitle("Eight in-library cases; one saved noisy realization each")
    for extension in ("png", "svg"):
        fig.savefig(root / f"retrieval-cases.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        text = (
            "# 多曝光有限谱库检索演示\n\n"
            "调用`arspectwin.infer.m2_multiexposure_library.rank_multiexposure_counts`，输入"
            "多帧计数、曝光时间、源计数率候选库、候选ID、仪器和选线窗口；可传显式有效像素"
            "掩码。返回全部候选的排序、共享亮度尺度、加权SSE、残差范数及饱和约束状态。"
            "非法输入、空有效窗口、候选在有效窗口内完全无信号均抛出ValueError。\n\n"
            "候选为先前8个CR工况，覆盖Te=1/2/3/4/5 eV，分别1/2/2/2/1个工况。"
            "复用24帧，无新正演或随机抽样。每个样品分别用期望谱作自洽控制、保存的含噪帧"
            "作单次演示；比较双曝光0.01+1 s与单帧1.01 s、两线与十线，共64次排序。"
            "同一合成工况也在候选库中，属于库内检索检查，没有独立测试集。\n\n"
            "所有候选使用由观测确定的同一有效像素与方差V=observed+σ_read²+Δ_ADC²/12，"
            "模板为确定性均值，故不额外加入模板散粒噪声。逐帧扣除暗计数，保留扣暗后负值；"
            "只拟合一个跨帧共享的非负亮度。名义模板过亮可缩放，不因候选而剔除观测；拟合"
            "均值受有效像素满阱余量约束。相同SSE按候选ID排序。每个温度以其有限工况的最小"
            "SSE排序；各温度工况数不均，不构成温度后验概率。\n\n"
            "本次分数与前面的两谱D不同，不能直接比较数值。低计数零裁剪及量化会使观测"
            "方差近似和拟合产生偏差，单次排序计数不等于误判率。当前只报告5个离散温度，"
            "未证明连续温度精度、库外泛化、完整物理闭合或实验适用性。\n\n"
            if lang == "zh"
            else "# Multi-exposure finite-library retrieval demonstration\n\n"
            "Call `arspectwin.infer.m2_multiexposure_library.rank_multiexposure_counts` with "
            "observed frames, exposures, source count-rate templates, candidate IDs, instrument "
            "and aperture; optional valid masks are accepted. Returns ranked candidates, shared "
            "brightness, weighted SSE/residual and saturation constraint. Invalid inputs, empty "
            "windows and zero usable template signals raise ValueError.\n\n"
            "Eight saved CR candidates cover Te1/2/3/4/5eV with1/2/2/2/1 snapshots. Reuse24frames "
            "without forward solves or noise draws. Eight samples×mean/noisy×joint/single×two/ten "
            "lines yield64rankings. Source cases are also in the library: this is an in-library "
            "check, not an independent test set.\n\n"
            "All candidates use the same observation-derived pixels and fixed variance "
            "V=observed+σ_read²+Δ_ADC²/12. Deterministic templates add no shot variance. "
            "Subtract per-frame dark and retain negative residual observations; fit one shared "
            "nonnegative brightness. Bright templates can scale down without discarding pixels. "
            "Fitted means stay within usable-pixel headroom. Exact ties sort by candidate ID. "
            "A temperature score is the minimum SSE over its available snapshots; unequal "
            "snapshot counts and these scores do not define posterior probabilities.\n\n"
            "Scores differ from earlier pairwise D. Low-count clipping/quantization can bias "
            "plug-in weights and fits. Single noisy realizations do not estimate error rates. "
            "Only five discrete temperatures are returned; continuous accuracy, out-of-library "
            "generalization, physical closure and experimental applicability unverified.\n\n"
        )
        lines = [
            text,
            "![Saved-case rankings](retrieval-cases.png)",
            "",
            "| input | strategy | aperture | Te matches / 8 | exact snapshot matches / 8 |",
            "|---|---|---|---:|---:|",
        ]
        for kind in ("mean_control", "noisy"):
            for strategy in STRATEGIES:
                for feature in ("two_lines", "ten_lines"):
                    selected = [
                        c
                        for c in cases
                        if (c["input_kind"], c["strategy"], c["feature_set"])
                        == (kind, strategy, feature)
                    ]
                    lines.append(
                        f"| {kind} | {strategy} | {feature} | "
                        f"{sum(c['temperature_matches'] for c in selected)} | "
                        f"{sum(c['snapshot_matches'] for c in selected)} |"
                    )
        lines += [
            "",
            "[Case results](cases.csv) · [All candidates](rankings.csv) · "
            "[Temperature rankings](temperature-rankings.csv) · [Library](library.csv) · "
            "[Arrays](retrieval-inputs.npz) · [Provenance](retrieval.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_joint_exposure_20261023_v0.1.0"
    base = ROOT / "reports/m2_adjacent_pixel_preview_20261023_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, base])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = inspect_parent(parent)
    request = read_json(parent / "request.snapshot.json")
    model = PopulationSpectrumRequest.model_validate(
        request["parent_request"]["spectrum_request"]
    ).instrument.to_model()
    with np.load(parent / "joint-exposure.npz", allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    expected, noisy, ids, times = (
        arrays[k] for k in ("expected", "noisy", "sample_ids", "exposures_s")
    )
    if (
        expected.shape != (3, 8, model.pixel_centers_m.size)
        or noisy.shape != expected.shape
        or not np.array_equal(times, np.array([0.01, 1.0, 1.01]))
        or len(set(ids)) != 8
    ):
        raise ValueError("saved joint observation layout mismatch")
    labels = {}
    for pair in tables._rows(base / "selected-pairs.csv"):
        for role in ("query", "alternative"):
            sample = int(pair[f"{role}_sample_id"])
            labels[sample] = {
                k.removeprefix(role + "_"): v for k, v in pair.items() if k.startswith(role + "_")
            }
    candidate_ids = tuple(f"sample-{int(s)}" for s in ids)
    labels_by_id = {cid: labels[int(s)] for cid, s in zip(candidate_ids, ids, strict=True)}
    rates = np.maximum(expected[0] / times[0] - model.dark_rate_counts_s, 0)
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/infer/m2_multiexposure_library.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        retrieval_calls=0,
        candidate_fits=0,
        new_rate_averages=0,
        population_solves=0,
        source_forwards=0,
        instrument_forwards=0,
        random_noise_frames=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                parent_request=request,
                candidate_ids=candidate_ids,
                observation_only_weights=True,
                template_variance_included=False,
                truth_used_by_ranker=False,
                independent_test_set=False,
                new_quality_gate=False,
            ),
        )
        tables._csv(
            root / "library.csv",
            [dict(candidate_id=cid, **labels_by_id[cid]) for cid in candidate_ids],
        )
        np.savez_compressed(
            root / "retrieval-inputs.npz",
            source_rate_counts_s=rates,
            candidate_ids=np.array(candidate_ids),
            exposures_s=times,
            pixel_centers_m=arrays["pixel_centers_m"],
            expected=expected,
            noisy=noisy,
            two_line_mask=arrays["two_line_mask"],
            ten_line_mask=arrays["ten_line_mask"],
        )
        cases: list[dict[str, Any]] = []
        rankings: list[dict[str, Any]] = []
        temperatures: list[dict[str, Any]] = []
        for kind, observations in (("mean_control", expected), ("noisy", noisy)):
            for strategy, sel in STRATEGIES.items():
                for feature in ("two_lines", "ten_lines"):
                    for si, sid in enumerate(ids):
                        case_id = f"{kind}-{strategy}-{feature}-{int(sid)}"
                        out = rank_multiexposure_counts(
                            observations[list(sel), si],
                            times[list(sel)],
                            rates,
                            candidate_ids,
                            model,
                            arrays["two_line_mask" if feature == "two_lines" else "ten_line_mask"],
                        )
                        state["retrieval_calls"] += 1
                        state["candidate_fits"] += len(out.candidates)
                        ranked = [
                            dict(
                                asdict(f),
                                case_id=case_id,
                                temperature_eV=float(
                                    labels_by_id[f.candidate_id]["temperature_eV"]
                                ),
                            )
                            for f in out.candidates
                        ]
                        rankings.extend(ranked)
                        best_by_te: dict[float, dict[str, Any]] = {}
                        for fit in ranked:
                            best_by_te.setdefault(fit["temperature_eV"], fit)
                        te_order = sorted(
                            best_by_te.values(),
                            key=lambda f: (f["weighted_sse"], f["candidate_id"]),
                        )
                        temperatures.extend(
                            dict(
                                case_id=case_id,
                                rank=i,
                                temperature_eV=f["temperature_eV"],
                                weighted_sse=f["weighted_sse"],
                                best_candidate_id=f["candidate_id"],
                            )
                            for i, f in enumerate(te_order, 1)
                        )
                        best = ranked[0]
                        true_te = float(labels[int(sid)]["temperature_eV"])
                        cases.append(
                            dict(
                                case_id=case_id,
                                input_kind=kind,
                                strategy=strategy,
                                feature_set=feature,
                                source_sample_id=int(sid),
                                true_Te_eV=true_te,
                                predicted_Te_eV=best["temperature_eV"],
                                best_candidate_id=best["candidate_id"],
                                best_sse=best["weighted_sse"],
                                best_brightness_scale=best["brightness_scale"],
                                temperature_sse_gap=te_order[1]["weighted_sse"]
                                - te_order[0]["weighted_sse"],
                                temperature_matches=best["temperature_eV"] == true_te,
                                snapshot_matches=best["candidate_id"] == f"sample-{int(sid)}",
                                usable_measurements=out.usable_measurements,
                                unique_usable_pixels=out.unique_usable_pixels,
                            )
                        )
        tables._csv(root / "rankings.csv", rankings)
        tables._csv(root / "cases.csv", cases)
        tables._csv(root / "temperature-rankings.csv", temperatures)
        deliver(root, cases)
        for binding in bindings:
            if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
                raise ValueError("source changed during retrieval")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "retrieval.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print(
        {
            k: state[k]
            for k in ("status", "duration_s", "retrieval_calls", "candidate_fits", "error")
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
