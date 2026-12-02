"""Ideal known-beta density control, not a truth-assisted blind retrieval benchmark."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m2_continuous_refinement import FixedTeCRResponse, FloatArray
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("zero_onset", "clipped_table")


def fixed_beta_signals(
    forward: Callable[[FloatArray], FloatArray], log_ne: FloatArray, betas: tuple[float, float]
) -> FloatArray:
    """Evaluate density nodes with two positive fixed betas in the existing domain."""
    density, beta = np.asarray(log_ne, dtype=float), np.asarray(betas, dtype=float)
    if (
        density.ndim != 1
        or not density.size
        or not np.isfinite(density).all()
        or np.any(density < 15)
        or np.any(density > 17)
        or beta.shape != (2,)
        or not np.isfinite(beta).all()
        or np.any(beta < 1e-6)
        or np.any(beta > 1)
    ):
        raise ValueError("finite density nodes and positive in-domain fixed betas required")
    result = np.stack([forward(np.r_[value, np.log10(beta)]) for value in density])
    if result.ndim != 2 or not np.isfinite(result).all() or np.any(result < 0):
        raise ValueError("finite nonnegative signal vectors required")
    return np.asarray(result, dtype=float)


def inspect_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    manifest = read_json(parent / "profiles.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed profile identity required")
    inventory = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat profile inventory required")
        if path.name != "profiles.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"]:
        raise ValueError("profile outputs changed")
    for source in manifest["source_bindings"]:
        no_links(Path(source["path"]))
        if pin(Path(source["path"]))["sha256"] != source["sha256"]:
            raise ValueError("profile source changed")
    return manifest


def compare_density_nodes(
    free: list[dict[str, Any]], fixed: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Compare identical density nodes; never clip negative local-search gaps."""
    keys = [(r["case_id"], float(r["fixed_value"])) for r in free]
    fixed_keys = {(r["case_id"], float(r["log_ne"])) for r in fixed}
    if not keys or len(keys) != len(set(keys)) or set(keys) != fixed_keys:
        raise ValueError("matched unique density nodes required")
    winners = []
    for case_id, value in keys:
        local = [r for r in fixed if r["case_id"] == case_id and float(r["log_ne"]) == value]
        if len(local) != 2 or {r["onset_policy"] for r in local} != set(POLICIES):
            raise ValueError("two policies required at all nodes")
        winners.append(min(local, key=lambda r: (float(r["weighted_sse"]), r["onset_policy"])))
    scores = np.array(
        [
            [float(a["weighted_sse"]), float(b["weighted_sse"])]
            for a, b in zip(free, winners, strict=True)
        ]
    )
    if not np.isfinite(scores).all() or np.any(scores < 0):
        raise ValueError("finite nonnegative SSE required")
    if len({k[0] for k in keys}) != 1:
        raise ValueError("one case per comparison required")
    minima = scores.min(axis=0)
    return [
        dict(
            case_id=key[0],
            log_ne=key[1],
            free_beta_sse=float(s[0]),
            fixed_beta_sse=float(s[1]),
            fixed_minus_free_sse=float(s[1] - s[0]),
            free_delta_sse=float(s[0] - minima[0]),
            fixed_delta_sse=float(s[1] - minima[1]),
            fixed_policy=winner["onset_policy"],
        )
        for key, s, winner in zip(keys, scores, winners, strict=True)
    ]


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_parameter_profiles_20261024_v0.1.0"
    refinement = ROOT / "reports/m2_continuous_refinement_20261023_v0.1.0"
    heldout = ROOT / "reports/m2_heldout_retrieval_20261023_v0.1.0"
    spec_path = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0/request.snapshot.json"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, refinement, heldout, spec_path.parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = inspect_parent(parent)
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "tests/test_fixed_beta_control.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    with np.load(refinement / "compiled-models.npz", allow_pickle=False) as saved:
        compiled = {k: saved[k].copy() for k in saved.files}
    with np.load(heldout / "observations.npz", allow_pickle=False) as saved:
        obs = {k: saved[k].copy() for k in saved.files}
    model = PopulationSpectrumRequest.model_validate(
        read_json(spec_path)["spectrum_request"]
    ).instrument.to_model()
    cases = tables._rows(parent / "cases.csv")
    free_profiles = [p for p in tables._rows(parent / "profiles.csv") if p["parameter"] == "log_ne"]
    queries = tables._rows(heldout / "queries.csv")
    qindex = {q["query_id"]: i for i, q in enumerate(queries)}
    if len(cases) != 8:
        raise ValueError("eight existing representative cases required")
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
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                beta_mode="known synthetic truth; ideal conditional control only",
                temperature_mode="previous observation-selected Te",
                brightness_mode="free shared",
                density_nodes="exact saved free-beta density profile nodes",
                onset_policies=list(POLICIES),
                confidence_cutoff=None,
                delta_SSE_reference="own curve minimum over saved nodes, not global minimum",
            ),
        )
        all_fixed: list[dict[str, Any]] = []
        comparisons: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        signals, node_arrays = [], []
        for case in cases:
            qi = qindex[case["query_id"]]
            truth = queries[qi]
            te = float(case["refined_Te_eV"])
            free = sorted(
                [p for p in free_profiles if p["case_id"] == case["case_id"]],
                key=lambda p: float(p["fixed_value"]),
            )
            nodes = np.array([float(p["fixed_value"]) for p in free])
            betas = float(truth["beta_1s4"]), float(truth["beta_1s2"])
            rates: list[FloatArray] = []
            labels: list[dict[str, Any]] = []
            for policy in POLICIES:
                mi = next(
                    i
                    for i, (t, p) in enumerate(
                        zip(compiled["model_Te_eV"], compiled["model_policies"], strict=True)
                    )
                    if t == te and p == policy
                )
                response = FixedTeCRResponse(
                    tuple(str(s) for s in compiled["state_ids"]),
                    compiled["matrices_s"][mi],
                    compiled["state_pixel_rate"],
                )
                rates.append(fixed_beta_signals(response.signal, nodes, betas))
                state["CR_evaluations"] += len(nodes)
                labels.extend(
                    dict(
                        candidate_id=f"node-{i:02}-{policy}",
                        log_ne=float(value),
                        onset_policy=policy,
                        beta_1s4=betas[0],
                        beta_1s2=betas[1],
                    )
                    for i, value in enumerate(nodes)
                )
            signal = np.concatenate(rates)
            signals.append(signal)
            node_arrays.append(nodes)
            select = [0, 1] if case["strategy"] == "joint_short_long" else [2]
            observed = obs["expected" if case["input_kind"] == "mean_control" else "noisy"][
                qi, select
            ]
            ranking = rank_multiexposure_counts(
                observed,
                obs["exposures_s"][select],
                signal,
                tuple(r["candidate_id"] for r in labels),
                model,
                obs["ten_line_mask"],
            )
            by_id = {r["candidate_id"]: r for r in labels}
            fixed = [
                dict(
                    case_id=case["case_id"],
                    temperature_eV=te,
                    **by_id[fit.candidate_id],
                    weighted_sse=fit.weighted_sse,
                    brightness_scale=fit.brightness_scale,
                    saturation_limited=fit.saturation_limited,
                )
                for fit in ranking.candidates
            ]
            local = compare_density_nodes(free, fixed)
            all_fixed.extend(fixed)
            comparisons.extend(local)
            free_sse, fixed_sse = [
                np.array([r[k] for r in local]) for k in ("free_beta_sse", "fixed_beta_sse")
            ]
            summaries.append(
                dict(
                    case_id=case["case_id"],
                    query_id=case["query_id"],
                    input_kind=case["input_kind"],
                    strategy=case["strategy"],
                    selected_Te_eV=te,
                    true_Te_eV=float(truth["temperature_eV"]),
                    beta_1s4=betas[0],
                    beta_1s2=betas[1],
                    nodes=len(nodes),
                    free_sse_min=float(free_sse.min()),
                    fixed_sse_min=float(fixed_sse.min()),
                    free_sse_span=float(np.ptp(free_sse)),
                    fixed_sse_span=float(np.ptp(fixed_sse)),
                    fixed_best_log_ne=float(nodes[np.argmin(fixed_sse)]),
                    true_log_ne=float(np.log10(float(truth["density_m3"]))),
                    min_fixed_minus_free=float(np.min(fixed_sse - free_sse)),
                    usable_measurements=ranking.usable_measurements,
                    unique_usable_pixels=ranking.unique_usable_pixels,
                )
            )
            atomic_json(
                root / "checkpoint.json",
                dict(
                    completed_cases=len(summaries),
                    fixed_candidates=all_fixed,
                    comparisons=comparisons,
                    summary=summaries,
                ),
            )
        np.savez_compressed(
            root / "fixed-signals.npz",
            case_ids=np.array([c["case_id"] for c in cases]),
            log_ne=np.stack(node_arrays),
            source_signal_rates=np.stack(signals),
        )
        tables._csv(root / "cases.csv", [dict(c) for c in cases])
        tables._csv(root / "fixed-candidates.csv", all_fixed)
        tables._csv(root / "comparison.csv", comparisons)
        tables._csv(root / "summary.csv", summaries)
        deliver(root, summaries, comparisons)
        for b in bindings:
            if pin(Path(b["path"]))["sha256"] != b["sha256"]:
                raise ValueError("source changed during fixed-beta control")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "fixed-beta.manifest.json", state)
    return state


