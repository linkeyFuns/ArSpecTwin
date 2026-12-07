"""Plan native exposures from sealed saved means, without generating or fitting spectra."""

from __future__ import annotations

import csv
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_velocity_exposure_run import inspect_exposure
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.instrument.exposure_plan import (
    ExposurePlanningPolicy,
    plan_exposure_from_expected_counts,
)
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel

MANIFEST = "exposure-plan.manifest.json"


class NamedExposurePolicy(StrictModel):
    policy_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    policy: ExposurePlanningPolicy


class SavedExposurePlanConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    source_exposure_directory: Path
    mean_indices: tuple[int, ...] = Field(min_length=1, max_length=32)
    policies: tuple[NamedExposurePolicy, ...] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_requests(self) -> SavedExposurePlanConfig:
        if min(self.mean_indices) < 0 or len(set(self.mean_indices)) != len(self.mean_indices):
            raise ValueError("mean_indices must be nonnegative and unique")
        if len({p.policy_id for p in self.policies}) != len(self.policies):
            raise ValueError("policy_id values must be unique")
        return self


def _load_saved_context(source: Path) -> dict[str, Any]:
    state = inspect_exposure(source)
    if state["status"] not in {"completed", "completed_with_retained_blocks_or_limits"}:
        raise ValueError("completed source-bound exposure study required")
    spec = read_json(source / "velocity-exposure.inputs.json")
    check_sources(spec["source_bindings"])
    scaling = read_json(source / "linear-scaling.manifest.json")
    request = read_json(Path(spec["task_directory"]) / "request.resolved.json")
    loaded = load_general_spectrometer_config(request["instrument_config"])
    with np.load(source / "linear-scaled-means.npz", allow_pickle=False) as saved:
        # Only deterministic unrounded means: no noisy observations, fits or synthetic truth.
        means = saved["scaled_expected_counts"].copy()
    if means.shape != (len(scaling["rows"]), loaded.model.pixel_centers_m.size):
        raise ValueError("saved mean matrix geometry differs from declared source rows")
    lo, hi = spec["fit_wavelength_bounds_m"]
    mask = (loaded.model.pixel_centers_m >= lo) & (loaded.model.pixel_centers_m <= hi)
    if loaded.model.bad_pixel_indices:
        mask[np.asarray(loaded.model.bad_pixel_indices)] = False
    return dict(
        model=loaded.model,
        expected_linear_counts=means,
        signal_target_mask=mask,
        source_rows=scaling["rows"],
        source_bindings=merge_sources(
            [
                *spec["source_bindings"],
                *(pin(p) for p in source.rglob("*") if p.is_file()),
                pin(loaded.path),
            ]
        ),
    )


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.6g}"


def _write_reports(root: Path, result: dict[str, Any]) -> None:
    for lang in ("zh", "en"):
        if lang == "zh":
            heading = "# 保存模拟均值的曝光规划结果\n\n"
            explanation = (
                "仅使用保存的ADC前均值进行约束运算，未重新正演、抽样、反演或训练。\n"
                "候选曝光是软件输入，不是已确认的硬件能力；选择最长的合格候选。\n"
                "目标只指指定掩码内最强像素的净期望计数，不保证弱线质量或参数精度。\n"
                "所有原生像素均参与上限保护，包括波段外及坏像素。噪声倍数是工程余量，"
                "不等同于置信水平或精确饱和概率。\n\n"
            )
            header = "|策略|均值行|状态|区间下限 s|区间上限 s|选择 s|合格候选数|\n"
            footer = (
                "\n无解和失败行不会删除。`infeasible_interval`表示目标与余量冲突；"
                "`no_supported_candidate`表示连续区间可行但候选列表没有合格值。\n"
                "全部候选及原因码见[候选表](exposure-candidates.csv)，完整输入哈希和结果见"
                "[清单](exposure-plan.manifest.json)。[接口说明](../../docs/m1/m1_exposure_plan.zh.md)。\n"
            )
        else:
            heading = "# Exposure plans from saved simulation means\n\n"
            explanation = (
                "Only pre-ADC saved expectations were used. "
                "No new transport, draws, fits or training.\n"
                "Candidate durations are software inputs, not confirmed hardware capabilities; "
                "the longest eligible candidate is selected.\n"
                "The target concerns the strongest net-signal pixel in the explicit mask, not "
                "weak-line quality or parameter precision. Every native pixel is protected, "
                "including out-of-window and bad pixels. The noise multiplier is engineering "
                "headroom, not a confidence level or exact saturation probability.\n\n"
            )
            header = "|Policy|Mean row|Status|Lower s|Upper s|Selected s|Eligible candidates|\n"
            footer = (
                "\nInfeasible/failed rows are retained. `infeasible_interval` means incompatible "
                "target/headroom; `no_supported_candidate` means an interval exists but no "
                "listed candidate qualifies.\nAll candidates/reasons: "
                "[CSV](exposure-candidates.csv); input hashes/results: "
                "[manifest](exposure-plan.manifest.json); "
                "[interface guide](../../docs/m1/m1_exposure_plan.en.md).\n"
            )
        table = [header, "|---|---:|---|---:|---:|---:|---:|\n"]
        for row in result["rows"]:
            plan = row["plan"] or {}
            table.append(
                f"|{row['policy_id']}|{row['mean_index']}|{row['status']}|"
                f"{_number(plan.get('minimum_exposure_s'))}|"
                f"{_number(plan.get('maximum_exposure_s'))}|"
                f"{_number(plan.get('selected_exposure_s'))}|"
                f"{len(plan.get('eligible_exposures_s', []))}|\n"
            )
        (root / f"exposure-plan.{lang}.md").write_text(
            heading + explanation + "".join(table) + footer,
            encoding="utf-8",
        )


