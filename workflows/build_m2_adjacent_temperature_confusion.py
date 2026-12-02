"""Compare adjacent Te pairs in the saved T3 library; no new physical solves."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from numpy.typing import NDArray

from arspectwin.identifiability.multiline_confusion import (
    nearest_temperature_alternatives,
    profiled_shape_distances,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows import build_m2_multiline_confusion as prior
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows import build_m2_temperature_populations as populations

ROOT = Path(__file__).resolve().parents[1]
PAIRS = ((1.0, 2.0), (2.0, 3.0), (3.0, 4.0), (4.0, 5.0))


def analyze(
    radiances: NDArray[np.float64],
    samples: list[dict[str, Any]],
    transition_ids: list[str],
    pair_ids: list[str],
    limits: tuple[float, ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compare fixed adjacent pairs, preserving input order for exact ties."""
    if (
        radiances.shape != (len(samples), 10)
        or len(transition_ids) != 10
        or len(set(transition_ids)) != 10
        or len(set(pair_ids)) != 2
        or not set(pair_ids).issubset(transition_ids)
        or not limits
        or any(not np.isfinite(v) or not 0 < v < 1 for v in limits)
        or [s["sample_id"] for s in samples] != sorted({s["sample_id"] for s in samples})
    ):
        raise ValueError(
            "ten lines, two-line subset, ordered sample IDs and finite limits required"
        )
    temp = np.array([s["temperature_eV"] for s in samples])
    density = np.array([s["density_m3"] for s in samples])
    positive = np.array([s["beta_1s4"] > 0 and s["beta_1s2"] > 0 for s in samples])
    if set(temp) != {1.0, 2.0, 3.0, 4.0, 5.0}:
        raise ValueError("complete Te1/2/3/4/5 library required")
    features = {
        "two_lines": [transition_ids.index(t) for t in pair_ids],
        "ten_lines": list(range(10)),
    }
    # Validate all lines, including samples later excluded by the positive-beta domain.
    if not np.all(np.isfinite(radiances)) or np.any(radiances <= 0):
        raise ValueError("positive finite radiances required")
    comparisons: list[dict[str, Any]] = []
    nearest: list[dict[str, Any]] = []
    thresholds: list[dict[str, Any]] = []
    for ta, tb in PAIRS:
        for domain in ("positive_beta_only", "including_zero_boundary"):
            keep = np.isin(temp, (ta, tb))
            if domain == "positive_beta_only":
                keep &= positive
            indices = np.flatnonzero(keep)
            distances = {
                name: profiled_shape_distances(radiances[indices][:, cols])
                for name, cols in features.items()
            }
            if np.any(distances["ten_lines"] + 2e-14 < distances["two_lines"]):
                raise ValueError("adding lines reduced same-pair mismatch")
            for mode in ("known", "unknown"):
                for name, cols in features.items():
                    matches = nearest_temperature_alternatives(
                        distances[name],
                        temperature_eV=temp[indices],
                        electron_density_m3=density[indices],
                        density_known=mode == "known",
                    )
                    key = dict(
                        temperature_a_eV=ta,
                        temperature_b_eV=tb,
                        domain=domain,
                        density_mode=mode,
                        feature_set=name,
                    )
                    best = int(np.argmin(matches.log_distances))
                    comparisons.append(
                        dict(
                            **key,
                            sample_count=len(indices),
                            compared_unordered_pairs=matches.compared_unordered_pairs,
                            minimum_log_distance=float(matches.log_distances[best]),
                            median_nearest_log_distance=float(np.median(matches.log_distances)),
                            maximum_nearest_log_distance=float(matches.log_distances.max()),
                            closest_query_id=int(indices[best]),
                            closest_alternative_id=int(indices[matches.nearest_indices[best]]),
                        )
                    )
                    for local, query in enumerate(indices):
                        alternative = int(indices[matches.nearest_indices[local]])
                        delta = np.log(radiances[query, cols]) - np.log(
                            radiances[alternative, cols]
                        )
                        scale = float((delta.max() + delta.min()) / 2)
                        residual = delta - scale
                        distance = float(matches.log_distances[local])
                        if not np.isclose(abs(residual).max(), distance, atol=2e-14, rtol=0):
                            raise ValueError("profiled residual does not reproduce distance")
                        nearest.append(
                            dict(
                                **key,
                                **{f"query_{k}": v for k, v in samples[query].items()},
                                **{f"alternative_{k}": v for k, v in samples[alternative].items()},
                                distance_log_minimax=distance,
                                log_brightness_scale_query_over_alternative=scale,
                                max_profiled_log_residual=float(abs(residual).max()),
                                worst_residual_transition_id=transition_ids[
                                    cols[int(np.argmax(abs(residual)))]
                                ],
                            )
                        )
                    for limit in limits:
                        count = int(
                            np.count_nonzero(matches.log_distances <= np.log1p(limit) + 1e-14)
                        )
                        thresholds.append(
                            dict(
                                **key,
                                fractional_mismatch_limit=limit,
                                log_distance_limit=float(np.log1p(limit)),
                                sample_count=len(indices),
                                ambiguous_query_count=count,
                                ambiguous_sample_fraction=count / len(indices),
                            )
                        )
    return comparisons, nearest, thresholds


