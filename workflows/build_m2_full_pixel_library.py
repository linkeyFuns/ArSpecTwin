"""Build 1080 saved CR pixel templates from 29 numerical line responses."""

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

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.instrument.affine_response_lines import CPU_GOLDEN_RELATIVE_L2_TOLERANCE
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_line_response_library import (
    build_line_response_basis,
    combine_line_radiances,
)
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows import build_m2_temperature_populations as populations

ROOT = Path(__file__).resolve().parents[1]
STRATEGIES = {"joint_short_long": (0, 1), "single_equal_time": (2,)}


def checked_parent(parent: Path) -> dict[str, Any]:
    no_links(parent.absolute())
    m = read_json(parent / "retrieval.manifest.json")
    if m["status"] != "completed" or m["content_sha256"] != digest(
        {k: v for k, v in m.items() if k != "content_sha256"}
    ):
        raise ValueError("completed retrieval with matching identity required")
    inventory = {}
    for path in parent.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat parent inventory required")
        if path.name != "retrieval.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != m["output_hashes"]:
        raise ValueError("retrieval inventory changed")
    for b in m["source_bindings"]:
        no_links(Path(b["path"]))
        if pin(Path(b["path"]))["sha256"] != b["sha256"]:
            raise ValueError("retrieval source changed")
    return m


