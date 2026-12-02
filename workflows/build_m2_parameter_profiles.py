"""Local nuisance-parameter profiles for eight saved representative observations."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.infer.m2_continuous_refinement import FixedTeCRResponse
from arspectwin.infer.m2_parameter_profiles import refine_fixed_coordinate
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables

ROOT = Path(__file__).resolve().parents[1]
LOWER, UPPER = np.array([15.0, -6.0, -6.0]), np.array([17.0, 0.0, 0.0])
PARAMETERS = ("log_ne", "log_beta4", "log_beta2")
POLICIES = ("zero_onset", "clipped_table")


def inspect_parent(parent: Path) -> dict[str, Any]:
    """Validate the frozen refinement inventory and all its pinned sources."""
    no_links(parent.absolute())
    manifest = read_json(parent / "refinement.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed refinement identity required")
    inventory = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat refinement inventory required")
        if path.name != "refinement.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"]:
        raise ValueError("refinement output changed")
    for source in manifest["source_bindings"]:
        no_links(Path(source["path"]))
        if pin(Path(source["path"]))["sha256"] != source["sha256"]:
            raise ValueError("refinement source changed")
    return manifest


def scan_case(
    case: dict[str, str],
    starts: dict[str, list[np.ndarray[Any, Any]]],
    forwards: dict[str, FixedTeCRResponse],
    target: np.ndarray[Any, Any],
    variance: np.ndarray[Any, Any],
    headroom: np.ndarray[Any, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Minimize over a finite set of local starts and both discrete policies."""
    attempts, profiles = [], []
    for axis, parameter in enumerate(PARAMETERS):
        # Anchors come from observation-only fits, never from query truth.
        anchors = [starts[p][0][axis] for p in POLICIES]
        values = np.unique(np.r_[np.linspace(LOWER[axis], UPPER[axis], 17), anchors])
        for node, value in enumerate(values):
            local = []
            for policy in POLICIES:
                for start_index, initial in enumerate(starts[policy]):
                    result = refine_fixed_coordinate(
                        forwards[policy].signal,
                        target,
                        variance,
                        headroom,
                        initial,
                        LOWER,
                        UPPER,
                        axis=axis,
                        value=float(value),
                    )
                    fit = result.fit
                    attempt = dict(
                        profile_id=f"{case['case_id']}-{parameter}-{node}",
                        attempt_id=f"{case['case_id']}-{parameter}-{node}-{policy}-{start_index}",
                        case_id=case["case_id"],
                        parameter=parameter,
                        fixed_value=float(value),
                        temperature_eV=float(case["refined_Te_eV"]),
                        onset_policy=policy,
                        start_kind="saved_refined" if start_index == 0 else "original_grid",
                        **{k: float(v) for k, v in zip(PARAMETERS, result.parameters, strict=True)},
                        initial_sse=fit.initial_sse,
                        weighted_sse=fit.weighted_sse,
                        brightness_scale=fit.brightness_scale,
                        optimizer_success=fit.optimizer_success,
                        optimizer_status=fit.optimizer_status,
                        optimizer_message=fit.optimizer_message,
                        forward_calls=fit.forward_calls,
                        nfev=fit.nfev,
                    )
                    attempts.append(attempt)
                    local.append(attempt)
            winner = min(local, key=lambda a: (a["weighted_sse"], a["attempt_id"]))
            profiles.append(dict(winner, attempts_at_node=len(local)))
    return attempts, profiles


