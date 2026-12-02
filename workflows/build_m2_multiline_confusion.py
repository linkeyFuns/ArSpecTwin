"""Compare saved two-line and ten-line shapes across different sampled Te."""

from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.identifiability.multiline_confusion import (
    nearest_temperature_alternatives,
    profiled_shape_distances,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows import build_m2_escape_scan as prior
from workflows import build_m2_ngfsrdw_comparison as table_io

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "multiline-confusion.manifest.json"
Fraction = Annotated[float, Field(strict=True, gt=0, lt=1, allow_inf_nan=False)]


class ConfusionRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    finite_library_only: Literal[True]
    metric: Literal["free_brightness_log_minimax"]
    pair_transition_ids: tuple[str, str]
    fractional_mismatch_limits: tuple[Fraction, ...]
    thresholds_are_engineering_policy_not_accuracy: Literal[True]

    @model_validator(mode="after")
    def ordered(self) -> ConfusionRequest:
        limits = self.fractional_mismatch_limits
        if (
            not limits
            or tuple(sorted(set(limits))) != limits
            or len(set(self.pair_transition_ids)) != 2
        ):
            raise ValueError("ordered unique mismatch limits and two distinct line IDs required")
        return self


def inspect(directory: Path) -> dict[str, Any]:
    """Inspect saved hashes and flat inventory, without any numerical replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    m = read_json(root / MANIFEST)
    if m["content_sha256"] != digest({k: v for k, v in m.items() if k != "content_sha256"}):
        raise ValueError("multiline manifest identity mismatch")
    outputs = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat output inventory required")
        if p.name != MANIFEST:
            outputs[p.name] = pin(p)["sha256"]
    if outputs != m["output_hashes"] or m["directory"] != str(root):
        raise ValueError("multiline output inventory mismatch")
    for r in m["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("multiline source identity mismatch")
    return m


def _library(
    baseline: Path, request: ConfusionRequest
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read only the saved spectral observables, preserving C-order sample identity."""
    saved_request = prior.EscapeScanRequest.model_validate(
        read_json(baseline / "request.snapshot.json")["request"]
    )
    with np.load(baseline / "scan.npz", allow_pickle=False) as z:
        fields = [
            "onset_policies",
            "case_index",
            "case_temperature_eV",
            "case_electron_density_m3",
            "beta_1s4",
            "beta_1s2",
            "transition_ids",
            "line_centers_m",
            "line_radiance_W_m2_sr",
        ]
        old = {key: z[key].copy() for key in fields}
    reps = table_io._rows(baseline / "representative-lines.csv")
    ids = tuple(str(t) for t in old["transition_ids"])
    selected = tuple(r["transition_id"] for r in reps)
    shape = (2, 9, len(saved_request.beta_1s4), len(saved_request.beta_1s2))
    if (
        tuple(old["onset_policies"]) != ("zero_onset", "clipped_table")
        or tuple(old["case_index"]) != tuple(range(9))
        or old["case_temperature_eV"].shape != (9,)
        or old["case_electron_density_m3"].shape != (9,)
        or tuple(old["beta_1s4"]) != saved_request.beta_1s4
        or tuple(old["beta_1s2"]) != saved_request.beta_1s2
        or len(ids) != 29
        or len(set(ids)) != 29
        or old["line_centers_m"].shape != (29,)
        or old["line_radiance_W_m2_sr"].shape != (*shape, 29)
        or len(selected) != 10
        or len(set(selected)) != 10
        or len({r["upper_level_id"] for r in reps}) != 10
        or not set(selected).issubset(ids)
        or not set(request.pair_transition_ids).issubset(selected)
    ):
        raise ValueError("saved grid/representative-line identity mismatch")
    columns = [ids.index(t) for t in selected]
    wavelengths = old["line_centers_m"][columns] * 1e9
    if not np.allclose(wavelengths, [float(r["wavelength_nm"]) for r in reps], rtol=0, atol=1e-9):
        raise ValueError("representative wavelength identity mismatch")
    source_rows = table_io._rows(baseline / "scan-cases.csv")
    samples: list[dict[str, Any]] = []
    for sample_id, (k, case, a, b) in enumerate(np.ndindex(shape)):
        samples.append(
            dict(
                sample_id=sample_id,
                onset_policy=str(old["onset_policies"][k]),
                case_index=case,
                temperature_eV=float(old["case_temperature_eV"][case]),
                density_m3=float(old["case_electron_density_m3"][case]),
                beta_1s4=float(old["beta_1s4"][a]),
                beta_1s2=float(old["beta_1s2"][b]),
            )
        )
    if len(source_rows) != len(samples):
        raise ValueError("saved case inventory mismatch")
    for row, s in zip(source_rows, samples, strict=True):
        if (
            row["onset_policy"] != s["onset_policy"]
            or int(row["case_index"]) != s["case_index"]
            or any(
                float(row[source]) != s[target]
                for source, target in (
                    ("electron_temperature_eV", "temperature_eV"),
                    ("electron_density_m3", "density_m3"),
                    ("beta_1s4", "beta_1s4"),
                    ("beta_1s2", "beta_1s2"),
                )
            )
        ):
            raise ValueError("saved CSV/array sample order mismatch")
    return dict(
        transition_ids=np.array(selected),
        line_centers_m=old["line_centers_m"][columns],
        line_radiance_W_m2_sr=old["line_radiance_W_m2_sr"].reshape(-1, 29)[:, columns],
        **{key: np.array([s[key] for s in samples]) for key in samples[0]},
    ), samples


def _plot(
    root: Path, rows: list[dict[str, Any]], summary: dict[str, Any], z: dict[str, Any]
) -> None:
    fig, ax = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    colors = ("#34576F", "#C47735")
    labels = ("two lines", "ten upper states")
    groups = summary["comparisons"]
    for j, mode in enumerate(("known", "unknown")):
        vals = [
            100
            * np.expm1(
                next(
                    g["minimum_log_distance"]
                    for g in groups
                    if g["domain"] == "positive_beta_only"
                    and g["density_mode"] == mode
                    and g["feature_set"] == feature
                )
            )
            for feature in ("two_lines", "ten_lines")
        ]
        ax[0, 0].bar(
            np.arange(2) + (j - 0.5) * 0.32, vals, width=0.32, color=colors[j], label=f"ne {mode}"
        )
    ax[0, 0].set(
        xticks=[0, 1],
        xticklabels=labels,
        ylabel="Minimum exp(d)-1 / %",
        title="Closest different-Te pair;positive beta",
    )
    ax[0, 0].legend(fontsize=8)
    for j, mode in enumerate(("known", "unknown")):
        for feature, style in (("two_lines", "--"), ("ten_lines", "-")):
            values = np.sort(
                [
                    r["distance_log_minimax"]
                    for r in rows
                    if r["domain"] == "positive_beta_only"
                    and r["density_mode"] == mode
                    and r["feature_set"] == feature
                ]
            )
            ax[0, 1].step(
                100 * np.expm1(values),
                np.arange(1, len(values) + 1) / len(values),
                where="post",
                color=colors[j],
                ls=style,
                label=f"{feature};ne {mode}",
            )
    ax[0, 1].set(
        xlabel="Nearest different-Te exp(d)-1 / %",
        ylabel="Fraction of sampled queries",
        title="Grid counts,not probabilities",
    )
    ax[0, 1].legend(fontsize=7)
    # Pairwise temperature minima for all10 lines; zero diagonal is not a cross-Te comparison.
    temps = sorted(set(z["temperature_eV"]))
    for j, mode in enumerate(("known", "unknown")):
        grid = np.full((len(temps), len(temps)), np.nan)
        for r in summary["temperature_pair_minima"]:
            if (
                r["domain"] == "positive_beta_only"
                and r["density_mode"] == mode
                and r["feature_set"] == "ten_lines"
            ):
                a = temps.index(r["temperature_a_eV"])
                b = temps.index(r["temperature_b_eV"])
                grid[a, b] = grid[b, a] = 100 * np.expm1(r["minimum_log_distance"])
        image = ax[1, j].imshow(grid, cmap="Blues", vmin=0)
        ax[1, j].set(
            xticks=range(len(temps)),
            xticklabels=temps,
            yticks=range(len(temps)),
            yticklabels=temps,
            xlabel="Alternative Te / eV",
            ylabel="Query Te / eV",
            title=f"Ten-line closest mismatch / %;ne {mode}",
        )
        for a, b in np.ndindex(grid.shape):
            ax[1, j].text(b, a, "—" if a == b else f"{grid[a, b]:.2f}", ha="center", va="center")
        fig.colorbar(image, ax=ax[1, j])
    fig.suptitle(
        "Finite saved-library temperature confusion;free brightness;no noise or transport solved",
        fontsize=12,
    )
    fig.savefig(root / "multiline-confusion.png", dpi=180)
    fig.savefig(root / "multiline-confusion.svg")
    plt.close(fig)


def build(baseline_directory: Path, config_path: Path, output: Path) -> dict[str, Any]:
    started = perf_counter()
    for p in (baseline_directory, config_path, output):
        no_links(p.absolute())
    baseline, config_path, root = (p.resolve() for p in (baseline_directory, config_path, output))
    safe_output(root, [baseline, config_path])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    request = ConfusionRequest.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    parent = prior.inspect(baseline)
    metadata = read_json(baseline / "escape-reference.json")
    if (
        parent["status"] != "completed"
        or metadata["model"] != "conditional_independent_resonance_escape_scan"
    ):
        raise ValueError("completed independent-beta scan required")
    z, samples = _library(baseline, request)
    all_ids = list(z["transition_ids"])
    features = {
        "two_lines": [all_ids.index(t) for t in request.pair_transition_ids],
        "ten_lines": list(range(10)),
    }
    feature_ids = tuple(features)
    radiances = z["line_radiance_W_m2_sr"]
    distances = np.stack(
        [profiled_shape_distances(radiances[:, cols]) for cols in features.values()]
    )
    if np.any(distances[1] + 2e-14 < distances[0]):
        raise ValueError("adding lines must not reduce profiled mismatch")
    paths = [
        *(Path(r["path"]) for r in parent["source_bindings"]),
        *baseline.iterdir(),
        config_path,
        Path(__file__),
        WORKSPACE / "src/arspectwin/identifiability/multiline_confusion.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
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
        atomic_json(root / "request.snapshot.json", request.model_dump(mode="json"))
        table_io._csv(root / "samples.csv", samples)
        comparisons = []
        pair_minima = []
        nearest_rows = []
        tolerance_rows = []
        for domain in ("positive_beta_only", "including_zero_boundary"):
            keep = (
                (z["beta_1s4"] > 0) & (z["beta_1s2"] > 0)
                if domain == "positive_beta_only"
                else np.ones(len(samples), dtype=bool)
            )
            indices = np.flatnonzero(keep)
            temp = z["temperature_eV"][indices]
            density = z["density_m3"][indices]
            for f, (feature, cols) in enumerate(features.items()):
                d = distances[f][np.ix_(indices, indices)]
                for mode in ("known", "unknown"):
                    matches = nearest_temperature_alternatives(
                        d,
                        temperature_eV=temp,
                        electron_density_m3=density,
                        density_known=mode == "known",
                    )
                    key = dict(domain=domain, feature_set=feature, density_mode=mode)
                    best_local = int(np.argmin(matches.log_distances))
                    best_query = int(indices[best_local])
                    best_alt = int(indices[matches.nearest_indices[best_local]])
                    comparisons.append(
                        dict(
                            **key,
                            sample_count=len(indices),
                            compared_unordered_pairs=matches.compared_unordered_pairs,
                            minimum_log_distance=float(matches.log_distances.min()),
                            median_nearest_log_distance=float(np.median(matches.log_distances)),
                            maximum_nearest_log_distance=float(matches.log_distances.max()),
                            closest_query_id=best_query,
                            closest_alternative_id=best_alt,
                        )
                    )
                    for local, query in enumerate(indices):
                        alternative = int(indices[matches.nearest_indices[local]])
                        delta = np.log(radiances[query, cols]) - np.log(
                            radiances[alternative, cols]
                        )
                        log_scale = float((delta.max() + delta.min()) * 0.5)
                        residuals = delta - log_scale
                        nearest_rows.append(
                            dict(
                                **key,
                                **{f"query_{k}": v for k, v in samples[query].items()},
                                **{f"alternative_{k}": v for k, v in samples[alternative].items()},
                                distance_log_minimax=float(matches.log_distances[local]),
                                log_brightness_scale_query_over_alternative=log_scale,
                                max_profiled_log_residual=float(abs(residuals).max()),
                                worst_residual_transition_id=str(
                                    z["transition_ids"][cols[int(np.argmax(abs(residuals)))]]
                                ),
                            )
                        )
                    for limit in request.fractional_mismatch_limits:
                        count = int(
                            np.count_nonzero(matches.log_distances <= np.log1p(limit) + 1e-14)
                        )
                        tolerance_rows.append(
                            dict(
                                **key,
                                fractional_mismatch_limit=limit,
                                log_distance_limit=float(np.log1p(limit)),
                                sample_count=len(indices),
                                ambiguous_query_count=count,
                                ambiguous_sample_fraction=count / len(indices),
                            )
                        )
                    for ta, tb in combinations(sorted(set(temp)), 2):
                        allowed = (temp[:, None] == ta) & (temp[None, :] == tb)
                        if mode == "known":
                            allowed &= density[:, None] == density[None, :]
                        masked = np.where(allowed, d, np.inf)
                        qa, qb = np.unravel_index(np.argmin(masked), masked.shape)
                        pair_minima.append(
                            dict(
                                **key,
                                temperature_a_eV=float(ta),
                                temperature_b_eV=float(tb),
                                minimum_log_distance=float(masked[qa, qb]),
                                query_id=int(indices[qa]),
                                alternative_id=int(indices[qb]),
                            )
                        )
        table_io._csv(root / "nearest-alternatives.csv", nearest_rows)
        table_io._csv(root / "tolerance-screen.csv", tolerance_rows)
        table_io._csv(root / "temperature-pair-minima.csv", pair_minima)
        np.savez_compressed(
            root / "shape-library.npz",
            **z,
            feature_sets=np.array(feature_ids),
            distance_log_minimax=distances,
            pair_transition_ids=np.array(request.pair_transition_ids),
        )
        summary = dict(
            schema_version="1.0.0",
            model="finite_library_multiline_temperature_confusion",
            metric=request.metric,
            comparisons=comparisons,
            temperature_pair_minima=pair_minima,
            sample_count=len(samples),
            selected_line_count=10,
            tolerance_screen=tolerance_rows,
            engineering_policy=request.model_dump(mode="json"),
            free_common_positive_brightness=True,
            equal_importance_per_line_log_residual=True,
            probabilities_or_noise_likelihood=False,
            continuous_identifiability_proven=False,
            beta_parameter_identifiability_proven=False,
            conditional_known_density_is_exact_not_an_uncertainty_prior=True,
            defaults_promoted=False,
            source_review_status=metadata["source_review_status"],
            radiation_transport_solved=metadata["radiation_transport_solved"],
            complete_physical_4s_closure=metadata["complete_physical_4s_closure"],
            zero_beta_mathematical_boundary=metadata["zero_beta_mathematical_boundary"],
            optical_thin_red_nir_observation_imposed_not_verified=metadata[
                "optical_thin_red_nir_observation_imposed_not_verified"
            ],
            primary_duplicate_policy=metadata["primary_duplicate_policy"],
            rights=metadata["rights"],
        )
        atomic_json(root / "confusion-reference.json", summary)
        _plot(root, nearest_rows, summary, z)
        for lang in ("zh", "en"):
            title = (
                "# 多谱线温度混淆：有限样本对照"
                if lang == "zh"
                else "# Multi-line temperature confusion: finite library"
            )
            caveat = (
                "自由整体亮度；密度已知/未知；1%、5%、10%只是确定性模板失配规则，非精度或概率。"
                if lang == "zh"
                else "Free brightness;known/unknown density;1%,5%,10% are deterministic "
                "mismatch policies,not accuracy or probabilities."
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
                stream.write(
                    f"{title}\n\n{caveat}\n\n![Comparison](multiline-confusion.png)\n\n"
                    "[Nearest alternatives](nearest-alternatives.csv) / "
                    "[Thresholds](tolerance-screen.csv)\n"
                )
        manifest["status"] = "completed"
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for r in bindings:
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            manifest.update(status="failed", error=dict(type="SourceChanged", message=r["path"]))
    manifest["duration_s"] = perf_counter() - started
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.is_file()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    return inspect(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    m = build(
        WORKSPACE / "reports/m2_escape_scan_20261022_v0.1.0",
        WORKSPACE / "configs/models/ar_i_multiline_confusion_stage160_v0.1.0.yaml",
        args.output,
    )
    print(
        json.dumps(
            {k: m[k] for k in ("status", "duration_s", "directory", "error")}, ensure_ascii=False
        )
    )
    if m["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