def deliver(
    root: Path,
    cases: list[dict[str, Any]],
    old: list[dict[str, Any]],
    validation: list[dict[str, Any]],
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    axes[0].bar(
        [str(r["sample_id"]) for r in validation],
        [r["relative_L2"] for r in validation],
        color="#34576F",
    )
    axes[0].set(
        yscale="log",
        xlabel="Saved full-forward sample ID",
        ylabel="Relative L2 error",
        title="29-line basis versus full forward",
    )
    settings = [(s, f) for s in STRATEGIES for f in ("two_lines", "ten_lines")]
    for offset, rows, label, color in (
        (-0.18, old, "8 candidates", "#34576F"),
        (0.18, cases, "1080 candidates", "#C47735"),
    ):
        counts = [
            sum(
                float(r["predicted_Te_eV"]) == float(r["true_Te_eV"])
                for r in rows
                if (r["input_kind"], r["strategy"], r["feature_set"]) == ("noisy", s, f)
            )
            for s, f in settings
        ]
        axes[1].bar(np.arange(4) + offset, counts, width=0.36, label=label, color=color)
    axes[1].set(
        xticks=range(4),
        xticklabels=["joint / two", "joint / ten", "single / two", "single / ten"],
        ylim=(0, 9),
        ylabel="Truth Te ranked first / 8 saved noisy cases",
        title="Same observations; expanded candidate coverage",
    )
    axes[1].tick_params(axis="x", labelsize=8)
    axes[1].legend(fontsize=8)
    for extension in ("png", "svg"):
        fig.savefig(root / f"full-library.{extension}", dpi=180)
    plt.close(fig)
    for lang in ("zh", "en"):
        text = (
            "# 1080点像素候选库与扩大库检索\n\n"
            "从通过来源检查的T3库复用1080×29支线积分，逐条单位辐亮度Voigt谱线经过原有"
            "响应、数值ILSF和像素积分，得到29×8192源计数率基底。固定线型、源网格、响应和"
            "仪器展宽时，源计数率=线积分矩阵×基底；暗计数在指定曝光时单独添加，噪声、"
            "饱和和ADC在均值生成之后处理，不能对已裁剪/量化计数作线性组合。"
            "包含29条全部支线及带外支线，不把空气波长误作光子能量；能量已包含于T3辐亮度。"
            "逐线面积沿用请求1e-5约束，无重新归一化。与8个既有完整正演比较所有8192像素，"
            "报告逐像素绝对/相对误差，沿用既有CPU参考后端的相对L2容差。\n\n"
            "候选覆盖Te=1/2/3/4/5 eV，每温度216点，共两种阈值起点政策、三档ne及6×6β组合；"
            "包含数学零β边界。保留条件CR、Maxwellian和外加光学薄观测假设；不代表完整物理闭合。"
            "复用原8查询、24帧和观测固定权重检索方法，共64次排序、69,120候选拟合。"
            "与旧8候选库使用相同观测，新增竞争候选会改变排序。查询真值只用于检索后核对。"
            "每温度取其候选最小SSE；分数及单帧案例计数不是概率或测温准确率。查询仍在候选库中，"
            "下一步需要未入库工况测试。相近工况可产生近乎相同谱形，原样品ID未必唯一。\n\n"
            if lang == "zh"
            else "# 1080-case pixel library and expanded retrieval\n\n"
            "Reuse source-checked T3 1080×29branch radiances. Propagate each unit-radiance Voigt "
            "profile through original response,numerical ILSF and pixel quadrature,forming a "
            "29×8192source-count-rate basis. At fixed optics/grid/profile,rates=radiances@basis. "
            "Add dark for each exposure;noise,saturation and ADC follow mean assembly. "
            "Clipped/quantized frames cannot be linearly combined. Include all branches,including "
            "out-of-band lines. Atomic energy is already in T3 radiance;air wavelength is not used "
            "as photon energy. Retain per-line1e-5area limit without renormalization.Compare all "
            "8192pixels against8saved full forwards,report pixel errors and retain the existing "
            "CPU-reference relativeL2 tolerance.\n\n"
            "Te1/2/3/4/5eV each has216cases:two onset policies,three densities,6×6betas including "
            "mathematical zero boundaries. Conditional CR,Maxwellian and imposed optically thin "
            "observations remain;physical closure is incomplete. Reuse8queries/24frames "
            "and observation-only weights:64retrievals/69,120fits. Compare with the8candidate "
            "library using identical observations. Truth is used after retrieval.Te scores "
            "minimize finite-case SSE;scores and single-realization counts are not probabilities "
            "or measurement accuracy. Queries remain in-library;out-of-library evaluation follows. "
            "Near-degenerate cases need not uniquely recover snapshot IDs.\n\n"
        )
        lines = [
            text,
            "![Basis and retrieval](full-library.png)",
            "",
            "| input | strategy | aperture | Te matches / 8 |",
            "|---|---|---|---:|",
        ]
        for kind in ("mean_control", "noisy"):
            for strategy, feature in settings:
                selected = [
                    r
                    for r in cases
                    if (r["input_kind"], r["strategy"], r["feature_set"])
                    == (kind, strategy, feature)
                ]
                lines.append(
                    f"| {kind} | {strategy} | {feature} | "
                    f"{sum(r['temperature_matches'] for r in selected)} |"
                )
        lines += [
            "",
            "| sample | max abs counts error | max relative pixel error | relative L2 |",
            "|---|---:|---:|---:|",
        ]
        for row in validation:
            lines.append(
                f"| {row['sample_id']} | {row['max_absolute_counts_error']:.6g} | "
                f"{row['max_relative_pixel_error']:.6g} | {row['relative_L2']:.6g} |"
            )
        lines += [
            "",
            "[Cases](cases.csv) · [Rankings](rankings.csv) · "
            "[Temperatures](temperature-rankings.csv) · [Library labels](library.csv) · "
            "[Pixel library](pixel-library.npz) · [Basis](line-basis.npz) · "
            "[Checks](validation.csv) · [Provenance](full-library.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent = ROOT / "reports/m2_multiexposure_retrieval_20261023_v0.1.0"
    grid_dir = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0"
    analysis = ROOT / "reports/m2_adjacent_temperature_confusion_20261023_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, grid_dir, analysis])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = checked_parent(parent)
    grid_request = read_json(grid_dir / "request.snapshot.json")
    atomic_path = Path(grid_request["atomic_path"])
    grid = populations.load_grid(grid_dir, atomic_path)
    request = PopulationSpectrumRequest.model_validate(grid_request["spectrum_request"])
    model = request.instrument.to_model()
    atomic = load_atomic_snapshot(atomic_path).snapshot
    with np.load(parent / "retrieval-inputs.npz", allow_pickle=False) as saved:
        observed = {k: saved[k].copy() for k in saved.files}
    labels = tables._rows(analysis / "samples.csv")
    if len(labels) != 1080 or [int(r["sample_id"]) for r in labels] != list(range(1080)):
        raise ValueError("ordered 1080 sample labels required")
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        *grid_dir.iterdir(),
        analysis / "samples.csv",
        Path(__file__),
        ROOT / "src/arspectwin/simulate/m2_line_response_library.py",
        ROOT / "src/arspectwin/instrument/affine_response_lines.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        line_response_forwards=0,
        assembled_candidates=0,
        retrieval_calls=0,
        candidate_fits=0,
        population_solves=0,
        new_rate_averages=0,
        random_noise_frames=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                spectrum_request=request.model_dump(mode="json"),
                source_population_directory=str(grid_dir),
                candidate_count=1080,
                zero_beta_boundary_included=True,
                observation_only_weights=True,
                cpu_reference_relative_L2_tolerance=CPU_GOLDEN_RELATIVE_L2_TOLERANCE,
            ),
        )
        basis = build_line_response_basis(atomic, request)
        state["line_response_forwards"] = len(basis.transition_ids)
        if list(basis.transition_ids) != list(grid["transition_ids"]):
            raise ValueError("branch order mismatch")
        radiances = grid["line_radiance_W_m2_sr"].reshape(1080, 29)
        rates = combine_line_radiances(radiances, basis)
        state["assembled_candidates"] = len(rates)
        validation = []
        for i, cid in enumerate(observed["candidate_ids"]):
            sample = int(str(cid).removeprefix("sample-"))
            reference = observed["expected"][0, i]
            predicted = (
                rates[sample] * observed["exposures_s"][0]
                + model.dark_rate_counts_s * observed["exposures_s"][0]
            )
            difference = predicted - reference
            rel = float(np.linalg.norm(difference) / np.linalg.norm(reference))
            validation.append(
                dict(
                    sample_id=sample,
                    max_absolute_counts_error=float(np.max(abs(difference))),
                    max_relative_pixel_error=float(np.max(abs(difference) / reference)),
                    relative_L2=rel,
                )
            )
            if rel > CPU_GOLDEN_RELATIVE_L2_TOLERANCE:
                raise ValueError(
                    "basis differs from saved full forward beyond existing CPU tolerance"
                )
        np.savez_compressed(
            root / "line-basis.npz",
            transition_ids=np.array(basis.transition_ids),
            pixel_centers_m=basis.pixel_centers_m,
            source_count_rate_per_radiance=basis.source_count_rate_per_radiance,
            profile_integral_errors=basis.profile_integral_errors,
        )
        candidate_ids = tuple(f"sample-{i}" for i in range(1080))
        np.savez_compressed(
            root / "pixel-library.npz",
            candidate_ids=np.array(candidate_ids),
            pixel_centers_m=basis.pixel_centers_m,
            source_rate_counts_s=rates,
            line_radiance_W_m2_sr=radiances,
        )
        tables._csv(
            root / "library.csv",
            [dict(r, candidate_id=candidate_ids[i]) for i, r in enumerate(labels)],
        )
        tables._csv(root / "validation.csv", validation)
        rows: list[dict[str, Any]] = []
        rankings: list[dict[str, Any]] = []
        temperatures: list[dict[str, Any]] = []
        for kind, key in (("mean_control", "expected"), ("noisy", "noisy")):
            for strategy, sel in STRATEGIES.items():
                for feature in ("two_lines", "ten_lines"):
                    for si, query_cid in enumerate(observed["candidate_ids"]):
                        sample = int(str(query_cid).removeprefix("sample-"))
                        case_id = f"{kind}-{strategy}-{feature}-{sample}"
                        out = rank_multiexposure_counts(
                            observed[key][list(sel), si],
                            observed["exposures_s"][list(sel)],
                            rates,
                            candidate_ids,
                            model,
                            observed[
                                "two_line_mask" if feature == "two_lines" else "ten_line_mask"
                            ],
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
                        for fit in fits:
                            best_by_te.setdefault(fit["temperature_eV"], fit)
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
                        true_te = float(labels[sample]["temperature_eV"])
                        rows.append(
                            dict(
                                case_id=case_id,
                                input_kind=kind,
                                strategy=strategy,
                                feature_set=feature,
                                source_sample_id=sample,
                                true_Te_eV=true_te,
                                predicted_Te_eV=best["temperature_eV"],
                                best_candidate_id=best["candidate_id"],
                                best_sse=best["weighted_sse"],
                                best_brightness_scale=best["brightness_scale"],
                                temperature_sse_gap=te_order[1]["weighted_sse"]
                                - te_order[0]["weighted_sse"],
                                temperature_matches=best["temperature_eV"] == true_te,
                                snapshot_matches=best["candidate_id"] == str(query_cid),
                                usable_measurements=out.usable_measurements,
                                unique_usable_pixels=out.unique_usable_pixels,
                            )
                        )
        tables._csv(root / "cases.csv", rows)
        tables._csv(root / "rankings.csv", rankings)
        tables._csv(root / "temperature-rankings.csv", temperatures)
        deliver(root, rows, tables._rows(parent / "cases.csv"), validation)
        for b in bindings:
            if pin(Path(b["path"]))["sha256"] != b["sha256"]:
                raise ValueError("source changed during library construction")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "full-library.manifest.json", state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print(
        {
            k: state[k]
            for k in ("status", "duration_s", "line_response_forwards", "candidate_fits", "error")
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