def deliver(root: Path, cases: list[dict[str, str]], profiles: list[dict[str, Any]]) -> None:
    for query_id in ("heldout-10", "heldout-18"):
        selected = [c for c in cases if c["query_id"] == query_id]
        truth = next(
            q for q in tables._rows(root / "truth-markers.csv") if q["query_id"] == query_id
        )
        for mode in ("residual", "compensation"):
            fig, axes = plt.subplots(4, 3, figsize=(12, 12), layout="constrained")
            for row, case in enumerate(selected):
                for axis, parameter in enumerate(PARAMETERS):
                    ax = axes[row, axis]
                    points = [
                        p
                        for p in profiles
                        if p["case_id"] == case["case_id"] and p["parameter"] == parameter
                    ]
                    x = [p["fixed_value"] for p in points]
                    if mode == "residual":
                        ax.semilogy(
                            x,
                            [max(p["weighted_sse"], np.finfo(float).tiny) for p in points],
                            ".-",
                            color="#34576F",
                            label="Local profile",
                        )
                        ax.axhline(
                            float(case["refined_sse"]),
                            color="#C47735",
                            ls="--",
                            label="Previous best",
                        )
                        ax.set_ylabel("Raw weighted SSE (log scale)")
                    else:
                        for free_axis, free_name in enumerate(PARAMETERS):
                            if free_axis != axis:
                                shift = 16 if free_axis == 0 else 0
                                label = "log10(ne / 1e16)" if shift else free_name
                                ax.plot(
                                    x, [p[free_name] - shift for p in points], ".-", label=label
                                )
                        ax.set_ylabel("Refitted free log coordinates")
                    ax.set_xlabel(parameter)
                    if float(case["refined_Te_eV"]) == float(truth["temperature_eV"]):
                        key = ("density_m3", "beta_1s4", "beta_1s2")[axis]
                        ax.axvline(
                            np.log10(float(truth[key])),
                            color="#555555",
                            ls=":",
                            label="Truth coordinate (same Te)",
                        )
                    ax.set_title(
                        f"{case['input_kind']} / {case['strategy']}\n"
                        f"selected Te={case['refined_Te_eV']} eV",
                        fontsize=9,
                    )
                    ax.grid(alpha=0.2)
                    if row == 0:
                        ax.legend(fontsize=7)
            fig.suptitle(f"{query_id}: {mode}; finite local starts, both policies")
            for extension in ("png", "svg"):
                fig.savefig(root / f"{mode}-{query_id}.{extension}", dpi=160)
            plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_continuous_refinement_20261023_v0.1.0"
    heldout = ROOT / "reports/m2_heldout_retrieval_20261023_v0.1.0"
    library = ROOT / "reports/m2_full_pixel_library_20261023_v0.1.0"
    spec_path = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0/request.snapshot.json"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, heldout, library, spec_path.parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    manifest = inspect_parent(parent)
    paths = [
        *(Path(b["path"]) for b in manifest["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/infer/m2_parameter_profiles.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    with np.load(parent / "compiled-models.npz", allow_pickle=False) as saved:
        compiled = {k: saved[k].copy() for k in saved.files}
    with np.load(heldout / "observations.npz", allow_pickle=False) as saved:
        obs = {k: saved[k].copy() for k in saved.files}
    model = PopulationSpectrumRequest.model_validate(
        read_json(spec_path)["spectrum_request"]
    ).instrument.to_model()
    queries = tables._rows(heldout / "queries.csv")
    qi = {q["query_id"]: i for i, q in enumerate(queries)}
    cases = [
        c
        for c in tables._rows(parent / "cases.csv")
        if c["query_id"] in ("heldout-10", "heldout-18")
    ]
    previous = tables._rows(parent / "attempts.csv")
    labels = {r["candidate_id"]: r for r in tables._rows(library / "library.csv")}
    old_temperatures = {
        (r["case_id"], float(r["temperature_eV"])): r
        for r in tables._rows(heldout / "temperature-rankings.csv")
    }
    if len(cases) != 8:
        raise ValueError("eight representative cases required")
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
                query_ids=["heldout-10", "heldout-18"],
                base_nodes_per_axis=17,
                fixed_temperature="previous observation-selected winner",
                policies=list(POLICIES),
                log_lower=LOWER.tolist(),
                log_upper=UPPER.tolist(),
                max_nfev=80,
                starts=["saved_refined", "original_grid"],
                truth_used_for_starts=False,
                confidence_cutoff=None,
                global_optimum_certified=False,
            ),
        )
        attempts: list[dict[str, Any]] = []
        profiles: list[dict[str, Any]] = []
        baselines: list[dict[str, Any]] = []
        for case in cases:
            query_index, te = qi[case["query_id"]], float(case["refined_Te_eV"])
            select = [0, 1] if case["strategy"] == "joint_short_long" else [2]
            observed = obs["expected" if case["input_kind"] == "mean_control" else "noisy"][
                query_index, select
            ]
            times = obs["exposures_s"][select]
            mask = np.stack([detector_count_fit_mask(f, model) for f in observed])
            mask &= obs["ten_line_mask"][None, :]
            fi, pi = np.nonzero(mask)
            dark = model.dark_rate_counts_s * times[:, None]
            target = (observed - dark)[mask]
            variance = (
                detector_count_standard_deviation_counts(observed.ravel(), model).reshape(
                    observed.shape
                )[mask]
                ** 2
            )
            headroom = np.broadcast_to(model.full_well_counts - dark, observed.shape)[mask]
            starts, forwards = {}, {}
            for policy in POLICIES:
                old = next(
                    a
                    for a in previous
                    if a["case_id"] == case["case_id"]
                    and float(a["temperature_eV"]) == te
                    and a["onset_policy"] == policy
                )
                seed = labels[old["seed_candidate_id"]]
                starts[policy] = [
                    np.array([float(old[k]) for k in PARAMETERS]),
                    np.log10([float(seed[k]) for k in ("density_m3", "beta_1s4", "beta_1s2")]),
                ]
                mi = next(
                    i
                    for i, (t, p) in enumerate(
                        zip(compiled["model_Te_eV"], compiled["model_policies"], strict=True)
                    )
                    if t == te and p == policy
                )
                forwards[policy] = FixedTeCRResponse(
                    tuple(str(s) for s in compiled["state_ids"]),
                    compiled["matrices_s"][mi],
                    compiled["state_pixel_rate"][:, pi] * times[fi][None, :],
                )
            local_attempts, local_profiles = scan_case(
                case, starts, forwards, target, variance, headroom
            )
            attempts.extend(local_attempts)
            profiles.extend(local_profiles)
            grid = old_temperatures[case["case_id"], te]
            label = labels[grid["best_candidate_id"]]
            baselines.append(
                dict(
                    case_id=case["case_id"],
                    temperature_eV=te,
                    weighted_sse=float(grid["weighted_sse"]),
                    **{k: label[k] for k in ("density_m3", "beta_1s4", "beta_1s2", "onset_policy")},
                    outside_log_domain=float(label["beta_1s4"]) == 0
                    or float(label["beta_1s2"]) == 0,
                )
            )
            state["optimization_attempts"] = len(attempts)
            state["CR_evaluations"] += sum(a["forward_calls"] for a in local_attempts)
            # Persist completed groups, so an interrupted run retains usable rows.
            atomic_json(
                root / "checkpoint.json",
                dict(
                    completed_case_ids=[b["case_id"] for b in baselines],
                    attempts=attempts,
                    profiles=profiles,
                ),
            )
            print({"completed_groups": len(baselines), "attempts": len(attempts)}, flush=True)
        tables._csv(root / "attempts.csv", attempts)
        tables._csv(root / "profiles.csv", profiles)
        tables._csv(root / "cases.csv", [dict(c) for c in cases])
        tables._csv(root / "grid-baselines.csv", baselines)
        tables._csv(
            root / "truth-markers.csv", [dict(queries[qi[q]]) for q in ("heldout-10", "heldout-18")]
        )
        deliver(root, cases, profiles)
        write_results(root, cases, attempts, profiles)
        for source in bindings:
            if pin(Path(source["path"]))["sha256"] != source["sha256"]:
                raise ValueError("source changed during profile calculation")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "profiles.manifest.json", state)
    return state