def deliver(root: Path, summary: list[dict[str, Any]], comparisons: list[dict[str, Any]]) -> None:
    for qid in ("heldout-10", "heldout-18"):
        fig, axes = plt.subplots(4, 2, figsize=(10, 11), layout="constrained")
        selected = [s for s in summary if s["query_id"] == qid]
        for row, s in enumerate(selected):
            points = [r for r in comparisons if r["case_id"] == s["case_id"]]
            for column, (key, label, color) in enumerate(
                (
                    ("free_delta_sse", "Free betas", "#34576F"),
                    ("fixed_delta_sse", "Known betas (ideal control)", "#C47735"),
                )
            ):
                ax = axes[row, column]
                ax.plot([r["log_ne"] for r in points], [r[key] for r in points], ".-", color=color)
                if s["selected_Te_eV"] == s["true_Te_eV"]:
                    ax.axvline(s["true_log_ne"], ls=":", color="#555555", label="Truth density")
                ax.set(
                    xlabel="log10(ne / m^-3)",
                    ylabel="SSE - own sampled minimum",
                    title=(
                        f"{s['input_kind']} / {s['strategy']}\n"
                        f"{label}; Te={s['selected_Te_eV']:g} eV"
                    ),
                )
                ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0), useOffset=False)
                ax.grid(alpha=0.2)
        fig.suptitle(f"{qid}: conditional density contrast; note DIFFERENT linear y scales")
        for extension in ("png", "svg"):
            fig.savefig(root / f"density-control-{qid}.{extension}", dpi=160)
        plt.close(fig)
    write_results(root, summary)