def plot(root: Path, comparisons: list[dict[str, Any]], thresholds: list[dict[str, Any]]) -> None:
    """Use identical axes and blue/orange line identities across all panels."""
    for kind, records in (("minimum-mismatch", comparisons), ("five-percent-counts", thresholds)):
        fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained", sharex=True)
        for i, domain in enumerate(("positive_beta_only", "including_zero_boundary")):
            for j, mode in enumerate(("known", "unknown")):
                ax = axes[i, j]
                for feature, color in (("two_lines", "#34576F"), ("ten_lines", "#C47735")):
                    rows = [
                        r
                        for r in records
                        if r["domain"] == domain
                        and r["density_mode"] == mode
                        and r["feature_set"] == feature
                        and (kind == "minimum-mismatch" or r["fractional_mismatch_limit"] == 0.05)
                    ]
                    y = [
                        100 * np.expm1(r["minimum_log_distance"])
                        if kind == "minimum-mismatch"
                        else 100 * r["ambiguous_sample_fraction"]
                        for r in rows
                    ]
                    ax.plot(range(4), y, "o-", color=color, label=feature.replace("_", " "))
                ax.set(
                    xticks=range(4),
                    xticklabels=["1/2", "2/3", "3/4", "4/5"],
                    xlabel="Adjacent Te pair / eV",
                    title=f"{domain}; ne {mode}",
                    ylabel="Minimum exp(d)-1 / %"
                    if kind == "minimum-mismatch"
                    else "Queries within 5% mismatch / %",
                )
                if kind != "minimum-mismatch":
                    ax.set_ylim(-2, 102)
                ax.grid(alpha=0.2)
                ax.legend(fontsize=8)
        fig.suptitle(
            "Adjacent-temperature template mismatch; free brightness; noiseless finite library"
        )
        for extension in ("png", "svg"):
            fig.savefig(root / f"{kind}.{extension}", dpi=180)
        plt.close(fig)


