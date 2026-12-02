"""Cross-module, source-bound inventory of existing pre-experiment M1 artifacts."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_electronics_sensitivity import validate_m1_electronics_sensitivity
from arspectwin.infer.m1_pixel_sampling_comparison import validate_m1_pixel_sampling_comparison
from arspectwin.infer.m1_width_ablation_figures import validate_m1_width_ablation_figures
from arspectwin.infer.m1_width_ablation_report import validate_m1_width_ablation_report
from arspectwin.simulate.preview import validate_m1_simulation_preview_artifact

ROLE_FILES = (
    ("forward_preview", "spectrum-preview.manifest.json"),
    ("pixel_sampling", "m1-pixel-sampling-comparison.manifest.json"),
    ("electronics", "m1-electronics-sensitivity.manifest.json"),
    ("width_inversion", "m1-width-ablation.manifest.json"),
    ("width_figures", "m1-width-figures.manifest.json"),
)
METHOD = "validated_existing_m1_artifact_status_inventory_no_cross_condition_ranking"


@dataclass(frozen=True)
class M1IndexSource:
    role: str
    manifest_path: Path
    manifest_file_sha256: str
    summary: dict[str, Any]


@dataclass(frozen=True)
class M1PreExperimentIndex:
    sources: tuple[M1IndexSource, ...]
    atomic_snapshot_sha256: str
    line_selection_sha256: str
    scenario_ids: tuple[str, ...]


@dataclass(frozen=True)
class WrittenM1PreExperimentIndex:
    directory: Path
    manifest_path: Path
    chinese_path: Path
    english_path: Path


@dataclass(frozen=True)
class ValidatedM1PreExperimentIndex:
    source_count: int
    scenario_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _load_payload(path: Path) -> dict[str, Any]:
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"M1 index source manifest must be a JSON object: {path}")
    return cast(dict[str, Any], payload)


def _source_input_hashes(width_payload: dict[str, Any]) -> tuple[str, str]:
    inputs = {item["label"]: item for item in width_payload["input_files"]}
    nominal_item = inputs["nominal_source_manifest"]
    nominal_path = Path(nominal_item["path"])
    if file_sha256(nominal_path) != nominal_item["sha256"]:
        raise ValueError("M1 index nominal width source hash differs")
    nominal = _load_payload(nominal_path)
    source_inputs = {item["label"]: item for item in nominal["input_files"]}
    return (
        str(source_inputs["atomic_snapshot"]["sha256"]),
        str(source_inputs["line_selection"]["sha256"]),
    )


def _shared_identity(
    payloads: dict[str, dict[str, Any]], width_atomic_hash: str, width_line_hash: str
) -> tuple[str, str, tuple[str, ...]]:
    preview = payloads["forward_preview"]
    atomic = str(preview["atomic_snapshot_file_sha256"])
    lines = str(preview["line_selection_file_sha256"])
    if any(
        value != atomic
        for value in (
            payloads["pixel_sampling"]["atomic_snapshot_sha256"],
            payloads["electronics"]["atomic_snapshot_sha256"],
            width_atomic_hash,
        )
    ):
        raise ValueError("M1 index atomic-snapshot identity differs across modules")
    if any(
        value != lines
        for value in (
            payloads["pixel_sampling"]["line_selection_sha256"],
            payloads["electronics"]["line_selection_sha256"],
            width_line_hash,
        )
    ):
        raise ValueError("M1 index line-selection identity differs across modules")
    scenarios = tuple(str(value) for value in payloads["width_inversion"]["scenario_ids"])
    if not scenarios or any(
        tuple(value) != scenarios
        for value in (
            payloads["pixel_sampling"]["scenario_ids"],
            payloads["electronics"]["scenario_ids"],
            payloads["width_figures"]["scenario_ids"],
        )
    ):
        raise ValueError("M1 index scenario identity differs across modules")
    if payloads["width_figures"]["case_ids"] != payloads["width_inversion"]["case_ids"]:
        raise ValueError("M1 index width-figure cases differ from inversion")
    if payloads["width_figures"]["scenario_id"] not in scenarios:
        raise ValueError("M1 index figure scenario is not in the shared set")
    return atomic, lines, scenarios


def _summarize_sources(payloads: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Copy only recorded conditions/statuses; never turn pilot screens into accuracy claims."""
    preview = payloads["forward_preview"]
    pixel = payloads["pixel_sampling"]
    electronics = payloads["electronics"]
    width = payloads["width_inversion"]
    figures = payloads["width_figures"]
    width_counts: dict[str, dict[str, int]] = {}
    for arm in width["arm_order"]:
        width_counts[str(arm)] = dict(sorted(Counter(
            str(row["status"]) for row in width["rows"] if row["arm"] == arm
        ).items()))
    return {
        "forward_preview": {
            "instrument_model_id": preview["instrument_model_id"],
            "selected_line_count": len(preview["selected_transition_ids"]),
            "saturated_pixel_count": preview["saturated_pixel_count"],
            "line_selection_review_status": preview["line_selection_review_status"],
            "atomic_license_statuses": [
                row["license_status"] for row in preview["atomic_source_records"]
            ],
            "plot_wavelength_min_nm": preview.get("assumptions", {}).get(
                "plot_wavelength_min_nm"
            ),
            "plot_wavelength_max_nm": preview.get("assumptions", {}).get(
                "plot_wavelength_max_nm"
            ),
        },
        "pixel_sampling": {
            "statuses": {
                str(row["pixel_count"]): row["screen_status"] for row in pixel["rows"]
            },
            "first_pilot_pass_pixel_count": pixel["first_pilot_pass_pixel_count"],
            "replicates_per_scenario": pixel.get("replicates_per_scenario"),
            "seed": pixel.get("seed"),
            "interpretation": pixel["screen_interpretation"],
        },
        "electronics": {
            "statuses": {str(row["factor"]): row["screen_status"]
                         for row in electronics["rows"]},
            "conditions": {
                str(row["factor"]): {
                    key: row.get(key)
                    for key in (
                        "read_noise_std_counts", "full_well_counts",
                        "conversion_counts_m2_sr_per_joule", "failed_draws",
                        "sampled_saturated_draws",
                    )
                }
                for row in electronics["rows"]
            },
            "replicates_per_scenario": electronics.get("replicates_per_scenario"),
            "seed": electronics.get("seed"),
            "interpretation": electronics["screen_interpretation"],
        },
        "width_inversion": {
            "case_ids": width["case_ids"],
            "arm_order": width["arm_order"],
            "status_counts": width_counts,
            "noise_mode": width.get("noise_mode"),
        },
        "width_figures": {
            "selected_scenario_id": figures["scenario_id"],
            "focus_wavelength_nm": figures["focus_wavelength_nm"],
            "omitted_fixed_count": len(figures["omitted_fixed_rows"]),
            "omitted_spectrum_cases": figures["omitted_spectrum_cases"],
        },
    }


