"""Masked M1 learning records with physical-group-disjoint dataset partitions."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import scipy
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator
from scipy.constants import Boltzmann, elementary_charge

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_joint_response_background import PARAMETER_ORDER, _canonical
from arspectwin.infer.m1_operating_recovery import ARRAYS_NAME as RECOVERY_ARRAYS
from arspectwin.infer.m1_operating_recovery import MANIFEST_NAME as RECOVERY_MANIFEST
from arspectwin.infer.m1_operating_recovery import validate_m1_operating_recovery
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_demo import _local_asset

SplitName = Literal["train", "validation", "test"]
SPLITS: tuple[SplitName, ...] = ("train", "validation", "test")
FloatArray = NDArray[np.float64]
MANIFEST_NAME = "m1-learning-dataset.manifest.json"
ARRAYS_NAME = "m1-learning-dataset.npz"
METHOD = "truth_labeled_masked_counts_with_source_physics_group_disjoint_partitions"
TARGET_NAMES = ("excitation_temperature_K", *PARAMETER_ORDER[1:])
TARGET_UNITS = ("K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1")
EV_TO_K = elementary_charge / Boltzmann


class M1LearningDatasetSettings(StrictModel):
    """Common observation-view policy, independent of optional inverse baselines."""

    dataset_id: str = Field(min_length=1)
    include_noise_off: bool = False
    minimum_usable_pixels: int = Field(ge=1)


class M1LearningDatasetConfig(M1LearningDatasetSettings):
    schema_version: Literal["1.0.0"]
    source_recovery_directory: Path
    train_case_ids: tuple[str, ...] = Field(min_length=1)
    validation_case_ids: tuple[str, ...] = Field(min_length=1)
    test_case_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def disjoint_cases(self) -> M1LearningDatasetConfig:
        ids = [
            case
            for names in (self.train_case_ids, self.validation_case_ids, self.test_case_ids)
            for case in names
        ]
        if any(not case for case in ids) or len(set(ids)) != len(ids):
            raise ValueError("partition case IDs must be nonempty, unique and disjoint")
        return self


def _truth_vector(value: Any) -> FloatArray:
    truth = np.asarray(value, dtype=np.float64)
    if (
        truth.shape != (6,)
        or not np.isfinite(truth).all()
        or np.any(truth[:3] <= 0)
        or truth[3] < 0
        or np.any(np.abs(truth[4:]) >= 1)
    ):
        raise ValueError("dataset requires six finite valid simulation truth parameters")
    return truth


def _to_si(value: Any) -> FloatArray:
    values = np.asarray(value, dtype=np.float64).copy()
    if values.shape[-1] != 6:
        raise ValueError("six target columns required")
    values[..., 0] *= EV_TO_K
    return values


def assign_case_splits(
    cases: list[dict[str, Any]],
    config: M1LearningDatasetConfig,
) -> tuple[list[str], list[str]]:
    """Exposure and noise aliases of identical source physics must remain together."""
    assignments = {case: split for split in SPLITS for case in getattr(config, f"{split}_case_ids")}
    return assign_case_partitions(cases, assignments)


def assign_case_partitions(
    cases: list[dict[str, Any]],
    assignments: Mapping[str, str],
) -> tuple[list[str], list[str]]:
    """Check the exact inventory and isolate identical physics, including signed zero."""
    if set(assignments.values()) != set(SPLITS):
        raise ValueError("all three dataset partitions must be present")
    ids = [row["case_id"] for row in cases]
    if len(set(ids)) != len(ids) or set(assignments) != set(ids):
        raise ValueError("partition configuration must cover the exact case inventory")
    keys: list[str] = []
    labels: list[str] = []
    occupied: dict[str, str] = {}
    for case in cases:
        vector = _truth_vector(case["truth_physical"])
        # Canonicalize signed zero; do not round nearby but distinct parameter values.
        normalized = [0.0 if value == 0 else float(value) for value in vector]
        key = "sha256:" + hashlib.sha256(_canonical({"source_physical": normalized})).hexdigest()
        split = assignments[case["case_id"]]
        if key in occupied and occupied[key] != split:
            raise ValueError(
                "identical source physical group crosses dataset splits: " + case["case_id"]
            )
        occupied[key] = split
        keys.append(key)
        labels.append(split)
    return labels, keys


@dataclass(frozen=True)
class BuiltM1LearningDataset:
    payload: dict[str, Any]
    arrays: dict[str, Any]


def _constant_names(targets: FloatArray) -> list[str]:
    if not targets.shape[0]:
        return list(TARGET_NAMES)
    return [
        name
        for index, name in enumerate(TARGET_NAMES)
        if np.all(targets[:, index] == targets[0, index])
    ]


def _eligibility_reason(
    sample_status: str,
    case_status: str,
    noise_mode: str,
    usable: int,
    config: M1LearningDatasetSettings,
) -> str:
    if sample_status not in {"sampled", "saturation_limited"} or case_status not in {
        "ready",
        "saturation_limited",
    }:
        return "source_failed"
    if not config.include_noise_off and noise_mode == "off":
        return "noise_off_reference"
    if usable < config.minimum_usable_pixels:
        return "insufficient_usable_pixels"
    return "eligible"


def build_dataset_from_observations(
    config: M1LearningDatasetSettings,
    cases: list[dict[str, Any]],
    samples: list[dict[str, Any]],
    operating_arrays: dict[str, Any],
    selected_mask: NDArray[np.bool_],
    case_partitions: Mapping[str, str],
) -> BuiltM1LearningDataset:
    """Assemble labels and masks without any optimizer input or fictional fit records."""
    case_splits, group_keys = assign_case_partitions(cases, case_partitions)
    pixel = np.asarray(operating_arrays["pixel_centers_m"], dtype=float)
    if (
        pixel.ndim != 1
        or not np.isfinite(pixel).all()
        or np.any(pixel <= 0)
        or np.any(np.diff(pixel) <= 0)
    ):
        raise ValueError("feature wavelengths must be finite, positive and increasing")
    selection = np.asarray(selected_mask)
    if selection.dtype != np.bool_ or selection.shape != pixel.shape:
        raise ValueError("invalid candidate feature mask")
    indices = np.flatnonzero(selection)
    if indices.size < config.minimum_usable_pixels:
        raise ValueError("insufficient selected feature pixels")
    n = len(samples)
    shape = (n, pixel.size)
    for key in ("sampled_counts", "sigma_counts", "usable_mask", "saturated_mask"):
        if operating_arrays[key].shape != shape:
            raise ValueError("source observation/mask inventory mismatch")
    if operating_arrays["bad_pixel_mask"].shape != pixel.shape or any(
        operating_arrays[key].dtype != np.bool_
        for key in ("usable_mask", "saturated_mask", "bad_pixel_mask")
    ):
        raise ValueError("source mask shape/type mismatch")
    if np.any(
        operating_arrays["usable_mask"]
        & (operating_arrays["saturated_mask"] | operating_arrays["bad_pixel_mask"][None, :])
    ):
        raise ValueError("source usable mask includes saturated/bad pixels")
    expected_mask = (
        operating_arrays["usable_mask"]
        & selection[None, :]
        & np.isfinite(operating_arrays["sampled_counts"])
        & np.isfinite(operating_arrays["sigma_counts"])
        & (operating_arrays["sigma_counts"] > 0)
    )
    arrays: dict[str, Any] = dict(
        feature_pixel_indices=indices,
        feature_wavelength_m=pixel[indices].copy(),
        spectra_counts=operating_arrays["sampled_counts"][:, indices].copy(),
        sigma_counts=operating_arrays["sigma_counts"][:, indices].copy(),
        feature_mask=expected_mask[:, indices].copy(),
        saturated_mask=operating_arrays["saturated_mask"][:, indices].copy(),
        bad_pixel_mask=operating_arrays["bad_pixel_mask"][indices].copy(),
        source_truth_physical=np.full((n, 6), np.nan),
        targets_SI=np.full((n, 6), np.nan),
        baseline_estimates_SI=np.full((n, 0, 6), np.nan),
        sample_indices=np.arange(n, dtype=np.int64),
        exposure_s=np.empty(n),
        eligible_for_model=np.zeros(n, dtype=bool),
    )
    records = []
    for si, sample in enumerate(samples):
        ci = sample["case_index"]
        if (
            not 0 <= ci < len(cases)
            or sample["sample_index"] != si
            or sample["case_id"] != cases[ci]["case_id"]
        ):
            raise ValueError("sample/case mapping mismatch")
        case = cases[ci]
        truth = _truth_vector(case["truth_physical"])
        exposure = float(case["exposure_s"])
        if not np.isfinite(exposure) or exposure <= 0:
            raise ValueError("known exposure must be positive and finite")
        arrays["source_truth_physical"][si] = truth
        arrays["targets_SI"][si] = _to_si(truth)
        arrays["exposure_s"][si] = exposure
        usable = int(arrays["feature_mask"][si].sum())
        reason = _eligibility_reason(
            sample["status"], case["status"], sample["noise_mode"], usable, config
        )
        arrays["eligible_for_model"][si] = reason == "eligible"
        records.append(
            dict(
                sample,
                sample_status=sample["status"],
                split=case_splits[ci],
                source_physical_group=group_keys[ci],
                case_status=case["status"],
                exposure_s=exposure,
                eligibility_reason=reason,
                eligible_for_model=reason == "eligible",
                usable_feature_count=usable,
                baseline_status={},
            )
        )
    arrays["split_names"] = np.asarray([r["split"] for r in records], dtype="U10")
    arrays["source_physical_groups"] = np.asarray(
        [r["source_physical_group"] for r in records], dtype="U71"
    )
    split_summary = {}
    for split in SPLITS:
        included = [r for r in records if r["split"] == split]
        split_summary[split] = dict(
            case_count=sum(s == split for s in case_splits),
            physical_group_count=len({r["source_physical_group"] for r in included}),
            stored_row_count=len(included),
            eligible_row_count=sum(r["eligible_for_model"] for r in included),
            eligibility_reasons=dict(Counter(r["eligibility_reason"] for r in included)),
        )
    train = (arrays["split_names"] == "train") & arrays["eligible_for_model"]
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        package_version=__version__,
        config=config.model_dump(mode="json"),
        dataset_tier="interface_debug",
        sample_count=n,
        feature_pixel_count=indices.size,
        original_pixel_count=pixel.size,
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        source_target_names=list(PARAMETER_ORDER),
        target_source="configured_simulation_truth_not_fit_estimates",
        baseline_arm_order=[],
        case_records=cases,
        sample_records=records,
        split_summary=split_summary,
        constant_target_names=_constant_names(arrays["targets_SI"]),
        training_constant_target_names=_constant_names(arrays["targets_SI"][train]),
        group_definition=(
            "exact six source parameters; exposure and noisy repeats excluded; "
            "one bound instrument family"
        ),
        temperature_conversion=dict(
            method="T_exc_K=T_exc_eV*elementary_charge_C/Boltzmann_J_K",
            elementary_charge_C=elementary_charge,
            Boltzmann_J_K=Boltzmann,
            eV_to_K=EV_TO_K,
            library="scipy.constants",
            library_version=scipy.__version__,
        ),
        feature_transform=(
            "none in stored arrays; model view zero-fills masked pixels and returns mask channel"
        ),
        normalization_fitted=False,
        new_noise_draw_count=0,
        new_optimizer_attempt_count=0,
        source_records=[],
        scope="dataset interface only; no model trained or generalization accuracy established",
    )
    return BuiltM1LearningDataset(payload, arrays)


def build_dataset_from_records(
    config: M1LearningDatasetConfig,
    recovery: dict[str, Any],
    operating_arrays: dict[str, Any],
    recovery_arrays: dict[str, Any],
) -> BuiltM1LearningDataset:
    """Legacy adapter: append actual numerical estimates after observation assembly."""
    arms = recovery["arm_order"]
    samples = recovery["sample_records"]
    if not arms or len(set(arms)) != len(arms):
        raise ValueError("baseline arm inventory is invalid")
    if [(r["sample_index"], r["prior_arm"]) for r in recovery["fit_rows"]] != [
        (si, arm) for si in range(len(samples)) for arm in arms
    ]:
        raise ValueError("baseline sample/arm inventory mismatch")
    partitions = {case: split for split in SPLITS for case in getattr(config, f"{split}_case_ids")}
    built = build_dataset_from_observations(
        config,
        recovery["case_records"],
        samples,
        operating_arrays,
        recovery_arrays["selected_mask"],
        partitions,
    )
    expected_mask = (
        operating_arrays["usable_mask"]
        & recovery_arrays["selected_mask"][None, :]
        & np.isfinite(operating_arrays["sampled_counts"])
        & np.isfinite(operating_arrays["sigma_counts"])
        & (operating_arrays["sigma_counts"] > 0)
    )
    if not np.array_equal(recovery_arrays["fit_masks"], expected_mask):
        raise ValueError("recovery features do not match source usable masks")
    built.payload["baseline_arm_order"] = arms
    built.arrays["baseline_estimates_SI"] = np.full((len(samples), len(arms), 6), np.nan)
    for si, record in enumerate(built.payload["sample_records"]):
        for ai, arm in enumerate(arms):
            row = recovery["fit_rows"][si * len(arms) + ai]
            record["baseline_status"][arm] = row["status"]
            if row["estimated_physical"] is not None:
                built.arrays["baseline_estimates_SI"][si, ai] = _to_si(
                    _truth_vector(row["estimated_physical"])
                )
    return built


def build_m1_learning_dataset(config_path: str | Path) -> BuiltM1LearningDataset:
    path = Path(config_path).resolve()
    config = M1LearningDatasetConfig.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )
    root = (path.parent / config.source_recovery_directory).resolve()
    validate_m1_operating_recovery(root)
    recovery = json.loads((root / RECOVERY_MANIFEST).read_text(encoding="utf-8"))
    inputs = {r["role"]: r for r in recovery["source_records"]}
    with np.load(inputs["operating_arrays"]["path"], allow_pickle=False) as npz:
        operating = {k: npz[k].copy() for k in npz.files}
    with np.load(root / RECOVERY_ARRAYS, allow_pickle=False) as npz:
        recovered = {k: npz[k].copy() for k in npz.files}
    built = build_dataset_from_records(config, recovery, operating, recovered)
    built.payload.update(
        config_path=str(path),
        source_records=[
            dict(role="dataset_config", path=str(path), sha256=file_sha256(path)),
            dict(
                role="recovery_manifest",
                path=str(root / RECOVERY_MANIFEST),
                sha256=file_sha256(root / RECOVERY_MANIFEST),
            ),
            dict(
                role="recovery_arrays",
                path=str(root / RECOVERY_ARRAYS),
                sha256=file_sha256(root / RECOVERY_ARRAYS),
            ),
            *recovery["source_records"],
        ],
        atomic_sources=recovery.get("atomic_sources", []),
        selection_review_status=recovery.get("selection_review_status"),
    )
    return built


@dataclass(frozen=True)
class M1LearningView:
    sample_indices: NDArray[np.int64]
    spectra_counts: FloatArray
    raw_spectra_counts: FloatArray
    sigma_counts: FloatArray
    feature_mask: NDArray[np.bool_]
    targets_SI: FloatArray
    exposure_s: FloatArray
    feature_wavelength_m: FloatArray


@dataclass(frozen=True)
class M1LearningDataset:
    payload: dict[str, Any]
    arrays: dict[str, Any]

    def view(self, split: SplitName) -> M1LearningView:
        if split not in SPLITS:
            raise ValueError("unknown dataset split")
        a = self.arrays
        indices = np.flatnonzero((a["split_names"] == split) & a["eligible_for_model"])
        mask = a["feature_mask"][indices].copy()
        raw = a["spectra_counts"][indices].copy()
        return M1LearningView(
            a["sample_indices"][indices].copy(),
            np.where(mask, raw, 0.0),
            raw,
            a["sigma_counts"][indices].copy(),
            mask,
            a["targets_SI"][indices].copy(),
            a["exposure_s"][indices].copy(),
            a["feature_wavelength_m"].copy(),
        )


def _csv(p: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    names = [
        "sample_index",
        "case_id",
        "split",
        "source_physical_group",
        "noise_mode",
        "sample_status",
        "eligible_for_model",
        "eligibility_reason",
        "usable_feature_count",
        "exposure_s",
    ]
    writer.writerow(names + list(p["baseline_arm_order"]))
    for row in p["sample_records"]:
        writer.writerow(
            [row[k] for k in names]
            + [row["baseline_status"][arm] for arm in p["baseline_arm_order"]]
        )
    return stream.getvalue()


def _markdown(p: dict[str, Any], chinese: bool) -> str:
    text = (
        "# M1 智能反演数据集接口\n\n标签来自配置模拟真值，不来自反演估计。相同六参数源端谱的"
        "所有曝光变体和噪声重复必须在同一分区。所有原始记录保留；默认排除噪声关闭参考参与模型。"
        "被掩码像素的原始值保存，模型视图填零并同时返回掩码。曝光以秒提供；标签温度为激发温度 K，"
        "不是电子温度。没有拟合归一化、生成新噪声、执行优化或训练模型。\n\n"
        if chinese
        else "# M1 intelligent-inversion dataset interface\n\n"
        "Labels are configured simulation truth, not inverse estimates. Exposure variants and "
        "noisy repeats of identical six-parameter source physics stay in the same partition. "
        "All raw records are retained; noise-off references are excluded from model views "
        "by default. "
        "Masked raw values are retained; model views zero-fill and return a mask channel. Exposure "
        "is in seconds; temperature labels are excitation temperature in K, "
        "not electron temperature. "
        "No normalization was fitted, noise drawn, optimization performed or model trained.\n\n"
    )
    if p["schema_version"] == "1.1.0":
        text += (
            (
                "本批直接由联合观测导出，继承上游固定分区和候选像素；未运行数值反演，"
                "对照臂为空轴，不是零误差估计。文件来源绑定："
                if chinese
                else "Direct joint-observation export with inherited partitions and pixels. "
                "No inverse baseline was run; its arm axis is empty, not a zero-error estimate. "
                "Source binding: "
            )
            + p["source_binding"]
            + ".\n\n"
        )
    text += (
        "| Split | Cases | Physical groups | Stored rows | Eligible rows |\n"
        "| --- | ---: | ---: | ---: | ---: |\n"
    )
    for split in SPLITS:
        r = p["split_summary"][split]
        text += (
            f"| {split} | {r['case_count']} | {r['physical_group_count']} | "
            f"{r['stored_row_count']} | {r['eligible_row_count']} |\n"
        )
    text += (
        "\n"
        + ("当前不变化的目标：" if chinese else "Currently constant targets: ")
        + ", ".join(p["constant_target_names"])
        + ".\n"
    )
    text += (
        "本数据集用于接口准备，不是智能反演精度基准。训练归一化只能使用训练分区。\n"
        if chinese
        else "This is an interface dataset, not a learned-accuracy benchmark. "
        "Fit normalization using the training partition only.\n"
    )
    return text


def _html(p: dict[str, Any], chinese: bool) -> str:
    title = "M1 学习数据集接口" if chinese else "M1 learning dataset interface"
    language, other = ("zh", "en") if chinese else ("en", "zh")
    note = (
        "原始样本全部保留；标签为模拟真值。曝光变体与噪声重复按源端物理组隔离。"
        "当前只是数据接口准备，尚未训练模型。激发温度不是电子温度。"
        if chinese
        else "All raw samples are retained; labels are simulation truth. Exposure/noise "
        "variants are isolated by source-physics group. This is an interface bundle, not a trained "
        "model. Excitation temperature is not electron temperature."
    )
    summary = "".join(
        "<tr>"
        + "".join(
            f"<td>{html.escape(str(value))}</td>"
            for value in [
                split,
                *[
                    p["split_summary"][split][key]
                    for key in (
                        "case_count",
                        "physical_group_count",
                        "stored_row_count",
                        "eligible_row_count",
                    )
                ],
            ]
        )
        + "</tr>"
        for split in SPLITS
    )
    records = "".join(
        "<tr>"
        + "".join(
            f"<td>{html.escape(str(value))}</td>"
            for value in [
                r["sample_index"],
                r["case_id"],
                r["split"],
                r["noise_mode"],
                r["eligibility_reason"],
                r["usable_feature_count"],
            ]
        )
        + "</tr>"
        for r in p["sample_records"]
    )
    constants = html.escape(", ".join(p["constant_target_names"]))
    return f'''<!doctype html><html lang="{"zh-CN" if chinese else "en"}"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{background:#edf1f5;color:#203244;margin:0;font:16px/1.7 system-ui,sans-serif}}
main{{max-width:1200px;margin:auto;padding:32px}}
section{{background:white;padding:24px;margin:24px 0;border:1px solid #d6dfe7}}
table{{width:100%;border-collapse:collapse}}
td,th{{padding:7px;text-align:left;border-bottom:1px solid #d6dfe7}}
a{{color:#14678a}}.scroll{{overflow:auto}}</style></head><body><main>
<h1>{title}</h1><p>{html.escape(p["config"]["dataset_id"])}</p><p>{note}</p>
<a href="index.{other}.html">{"English" if chinese else "中文"}</a> ·
<a href="m1-learning-dataset.{language}.md">Summary</a> · <a href="sample-index.csv">CSV</a> ·
<a href="{ARRAYS_NAME}">NPZ</a> · <a href="{MANIFEST_NAME}">Manifest</a>
<section><h2>{"分区清单" if chinese else "Partition inventory"}</h2><table><tr><th>Split</th>
<th>Cases</th><th>Physics groups</th><th>Stored rows</th><th>Eligible rows</th></tr>
{summary}</table>
<p>{"不变化的目标" if chinese else "Constant targets"}: {constants}</p></section>
<section class="scroll"><table><tr>
<th>Sample</th><th>Case</th><th>Split</th><th>Noise</th>
<th>Eligibility</th><th>Usable pixels</th></tr>{records}</table></section></main></body></html>'''


def write_m1_learning_dataset(built: BuiltM1LearningDataset, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("dataset directory already exists")
    for record in built.payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("dataset source changed after assembly")
    root.mkdir(parents=True)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / "sample-index.csv").write_text(_csv(built.payload), encoding="utf-8-sig", newline="")
    for language, chinese in (("zh", True), ("en", False)):
        (root / f"index.{language}.html").write_text(
            _html(built.payload, chinese), encoding="utf-8"
        )
        (root / f"m1-learning-dataset.{language}.md").write_text(
            _markdown(built.payload, chinese), encoding="utf-8"
        )
    payload = dict(
        built.payload, output_hashes={path.name: file_sha256(path) for path in root.iterdir()}
    )
    (root / MANIFEST_NAME).write_bytes(_canonical(payload) + b"\n")
    return root


def validate_m1_learning_dataset(directory: str | Path) -> None:
    """Replay units, group isolation and membership; never fit, draw noise or normalize."""
    root = Path(directory).resolve()
    p = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    if p["schema_version"] == "1.2.0":
        from arspectwin.datasets.m1_merged_learning import validate_merged_learning_dataset

        validate_merged_learning_dataset(root)
        return
    config: M1LearningDatasetSettings
    if p["schema_version"] == "1.0.0":
        config = M1LearningDatasetConfig.model_validate(p["config"])
    elif p["schema_version"] == "1.1.0":
        from arspectwin.datasets.m1_joint_learning import M1JointLearningDatasetConfig

        config = M1JointLearningDatasetConfig.model_validate(p["config"])
        if p.get("source_mode") != "joint_observations_without_recovery":
            raise ValueError("joint dataset source mode mismatch")
        if p["baseline_arm_order"] or any(r["baseline_status"] for r in p["sample_records"]):
            raise ValueError("observation-only dataset cannot invent baseline estimates")
    else:
        raise ValueError("unsupported learning dataset schema")
    if (
        p["method"] != METHOD
        or p["target_source"] != "configured_simulation_truth_not_fit_estimates"
    ):
        raise ValueError("dataset method/label source mismatch")
    if (
        p["dataset_tier"] != "interface_debug"
        or p["target_names"] != list(TARGET_NAMES)
        or p["target_units"] != list(TARGET_UNITS)
        or p["source_target_names"] != list(PARAMETER_ORDER)
        or p["temperature_conversion"]["eV_to_K"] != EV_TO_K
        or p["temperature_conversion"]["elementary_charge_C"] != elementary_charge
        or p["temperature_conversion"]["Boltzmann_J_K"] != Boltzmann
    ):
        raise ValueError("dataset target metadata/units mismatch")
    for record in p["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("dataset source hash mismatch")
    required = {
        ARRAYS_NAME,
        "sample-index.csv",
        "index.zh.html",
        "index.en.html",
        "m1-learning-dataset.zh.md",
        "m1-learning-dataset.en.md",
    }
    if set(p["output_hashes"]) != required or any(
        file_sha256(root / _local_asset(name)) != digest
        for name, digest in p["output_hashes"].items()
    ):
        raise ValueError("dataset output inventory/hash mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as npz:
        a = {k: npz[k] for k in npz.files}
    count = len(p["sample_records"])
    if count != p["sample_count"] or a["targets_SI"].shape != (count, 6):
        raise ValueError("dataset sample inventory mismatch")
    features = p["feature_pixel_count"]
    shapes = dict(
        feature_pixel_indices=(features,),
        feature_wavelength_m=(features,),
        spectra_counts=(count, features),
        sigma_counts=(count, features),
        feature_mask=(count, features),
        saturated_mask=(count, features),
        bad_pixel_mask=(features,),
        source_truth_physical=(count, 6),
        targets_SI=(count, 6),
        baseline_estimates_SI=(count, len(p["baseline_arm_order"]), 6),
        sample_indices=(count,),
        exposure_s=(count,),
        eligible_for_model=(count,),
        split_names=(count,),
        source_physical_groups=(count,),
    )
    if set(a) != set(shapes) or any(a[k].shape != shape for k, shape in shapes.items()):
        raise ValueError("dataset array inventory/shape mismatch")
    if any(
        a[k].dtype != np.bool_
        for k in ("feature_mask", "saturated_mask", "bad_pixel_mask", "eligible_for_model")
    ) or not np.array_equal(a["sample_indices"], np.arange(count)):
        raise ValueError("dataset mask/index type mismatch")
    mask = a["feature_mask"]
    if np.any(
        mask
        & (
            a["saturated_mask"]
            | a["bad_pixel_mask"][None, :]
            | ~np.isfinite(a["spectra_counts"])
            | ~np.isfinite(a["sigma_counts"])
            | (a["sigma_counts"] <= 0)
        )
    ):
        raise ValueError("dataset usable features are invalid")
    if isinstance(config, M1LearningDatasetConfig):
        case_splits, groups = assign_case_splits(p["case_records"], config)
    else:
        case_splits, groups = assign_case_partitions(p["case_records"], p["source_case_splits"])
    for si, r in enumerate(p["sample_records"]):
        ci = r["case_index"]
        if not 0 <= ci < len(p["case_records"]):
            raise ValueError("dataset sample/case mapping mismatch")
        case = p["case_records"][ci]
        truth = _truth_vector(p["case_records"][ci]["truth_physical"])
        if (
            r["sample_index"] != si
            or r["split"] != case_splits[ci]
            or r["source_physical_group"] != groups[ci]
            or a["split_names"][si] != r["split"]
            or a["source_physical_groups"][si] != groups[ci]
            or not np.array_equal(a["source_truth_physical"][si], truth)
            or not np.array_equal(a["targets_SI"][si], _to_si(truth))
            or r["case_id"] != case["case_id"]
            or r["sample_status"] != r["status"]
            or r["case_status"] != case["status"]
            or a["exposure_s"][si] != case["exposure_s"]
            or r["exposure_s"] != case["exposure_s"]
        ):
            raise ValueError("dataset truth/split/unit replay mismatch")
        usable = int(a["feature_mask"][si].sum())
        if (
            usable != r["usable_feature_count"]
            or a["eligible_for_model"][si] != r["eligible_for_model"]
            or r["eligible_for_model"] != (r["eligibility_reason"] == "eligible")
            or r["eligibility_reason"]
            != _eligibility_reason(r["status"], case["status"], r["noise_mode"], usable, config)
        ):
            raise ValueError("eligibility/mask inventory mismatch")
    train = (a["split_names"] == "train") & a["eligible_for_model"]
    if p["constant_target_names"] != _constant_names(a["targets_SI"]) or p[
        "training_constant_target_names"
    ] != _constant_names(a["targets_SI"][train]):
        raise ValueError("dataset constant-target metadata mismatch")
    sources = {r["role"]: r for r in p["source_records"]}
    if "recovery_manifest" in sources:
        if not isinstance(config, M1LearningDatasetConfig):
            raise ValueError("joint observation dataset must not use recovery sources")
        recovery = json.loads(
            Path(sources["recovery_manifest"]["path"]).read_text(encoding="utf-8")
        )
        with np.load(sources["operating_arrays"]["path"], allow_pickle=False) as npz:
            original = {key: npz[key] for key in npz.files}
        with np.load(sources["recovery_arrays"]["path"], allow_pickle=False) as npz:
            recovered = {key: npz[key] for key in npz.files}
        expected = build_dataset_from_records(config, recovery, original, recovered)
        for key, value in expected.arrays.items():
            equal = (
                np.array_equal(a[key], value, equal_nan=True)
                if value.dtype.kind in "fc"
                else np.array_equal(a[key], value)
            )
            if not equal:
                raise ValueError("dataset source array mismatch: " + key)
        for key in (
            "sample_records",
            "split_summary",
            "constant_target_names",
            "training_constant_target_names",
        ):
            if p[key] != expected.payload[key]:
                raise ValueError("dataset source metadata mismatch: " + key)
    if p["schema_version"] == "1.1.0":
        from arspectwin.datasets.m1_joint_learning import replay_joint_dataset_source

        joint_expected = replay_joint_dataset_source(p, config)
        if joint_expected is not None:
            for key, value in joint_expected.arrays.items():
                equal = (
                    np.array_equal(a[key], value, equal_nan=True)
                    if value.dtype.kind in "fc"
                    else np.array_equal(a[key], value)
                )
                if not equal:
                    raise ValueError("dataset source array mismatch: " + key)
            for key in (
                "case_records",
                "sample_records",
                "source_case_splits",
                "split_summary",
                "constant_target_names",
                "training_constant_target_names",
            ):
                if p[key] != joint_expected.payload[key]:
                    raise ValueError("dataset source metadata mismatch: " + key)
    if not np.array_equal(a["targets_SI"], _to_si(a["source_truth_physical"])):
        raise ValueError("SI label mismatch")
    if p["normalization_fitted"] or p["new_noise_draw_count"] or p["new_optimizer_attempt_count"]:
        raise ValueError("unexpected dataset-side normalization/simulation/optimization")
    with (root / "sample-index.csv").open(encoding="utf-8-sig", newline="") as stream:
        if stream.read() != _csv(p):
            raise ValueError("dataset CSV mismatch")
    for language, chinese in (("zh", True), ("en", False)):
        if (root / f"index.{language}.html").read_text(encoding="utf-8") != _html(p, chinese):
            raise ValueError("dataset HTML mismatch")
        if (root / f"m1-learning-dataset.{language}.md").read_text(encoding="utf-8") != _markdown(
            p, chinese
        ):
            raise ValueError("dataset Markdown mismatch")


def load_m1_learning_dataset(directory: str | Path) -> M1LearningDataset:
    root = Path(directory).resolve()
    validate_m1_learning_dataset(root)
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as npz:
        arrays = {key: npz[key].copy() for key in npz.files}
    return M1LearningDataset(payload, arrays)
