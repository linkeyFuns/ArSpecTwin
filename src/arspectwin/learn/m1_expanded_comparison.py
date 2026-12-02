"""Paired saved-model diagnosis on development splits, with a fixed old training scale."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import matplotlib.pyplot as plt
import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, load_m1_learning_dataset
from arspectwin.learn.m1_evaluation_protocol import evaluate_common_rows, read_json, source_record
from arspectwin.learn.saved_prediction import validate_saved_predictions
from arspectwin.schemas import StrictModel

MANIFEST = "expanded-comparison.manifest.json"


class ExpandedComparisonConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    predictions_directory: Path
    reference_dataset_directory: Path
    pairs: tuple[tuple[str, str, str], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_pairs(self) -> ExpandedComparisonConfig:
        names = [name for _, old, new in self.pairs for name in (old, new)]
        if len(set(names)) != len(names) or len({p[0] for p in self.pairs}) != len(self.pairs):
            raise ValueError("comparison pairs require unique labels and model IDs")
        return self


def compare_splits(
    truth: Any,
    predictions: Any,
    groups: Any,
    split_names: Any,
    requested: Any,
    scale: Any,
    names: list[str],
    pairs: Any,
) -> dict[str, Any]:
    """Do not select/retrain models; negative paired changes mean lower observed error."""
    if np.asarray(split_names).shape != (len(truth),):
        raise ValueError("split axis mismatch")
    if any(old not in names or new not in names for _, old, new in pairs):
        raise ValueError("paired model ID missing")
    result = {}
    for split in ("validation", "test"):
        mask = np.asarray(requested) & (np.asarray(split_names) == split)
        stats = evaluate_common_rows(truth, predictions, groups, mask, scale, names)
        stats["paired_changes"] = []
        if stats["status"] == "evaluated":
            for label, old, new in pairs:
                old_metric, new_metric = stats["metrics"][old], stats["metrics"][new]
                before, after = np.asarray(old_metric["rmse_SI"]), np.asarray(new_metric["rmse_SI"])
                stats["paired_changes"].append(
                    dict(
                        family=label,
                        old_model=old,
                        new_model=new,
                        score_change_new_minus_old=new_metric["score"] - old_metric["score"],
                        rmse_change_SI_new_minus_old=(after - before).tolist(),
                        rmse_change_percent=[
                            float(100 * (n / o - 1)) if o > 0 else None
                            for o, n in zip(before, after, strict=True)
                        ],
                    )
                )
        result[split] = stats
    return result


def _compute(config_path: Path) -> dict[str, Any]:
    config = ExpandedComparisonConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    prediction_root = (config_path.parent / config.predictions_directory).resolve()
    validate_saved_predictions(prediction_root)
    saved = read_json(prediction_root / "saved-predictions.manifest.json")
    sources = {r["role"]: r for r in saved["source_records"]}
    dataset_root = Path(sources["input_manifest"]["path"]).parent
    dataset = load_m1_learning_dataset(dataset_root)
    reference_root = (config_path.parent / config.reference_dataset_directory).resolve()
    reference = load_m1_learning_dataset(reference_root)
    old_hash = file_sha256(reference_root / "m1-learning-dataset.manifest.json")
    new_hash = file_sha256(dataset_root / "m1-learning-dataset.manifest.json")
    if dataset.payload["schema_version"] != "1.2.0" or not any(
        r["role"] == "parent0_manifest" and r["sha256"] == old_hash
        for r in dataset.payload["source_records"]
    ):
        raise ValueError("comparison requires declared original parent of merged dataset")
    names = saved["model_order"]
    if set(names) != {name for _, old, new in config.pairs for name in (old, new)}:
        raise ValueError("comparison model pair inventory mismatch")
    for _, old, new in config.pairs:
        for name, expected_hash in ((old, old_hash), (new, new_hash)):
            model = read_json(Path(sources[name + ":manifest"]["path"]))
            bound = {r["role"]: r for r in model["source_records"]}
            if "summary_manifest" in bound:
                summary = read_json(Path(bound["summary_manifest"]["path"]))
                bound = {r["role"]: r for r in summary["source_records"]}
            if bound["dataset_manifest"]["sha256"] != expected_hash:
                raise ValueError("paired model training dataset identity mismatch")
    scale = reference.view("train").targets_SI.std(axis=0)
    with np.load(prediction_root / "saved-predictions.npz", allow_pickle=False) as a:
        predictions = a["predictions_SI"]
        requested = a["requested"]
    data = dataset.arrays
    statistics = compare_splits(
        data["targets_SI"],
        predictions,
        data["source_physical_groups"],
        data["split_names"],
        requested,
        scale,
        names,
        config.pairs,
    )
    return dict(
        schema_version="1.0.0",
        run_id=config.run_id,
        config=config.model_dump(mode="json"),
        config_path=str(config_path),
        model_order=names,
        resolved_arms=saved["resolved_arms"],
        common_scale_SI=scale.tolist(),
        scale_source="original training rows only, not new model scales",
        statistics=statistics,
        target_names=list(TARGET_NAMES),
        status_counts={
            name: dict(Counter(r["status"] for r in saved["records"][name])) for name in names
        },
        evidence_scope=(
            "development diagnosis; viewed old test groups plus new test groups; "
            "not fresh blind evidence"
        ),
        new_training_fit_count=0,
        new_physical_simulation_count=0,
        new_noise_draw_count=0,
        source_records=[
            source_record("config", config_path),
            source_record("comparison_algorithm", Path(__file__)),
            source_record(
                "prediction_manifest", prediction_root / "saved-predictions.manifest.json"
            ),
            source_record("prediction_arrays", prediction_root / "saved-predictions.npz"),
            source_record(
                "reference_manifest", reference_root / "m1-learning-dataset.manifest.json"
            ),
            source_record("reference_arrays", reference_root / "m1-learning-dataset.npz"),
            source_record("merged_manifest", dataset_root / "m1-learning-dataset.manifest.json"),
            source_record("merged_arrays", dataset_root / "m1-learning-dataset.npz"),
        ],
    )


def _texts(payload: dict[str, Any]) -> dict[str, str]:
    result = {}
    for language in ("zh", "en"):
        chinese = language == "zh"
        title = (
            "开发工况扩充与新旧模型比较"
            if chinese
            else "Development expansion: old/new model comparison"
        )
        note = (
            "这是开发诊断：含已查看的旧留出组，不是全新盲测。验证分区选择模型；"
            "本报告不更改默认模型。激发温度不是电子温度。"
            if chinese
            else "Development diagnosis including viewed old test groups, not a fresh blind test. "
            "Models were selected on validation; this report does not change defaults. "
            "Excitation temperature is not electron temperature."
        )
        lines = [
            f"# {title}",
            "",
            note,
            "",
            f"Run: `{payload['run_id']}`",
            "",
            "Scale: original training standard deviations; equal physical-group weights; "
            "common finite prediction rows only. Missing/nonphysical statuses remain visible.",
            "",
            "| Model | Status | Rows |",
            "|---|---|---:|",
        ]
        for name, counts in payload["status_counts"].items():
            for status, count in sorted(counts.items()):
                lines.append(f"| {name} | {status} | {count} |")
        for split, stats in payload["statistics"].items():
            lines += [
                "",
                f"## {split}",
                "",
                f"Common rows/groups: {stats['common_row_count']}/{stats['common_group_count']}; "
                f"requested rows: {stats['requested_row_count']}.",
                "",
                "| Model | Fixed-scale mean normalized RMSE |",
                "|---|---:|",
            ]
            for name, values in stats["metrics"].items():
                lines.append(f"| {name} | {values['score']:.6f} |")
            lines += [
                "",
                "| Family | Target | Old RMSE (SI) | New RMSE (SI) | Change (%) |",
                "|---|---|---:|---:|---:|",
            ]
            for change in stats["paired_changes"]:
                old = stats["metrics"][change["old_model"]]
                new = stats["metrics"][change["new_model"]]
                for i, target in enumerate(TARGET_NAMES):
                    delta = change["rmse_change_percent"][i]
                    delta_text = "undefined" if delta is None else f"{delta:.2f}"
                    lines.append(
                        f"| {change['family']} | {target} | {old['rmse_SI'][i]:.6g} | "
                        f"{new['rmse_SI'][i]:.6g} | {delta_text} |"
                    )
        lines += [
            "",
            "![Fixed-scale development test errors](test-comparison.png)",
            "",
            "Single-group deletion diagnostics are in the manifest; they are not confidence "
            "intervals or experimental accuracy estimates.",
            "",
        ]
        result[f"expanded-comparison.{language}.md"] = "\n".join(lines)
    return result


def _plot(payload: dict[str, Any], root: Path) -> None:
    metrics = payload["statistics"]["test"]["metrics"]
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.5), sharex=True)
    labels = [
        "Excitation T",
        "Upper-column scale",
        "Intrinsic Gaussian width",
        "Source background",
        "Response tilt",
        "Background slope",
    ]
    colors = ["#a8b7c5", "#244e73", "#b8c4a5", "#517532", "#d2b7a1", "#96502c"]
    for i, ax in enumerate(axes.flat):
        names = payload["model_order"]
        if metrics:
            ax.bar(
                np.arange(len(names)),
                [metrics[n]["normalized_rmse"][i] for n in names],
                color=colors[: len(names)],
            )
        else:
            ax.text(0.5, 0.5, "No common evaluable rows", transform=ax.transAxes, ha="center")
        ax.set_title(labels[i], fontsize=10)
        ax.set_xticks(np.arange(len(names)), [n.replace("_", "\n") for n in names], fontsize=8)
        ax.set_ylabel("RMSE / original train std", fontsize=8)
        ax.grid(axis="y", alpha=0.2)
        ax.set_axisbelow(True)
    stats = payload["statistics"]["test"]
    fig.suptitle(
        f"Development test: {stats['common_group_count']} physical groups, "
        f"{stats['common_row_count']} common noisy spectra",
        fontsize=12,
    )
    fig.text(
        0.5,
        0.012,
        "Viewed development evidence, not a fresh blind test; lower is better.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.045, 1, 0.96))
    for suffix in ("png", "svg"):
        fig.savefig(root / f"test-comparison.{suffix}", dpi=160)
    plt.close(fig)


def run_expanded_comparison(config_path: str | Path, output_directory: str | Path) -> Path:
    root = Path(output_directory).resolve()
    if root.exists():
        raise ValueError("comparison output already exists")
    payload = _compute(Path(config_path).resolve())
    texts = _texts(payload)
    for record in payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("comparison source changed during assembly")
    root.mkdir(parents=True)
    for name, content in texts.items():
        (root / name).write_text(content, encoding="utf-8", newline="\n")
    _plot(payload, root)
    payload["output_hashes"] = {
        name: file_sha256(root / name)
        for name in [*texts, "test-comparison.png", "test-comparison.svg"]
    }
    (root / MANIFEST).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def validate_expanded_comparison(output_directory: str | Path) -> None:
    root = Path(output_directory).resolve()
    payload = read_json(root / MANIFEST)
    for record in payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("comparison source hash mismatch")
    expected = _compute(Path(payload["config_path"]))
    if {k: v for k, v in payload.items() if k != "output_hashes"} != expected:
        raise ValueError("comparison metric/identity replay mismatch")
    texts = _texts(payload)
    if set(payload["output_hashes"]) != {*texts, "test-comparison.png", "test-comparison.svg"}:
        raise ValueError("comparison output inventory mismatch")
    for name, digest in payload["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("comparison output hash mismatch")
    for name, content in texts.items():
        if (root / name).read_text(encoding="utf-8") != content:
            raise ValueError("comparison report replay mismatch")
