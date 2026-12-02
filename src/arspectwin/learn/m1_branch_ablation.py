"""Source-bound branching/background feature ablation, preserving prior models."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.datasets.m1_learning import (
    SPLITS,
    TARGET_NAMES,
    load_m1_learning_dataset,
)
from arspectwin.learn import branch_features as branch_module
from arspectwin.learn import m1_summary_ridge as summary
from arspectwin.learn.branch_features import background_separation, branch_features, discover_pairs
from arspectwin.learn.m1_ridge import _plot
from arspectwin.schemas import StrictModel

RUN_MANIFEST = "m1-branch-ablation.manifest.json"
ARRAYS_NAME = "branch-ablation.npz"
TOLERANCE = 1e-10


class BranchAblationConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    source_summary_directory: Path
    include_branch_features: bool = True
    include_background_separation: bool = True

    @model_validator(mode="after")
    def conditional_background(self) -> BranchAblationConfig:
        if self.include_background_separation and not self.include_branch_features:
            raise ValueError("background separation requires branch features")
        return self


def _arms(config: BranchAblationConfig) -> list[str]:
    result = ["base"]
    if config.include_branch_features:
        result.append("branch")
    if config.include_background_separation:
        result.append("branch_background")
    return result


def _context(config_path: Path, config: BranchAblationConfig) -> dict[str, Any]:
    root = (config_path.parent / config.source_summary_directory).resolve()
    summary.validate_summary_ridge(root)
    prior = json.loads((root / summary.RUN_MANIFEST).read_text(encoding="utf-8"))
    sources = {r["role"]: r for r in prior["source_records"]}
    dataset_root = Path(sources["dataset_manifest"]["path"]).parent
    dataset = load_m1_learning_dataset(dataset_root)
    upstream = {r["role"]: r for r in dataset.payload["source_records"]}
    required = ("atomic_snapshot", "line_selection", "instrument_config", "preview_config")
    for role in required:
        if role not in upstream or file_sha256(upstream[role]["path"]) != upstream[role]["sha256"]:
            raise ValueError("branch source missing or changed: " + role)
    snapshot = load_atomic_snapshot(upstream["atomic_snapshot"]["path"]).snapshot
    selection = load_line_selection(upstream["line_selection"]["path"])
    transitions = sorted(match_line_selection(snapshot, selection), key=lambda t: t.wavelength_nm)
    geometry, _ = summary._geometry(
        dataset, summary.SummaryRidgeConfig.model_validate(prior["config"])
    )
    centers = np.asarray([t.wavelength_nm * 1e-9 for t in transitions])
    if not np.allclose(centers, geometry.line_centers_m, atol=1e-15, rtol=0):
        raise ValueError("atomic centers differ from saved summary geometry")
    instrument = yaml.safe_load(
        Path(upstream["instrument_config"]["path"]).read_text(encoding="utf-8")
    )
    preview = yaml.safe_load(Path(upstream["preview_config"]["path"]).read_text(encoding="utf-8"))
    if instrument["nonlinearity_curvature"] != 0 or not np.all(
        np.asarray(instrument["relative_response"]) == 1
    ):
        raise ValueError("branch proxies require linear detector and flat unit base response")
    if any(t.wavelength_medium.value != instrument["wavelength_medium"] for t in transitions):
        raise ValueError("branch wavelength medium differs from source instrument")
    with np.load(root / "summaries-and-predictions.npz", allow_pickle=False) as arrays:
        base = {k: arrays[k].copy() for k in arrays.files}
    with np.load(root / "summary-model.npz", allow_pickle=False) as arrays:
        model = summary.SummaryRidgeModel.from_arrays({k: arrays[k] for k in arrays.files})
    return dict(
        root=root,
        prior=prior,
        dataset=dataset,
        upstream=upstream,
        snapshot=snapshot,
        geometry=geometry,
        pairs=discover_pairs(transitions),
        base=base,
        base_model=model,
        instrument=instrument,
        preview=preview,
    )


def _extract(context: dict[str, Any]) -> dict[str, Any]:
    c, a = context, context["base"]
    instrument, preview = c["instrument"], c["preview"]
    endpoints = (
        float(instrument["response_wavelength_nm"][0]) * 1e-9,
        float(instrument["response_wavelength_nm"][-1]) * 1e-9,
    )
    source_endpoints = (
        float(preview["source_wavelength_min_nm"]) * 1e-9,
        float(preview["source_wavelength_max_nm"]) * 1e-9,
    )
    f = branch_features(a["line_integral_counts_per_s"], a["line_centers_m"], c["pairs"], endpoints)
    data = c["dataset"].arrays
    b = background_separation(
        a["feature_wavelength_m"],
        data["spectra_counts"],
        data["feature_mask"],
        data["exposure_s"],
        a["line_centers_m"],
        c["geometry"].sideband_inner_m,
        f.response_proxy,
        endpoints,
        source_endpoints,
        float(instrument["dark_rate_counts_s"]),
    )
    return dict(
        base_features=a["summary_features"],
        base_valid=a["summary_valid"],
        branch_values=f.values,
        branch_valid=f.valid,
        branch_response_proxy=f.response_proxy,
        pair_response_proxy_raw=f.pair_response_proxy_raw,
        branch_status=f.status,
        background_values=b.values,
        background_valid=b.valid,
        background_status=b.status,
        eligible_for_model=a["eligible_for_model"],
        targets_SI=a["targets_SI"],
        sample_indices=a["sample_indices"],
        feature_wavelength_m=a["feature_wavelength_m"],
        line_centers_m=a["line_centers_m"],
    )


def _arm_arrays(shared: dict[str, Any], base: dict[str, Any], arm: str) -> dict[str, Any]:
    values, valid = [shared["base_features"]], [shared["base_valid"]]
    if arm != "base":
        values.append(shared["branch_values"])
        valid.append(shared["branch_valid"])
    if arm == "branch_background":
        values.append(shared["background_values"])
        valid.append(shared["background_valid"])
    return {
        **base,
        "summary_features": np.column_stack(values),
        "summary_valid": np.column_stack(valid),
    }


def _report(p: dict[str, Any], chinese: bool) -> str:
    title = (
        "同上能级支线与背景分离特征消融" if chinese else "Branching and background feature ablation"
    )
    note = (
        "仅限既有模拟域。激发温度不是电子温度。原测试区已查看，只作开发诊断。"
        "响应与背景代理量不等同于校准值；保持原能量约定，不改变空气/真空波长审核边界。"
        if chinese
        else "Existing simulation domain only; excitation temperature is not electron temperature. "
        "Previously viewed test is development diagnosis. Proxies are not calibration "
        "measurements; "
        "the original energy convention and air/vacuum review boundary remain unchanged."
    )
    lines = [
        f"# {title}",
        "",
        note,
        "",
        f"Selected by validation: `{p['selected_arm']}`.",
        "",
        "```mermaid",
        "flowchart LR",
        "A[Saved 40 summaries] --> B[Base reused model]",
        "A --> C[Same-upper branching features]",
        "C --> D[Conditional background division]",
        "B --> E[Validation-only comparison]",
        "C --> E",
        "D --> E",
        "E --> F[Freeze / report development holdout]",
        "```",
        "",
        "![Comparison](ablation-comparison.png)",
        "",
        "| Arm | Features / channels | Alpha | Train score | Validation score | Test score |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, arm in p["arms"].items():
        scores = [arm["metrics"][s]["summary_ridge"]["score"] for s in SPLITS]
        lines.append(
            f"| {name} | {arm['feature_count']}/{arm['channel_count']} | {arm['alpha']} | "
            + " | ".join(f"{v:.6f}" for v in scores)
            + " |"
        )
    lines += [
        "",
        "## Test per-target normalized RMSE / 测试逐目标归一化误差",
        "",
        "| Target | " + " | ".join(p["arms"]) + " |",
        "|---|" + "---:|" * len(p["arms"]),
    ]
    for j, name in enumerate(TARGET_NAMES):
        lines.append(
            f"| {name} | "
            + " | ".join(
                f"{arm['metrics']['test']['summary_ridge']['normalized_rmse'][j]:.6f}"
                for arm in p["arms"].values()
            )
            + " |"
        )
    lines += ["", "## Atomic identity / 原子身份", ""]
    for pair in p["branch_pairs"]:
        lines.append(
            f"- `{pair['upper_level_id']}`: indices {pair['first_index']}/{pair['second_index']}; "
            f"current energy-radiance ratio={pair['energy_radiance_ratio_current_convention']:.9g}."
        )
    lines += [
        "",
        "Metric: equal physical groups and replicates within group; normalized by train std, "
        "not percentage error. Background arm is conditional on branch estimation, "
        "not independent.",
        f"New alpha fits={p['new_candidate_fit_count']}; no new spectra/noise. "
        f"Extraction/new fit seconds={p['extraction_fit_seconds']:.6f}.",
        "All source slots, proxy failures and arm statuses remain stored. "
        "A failed proxy is masked and train-imputed, not clipped or labeled calibrated.",
        "Model files: model-<arm>.npz; arrays: branch-ablation.npz; statuses: predictions.csv. "
        "Complete metrics, provenance and grid: m1-branch-ablation.manifest.json.",
        "",
    ]
    return "\n".join(lines)


def _comparison_plot(root: Path, p: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
    arms = list(p["arms"])
    colors = {"base": "#9aa5b1", "branch": "#c77c26", "branch_background": "#246a96"}
    width = 0.8 / len(arms)
    for ax, split in zip(axes, ("validation", "test"), strict=True):
        for j, name in enumerate(arms):
            x = np.arange(6) + (j - (len(arms) - 1) / 2) * width
            ax.bar(
                x,
                p["arms"][name]["metrics"][split]["summary_ridge"]["normalized_rmse"],
                width,
                label=name,
                color=colors[name],
            )
        ax.set(title=split, ylabel="RMSE / train target std", xticks=np.arange(6))
        ax.set_xticklabels(
            ["T_exc", "N_upper", "sigma", "background", "response tilt", "bg slope"],
            rotation=25,
            ha="right",
        )
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=8)
    fig.savefig(root / "ablation-comparison.png", dpi=160)
    fig.savefig(root / "ablation-comparison.svg")
    plt.close(fig)


def run_branch_ablation(config_path: str | Path, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("branch ablation directory already exists")
    path = Path(config_path).resolve()
    config_hash = file_sha256(path)
    config = BranchAblationConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    c = _context(path, config)
    sources = [
        dict(role=role, path=str(f), sha256=file_sha256(f))
        for role, f in (
            ("config", path),
            ("summary_manifest", c["root"] / summary.RUN_MANIFEST),
            ("summary_arrays", c["root"] / "summaries-and-predictions.npz"),
            ("summary_model", c["root"] / "summary-model.npz"),
            ("algorithm", Path(__file__).resolve()),
            ("branch_algorithm", Path(branch_module.__file__).resolve()),
            ("shared_summary_algorithm", Path(summary.__file__).resolve()),
        )
    ]
    for role in ("atomic_snapshot", "line_selection", "instrument_config", "preview_config"):
        sources.append(
            dict(role=role, path=c["upstream"][role]["path"], sha256=c["upstream"][role]["sha256"])
        )
    started = perf_counter()
    shared = _extract(c)
    arm_records, models = {}, {}
    for name in _arms(config):
        a = _arm_arrays(shared, c["base"], name)
        if name == "base":
            model, grid = c["base_model"], c["prior"]["validation_candidates"]
        else:
            train, val = (
                summary._indices(c["dataset"], a, "train"),
                summary._indices(c["dataset"], a, "validation"),
            )
            model, grid = summary.select_summary_ridge(
                summary._batch(a, train),
                summary._batch(a, val),
                c["dataset"].arrays["source_physical_groups"][val],
                tuple(c["prior"]["config"]["alpha_candidates"]),
            )
        models[name] = model
        arm_records[name] = dict(
            alpha=model.alpha,
            validation_candidates=grid,
            selection_score=next(r["validation_score"] for r in grid if r["alpha"] == model.alpha),
            feature_count=a["summary_features"].shape[1],
            channel_count=model.feature_mean.size,
            model_source="reused_saved" if name == "base" else "new_train_only_fit",
        )
    # Freeze arm choice using validation scores before computing this run's test metrics.
    winner = min(arm_records, key=lambda name: arm_records[name]["selection_score"])
    seconds = perf_counter() - started
    for name, record in arm_records.items():
        a = _arm_arrays(shared, c["base"], name)
        metrics, rows = summary._evaluate(c["dataset"], a, models[name], None)
        record.update(
            metrics=metrics,
            sample_records=rows,
            nonphysical_prediction_count=sum(r["status"] == "predicted_nonphysical" for r in rows),
        )
        shared["predictions_" + name + "_SI"] = a["predictions_SI"]
    p = dict(
        schema_version="1.0.0",
        config=config.model_dump(mode="json"),
        created_at_utc=datetime.now(UTC).isoformat(),
        selected_arm=winner,
        arms=arm_records,
        branch_pairs=[asdict(pair) for pair in c["pairs"]],
        source_records=sources,
        atomic_sources=[s.model_dump(mode="json") for s in c["snapshot"].sources],
        inherited_source_records=c["dataset"].payload["source_records"],
        scaling_fit_split="train",
        selection_uses_test=False,
        test_role="previously_viewed_development_holdout",
        new_candidate_fit_count=(len(models) - 1) * len(c["prior"]["config"]["alpha_candidates"]),
        physical_simulation_count=0,
        new_noise_draw_count=0,
        extraction_fit_seconds=seconds,
        replay_normalized_atol=TOLERANCE,
        branch_feature_names=[
            *[f"log_corrected_branch_ratio_{k}" for k in range(len(c["pairs"]))],
            *[f"branch_response_proxy_{k}" for k in range(len(c["pairs"]))],
            "combined_branch_response_proxy",
        ],
        background_feature_names=[
            "log_detector_background_intercept_counts_per_s",
            "conditional_background_slope_proxy",
            "conditional_curvature_ratio",
        ],
        proxy_scope="descriptors, not calibrated physical estimates; current energy convention",
    )
    if file_sha256(path) != config_hash or any(
        file_sha256(s["path"]) != s["sha256"] for s in sources
    ):
        raise ValueError("branch source changed during run")
    root.mkdir(parents=True)
    np.savez_compressed(root / ARRAYS_NAME, **shared)
    for name, model in models.items():
        np.savez_compressed(root / f"model-{name}.npz", **model.arrays())
    _comparison_plot(root, p)
    chosen = {**shared, "predictions_SI": shared["predictions_" + winner + "_SI"]}
    _plot(root, c["dataset"], chosen)
    with (root / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["arm", "sample_index", "case_id", "split", "status", *TARGET_NAMES])
        for name, arm in arm_records.items():
            for row in arm["sample_records"]:
                i = row["sample_index"]
                writer.writerow(
                    [
                        name,
                        i,
                        row["case_id"],
                        row["split"],
                        row["status"],
                        *[
                            float(v) if np.isfinite(v) else ""
                            for v in shared["predictions_" + name + "_SI"][i]
                        ],
                    ]
                )
    for lang in ("zh", "en"):
        (root / f"m1-branch-ablation.{lang}.md").write_text(
            _report(p, lang == "zh"), encoding="utf-8"
        )
    p["output_hashes"] = {f.name: file_sha256(f) for f in root.iterdir() if f.is_file()}
    (root / RUN_MANIFEST).write_text(
        json.dumps(p, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    validate_branch_ablation(root)
    return root


def validate_branch_ablation(directory: str | Path) -> None:
    """Source and numerical replay; no candidate fitting or physical simulation."""
    root = Path(directory).resolve()
    p = json.loads((root / RUN_MANIFEST).read_text(encoding="utf-8"))
    config = BranchAblationConfig.model_validate(p["config"])
    arms = _arms(config)
    if (
        p["schema_version"] != "1.0.0"
        or list(p["arms"]) != arms
        or p["scaling_fit_split"] != "train"
        or p["selection_uses_test"]
    ):
        raise ValueError("branch policy/arm inventory mismatch")
    files = {
        ARRAYS_NAME,
        "ablation-comparison.png",
        "ablation-comparison.svg",
        "prediction-parity.png",
        "prediction-parity.svg",
        "predictions.csv",
        "m1-branch-ablation.zh.md",
        "m1-branch-ablation.en.md",
    }
    files.update(f"model-{name}.npz" for name in arms)
    if set(p["output_hashes"]) != files:
        raise ValueError("branch output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("branch output hash mismatch: " + name)
    sources = {s["role"]: s for s in p["source_records"]}
    expected_roles = {
        "config",
        "summary_manifest",
        "summary_arrays",
        "summary_model",
        "algorithm",
        "branch_algorithm",
        "shared_summary_algorithm",
        "atomic_snapshot",
        "line_selection",
        "instrument_config",
        "preview_config",
    }
    if set(sources) != expected_roles or len(sources) != len(p["source_records"]):
        raise ValueError("branch source inventory mismatch")
    for s in sources.values():
        if file_sha256(s["path"]) != s["sha256"]:
            raise ValueError("branch source hash mismatch: " + s["role"])
    path = Path(sources["config"]["path"])
    if (
        BranchAblationConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        != config
    ):
        raise ValueError("branch configuration identity mismatch")
    c = _context(path, config)
    for role, filename in (
        ("summary_manifest", summary.RUN_MANIFEST),
        ("summary_arrays", "summaries-and-predictions.npz"),
        ("summary_model", "summary-model.npz"),
    ):
        if Path(sources[role]["path"]) != c["root"] / filename:
            raise ValueError("branch summary identity mismatch")
    for role in ("atomic_snapshot", "line_selection", "instrument_config", "preview_config"):
        if sources[role] != dict(
            role=role, path=c["upstream"][role]["path"], sha256=c["upstream"][role]["sha256"]
        ):
            raise ValueError("branch upstream identity mismatch")
    if p["branch_pairs"] != [asdict(pair) for pair in c["pairs"]]:
        raise ValueError("branch pair identity mismatch")
    shared = _extract(c)
    for name in arms:
        with np.load(root / f"model-{name}.npz", allow_pickle=False) as stored:
            model = summary.SummaryRidgeModel.from_arrays({k: stored[k] for k in stored.files})
        a = _arm_arrays(shared, c["base"], name)
        train = summary._indices(c["dataset"], a, "train")
        batch = summary._batch(a, train)
        if name == "base" and any(
            not np.array_equal(model.arrays()[k], v) for k, v in c["base_model"].arrays().items()
        ):
            raise ValueError("base reused model mismatch")
        transform = summary._transform(*batch, model.alpha)
        for k, value in transform.arrays().items():
            if k not in {"alpha", "coefficients"} and not np.array_equal(model.arrays()[k], value):
                raise ValueError("branch train-only transform mismatch")
        x = model.features(*batch[:2])
        y = (batch[2] - model.target_mean_SI) / model.target_scale_SI
        residual = x.T @ (x @ model.coefficients - y) + model.alpha * model.coefficients
        if np.linalg.norm(residual) / max(1, float(np.linalg.norm(x.T @ y))) > TOLERANCE:
            raise ValueError("branch normal-equation mismatch")
        record = p["arms"][name]
        grid = record["validation_candidates"]
        if [g["alpha"] for g in grid] != c["prior"]["config"]["alpha_candidates"] or (
            model.alpha != record["alpha"]
            or min(grid, key=lambda g: g["validation_score"])["alpha"] != model.alpha
        ):
            raise ValueError("branch alpha record mismatch")
        metrics, rows = summary._evaluate(c["dataset"], a, model, None)
        if (
            metrics != record["metrics"]
            or rows != record["sample_records"]
            or (metrics["validation"]["summary_ridge"]["score"] != record["selection_score"])
        ):
            raise ValueError("branch metric/status replay mismatch")
        shared["predictions_" + name + "_SI"] = a["predictions_SI"]
    if p["selected_arm"] != min(arms, key=lambda name: p["arms"][name]["selection_score"]):
        raise ValueError("branch validation arm selection mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as stored:
        if set(stored.files) != set(shared):
            raise ValueError("branch array inventory mismatch")
        for k, value in shared.items():
            if k.startswith("predictions_"):
                scale = c["base_model"].target_scale_SI
                equal = np.allclose(
                    stored[k] / scale, value / scale, atol=TOLERANCE, rtol=0, equal_nan=True
                )
            else:
                equal = (
                    np.array_equal(stored[k], value, equal_nan=True)
                    if value.dtype.kind in "fc"
                    else np.array_equal(stored[k], value)
                )
            if not equal:
                raise ValueError("branch extraction/prediction replay mismatch: " + k)
    for lang in ("zh", "en"):
        if (root / f"m1-branch-ablation.{lang}.md").read_text(encoding="utf-8") != _report(
            p, lang == "zh"
        ):
            raise ValueError("branch report mismatch")
