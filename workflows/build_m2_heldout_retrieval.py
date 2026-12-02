"""Independent off-grid density/beta CR queries against the frozen 1080-case library."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.kinetics.heldout_density import rescale_electron_density
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.resonance_reweight import reweight_resonance_escape
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_adjacent_pixel_preview as preview
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows import build_m2_temperature_populations as populations

ROOT = Path(__file__).resolve().parents[1]
EXPOSURES = (0.01, 1.0, 1.01)
STRATEGIES = {"joint_short_long": (0, 1), "single_equal_time": (2,)}


def load_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    m = read_json(parent / "full-library.manifest.json")
    if m["status"] != "completed" or m["content_sha256"] != digest(
        {k: v for k, v in m.items() if k != "content_sha256"}
    ):
        raise ValueError("completed full-library identity required")
    inventory = {}
    for p in parent.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat library inventory required")
        if p.name != "full-library.manifest.json":
            inventory[p.name] = pin(p)["sha256"]
    if inventory != m["output_hashes"]:
        raise ValueError("full library inventory mismatch")
    for b in m["source_bindings"]:
        no_links(Path(b["path"]))
        if pin(Path(b["path"]))["sha256"] != b["sha256"]:
            raise ValueError("full library source changed")
    return m


def query_conditions() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for policy in ("zero_onset", "clipped_table"):
        for te in (1.0, 2.0, 3.0, 4.0, 5.0):
            for j, ne in enumerate((np.sqrt(1e15 * 1e16), np.sqrt(1e16 * 1e17))):
                betas = (1e-5, float(np.sqrt(0.01 * 0.1)))
                rows.append(
                    dict(
                        query_id=f"heldout-{len(rows):02d}",
                        onset_policy=policy,
                        temperature_eV=te,
                        density_m3=float(ne),
                        beta_1s4=betas[j],
                        beta_1s2=betas[1 - j],
                    )
                )
    return rows


def deliver(root: Path, cases: list[dict[str, Any]], queries: list[dict[str, Any]]) -> None:
    settings = [(s, f) for s in STRATEGIES for f in ("two_lines", "ten_lines")]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, kind in zip(axes, ("mean_control", "noisy"), strict=True):
        counts = [
            sum(
                c["temperature_matches"]
                for c in cases
                if (c["input_kind"], c["strategy"], c["feature_set"]) == (kind, s, f)
            )
            for s, f in settings
        ]
        ax.bar(range(4), counts, color=("#34576F", "#C47735", "#34576F", "#C47735"))
        ax.set(
            xticks=range(4),
            xticklabels=["joint / two", "joint / ten", "single / two", "single / ten"],
            ylim=(0, 21),
            ylabel="Truth Te ranked first / 20 off-grid cases",
            title=kind.replace("_", " "),
        )
        ax.tick_params(axis="x", labelsize=8)
    fig.suptitle("Off-grid density/beta; independent CR and full forward; existing Te nodes")
    for extension in ("png", "svg"):
        fig.savefig(root / f"heldout-results.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        intro = (
            "# 未入库密度与β工况的独立CR检索\n\n"
            "20个工况覆盖两种起点政策、Te=1/2/3/4/5 eV和ne=√(10¹⁵×10¹⁶)、"
            "√(10¹⁶×10¹⁷) m⁻³。两个正β取10⁻⁵与√(0.01×0.1)，按密度档互换；"
            "ne和两个β均不在原候选轴上，已逐项检查参数组合不在1080点库内。"
            "温度仍在库温度节点上。\n\n"
            "复用固定Te的来源绑定速率系数，以保存的β=1、ne=10¹⁶ m⁻³过程为参考。"
            "仅电子过程随ne缩放；29条自发辐射不变，两条共振回落由原接口按βA重加权。"
            "每个工况重新组装139过程、15状态矩阵并解归一化稳态，沿用已有残差及守恒约束。"
            "不插值布居或库谱。20个工况均通过原完整源谱/仪器正演，然后缩放期望计数至"
            "0.01/1/1.01 s，生成60帧固定种子散粒/读噪/饱和/ADC示例。"
            "不使用候选基底生成查询真值；光学和CR物理假设与候选库相同。\n\n"
            "使用冻结1080候选库和观测固定权重，期望/含噪、双/单曝光、两/十线共160次排序。"
            "期望控制组检查离网格失配，含噪组额外包含单次噪声影响；无重复抽样误判率，"
            "未检验连续温度、不同物理模型、实测标定误差或实验准确率。"
            "保存的真值仅在排序完成后核对，结果分数不是概率。\n\n"
            if lang == "zh"
            else "# Independent CR retrieval for held-out density/beta conditions\n\n"
            "20queries span2onset policies,Te1/2/3/4/5eV and densities sqrt(1e15*1e16), "
            "sqrt(1e16*1e17)m^-3. Betas1e-5 and sqrt(0.01*0.1) swap between density bands. "
            "Both betas and density are absent from library axes;all tuples are checked absent "
            "from1080candidates.Te remains at existing library nodes.\n\n"
            "Reuse source-bound fixed-Te rates from beta1/ne1e16 reference processes.Scale only "
            "electron rates with density;retain29radiative branches and reweight2resonance "
            "returns using the existing beta*A adapter.Reassemble139processes/15states and solve "
            "normalized steadyCR for each query under existing residual/conservation constraints. "
            "No population/spectrum interpolation.All20queries use original full source/instrument "
            "forwards,scale means to0.01/1/1.01s and generate60seeded shot/read/saturation/ADC "
            "examples.Query truth does not use the library response basis;optical/CR assumptions "
            "remain shared with the library.\n\n"
            "Frozen1080candidates,observation-only weights,mean/noisy,joint/single,two/ten yield "
            "160rankings.Mean controls test off-grid mismatch;noisy cases add one realization. "
            "No repeated-sampling error rate,continuous-temperature test,alternate physics, "
            "calibration uncertainty or experimental accuracy.Truth is checked after ranking; "
            "scores are not probabilities.\n\n"
        )
        lines = [
            intro,
            "![Off-grid cases](heldout-results.png)",
            "",
            "| input | strategy | aperture | Te matches / 20 |",
            "|---|---|---|---:|",
        ]
        for kind in ("mean_control", "noisy"):
            for strategy, feature in settings:
                count = sum(
                    c["temperature_matches"]
                    for c in cases
                    if (c["input_kind"], c["strategy"], c["feature_set"])
                    == (kind, strategy, feature)
                )
                lines.append(f"| {kind} | {strategy} | {feature} | {count} |")
        lines += [
            "",
            "[Query conditions/CR diagnostics](queries.csv) · [Cases](cases.csv) · "
            "[All rankings](rankings.csv) · [Temperature rankings](temperature-rankings.csv) · "
            "[CR truth](truth.npz) · [Observations](observations.npz) · "
            "[Provenance](heldout.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_full_pixel_library_20261023_v0.1.0"
    grid_dir = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, grid_dir])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = load_parent(parent)
    saved_request = read_json(grid_dir / "request.snapshot.json")
    grid = populations.load_grid(grid_dir, Path(saved_request["atomic_path"]))
    atomic = load_atomic_snapshot(saved_request["atomic_path"]).snapshot
    resonance = extract_resonance_snapshot(Path(saved_request["raw_path"]), atomic)
    resonance_ids = saved_request["resonance_state_ids"]
    baseline_beta = {sid: 1.0 for sid in resonance_ids.values()}
    request = PopulationSpectrumRequest.model_validate(saved_request["spectrum_request"])
    model = request.instrument.to_model()
    with np.load(parent / "pixel-library.npz", allow_pickle=False) as saved:
        rates, ids = (
            saved["source_rate_counts_s"].copy(),
            tuple(str(s) for s in saved["candidate_ids"]),
        )
    with np.load(
        ROOT / "reports/m2_multiexposure_retrieval_20261023_v0.1.0/retrieval-inputs.npz",
        allow_pickle=False,
    ) as saved:
        masks = {
            "two_lines": saved["two_line_mask"].copy(),
            "ten_lines": saved["ten_line_mask"].copy(),
        }
    labels = tables._rows(parent / "library.csv")
    queries = query_conditions()
    for q in queries:
        if any(
            q[axis] == float(label[axis])
            for axis in ("density_m3", "beta_1s4", "beta_1s2")
            for label in labels
        ):
            raise ValueError("held-out coordinates must lie off every library density/beta axis")
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/kinetics/heldout_density.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        new_rate_averages=0,
        full_source_forwards=0,
        instrument_forwards=0,
        random_noise_frames=0,
        retrieval_calls=0,
        candidate_fits=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                spectrum_request=request.model_dump(mode="json"),
                queries=queries,
                exposures_s=EXPOSURES,
                strategies=STRATEGIES,
                seed_base=20261023,
                seed_formula="20261023 + query_index + 10000 * exposure_index",
                truth_generation="independent_CR_and_full_numerical_forward",
                query_density_beta_in_library=False,
                query_Te_on_existing_nodes=True,
            ),
        )
        states = tuple(str(s) for s in grid["state_ids"])
        matrix_rows, pop_rows, line_rows, process_rows, expected_rows, noisy_rows = (
            [],
            [],
            [],
            [],
            [],
            [],
        )
        for qi, q in enumerate(queries):
            k = list(grid["onset_policies"]).index(q["onset_policy"])
            ci = next(
                i
                for i, (t, d) in enumerate(
                    zip(grid["case_temperature_eV"], grid["case_electron_density_m3"], strict=True)
                )
                if t == q["temperature_eV"] and d == 1e16
            )
            processes = tuple(
                RateProcess(str(pid), str(fr), str(to) or None, float(rate), str(group), str(ptype))
                for pid, fr, to, rate, group, ptype in zip(
                    grid["process_ids"],
                    grid["process_from_state_ids"],
                    grid["process_to_state_ids"],
                    grid["process_rate_s"][k, ci, -1, -1],
                    grid["process_groups"],
                    grid["process_types"],
                    strict=True,
                )
            )
            system = assemble_rate_matrix(states, processes)
            if not np.array_equal(system.matrix_s, grid["matrix_s"][k, ci, -1, -1]):
                raise ValueError("source process/matrix mismatch")
            base = rescale_electron_density(
                MaxwellianReferenceNetwork(system, processes, (), ()), 1e16, q["density_m3"]
            )
            net = reweight_resonance_escape(
                base,
                atomic,
                resonance,
                baseline_escape_factors=baseline_beta,
                escape_factors={
                    resonance_ids["1s4"]: q["beta_1s4"],
                    resonance_ids["1s2"]: q["beta_1s2"],
                },
            )
            state["population_solves"] += 1
            sol = solve_population(net.system, PopulationConstraint(1.0))
            diag = population_diagnostics(net.system, sol.population_m3)
            state["full_source_forwards"] += 1
            result = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=states,
                population_fraction=sol.population_m3,
                request=request,
            )
            state["instrument_forwards"] += 1
            means = np.stack(
                [
                    result.observation.expected_linear_counts * (t / model.exposure_s)
                    for t in EXPOSURES
                ]
            )
            noise = []
            for ei, t in enumerate(EXPOSURES):
                counts, _ = preview.noisy_frame(
                    means[ei], replace(model, exposure_s=t), 20261023 + qi + 10000 * ei
                )
                noise.append(counts)
                state["random_noise_frames"] += 1
            expected_rows.append(means)
            noisy_rows.append(np.stack(noise))
            matrix_rows.append(net.system.matrix_s)
            pop_rows.append(sol.population_m3)
            line_rows.append(result.integrated_line_radiance_W_m2_sr)
            process_rows.append([p.rate_s for p in net.active_processes])
            q.update(
                **diag,
                condition_number=sol.condition_number,
                max_branch_integral_error=result.diagnostics["max_relative_branch_integral_error"],
            )
        expected, noisy = np.stack(expected_rows), np.stack(noisy_rows)
        tables._csv(root / "queries.csv", queries)
        np.savez_compressed(
            root / "truth.npz",
            state_ids=np.array(states),
            transition_ids=grid["transition_ids"],
            population_fraction=np.stack(pop_rows),
            matrix_s=np.stack(matrix_rows),
            process_rate_s=np.array(process_rows),
            line_radiance_W_m2_sr=np.stack(line_rows),
            process_ids=grid["process_ids"],
        )
        np.savez_compressed(
            root / "observations.npz",
            exposures_s=np.array(EXPOSURES),
            pixel_centers_m=model.pixel_centers_m,
            expected=expected,
            noisy=noisy,
            two_line_mask=masks["two_lines"],
            ten_line_mask=masks["ten_lines"],
        )
        cases: list[dict[str, Any]] = []
        rankings: list[dict[str, Any]] = []
        temperatures: list[dict[str, Any]] = []
        for kind, observed in (("mean_control", expected), ("noisy", noisy)):
            for strategy, sel in STRATEGIES.items():
                for feature, mask in masks.items():
                    for qi, q in enumerate(queries):
                        case_id = f"{kind}-{strategy}-{feature}-{q['query_id']}"
                        out = rank_multiexposure_counts(
                            observed[qi, list(sel)],
                            np.array(EXPOSURES)[list(sel)],
                            rates,
                            ids,
                            model,
                            mask,
                        )
                        state["retrieval_calls"] += 1
                        state["candidate_fits"] += len(out.candidates)
                        fits = [
                            dict(
                                asdict(f),
                                case_id=case_id,
                                temperature_eV=float(
                                    labels[int(f.candidate_id[7:])]["temperature_eV"]
                                ),
                            )
                            for f in out.candidates
                        ]
                        rankings.extend(fits)
                        best_by_te: dict[float, dict[str, Any]] = {}
                        for f in fits:
                            best_by_te.setdefault(f["temperature_eV"], f)
                        te_order = list(best_by_te.values())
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
                        best = fits[0]
                        cases.append(
                            dict(
                                case_id=case_id,
                                query_id=q["query_id"],
                                input_kind=kind,
                                strategy=strategy,
                                feature_set=feature,
                                onset_policy=q["onset_policy"],
                                true_Te_eV=q["temperature_eV"],
                                predicted_Te_eV=best["temperature_eV"],
                                temperature_matches=best["temperature_eV"] == q["temperature_eV"],
                                best_candidate_id=best["candidate_id"],
                                best_sse=best["weighted_sse"],
                                best_brightness_scale=best["brightness_scale"],
                                temperature_sse_gap=te_order[1]["weighted_sse"]
                                - te_order[0]["weighted_sse"],
                                usable_measurements=out.usable_measurements,
                                unique_usable_pixels=out.unique_usable_pixels,
                            )
                        )
        tables._csv(root / "cases.csv", cases)
        tables._csv(root / "rankings.csv", rankings)
        tables._csv(root / "temperature-rankings.csv", temperatures)
        deliver(root, cases, queries)
        for b in bindings:
            if pin(Path(b["path"]))["sha256"] != b["sha256"]:
                raise ValueError("source changed during held-out evaluation")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "heldout.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print(
        {
            k: state[k]
            for k in ("status", "duration_s", "population_solves", "candidate_fits", "error")
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
