"""Refine held-out ten-line cases at five fixed Te values with grid-seeded local fits."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.constants import elementary_charge

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.infer.m2_continuous_refinement import FixedTeCRResponse, refine_profiled_counts
from arspectwin.instrument.affine_response_lines import CPU_GOLDEN_RELATIVE_L2_TOLERANCE
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows import build_m2_temperature_populations as populations

ROOT = Path(__file__).resolve().parents[1]
LOWER = np.array([15.0, -6.0, -6.0])
UPPER = np.array([17.0, 0.0, 0.0])


def inspect_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    m = read_json(parent / "heldout.manifest.json")
    if m["status"] != "completed" or m["content_sha256"] != digest(
        {k: v for k, v in m.items() if k != "content_sha256"}
    ):
        raise ValueError("completed heldout identity required")
    inventory = {}
    for p in parent.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat heldout inventory required")
        if p.name != "heldout.manifest.json":
            inventory[p.name] = pin(p)["sha256"]
    if inventory != m["output_hashes"]:
        raise ValueError("heldout outputs changed")
    for b in m["source_bindings"]:
        no_links(Path(b["path"]))
        if pin(Path(b["path"]))["sha256"] != b["sha256"]:
            raise ValueError("heldout source changed")
    return m


def deliver(root: Path, cases: list[dict[str, Any]], attempts: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), layout="constrained")
    for ax, kind in zip(axes, ("mean_control", "noisy"), strict=True):
        for shift, key, label, color in (
            (-0.18, "grid_Te_eV", "Grid", "#34576F"),
            (0.18, "refined_Te_eV", "Refined", "#C47735"),
        ):
            counts = [
                sum(
                    c[key] == c["true_Te_eV"]
                    for c in cases
                    if c["input_kind"] == kind and c["strategy"] == s
                )
                for s in ("joint_short_long", "single_equal_time")
            ]
            ax.bar(np.arange(2) + shift, counts, width=0.36, label=label, color=color)
        ax.set(
            xticks=range(2),
            xticklabels=["joint", "single"],
            ylim=(0, 21),
            ylabel="Truth Te ranked first / 20 cases",
            title=kind.replace("_", " "),
        )
        ax.legend()
    fig.suptitle("Ten-line refinement; five fixed Te; finite grid-seeded local starts")
    for extension in ("png", "svg"):
        fig.savefig(root / f"refinement.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        text = (
            "# 固定Te下连续ne/β精修\n\n"
            "仅处理十线观测，复用20个未入库工况的期望/含噪、双/单曝光，共80组。"
            "每组对5个Te、两种政策各取最佳正β库候选作为初值，共800次局部优化。"
            "初值仅由观测排序提供，真值参数不参与启动。以log10(ne,β1s4,β1s2)为变量，"
            "边界[15,-6,-6]至[17,0,0]，亮度按固定观测权重解析消元。"
            "全部离散候选（含β=0）保留基线；每Te取基线及已访问有效连续点的最小SSE，"
            "保留点不一定等于优化器最终点。\n\n"
            "矩阵按电子ne比例、固定辐射及两个βA分解，每次前向重新求解CR并检查原布居约束；"
            "计数通过已验证的状态响应基底生成。20个真值参数仅用于独立前向一致性检查。"
            "max_nfev=80，ftol/xtol/gtol均1e-8；为避免弱信号提前停止，优化残差除以固定初始范数，"
            "最终排名使用未缩放SSE。计算预算及终止设置不是精度认证。\n\n"
            "attempts.csv保留优化器成功、状态0预算耗尽、异常、实际CR调用数、最终点边界和"
            "Jacobian奇异值；这些终点诊断不属于被保留的最佳访问点。"
            "非收敛尝试的有效改进点也可能被选中，case明确记录该状态。"
            "有限初值不保证全局最优；低SSE不保证ne/β唯一，Te仍是5个离散值。"
            "单次噪声案例不代表误判率或实验准确率。\n\n"
            if lang == "zh"
            else "# Continuous density/beta refinement at fixed Te\n\n"
            "Ten-line:20queries×mean/noisy×joint/single=80groups. At5Te and2policies "
            "start from best positive-beta candidates:800attempts.No truth-based starts. "
            "Optimize log10(ne,beta4,beta2) in[15,-6,-6]to[17,0,0],profiling brightness with "
            "fixed weights.Retain grid candidates including zero betas;eachTe score "
            "is the minimum over grid and valid visited continuous points.The retained "
            "point may differ from the optimizer endpoint.\n\n"
            "Decompose matrices into density-scaled electrons,fixed radiation,two beta*A terms. "
            "Every forward solvesCR with existing invariants and verified response basis. "
            "Truth parameters only check forward agreement.Max_nfev80,ftol/xtol/gtol1e-8;normalize "
            "solver residuals by fixed initial norm,but rank originalSSE.Budgets/stopping settings "
            "do not certify accuracy.\n\n"
            "attempts.csv retains convergence,budgets,exceptions,CRcalls,endpoint "
            "bounds/Jacobian singular values.Endpoint diagnostics do not describe the best "
            "visited point.A nonconverged valid improvement may win and is explicitly flagged. "
            "Finite starts do not prove global optimality or unique density/betas. "
            "Te remains discrete and one noise realization does not estimate error rates or "
            "experimental accuracy.\n\n"
        )
        lines = [
            text,
            "![Refinement](refinement.png)",
            "",
            "| input | strategy | grid Te matches /20 | refined Te matches /20 |",
            "|---|---|---:|---:|",
        ]
        for kind in ("mean_control", "noisy"):
            for strategy in ("joint_short_long", "single_equal_time"):
                selected = [
                    c for c in cases if (c["input_kind"], c["strategy"]) == (kind, strategy)
                ]
                lines.append(
                    f"| {kind} | {strategy} | "
                    f"{sum(c['grid_Te_eV'] == c['true_Te_eV'] for c in selected)} | "
                    f"{sum(c['refined_Te_eV'] == c['true_Te_eV'] for c in selected)} |"
                )
        lines += [
            "",
            f"Converged: {sum(a['optimizer_success'] for a in attempts)}/{len(attempts)}; "
            f"budget exhausted: {sum(a['optimizer_status'] == 0 for a in attempts)}; "
            f"exceptions: {sum(a['optimizer_status'] == -1 for a in attempts)}.",
            "",
            "[Cases](cases.csv) · [Attempts](attempts.csv) · [Te scores](temperature-scores.csv) · "
            "[Compiled arrays](compiled-models.npz) · [Forward checks](validation.csv) · "
            "[Provenance](refinement.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_heldout_retrieval_20261023_v0.1.0"
    library = ROOT / "reports/m2_full_pixel_library_20261023_v0.1.0"
    grid_dir = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, library, grid_dir])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = inspect_parent(parent)
    spec = read_json(grid_dir / "request.snapshot.json")
    grid = populations.load_grid(grid_dir, Path(spec["atomic_path"]))
    atomic = load_atomic_snapshot(spec["atomic_path"]).snapshot
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    model = request.instrument.to_model()
    with np.load(parent / "observations.npz", allow_pickle=False) as saved:
        obs = {k: saved[k].copy() for k in saved.files}
    with np.load(library / "line-basis.npz", allow_pickle=False) as saved:
        basis = saved["source_count_rate_per_radiance"].copy()
    states = tuple(str(s) for s in grid["state_ids"])
    lookup = {s: i for i, s in enumerate(states)}
    levels = {level.level_id: level for level in atomic.levels}
    mapping = np.zeros((15, 8192))
    for t, row in zip(atomic.transitions, basis, strict=True):
        coefficient = (
            t.einstein_a_s
            * (levels[t.upper_level_id].energy_eV - levels[t.lower_level_id].energy_eV)
            * elementary_charge
        )
        coefficient *= request.total_argon_density_m3 * request.line_of_sight_m / (4 * np.pi)
        mapping[lookup[t.upper_level_id]] += coefficient * row
    kernels = {}
    for k, policy in enumerate(grid["onset_policies"]):
        for te in (1.0, 2.0, 3.0, 4.0, 5.0):
            ci = next(
                i
                for i, (t, d) in enumerate(
                    zip(grid["case_temperature_eV"], grid["case_electron_density_m3"], strict=True)
                )
                if t == te and d == 1e16
            )
            matrices = np.zeros((4, 15, 15))
            for rate, group, fr, to in zip(
                grid["process_rate_s"][k, ci, -1, -1],
                grid["process_groups"],
                grid["process_from_state_ids"],
                grid["process_to_state_ids"],
                strict=True,
            ):
                part = 0 if str(group).startswith("electron_") else 1
                if group == "4s_resonance_ground_radiation":
                    part = 2 if fr == spec["resonance_state_ids"]["1s4"] else 3
                i = lookup[fr]
                matrices[part, i, i] -= rate
                if to:
                    matrices[part, lookup[to], i] += rate
            kernels[te, str(policy)] = matrices
    labels = tables._rows(library / "library.csv")
    old_cases = [c for c in tables._rows(parent / "cases.csv") if c["feature_set"] == "ten_lines"]
    old_te = {
        (r["case_id"], float(r["temperature_eV"])): r
        for r in tables._rows(parent / "temperature-rankings.csv")
    }
    queries = tables._rows(parent / "queries.csv")
    qindex = {q["query_id"]: i for i, q in enumerate(queries)}
    seeds: dict[str, dict[tuple[float, str], dict[str, str]]] = {}
    with (parent / "rankings.csv").open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if "-ten_lines-" not in r["case_id"]:
                continue
            label = labels[int(r["candidate_id"][7:])]
            if float(label["beta_1s4"]) > 0 and float(label["beta_1s2"]) > 0:
                seeds.setdefault(r["case_id"], {}).setdefault(
                    (float(label["temperature_eV"]), label["onset_policy"]), label
                )
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/infer/m2_continuous_refinement.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        optimization_attempts=0,
        CR_evaluations=0,
        new_rate_averages=0,
        random_noise_frames=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                log_lower=LOWER.tolist(),
                log_upper=UPPER.tolist(),
                max_nfev=80,
                stopping_tolerances=1e-8,
                feature_set="ten_lines",
                preserve_all_grid_candidates=True,
                initialization="best_positive_beta_candidate_per_Te_policy",
                truth_used_for_starts=False,
            ),
        )
        validation = []
        for qi, q in enumerate(queries):
            forward = FixedTeCRResponse(
                states, kernels[float(q["temperature_eV"]), q["onset_policy"]], mapping
            )
            predicted = (
                forward.signal(
                    np.log10([float(q[x]) for x in ("density_m3", "beta_1s4", "beta_1s2")])
                )
                * 0.01
                + 0.002
            )
            reference = obs["expected"][qi, 0]
            error = float(np.linalg.norm(predicted - reference) / np.linalg.norm(reference))
            validation.append(dict(query_id=q["query_id"], relative_L2=error))
            if error > CPU_GOLDEN_RELATIVE_L2_TOLERANCE:
                raise ValueError("compiled CR response fails existing CPU-reference tolerance")
        np.savez_compressed(
            root / "compiled-models.npz",
            state_ids=np.array(states),
            model_Te_eV=np.array([t for t, p in kernels]),
            model_policies=np.array([p for t, p in kernels]),
            matrices_s=np.stack(list(kernels.values())),
            state_pixel_rate=mapping,
        )
        tables._csv(root / "validation.csv", validation)
        attempts: list[dict[str, Any]] = []
        scores: list[dict[str, Any]] = []
        cases: list[dict[str, Any]] = []
        for old in old_cases:
            qi = qindex[old["query_id"]]
            sel = [0, 1] if old["strategy"] == "joint_short_long" else [2]
            observed = obs["expected" if old["input_kind"] == "mean_control" else "noisy"][qi, sel]
            times = obs["exposures_s"][sel]
            use = (
                np.stack([detector_count_fit_mask(f, model) for f in observed])
                & obs["ten_line_mask"][None, :]
            )
            fi, pi = np.nonzero(use)
            dark = model.dark_rate_counts_s * times[:, None]
            target = (observed - dark)[use]
            variance = (
                detector_count_standard_deviation_counts(observed.ravel(), model).reshape(
                    observed.shape
                )[use]
                ** 2
            )
            headroom = np.broadcast_to(model.full_well_counts - dark, observed.shape)[use]
            local_scores = []
            for te in (1.0, 2.0, 3.0, 4.0, 5.0):
                baseline = old_te[old["case_id"], te]
                label = labels[int(baseline["best_candidate_id"][7:])]
                best: dict[str, Any] = dict(
                    case_id=old["case_id"],
                    temperature_eV=te,
                    weighted_sse=float(baseline["weighted_sse"]),
                    source="grid",
                    attempt_id="",
                    density_m3=float(label["density_m3"]),
                    beta_1s4=float(label["beta_1s4"]),
                    beta_1s2=float(label["beta_1s2"]),
                    onset_policy=label["onset_policy"],
                    optimizer_success=None,
                )
                for policy in ("zero_onset", "clipped_table"):
                    seed = seeds[old["case_id"]][te, policy]
                    initial = np.log10(
                        [float(seed[x]) for x in ("density_m3", "beta_1s4", "beta_1s2")]
                    )
                    forward = FixedTeCRResponse(
                        states, kernels[te, policy], mapping[:, pi] * times[fi][None, :]
                    )
                    fit = refine_profiled_counts(
                        forward.signal, target, variance, headroom, initial, LOWER, UPPER
                    )
                    aid = f"{old['case_id']}-{te:g}-{policy}"
                    state["optimization_attempts"] += 1
                    state["CR_evaluations"] += fit.forward_calls
                    attempts.append(
                        dict(
                            attempt_id=aid,
                            case_id=old["case_id"],
                            temperature_eV=te,
                            onset_policy=policy,
                            seed_candidate_id=seed["candidate_id"],
                            log_ne=float(fit.log_parameters[0]),
                            log_beta4=float(fit.log_parameters[1]),
                            log_beta2=float(fit.log_parameters[2]),
                            initial_sse=fit.initial_sse,
                            weighted_sse=fit.weighted_sse,
                            brightness_scale=fit.brightness_scale,
                            optimizer_success=fit.optimizer_success,
                            optimizer_status=fit.optimizer_status,
                            optimizer_message=fit.optimizer_message,
                            forward_calls=fit.forward_calls,
                            nfev=fit.nfev,
                            optimizer_endpoint_active_bounds=str(fit.active_bounds),
                            optimizer_endpoint_singular_values=str(fit.jacobian_singular_values),
                            selected_from=fit.selected_from,
                        )
                    )
                    if fit.weighted_sse < best["weighted_sse"]:
                        ne, b4, b2 = 10.0**fit.log_parameters
                        best.update(
                            weighted_sse=fit.weighted_sse,
                            source="refined",
                            attempt_id=aid,
                            density_m3=float(ne),
                            beta_1s4=float(b4),
                            beta_1s2=float(b2),
                            onset_policy=policy,
                            optimizer_success=fit.optimizer_success,
                        )
                local_scores.append(best)
            local_scores.sort(key=lambda r: (r["weighted_sse"], r["temperature_eV"]))
            scores.extend(dict(s, rank=i) for i, s in enumerate(local_scores, 1))
            winner = local_scores[0]
            cases.append(
                dict(
                    case_id=old["case_id"],
                    query_id=old["query_id"],
                    input_kind=old["input_kind"],
                    strategy=old["strategy"],
                    true_Te_eV=float(old["true_Te_eV"]),
                    grid_Te_eV=float(old["predicted_Te_eV"]),
                    grid_sse=float(old["best_sse"]),
                    refined_Te_eV=winner["temperature_eV"],
                    refined_sse=winner["weighted_sse"],
                    selected_source=winner["source"],
                    attempt_id=winner["attempt_id"],
                    selected_optimizer_success=winner["optimizer_success"],
                    density_m3=winner["density_m3"],
                    beta_1s4=winner["beta_1s4"],
                    beta_1s2=winner["beta_1s2"],
                    selected_on_boundary=winner["beta_1s4"] == 0
                    or winner["beta_1s2"] == 0
                    or any(
                        np.isclose(np.log10(winner[k]), b, rtol=0, atol=1e-8)
                        for k, limits in (
                            ("density_m3", (15, 17)),
                            ("beta_1s4", (-6, 0)),
                            ("beta_1s2", (-6, 0)),
                        )
                        for b in limits
                    ),
                )
            )
            if len(cases) % 10 == 0:
                print({"completed_case_groups": len(cases), "attempts": len(attempts)}, flush=True)
        tables._csv(root / "cases.csv", cases)
        tables._csv(root / "attempts.csv", attempts)
        tables._csv(root / "temperature-scores.csv", scores)
        deliver(root, cases, attempts)
        for b in bindings:
            if pin(Path(b["path"]))["sha256"] != b["sha256"]:
                raise ValueError("source changed during refinement")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "refinement.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print(
        {
            k: state[k]
            for k in ("status", "duration_s", "optimization_attempts", "CR_evaluations", "error")
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