def write_results(
    root: Path,
    cases: list[dict[str, str]],
    attempts: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
) -> None:
    for lang in ("zh", "en"):
        text = (
            "# 参数可辨识性：局部剖面诊断\n\n"
            "复用heldout-10/18的期望/含噪、双/单曝光，共8组十线观测。固定各组上次观测选出的Te，"
            "不是固定为真值温度。每次固定一个log参数，重拟合另两个，亮度按原权重解析消元。"
            "每轴17个全域节点加两政策保存解的坐标；两政策各从保存精修解与原网格初值出发。"
            "真值不参与启动。这里只考察正β域[1e-6,1]及ne=[1e15,1e17]；"
            "旧网格（含零β）每Te基线单独保存，不与连续剖面拼接。\n\n"
            "图中纵轴是原始加权SSE，不是概率、置信度或误判率。折线仅连接计算节点；"
            "有限局部起点给全局剖面最小值的上界估计，政策切换和局部盆地可能造成跳变。"
            "保存最低有效访问点，即使该次优化未收敛也保留状态，不能只凭低SSE宣布成功。"
            "补偿图显示每节点所选解的两个自由坐标（ne减去16便于同图），不代表唯一关系。"
            "含噪误差或平坦谷不能直接解释为物理参数变化；不设置信心阈值，不给置信区间。"
            "仅8组代表案例、同一模型和单次噪声，不推广为全域或实验结论。\n\n"
            if lang == "zh"
            else "# Identifiability: local parameter profiles\n\n"
            "Eight ten-line groups: heldout-10/18 × mean/noisy × joint/single. Fix the previously "
            "observation-selected Te, not truth. Fix one log coordinate, refit the other two and "
            "analytically profile shared brightness with original observation masks/weights. "
            "Use 17 full-domain nodes plus both policies' saved fit coordinates; each policy "
            "starts from its saved fit and original grid seed. No truth-based starts. "
            "Positive beta domain [1e-6,1], density [1e15,1e17]. Retain previous per-Te grid "
            "baselines (including zero beta) separately; do not splice them into log profiles.\n\n"
            "Plots show raw weighted SSE, not probability, confidence or misclassification rates. "
            "Lines only join evaluated nodes. Finite local starts estimate global profile minima "
            "from above; policy switches/local basins may cause jumps. Best valid visited points "
            "are retained even for unsuccessful attempts, with statuses saved. Compensation "
            "plots show two selected free log coordinates (density shifted by 16), not a unique "
            "relationship. Flat valleys/noisy errors do not establish physical parameter changes. "
            "No confidence cutoffs or intervals; eight same-model, single-noise cases only.\n\n"
        )
        text += (
            f"Groups: {len(cases)}; nodes: {len(profiles)}; attempts: {len(attempts)}; "
            f"converged: {sum(a['optimizer_success'] for a in attempts)}; "
            f"budget exhausted: {sum(a['optimizer_status'] == 0 for a in attempts)}; "
            f"exceptions: {sum(a['optimizer_status'] == -1 for a in attempts)}.\n\n"
        )
        for query_id in ("heldout-10", "heldout-18"):
            text += f"## {query_id}\n\n![Residual](residual-{query_id}.png)\n\n"
            text += f"![Compensation](compensation-{query_id}.png)\n\n"
        text += (
            "[Profiles](profiles.csv) · [All attempts](attempts.csv) · "
            "[Grid baselines](grid-baselines.csv) · [Truth metadata](truth-markers.csv) · "
            "[Cases](cases.csv) · [Provenance](profiles.manifest.json)\n"
        )
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write(text)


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