def write_results(
    root: Path, comparisons: list[dict[str, Any]], thresholds: list[dict[str, Any]]
) -> None:
    for lang in ("zh", "en"):
        title = (
            "相邻电子温度谱形混淆"
            if lang == "zh"
            else "Adjacent electron-temperature shape confusion"
        )
        explanation = (
            "复用1080点、29线库；选定两线是十条独立上能级代表线的子集。每对温度单独搜索，"
            "允许两个β和阈值策略变化；已知密度要求精确同ne。自由正整体亮度经对数极小极大残差消去。"
            "每条线等对数权重；理想线积分、无仪器/噪声计算；β=0只是数学边界。"
            "1%、5%、10%沿用模板失配规则，不是测温精度或混淆概率。中间温度重复参与相邻对，"
            "11,712条是有方向的查询记录，不能当作独立实验。"
            "离散1 eV间隔不证明连续可辨识性或β唯一性。"
            if lang == "zh"
            else "Reuses 1080 samples and 29 lines; the selected pair is a subset of ten "
            "representative upper states. Search each adjacent Te pair separately, allowing "
            "both betas and onset policies to vary. Known ne requires exact density equality. "
            "Free positive brightness is profiled using log-minimax residuals. Equal log weights, "
            "ideal integrated lines, no instrument or noise calculation; beta=0 is a mathematical "
            "boundary. The 1%, 5%, 10% rules are template mismatch limits, not accuracy or "
            "probabilities. The 11,712 directed queries reuse intermediate temperatures; "
            "they are not independent experiments. A 1 eV grid "
            "does not prove continuous identifiability or unique betas."
        )
        lines = [
            f"# {title}",
            "",
            explanation,
            "",
            "![Minimum mismatch](minimum-mismatch.png)",
            "",
            "![Queries within 5%](five-percent-counts.png)",
            "",
            "| Te/eV | beta domain | ne | lines | min exp(d)-1 (%) | "
            "within 1% | within 5% | within 10% |",
            "|---|---|---|---|---:|---:|---:|---:|",
        ]
        for r in comparisons:
            counts = [
                t
                for t in thresholds
                if all(
                    t[k] == r[k]
                    for k in (
                        "temperature_a_eV",
                        "temperature_b_eV",
                        "domain",
                        "density_mode",
                        "feature_set",
                    )
                )
            ]
            lines.append(
                f"| {r['temperature_a_eV']:g}/{r['temperature_b_eV']:g} | {r['domain']} | "
                f"{r['density_mode']} | {r['feature_set']} | "
                f"{100 * np.expm1(r['minimum_log_distance']):.6g} | "
                + " | ".join(f"{t['ambiguous_query_count']}/{t['sample_count']}" for t in counts)
                + " |"
            )
        lines += [
            "",
            "[Nearest alternatives](nearest-alternatives.csv) · "
            "[Thresholds](tolerance-screen.csv) · "
            "[Pair summaries](comparisons.csv) · [Provenance](adjacent-confusion.manifest.json)",
        ]
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def build(population_directory: Path, output: Path) -> dict[str, Any]:
    started = perf_counter()
    parent, root = population_directory.resolve(), output.resolve()
    safe_output(root, [parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifact forbidden")
    atomic = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
    z = populations.load_grid(parent, atomic)
    parent_manifest = populations.inspect(parent)
    request = read_json(parent / "request.snapshot.json")
    reps_path = Path(request["scan_directory"]) / "representative-lines.csv"
    config = ROOT / "configs/models/ar_i_multiline_confusion_stage160_v0.1.0.yaml"
    bound = {r["path"]: r["sha256"] for r in parent_manifest["source_bindings"]}
    for path in (reps_path, config):
        if bound.get(str(path.resolve())) != pin(path)["sha256"]:
            raise ValueError("representative lines/config must be bound to T3 sources")
    policy = prior.ConfusionRequest.model_validate(
        yaml.safe_load(config.read_text(encoding="utf-8"))
    )
    representatives = tables._rows(reps_path)
    selected = [r["transition_id"] for r in representatives]
    if len({r["upper_level_id"] for r in representatives}) != 10:
        raise ValueError("ten distinct representative upper states required")
    all_ids = list(z["transition_ids"])
    columns = [all_ids.index(t) for t in selected]
    values = z["line_radiance_W_m2_sr"].reshape(1080, 29)[:, columns]
    samples = [
        dict(
            sample_id=i,
            onset_policy=str(z["onset_policies"][k]),
            case_index=c,
            temperature_eV=float(z["case_temperature_eV"][c]),
            density_m3=float(z["case_electron_density_m3"][c]),
            beta_1s4=float(z["beta_1s4"][a]),
            beta_1s2=float(z["beta_1s2"][b]),
        )
        for i, (k, c, a, b) in enumerate(np.ndindex(2, 15, 6, 6))
    ]
    comparisons, nearest, thresholds = analyze(
        values,
        samples,
        selected,
        list(policy.pair_transition_ids),
        policy.fractional_mismatch_limits,
    )
    if (len(comparisons), len(nearest), len(thresholds)) != (32, 11712, 96):
        raise ValueError("unexpected adjacent-analysis inventory")
    paths = [
        *(Path(p) for p in bound),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/identifiability/multiline_confusion.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        new_population_solves=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
        fits=0,
        random_noise_draws=0,
    )
    try:
        for filename, rows in (
            ("samples.csv", samples),
            ("comparisons.csv", comparisons),
            ("nearest-alternatives.csv", nearest),
            ("tolerance-screen.csv", thresholds),
        ):
            tables._csv(root / filename, rows)
        atomic_json(
            root / "analysis-reference.json",
            dict(
                schema_version="1.0.0",
                model="adjacent_Te_finite_library_confusion",
                temperature_pairs=PAIRS,
                sample_count=1080,
                settings=32,
                directed_queries=11712,
                threshold_rows=96,
                selected_transition_ids=selected,
                policy=policy.model_dump(mode="json"),
                boundary_tolerance=1e-14,
                inherited_physical_assumptions=read_json(parent / "population-reference.json"),
            ),
        )
        plot(root, comparisons, thresholds)
        write_results(root, comparisons, thresholds)
        for binding in bindings:
            if pin(Path(binding["path"]))["sha256"] != binding["sha256"]:
                raise ValueError("source changed during analysis")
        manifest["status"] = "completed"
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    manifest["duration_s"] = perf_counter() - started
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "adjacent-confusion.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(ROOT / "reports/m2_temperature_populations_20261022_v0.1.0", args.output)
    print({k: result[k] for k in ("status", "duration_s", "error")})
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