def write_saved_exposure_plan(config_path: str | Path, output: str | Path) -> Path:
    """Independently write all requested planning slots; never overwrite a saved result."""
    path, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new independent exposure-plan output directory required")
    cfg = SavedExposurePlanConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    source = (path.parent / cfg.source_exposure_directory).resolve()
    workspace = Path(__file__).resolve().parents[3]
    protected = [source, *(workspace / p for p in ("src", "tests", "configs", "docs", "data"))]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("independent output outside source and implementation trees required")
    context = _load_saved_context(source)
    source_rows = {row["mean_index"]: row for row in context["source_rows"]}
    if any(i not in source_rows for i in cfg.mean_indices):
        raise ValueError("requested mean_index absent from source manifest")
    sources = merge_sources(
        [
            *context["source_bindings"],
            pin(path),
            pin(Path(__file__)),
            pin(workspace / "src/arspectwin/instrument/exposure_plan.py"),
            pin(workspace / "workflows/plan_saved_exposures.py"),
        ]
    )
    check_sources(sources)
    root.mkdir(parents=True, exist_ok=False)
    rows: list[dict[str, Any]] = []
    for named in cfg.policies:
        for index in cfg.mean_indices:
            metadata = source_rows[index]
            row: dict[str, Any] = dict(
                policy_id=named.policy_id,
                mean_index=index,
                source_observation_index=metadata["source_observation_index"],
                point_index=metadata["point_index"],
                reference_exposure_s=metadata["exposure_s"],
                source_status=metadata["status"],
                status="pending",
                plan=None,
                error=None,
            )
            if metadata["status"] != "scaled":
                row.update(
                    status="source_blocked",
                    error=dict(
                        type="SourceBlocked",
                        message=f"source mean status: {metadata['status']}",
                    ),
                )
            else:
                try:
                    plan = plan_exposure_from_expected_counts(
                        context["expected_linear_counts"][index],
                        reference_exposure_s=metadata["exposure_s"],
                        model=context["model"],
                        signal_target_mask=context["signal_target_mask"],
                        policy=named.policy,
                    )
                    row.update(status=plan.status, plan=asdict(plan))
                except (ValueError, OverflowError, IndexError) as error:
                    row.update(
                        status="planning_failed",
                        error=dict(
                            type=type(error).__name__,
                            message=str(error),
                        ),
                    )
            rows.append(row)
    integrity_error = None
    try:
        check_sources(sources)
    except ValueError as error:
        integrity_error = dict(type=type(error).__name__, message=str(error))
    status = (
        "completed"
        if all(r["status"] == "ready" for r in rows)
        else ("completed_with_retained_constraints_or_failures")
    )
    result = dict(
        schema_version="1.0.0",
        plan_id=cfg.plan_id,
        created_utc=now(),
        status="source_integrity_failed" if integrity_error else status,
        source_integrity_error=integrity_error,
        config=cfg.model_dump(mode="json"),
        source_bindings=sources,
        rows=rows,
        input_kind="saved_stationary_linear_pre_ADC_means_including_dark",
        protection_scope="all_native_pixels_including_bad_and_out_of_signal_mask",
        selection_rule="longest_eligible_declared_candidate_no_rounding_or_fallback",
        scientific_calls=dict(CPU_propagations=0, noise_draws=0, fits=0, training=0),
        inference_precision_guarantee=False,
        saturation_probability_guarantee=False,
        external_physical_data_added=False,
    )
    fields = [
        "policy_id",
        "mean_index",
        "plan_status",
        "exposure_s",
        "eligible",
        "reason_codes",
        "target_peak_net_expected_counts",
        "detector_peak_expected_counts",
        "detector_peak_margin_counts",
    ]
    with (root / "exposure-candidates.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            for candidate in (row["plan"] or {}).get("candidates", []):
                writer.writerow(
                    dict(
                        candidate,
                        policy_id=row["policy_id"],
                        mean_index=row["mean_index"],
                        plan_status=row["status"],
                        reason_codes=";".join(candidate["reason_codes"]),
                    )
                )
    _write_reports(root, result)
    result["outputs"] = [pin(p) for p in sorted(root.iterdir()) if p.is_file()]
    atomic_json(root / MANIFEST, result)
    return root