def build_m1_pre_experiment_index(
    forward_preview_directory: str | Path,
    pixel_sampling_directory: str | Path,
    electronics_directory: str | Path,
    width_inversion_directory: str | Path,
    width_figures_directory: str | Path,
) -> M1PreExperimentIndex:
    """Validate five saved artifacts and inventory their shared identity and statuses."""
    directories = tuple(Path(item).resolve() for item in (
        forward_preview_directory, pixel_sampling_directory, electronics_directory,
        width_inversion_directory, width_figures_directory,
    ))
    validate_m1_simulation_preview_artifact(directories[0])
    validate_m1_pixel_sampling_comparison(directories[1])
    validate_m1_electronics_sensitivity(directories[2])
    validate_m1_width_ablation_report(directories[3])
    validate_m1_width_ablation_figures(directories[4])
    paths = {role: directory / filename for (role, filename), directory in zip(
        ROLE_FILES, directories, strict=True
    )}
    payloads = {role: _load_payload(path) for role, path in paths.items()}
    width_atomic, width_lines = _source_input_hashes(payloads["width_inversion"])
    atomic, lines, scenarios = _shared_identity(payloads, width_atomic, width_lines)
    figure = payloads["width_figures"]
    if (
        Path(figure["report_manifest_path"]).resolve() != paths["width_inversion"].resolve()
        or figure["report_manifest_sha256"] != file_sha256(paths["width_inversion"])
    ):
        raise ValueError("M1 index width figures do not point to the selected inversion")
    summaries = _summarize_sources(payloads)
    sources = tuple(
        M1IndexSource(role, paths[role], file_sha256(paths[role]), summaries[role])
        for role, _ in ROLE_FILES
    )
    return M1PreExperimentIndex(sources, atomic, lines, scenarios)


