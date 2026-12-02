"""Known-truth error inventory for saved, background-aware M1 width fits."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m1_ilsf_noisy_ensemble import LABELS
from arspectwin.simulate.m1_width_background_exposures import (
    ARMS,
    validate_m1_width_background_exposures,
)

MANIFEST_NAME = "m1-width-batch-diagnostics.manifest.json"
ZH_NAME = "m1-width-batch-diagnostics.zh.md"
EN_NAME = "m1-width-batch-diagnostics.en.md"
METHOD = "known_simulation_truth_continuous_errors_all_saved_fit_statuses"
PARAMETERS = (
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
)


@dataclass(frozen=True)
class WidthFitErrorSummary:
    rows: tuple[dict[str, Any], ...]
    summaries: dict[str, dict[str, dict[str, Any]]]


@dataclass(frozen=True)
class BuiltM1WidthBatchDiagnostics:
    exposure_directory: Path
    exposure_manifest_sha256: str
    source_scenario_config_path: Path
    source_scenario_config_sha256: str
    scenario_id: str
    fit_replicate_indices: tuple[int, ...]
    truth_physical: tuple[float, float, float, float]
    result: WidthFitErrorSummary


@dataclass(frozen=True)
class WrittenM1WidthBatchDiagnostics:
    directory: Path
    manifest_path: Path
    chinese_path: Path
    english_path: Path


def summarize_width_fit_errors(
    fit_rows: Sequence[dict[str, Any]],
    *, truth_physical: tuple[float, float, float, float],
    labels: tuple[str, ...] = LABELS,
    arms: tuple[str, ...] = ARMS,
) -> WidthFitErrorSummary:
    """Keep all statuses; calculate errors only for finite positive estimates."""
    truth = np.asarray(truth_physical, dtype=np.float64)
    if (truth.shape != (4,) or not np.all(np.isfinite(truth)) or np.any(truth <= 0.0)
            or not labels or not arms or len(set(labels)) != len(labels)
            or len(set(arms)) != len(arms)):
        raise ValueError("width-fit truth or summary topology is invalid")
    enriched: list[dict[str, Any]] = []
    identities: set[tuple[str, int, str]] = set()
    for item in fit_rows:
        label = str(item["label"])
        arm = str(item["arm"])
        replicate_index = int(item["replicate_index"])
        identity = (label, replicate_index, arm)
        if (label not in labels or arm not in arms or replicate_index < 0
                or not item.get("status")):
            raise ValueError("width-fit row identity or status is invalid")
        if identity in identities:
            raise ValueError("duplicate width-fit row identity")
        identities.add(identity)
        estimate = item.get("estimated_physical")
        if estimate is None:
            signed_error = absolute_error = None
        else:
            physical = np.asarray(estimate, dtype=np.float64)
            if (physical.shape != (4,) or not np.all(np.isfinite(physical))
                    or np.any(physical <= 0.0)):
                raise ValueError("width-fit estimated physical parameters are invalid")
            signed = (physical - truth) / truth
            signed_error = [float(x) for x in signed]
            absolute_error = [float(x) for x in np.abs(signed)]
        enriched.append({
            "label": label, "replicate_index": replicate_index,
            "arm": arm, "status": str(item["status"]),
            "estimated_physical": estimate,
            "signed_relative_error": signed_error,
            "absolute_relative_error": absolute_error,
        })
    summaries: dict[str, dict[str, dict[str, Any]]] = {}
    for label in labels:
        summaries[label] = {}
        for arm in arms:
            selected = [row for row in enriched if row["label"] == label and row["arm"] == arm]
            estimates = [row["absolute_relative_error"] for row in selected
                         if row["absolute_relative_error"] is not None]
            median: list[float] | None
            maximum: list[float] | None
            if estimates:
                values = np.asarray(estimates, dtype=np.float64)
                median = [float(x) for x in np.median(values, axis=0)]
                maximum = [float(x) for x in np.max(values, axis=0)]
            else:
                median = maximum = None
            summaries[label][arm] = {
                "row_count": len(selected),
                "status_counts": dict(sorted(Counter(
                    row["status"] for row in selected
                ).items())),
                "estimated_row_count": len(estimates),
                "median_absolute_relative_error": median,
                "maximum_absolute_relative_error": maximum,
            }
    return WidthFitErrorSummary(tuple(enriched), summaries)


def _scenario_truth(exposure: dict[str, Any]) -> tuple[Path, str, tuple[float, float, float]]:
    report_path = Path(exposure["width_report_directory"]) / "m1-width-ablation.manifest.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in report["input_files"]}
    source_path = Path(inputs["nominal_source_manifest"]["path"])
    source = json.loads(source_path.read_text(encoding="utf-8"))
    source_inputs = {item["label"]: item for item in source["input_files"]}
    cpu_path = Path(source_inputs["cpu_manifest"]["path"])
    cpu = json.loads(cpu_path.read_text(encoding="utf-8"))
    scenario_id = exposure["config"]["scenario_id"]
    matches = [item for item in cpu["config"]["scenarios"]
               if item["scenario_id"] == scenario_id]
    if len(matches) != 1:
        raise ValueError("width-fit truth scenario is missing or ambiguous")
    spec = matches[0]
    return (
        cpu_path, file_sha256(cpu_path),
        (float(spec["excitation_temperature_eV"]),
         float(spec["total_upper_column_density_m2"]),
         float(spec["intrinsic_gaussian_sigma_m"])),
    )


def build_m1_width_batch_diagnostics(
    exposure_directory: str | Path,
) -> BuiltM1WidthBatchDiagnostics:
    root = Path(exposure_directory).resolve()
    validate_m1_width_background_exposures(root)
    manifest_path = root / "m1-width-background-exposures.manifest.json"
    exposure = json.loads(manifest_path.read_text(encoding="utf-8"))
    config = exposure["config"]
    if config["schema_version"] != "1.1.0":
        raise ValueError("width-fit diagnostics require explicit batch selection")
    indices = tuple(int(x) for x in config["fit_replicate_indices"])
    source_path, source_sha, truth3 = _scenario_truth(exposure)
    truth = (*truth3, float(exposure["common_source_amplitude_W_m2_sr_m"]))
    fit_rows = exposure["fit_rows"]
    result = summarize_width_fit_errors(fit_rows, truth_physical=truth)
    expected_identities = {
        (label, index, arm) for label in LABELS for index in indices for arm in ARMS
    }
    actual_identities = {
        (row["label"], row["replicate_index"], row["arm"]) for row in result.rows
    }
    if actual_identities != expected_identities or len(result.rows) != len(expected_identities):
        raise ValueError("width-fit diagnostic rows do not cover all selected draws and arms")
    return BuiltM1WidthBatchDiagnostics(
        root, file_sha256(manifest_path), source_path, source_sha,
        str(config["scenario_id"]), indices,
        (truth[0], truth[1], truth[2], truth[3]), result,
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _markdown(result: BuiltM1WidthBatchDiagnostics, *, chinese: bool) -> str:
    n = len(result.fit_replicate_indices)
    if chinese:
        lines = [
            "# M1 带背景线宽批量拟合误差", "",
            f"场景 `{result.scenario_id}`；每档选定 {n} 条曝光："
            + ", ".join(str(i) for i in result.fit_replicate_indices) + "。",
            "仅对已有估计计算相对模拟真值的绝对误差；触边估计照样计入，"
            "无估计状态保留为空，不作为零误差。不是实验置信区间。", "",
            ("| ILSF 档位 | 固定 ILSF 状态 | 激发温度中位绝对相对误差 | "
             "上能级柱密度 | 本征高斯 σ | 背景幅度 |"),
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    else:
        lines = [
            "# M1 background-aware width-batch fit errors", "",
            f"Scenario `{result.scenario_id}`; {n} selected exposures/width: "
            + ", ".join(str(i) for i in result.fit_replicate_indices) + ".",
            "Absolute relative errors against known simulation truth are calculated only "
            "for saved estimates. Boundary-limited estimates remain included; missing "
            "estimates stay missing, never zero. Not experimental confidence intervals.", "",
            ("| ILSF branch | Fixed-ILSF states | Median abs. relative error: "
             "excitation T | Upper-column density | Intrinsic Gaussian σ | "
             "Background amplitude |"),
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    label_names = {"narrow": "0.09 nm", "nominal": "0.10 nm", "broad": "0.11 nm"}
    for label in LABELS:
        item = result.result.summaries[label]["fixed_ilsf"]
        statuses = ", ".join(f"{key}={value}" for key, value in item["status_counts"].items())
        errors = item["median_absolute_relative_error"]
        cells = ["—"] * 4 if errors is None else [f"{100 * value:.2f}%" for value in errors]
        lines.append(f"| {label_names[label]} | {statuses} | " + " | ".join(cells) + " |")
    no_constraint = sum(
        result.result.summaries[label]["no_constraint"]["status_counts"].get(
            "not_identifiable", 0
        ) for label in LABELS
    )
    if chinese:
        lines.extend([
            "", f"无独立 ILSF 约束：{no_constraint}/{3*n} 行为 `not_identifiable`；"
            "这是模型判定，不是优化失败。",
            "激发温度并非电子温度。样本数仍小，表中中位数只是此次假设和随机种子的描述性结果。",
            "", "## 来源", "",
        ])
    else:
        lines.extend([
            "", f"Without an independent ILSF constraint: {no_constraint}/{3*n} rows "
            "are `not_identifiable` by model design, not optimizer failure.",
            "Excitation temperature is not electron temperature. With few selected draws, "
            "these medians are descriptive for this assumption and seed only.",
            "", "## Provenance", "",
        ])
    lines.extend([
        f"- `{result.exposure_directory}` (`{result.exposure_manifest_sha256}`)",
        f"- `{result.source_scenario_config_path}` "
        f"(`{result.source_scenario_config_sha256}`)",
    ])
    return "\n".join(lines) + "\n"


def write_m1_width_batch_diagnostics(
    built: BuiltM1WidthBatchDiagnostics,
    output_directory: str | Path,
) -> WrittenM1WidthBatchDiagnostics:
    if (file_sha256(built.exposure_directory / "m1-width-background-exposures.manifest.json")
            != built.exposure_manifest_sha256
            or file_sha256(built.source_scenario_config_path)
            != built.source_scenario_config_sha256):
        raise ValueError("width-fit diagnostic input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite width-fit diagnostics: {root}")
    root.mkdir(parents=True, exist_ok=False)
    chinese_path, english_path, manifest_path = root / ZH_NAME, root / EN_NAME, root / MANIFEST_NAME
    chinese_path.write_text(_markdown(built, chinese=True), encoding="utf-8", newline="\n")
    english_path.write_text(_markdown(built, chinese=False), encoding="utf-8", newline="\n")
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "interpretation": "descriptive_known_truth_errors_not_experimental_precision",
        "exposure_directory": str(built.exposure_directory),
        "exposure_manifest_sha256": built.exposure_manifest_sha256,
        "source_scenario_config_path": str(built.source_scenario_config_path),
        "source_scenario_config_sha256": built.source_scenario_config_sha256,
        "scenario_id": built.scenario_id,
        "fit_replicate_indices": list(built.fit_replicate_indices),
        "parameter_order": list(PARAMETERS),
        "truth_physical": list(built.truth_physical),
        "rows": list(built.result.rows),
        "summaries": built.result.summaries,
        "chinese_file_sha256": file_sha256(chinese_path),
        "english_file_sha256": file_sha256(english_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1WidthBatchDiagnostics(root, manifest_path, chinese_path, english_path)


def validate_m1_width_batch_diagnostics(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or payload.get("interpretation")
            != "descriptive_known_truth_errors_not_experimental_precision"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / EN_NAME) != payload.get("english_file_sha256")):
        raise ValueError("width-fit diagnostic manifest or documents differ")
    rebuilt = build_m1_width_batch_diagnostics(payload["exposure_directory"])
    expected = {
        "exposure_directory": str(rebuilt.exposure_directory),
        "exposure_manifest_sha256": rebuilt.exposure_manifest_sha256,
        "source_scenario_config_path": str(rebuilt.source_scenario_config_path),
        "source_scenario_config_sha256": rebuilt.source_scenario_config_sha256,
        "scenario_id": rebuilt.scenario_id,
        "fit_replicate_indices": list(rebuilt.fit_replicate_indices),
        "parameter_order": list(PARAMETERS),
        "truth_physical": list(rebuilt.truth_physical),
        "rows": list(rebuilt.result.rows),
        "summaries": rebuilt.result.summaries,
    }
    if (any(payload.get(key) != value for key, value in expected.items())
            or (root / ZH_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=True)
            or (root / EN_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=False)):
        raise ValueError("width-fit diagnostics differ from source replay")