def write_results(root: Path, summary: list[dict[str, Any]]) -> None:
    for lang in ("zh", "en"):
        text = (
            "# β已知条件下的密度剖面对照\n\n"
            "固定β取已有合成查询的真实值，仅为理想已知参数对照，不是盲反演。复用8组原始观测，"
            "Te保持上次观测所选值，密度节点与自由β剖面完全一致；两种政策均评估并取最低SSE，"
            "亮度仍自由。固定β侧无非线性优化；自由β侧复用之前有限起点的局部解。"
            "若固定β得分更低，原始有符号差值保留，不修改旧结果。\n\n"
            "每条ΔSSE曲线减去本曲线自己的采样最低值，绝非统一零点或全局最小值。"
            "左右列纵轴尺度不同，必须看数字，不能凭视觉宽窄比较。原始SSE及其跨度保存在表中。"
            "heldout-10含噪单曝光仍固定错选的5 eV（真实1 eV），不能当作真温度下的密度结论。"
            "不设置置信门槛、不输出置信区间；同一模型和单次噪声不代表实验精度。\n\n"
            if lang == "zh"
            else "# Density profiles with known betas\n\n"
            "Betas are fixed to saved synthetic truth: an ideal known-parameter control, NOT blind "
            "retrieval. Reuse eight observations, previously selected Te, identical density nodes, "
            "both policies and free shared brightness. No nonlinear optimization on the fixed "
            "side; reuse prior finite-start local fits on the free side. "
            "Preserve negative fixed-minus-free "
            "score gaps without modifying old results.\n\n"
            "Each delta-SSE curve subtracts its OWN sampled minimum, not a common reference or "
            "certified global minimum. Left/right panels use DIFFERENT linear y scales: "
            "read numbers, "
            "not apparent widths. Raw scores/spans are saved. Noisy single heldout-10 retains its "
            "incorrect selected Te=5 eV (truth 1 eV). No confidence cutoffs/intervals "
            "or experimental "
            "accuracy claims; same-model, single-noise controls only.\n\n"
        )
        text += (
            "| query | input | exposure | Te/eV | free SSE span | fixed SSE span | "
            "fixed best log ne |\n"
            "|---|---|---|---:|---:|---:|---:|\n"
        )
        for s in summary:
            text += (
                f"| {s['query_id']} | {s['input_kind']} | {s['strategy']} | "
                f"{s['selected_Te_eV']:g} | {s['free_sse_span']:.8g} | "
                f"{s['fixed_sse_span']:.8g} | {s['fixed_best_log_ne']:.8g} |\n"
            )
        for qid in ("heldout-10", "heldout-18"):
            text += f"\n## {qid}\n\n![Density control](density-control-{qid}.png)\n"
        text += (
            "\n[Raw comparison](comparison.csv) · [All policy scores](fixed-candidates.csv) · "
            "[Summary](summary.csv) · [Signals](fixed-signals.npz) · "
            "[Provenance](fixed-beta.manifest.json)\n"
        )
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print({k: state[k] for k in ("status", "duration_s", "CR_evaluations", "error")})
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