def _markdown(index: M1PreExperimentIndex, *, chinese: bool) -> str:
    by_role = {item.role: item.summary for item in index.sources}
    preview = by_role["forward_preview"]
    pixel = by_role["pixel_sampling"]
    electronic = by_role["electronics"]
    width = by_role["width_inversion"]
    figures = by_role["width_figures"]
    pixel_status = ", ".join(
        f"{count} px: `{status}`" for count, status in pixel["statuses"].items()
    )
    electronic_labels = {
        "read_noise": ("read_noise_std_counts", "counts"),
        "full_well": ("full_well_counts", "counts"),
        "conversion": ("conversion_counts_m2_sr_per_joule", "counts m² sr/J"),
    }
    electronic_parts = []
    for factor, status in electronic["statuses"].items():
        condition = electronic["conditions"][factor]
        if factor in electronic_labels:
            key, unit = electronic_labels[factor]
            value = condition[key]
            label = f"{factor} ({value:g} {unit})" if value is not None else factor
        else:
            label = factor
        electronic_parts.append(f"{label}: `{status}`")
    electronic_status = ", ".join(electronic_parts)
    preview_band = (
        f"; {preview['plot_wavelength_min_nm']:g}–{preview['plot_wavelength_max_nm']:g} nm"
        if preview["plot_wavelength_min_nm"] is not None
        and preview["plot_wavelength_max_nm"] is not None else ""
    )
    pixel_pilot_context_en = (
        f"; seed {pixel['seed']}, {pixel['replicates_per_scenario']} repeats/scenario"
        if pixel["seed"] is not None and pixel["replicates_per_scenario"] is not None else ""
    )
    electronic_pilot_context_en = (
        f"; seed {electronic['seed']}, {electronic['replicates_per_scenario']} repeats/scenario"
        if electronic["seed"] is not None
        and electronic["replicates_per_scenario"] is not None else ""
    )
    pixel_pilot_context_zh = (
        f"；随机种子 {pixel['seed']}，每场景 {pixel['replicates_per_scenario']} 次重复"
        if pixel["seed"] is not None and pixel["replicates_per_scenario"] is not None else ""
    )
    electronic_pilot_context_zh = (
        f"；随机种子 {electronic['seed']}，每场景 {electronic['replicates_per_scenario']} 次重复"
        if electronic["seed"] is not None
        and electronic["replicates_per_scenario"] is not None else ""
    )
    width_status = "; ".join(
        f"{arm}: " + ", ".join(f"{status}={count}" for status, count in states.items())
        for arm, states in width["status_counts"].items()
    )
    if chinese:
        lines = [
            "# M1 实验前模拟结果索引", "",
            "仅汇集五份已保存并通过各自校验器的产物；不是实验验证或跨条件精度排名。", "",
            f"共同原子快照 SHA-256：`{index.atomic_snapshot_sha256}`。  ",
            f"共同谱线选择 SHA-256：`{index.line_selection_sha256}`。  ",
            f"试筛与反演共同场景：{', '.join(index.scenario_ids)}。", "",
            "| 模块 | 已记录结果 |", "| --- | --- |",
            ("| 正演谱 | 仪器 `" + str(preview["instrument_model_id"])
             + "`；谱线 " + str(preview["selected_line_count"])
             + "；饱和像素 " + str(preview["saturated_pixel_count"])
             + preview_band + " |"),
            f"| 像素采样试筛 | {pixel_status}{pixel_pilot_context_zh} |",
            f"| 电子学单因素试筛 | {electronic_status}{electronic_pilot_context_zh} |",
            f"| 线宽反演 | {width_status} |",
            ("| 谱图与误差图 | 场景 `" + str(figures["selected_scenario_id"])
             + "`；展示中心 " + f"{figures['focus_wavelength_nm']:.3f} nm" + " |"),
            "",
            ("限制：谱线选择状态为 `" + str(preview["line_selection_review_status"])
             + "`；原子来源许可状态为 "
             + ", ".join(f"`{item}`" for item in preview["atomic_license_statuses"])
             + "。像素与电子学状态只代表所设噪声种子/重复数下的 pilot 规则；"
             "不同模块仪器与条件并未统一，不能合并为诊断精度。"),
            "",
            "## 产物来源", "",
        ]
    else:
        lines = [
            "# M1 pre-experiment simulation index", "",
            "Inventory of five saved artifacts checked by their own validators; "
            "not experimental validation or a cross-condition accuracy ranking.", "",
            f"Shared atomic snapshot SHA-256: `{index.atomic_snapshot_sha256}`.  ",
            f"Shared line-selection SHA-256: `{index.line_selection_sha256}`.  ",
            f"Shared pilot/inversion scenarios: {', '.join(index.scenario_ids)}.", "",
            "| Module | Recorded result |", "| --- | --- |",
            ("| Forward spectrum | Instrument `" + str(preview["instrument_model_id"])
             + "`; lines " + str(preview["selected_line_count"])
             + "; saturated pixels " + str(preview["saturated_pixel_count"])
             + preview_band + " |"),
            f"| Pixel-sampling pilot | {pixel_status}{pixel_pilot_context_en} |",
            f"| One-factor electronics pilot | {electronic_status}{electronic_pilot_context_en} |",
            f"| Width inversion | {width_status} |",
            ("| Spectral and error figures | Scenario `" + str(figures["selected_scenario_id"])
             + "`; display center " + f"{figures['focus_wavelength_nm']:.3f} nm" + " |"),
            "",
            ("Limitations: line selection is `" + str(preview["line_selection_review_status"])
             + "`; atomic-source rights are "
             + ", ".join(f"`{item}`" for item in preview["atomic_license_statuses"])
             + ". Pixel/electronics statuses are pilot rules for the recorded noise seed and "
             "replicates. Instrument settings differ between modules; do not pool them "
             "into diagnostic accuracy."),
            "", "## Source artifacts", "",
        ]
    lines.extend(
        f"- `{item.role}`: `{item.manifest_path}` (`{item.manifest_file_sha256}`)"
        for item in index.sources
    )
    return "\n".join(lines) + "\n"


