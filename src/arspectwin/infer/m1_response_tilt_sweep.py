"""Prespecified response-tilt sweep from compatible paired fit artifacts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_background_shape_mismatch import summarize_paired_shape_errors
from arspectwin.infer.m1_response_tilt_mismatch import (
    ARRAYS_NAME as INPUT_ARRAYS_NAME,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    EN_NAME as INPUT_EN_NAME,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    MANIFEST_NAME as INPUT_MANIFEST_NAME,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    METHOD as INPUT_METHOD,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    ZH_NAME as INPUT_ZH_NAME,
)
from arspectwin.schemas import StrictModel

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MANIFEST_NAME = "m1-response-tilt-sweep.manifest.json"
ZH_NAME = "m1-response-tilt-sweep.zh.md"
EN_NAME = "m1-response-tilt-sweep.en.md"
FIGURE_NAME = "m1-response-tilt-sweep.png"
METHOD = "prespecified_paired_response_tilt_level_inventory_from_saved_fits"


class M1ResponseTiltSweepConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    sweep_id: str = Field(min_length=1)
    source_artifact_directories: tuple[Path, ...] = Field(min_length=2, max_length=4)
    expected_tilt_fractions: tuple[float, ...] = Field(min_length=3, max_length=11)

    @model_validator(mode="after")
    def valid_levels(self) -> M1ResponseTiltSweepConfig:
        levels = self.expected_tilt_fractions
        if (not all(np.isfinite(x) and abs(x) < 1.0 for x in levels)
                or tuple(sorted(set(levels))) != levels or 0.0 not in levels
                or not any(x < 0.0 for x in levels)
                or not any(x > 0.0 for x in levels)):
            raise ValueError("response-tilt sweep levels must be ordered, unique, and straddle 0")
        return self


@dataclass(frozen=True)
class BuiltM1ResponseTiltSweep:
    config_path: Path
    config_sha256: str
    config: M1ResponseTiltSweepConfig
    source_records: tuple[dict[str, str], ...]
    exposure_manifest_sha256: str
    scenario_id: str
    fit_replicate_indices: tuple[int, ...]
    truth_physical: tuple[float, float, float, float]
    merged: dict[str, Any]


@dataclass(frozen=True)
class WrittenM1ResponseTiltSweep:
    directory: Path
    manifest_path: Path
    figure_path: Path
    chinese_path: Path
    english_path: Path


def load_m1_response_tilt_sweep_config(path: str | Path) -> M1ResponseTiltSweepConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("response-tilt sweep config must be a YAML mapping")
    return M1ResponseTiltSweepConfig.model_validate(payload)


def merge_response_tilt_artifacts(
    payloads: Sequence[dict[str, Any]],
    *, expected_tilt_fractions: tuple[float, ...],
) -> dict[str, Any]:
    """Merge only matching controls and complete prespecified tilt levels."""
    if (len(payloads) < 2 or tuple(sorted(set(expected_tilt_fractions)))
            != expected_tilt_fractions or 0.0 not in expected_tilt_fractions):
        raise ValueError("response-tilt sweep level topology is invalid")
    invariant_keys = (
        "exposure_manifest_sha256", "source_manifest_sha256",
        "preview_config_sha256", "scenario_id", "truth_physical", "fit_pixel_count",
    )
    reference = payloads[0]
    indices = tuple(int(x) for x in reference["config"]["fit_replicate_indices"])
    truth_values = tuple(float(x) for x in reference["truth_physical"])
    if len(truth_values) != 4:
        raise ValueError("response-tilt sweep truth dimension differs")
    truth = (truth_values[0], truth_values[1], truth_values[2], truth_values[3])
    matched_rows: list[dict[str, Any]] | None = None
    alternative_by_tilt: dict[float, tuple[str, list[dict[str, Any]]]] = {}
    for payload in payloads:
        if (any(payload.get(key) != reference.get(key) for key in invariant_keys)
                or tuple(payload["config"]["fit_replicate_indices"]) != indices):
            raise ValueError("response-tilt sweep source or exposure invariants differ")
        records = payload["arm_records"]
        if (not records or records[0]["arm"] != "matched"
                or records[0]["response_tilt_fraction"] != 0.0):
            raise ValueError("response-tilt sweep matched arm record is invalid")
        arms = tuple(str(record["arm"]) for record in records)
        if len(set(arms)) != len(arms):
            raise ValueError("response-tilt sweep has duplicate arm names")
        summarize_paired_shape_errors(
            tuple(payload["fit_rows"]), truth_physical=truth, indices=indices, arms=arms,
        )
        # This checks input topology; the combined summary is rebuilt below.
        own_matched = sorted(
            (row for row in payload["fit_rows"] if row["arm"] == "matched"),
            key=lambda row: int(row["replicate_index"]),
        )
        if matched_rows is None:
            matched_rows = own_matched
        elif own_matched != matched_rows:
            raise ValueError("response-tilt sweep matched control rows differ")
        for record in records[1:]:
            tilt = float(record["response_tilt_fraction"])
            if tilt == 0.0 or tilt in alternative_by_tilt:
                raise ValueError("response-tilt sweep has duplicate or zero alternative level")
            arm = str(record["arm"])
            arm_rows = sorted(
                (row for row in payload["fit_rows"] if row["arm"] == arm),
                key=lambda row: int(row["replicate_index"]),
            )
            alternative_by_tilt[tilt] = (arm, arm_rows)
    if matched_rows is None or set(alternative_by_tilt) | {0.0} != set(expected_tilt_fractions):
        raise ValueError("response-tilt sweep expected level coverage differs")
    combined_rows = [{**row, "arm": "matched"} for row in matched_rows]
    arm_for_tilt: dict[float, str] = {0.0: "matched"}
    for index, tilt in enumerate(x for x in expected_tilt_fractions if x != 0.0):
        merged_arm = f"level_{index}"
        arm_for_tilt[tilt] = merged_arm
        combined_rows.extend({**row, "arm": merged_arm}
                             for row in alternative_by_tilt[tilt][1])
    arm_order = ("matched", *(arm_for_tilt[x] for x in expected_tilt_fractions if x != 0.0))
    recomputed = summarize_paired_shape_errors(
        tuple(combined_rows), truth_physical=truth, indices=indices, arms=arm_order,
    )
    levels: list[dict[str, Any]] = []
    for tilt in expected_tilt_fractions:
        arm = arm_for_tilt[tilt]
        info = recomputed["arms"][arm]
        levels.append({
            "response_tilt_fraction": tilt,
            "source_arm": "matched" if tilt == 0.0 else alternative_by_tilt[tilt][0],
            **info,
        })
    first_boundary: dict[str, float | None] = {}
    for sign, selected in (
        ("negative", [row for row in levels if row["response_tilt_fraction"] < 0.0]),
        ("positive", [row for row in levels if row["response_tilt_fraction"] > 0.0]),
    ):
        ordered = sorted(selected, key=lambda row: abs(row["response_tilt_fraction"]))
        first_boundary[sign] = next(
            (float(row["response_tilt_fraction"]) for row in ordered
             if row["status_counts"].get("boundary_limited", 0) > 0),
            None,
        )
    return {
        "levels": levels,
        "first_tested_boundary_by_sign": first_boundary,
        "selected_replicate_indices": list(indices),
        "truth_physical": list(truth),
        "error_rule": "finite_estimates_including_boundary; null_missing; paired_only_if_both",
    }


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _load_source_artifact(directory: Path) -> tuple[dict[str, Any], str]:
    root = directory.resolve()
    manifest_path = root / INPUT_MANIFEST_NAME
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != INPUT_METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / INPUT_ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / INPUT_ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / INPUT_EN_NAME) != payload.get("english_file_sha256")
            or file_sha256(Path(payload["config_path"])) != payload.get("config_sha256")
            or file_sha256(
                Path(payload["exposure_directory"])
                / "m1-width-background-exposures.manifest.json"
            ) != payload.get("exposure_manifest_sha256")):
        raise ValueError(f"response-tilt source artifact hash differs: {root}")
    return payload, file_sha256(manifest_path)


def build_m1_response_tilt_sweep(config_path: str | Path) -> BuiltM1ResponseTiltSweep:
    config_file = Path(config_path).resolve()
    config = load_m1_response_tilt_sweep_config(config_file)
    sources: list[dict[str, str]] = []
    payloads: list[dict[str, Any]] = []
    for relative in config.source_artifact_directories:
        directory = (config_file.parent / relative).resolve()
        payload, sha = _load_source_artifact(directory)
        payloads.append(payload)
        sources.append({"directory": str(directory), "manifest_sha256": sha})
    merged = merge_response_tilt_artifacts(
        payloads, expected_tilt_fractions=config.expected_tilt_fractions,
    )
    first = payloads[0]
    truth = tuple(float(x) for x in first["truth_physical"])
    return BuiltM1ResponseTiltSweep(
        config_file, file_sha256(config_file), config, tuple(sources),
        str(first["exposure_manifest_sha256"]), str(first["scenario_id"]),
        tuple(merged["selected_replicate_indices"]),
        (truth[0], truth[1], truth[2], truth[3]), merged,
    )


def _figure(built: BuiltM1ResponseTiltSweep, path: Path) -> None:
    levels = built.merged["levels"]
    x = np.asarray([100 * row["response_tilt_fraction"] for row in levels])
    errors = np.asarray([
        100 * row["median_absolute_relative_error"][0]
        if row["median_absolute_relative_error"] is not None else np.nan
        for row in levels
    ])
    recovered = np.asarray([row["status_counts"].get("recovered", 0) for row in levels])
    boundary = np.asarray([row["status_counts"].get("boundary_limited", 0) for row in levels])
    other = np.asarray([row["row_count"] - a - b for row, a, b in zip(
        levels, recovered, boundary, strict=True
    )])
    fig, axes = plt.subplots(2, 1, figsize=(8.5, 7), sharex=True, layout="constrained")
    axes[0].scatter(x, errors, marker="o", color="#1b4965", s=52, zorder=3)
    axes[0].axvline(0.0, color="0.5", linestyle="--", linewidth=0.8)
    axes[0].set_ylabel("Median absolute excitation-T error (%)")
    axes[0].grid(axis="y", alpha=0.25)
    width = min(3.0, 0.6 * float(np.min(np.diff(x))))
    axes[1].bar(x, recovered, width=width, color="#2a9d8f", label="recovered")
    axes[1].bar(x, boundary, bottom=recovered, width=width, color="#e76f51",
                label="boundary-limited")
    axes[1].bar(x, other, bottom=recovered + boundary, width=width, color="0.5",
                label="other / unestimated")
    axes[1].set_ylabel("Fit rows (n)")
    axes[1].set_xlabel("Assumed response endpoint tilt fraction (%)")
    axes[1].set_xticks(x)
    axes[1].set_ylim(0, max(row["row_count"] for row in levels) + 0.8)
    axes[1].legend(loc="upper center", ncol=3, fontsize=8)
    fig.suptitle("Paired simulated exposures; discrete assumed response tilts")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def _markdown(built: BuiltM1ResponseTiltSweep, *, chinese: bool) -> str:
    if chinese:
        lines = [
            "# M1 波长响应倾斜离散扫描", "",
            "同一批 8 条 0.10 nm ILSF 模拟曝光，合并两次已保存拟合产物。"
            "预先列出的响应端点倾斜依次为 −20%、−10%、−5%、0、+5%、+10%、+20%。"
            "仅改变拟合响应；不是实测标定不确定度。", "",
            "| 响应倾斜 | 状态 | 激发温度绝对相对误差中位数 | 柱密度 | 本征 σ | "
            "背景幅度 | 配对温度误差变化中位数 |",
            "| ---: | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    else:
        lines = [
            "# M1 discrete wavelength-response tilt sweep", "",
            "The same eight 0.10 nm ILSF simulated exposures combine two saved fit artifacts. "
            "Prespecified endpoint tilts are −20%, −10%, −5%, 0, +5%, +10%, +20%. "
            "Only the fitted response changes; this is not measured calibration uncertainty.",
            "", "| Response tilt | States | Median abs. excitation-T error | Upper column | "
            "Intrinsic σ | Background amplitude | Median paired T-error change |",
            "| ---: | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    for row in built.merged["levels"]:
        status = ", ".join(f"{key}={value}" for key, value in row["status_counts"].items())
        errors = row["median_absolute_relative_error"]
        values = ["—"] * 4 if errors is None else [f"{100*x:.2f}%" for x in errors]
        delta = row["median_paired_delta_absolute_relative_error"]
        paired = "—" if delta is None else f"{100*delta[0]:+.2f} pp ({row['paired_count']})"
        lines.append(f"| {100*row['response_tilt_fraction']:+.0f}% | {status} | "
                     + " | ".join(values) + f" | {paired} |")
    first = built.merged["first_tested_boundary_by_sign"]
    negative = "none" if first["negative"] is None else f"{100*first['negative']:+.0f}%"
    positive = "none" if first["positive"] is None else f"{100*first['positive']:+.0f}%"
    if chinese:
        lines.extend([
            "", f"本次离散网格中首次出现触边的测试点：负向 {negative}，正向 {positive}。"
            "这不是触边阈值；测试点之间以及其他噪声实现均未推断。",
            "触边估计照样计入误差，失败和无估计行保留为空。配对差值逐条计算后取中位数。"
            "激发温度不是电子温度。单场景、单种子的小批量结果不能外推为实验精度。",
            "", "## 来源", "",
        ])
    else:
        lines.extend([
            "", f"First tested levels with a boundary hit on this discrete grid: "
            f"negative {negative}; positive {positive}. These are not thresholds; no "
            "interpolation or other-noise inference is made.",
            "Boundary estimates contribute errors. Failed and missing estimates stay null. "
            "Paired changes are medians of within-exposure differences. Excitation "
            "temperature is not electron temperature. One scenario, one seed and a small "
            "batch cannot establish experimental precision.", "", "## Provenance", "",
        ])
    lines.append(f"- `{built.config_path}` (`{built.config_sha256}`)")
    for source in built.source_records:
        lines.append(f"- `{source['directory']}` (`{source['manifest_sha256']}`)")
    return "\n".join(lines) + "\n"


def _payload(built: BuiltM1ResponseTiltSweep) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "summary_validation_scope": "source_hashes_and_saved_fit_inventory_not_optimizer_replay",
        "config_path": str(built.config_path),
        "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json"),
        "source_records": list(built.source_records),
        "exposure_manifest_sha256": built.exposure_manifest_sha256,
        "scenario_id": built.scenario_id,
        "fit_replicate_indices": list(built.fit_replicate_indices),
        "truth_physical": list(built.truth_physical),
        "merged": built.merged,
    }


def write_m1_response_tilt_sweep(
    built: BuiltM1ResponseTiltSweep, output_directory: str | Path,
) -> WrittenM1ResponseTiltSweep:
    if file_sha256(built.config_path) != built.config_sha256 or any(
        file_sha256(Path(item["directory"]) / INPUT_MANIFEST_NAME)
        != item["manifest_sha256"] for item in built.source_records
    ):
        raise ValueError("response-tilt sweep input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite response-tilt sweep: {root}")
    root.mkdir(parents=True, exist_ok=False)
    figure_path = root / FIGURE_NAME
    zh_path, en_path, manifest_path = root / ZH_NAME, root / EN_NAME, root / MANIFEST_NAME
    _figure(built, figure_path)
    zh_path.write_text(_markdown(built, chinese=True), encoding="utf-8", newline="\n")
    en_path.write_text(_markdown(built, chinese=False), encoding="utf-8", newline="\n")
    payload = _payload(built)
    payload["figure_file_sha256"] = file_sha256(figure_path)
    payload["chinese_file_sha256"] = file_sha256(zh_path)
    payload["english_file_sha256"] = file_sha256(en_path)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1ResponseTiltSweep(root, manifest_path, figure_path, zh_path, en_path)


def validate_m1_response_tilt_sweep(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or payload.get("summary_validation_scope")
            != "source_hashes_and_saved_fit_inventory_not_optimizer_replay"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / FIGURE_NAME) != payload.get("figure_file_sha256")
            or file_sha256(root / ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / EN_NAME) != payload.get("english_file_sha256")):
        raise ValueError("response-tilt sweep manifest or output hash differs")
    rebuilt = build_m1_response_tilt_sweep(payload["config_path"])
    expected = _payload(rebuilt)
    expected.update({
        "figure_file_sha256": file_sha256(root / FIGURE_NAME),
        "chinese_file_sha256": file_sha256(root / ZH_NAME),
        "english_file_sha256": file_sha256(root / EN_NAME),
    })
    if (payload != json.loads(json.dumps(expected, allow_nan=False))
            or (root / ZH_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=True)
            or (root / EN_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=False)):
        raise ValueError("response-tilt sweep differs from source inventory replay")