def write_m1_pre_experiment_index(
    index: M1PreExperimentIndex, directory: str | Path
) -> WrittenM1PreExperimentIndex:
    for source in index.sources:
        if file_sha256(source.manifest_path) != source.manifest_file_sha256:
            raise ValueError(f"M1 index source changed before write: {source.role}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 pre-experiment index: {root}")
    root.mkdir(parents=True, exist_ok=False)
    chinese_path = root / "m1-pre-experiment-index.zh.md"
    english_path = root / "m1-pre-experiment-index.en.md"
    manifest_path = root / "m1-pre-experiment-index.manifest.json"
    chinese_path.write_text(_markdown(index, chinese=True), encoding="utf-8", newline="\n")
    english_path.write_text(_markdown(index, chinese=False), encoding="utf-8", newline="\n")
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "comparability": "shared_atomic_and_line_selection_only_conditions_differ",
        "atomic_snapshot_sha256": index.atomic_snapshot_sha256,
        "line_selection_sha256": index.line_selection_sha256,
        "scenario_ids": list(index.scenario_ids),
        "sources": [
            {**asdict(item), "manifest_path": str(item.manifest_path)}
            for item in index.sources
        ],
        "chinese_file_sha256": file_sha256(chinese_path),
        "english_file_sha256": file_sha256(english_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1PreExperimentIndex(root, manifest_path, chinese_path, english_path)


def validate_m1_pre_experiment_index(
    directory: str | Path,
) -> ValidatedM1PreExperimentIndex:
    root = Path(directory).resolve()
    manifest_path = root / "m1-pre-experiment-index.manifest.json"
    payload = _load_payload(manifest_path)
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("comparability")
        != "shared_atomic_and_line_selection_only_conditions_differ"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 pre-experiment index identity is invalid")
    for filename, field in (
        ("m1-pre-experiment-index.zh.md", "chinese_file_sha256"),
        ("m1-pre-experiment-index.en.md", "english_file_sha256"),
    ):
        if file_sha256(root / filename) != payload.get(field):
            raise ValueError(f"M1 pre-experiment index document hash differs: {field}")
    sources = payload.get("sources")
    if not isinstance(sources, list) or [item.get("role") for item in sources] != [
        role for role, _ in ROLE_FILES
    ]:
        raise ValueError("M1 pre-experiment index source roles are invalid")
    rebuilt = build_m1_pre_experiment_index(*(
        Path(item["manifest_path"]).parent for item in sources
    ))
    expected_sources = [
        {**asdict(item), "manifest_path": str(item.manifest_path)}
        for item in rebuilt.sources
    ]
    if (
        sources != expected_sources
        or payload.get("atomic_snapshot_sha256") != rebuilt.atomic_snapshot_sha256
        or payload.get("line_selection_sha256") != rebuilt.line_selection_sha256
        or payload.get("scenario_ids") != list(rebuilt.scenario_ids)
        or (root / "m1-pre-experiment-index.zh.md").read_text(encoding="utf-8")
        != _markdown(rebuilt, chinese=True)
        or (root / "m1-pre-experiment-index.en.md").read_text(encoding="utf-8")
        != _markdown(rebuilt, chinese=False)
    ):
        raise ValueError("M1 pre-experiment index differs from source replay")
    return ValidatedM1PreExperimentIndex(
        len(rebuilt.sources), len(rebuilt.scenario_ids), file_sha256(manifest_path)
    )
