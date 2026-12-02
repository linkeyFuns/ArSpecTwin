"""Frozen multi-instrument native-count physical recovery; no new noisy observations."""

from __future__ import annotations

import os
import platform
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import scipy
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_local_lines as local
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.infer import m1_joint_backend_audit as auditor_module
from arspectwin.infer import m1_joint_response_background as joint_module
from arspectwin.infer import m1_native_forward as forward_module
from arspectwin.infer import m1_native_recovery as numerical
from arspectwin.infer import multistart as multistart_module
from arspectwin.infer import wls as wls_module
from arspectwin.infer.m1_joint_backend_audit import (
    ACTIVE_MAX_RELATIVE_TOLERANCE,
    RELATIVE_L2_TOLERANCE,
)
from arspectwin.infer.m1_joint_response_background import (
    decode_joint_parameters,
    encode_joint_parameters,
)
from arspectwin.infer.m1_native_forward import NativeForward
from arspectwin.infer.m1_native_recovery import fit_observation_SI
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.instrument import affine_response_lines as affine_module
from arspectwin.instrument import bilinear_continuum as continuum_module
from arspectwin.instrument import general as instrument_module
from arspectwin.learn import m1_common_ridge as ridge
from arspectwin.learn import m1_common_ridge_run as table
from arspectwin.learn import m1_feature_comparison as previous
from arspectwin.learn.m1_ridge import group_metrics
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read
from arspectwin.spectra import atomic_m1_line_radiance

MANIFEST = "native-recovery.manifest.json"
STATE = "native-recovery.state.json"
INPUTS = "recovery-inputs.manifest.json"
ADMISSION = "backend-admission.manifest.json"
METHOD = "bounded_native_count_recovery_audited_affine_gaussian_paired_fixed_shapes"
_build_backend = forward_module.build_native_forward


class NativeRecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    feature_comparison_directory: Path
    selected_split: Literal["validation", "test"]
    fit_wavelength_bounds_m: tuple[float, float]
    lower_parameters_SI: tuple[float, float, float, float, float, float]
    upper_parameters_SI: tuple[float, float, float, float, float, float]
    initial_bound_fractions: tuple[float, ...] = Field(min_length=1, max_length=8)
    fit_arms: tuple[numerical.Arm, ...] = Field(min_length=1, max_length=2)
    fixed_shapes: tuple[float, float]
    relative_solution_tolerance: float = Field(gt=0)
    minimum_fit_pixels: int = Field(ge=7)
    backend: Literal["audited_affine_gaussian_cpu_continuum"]

    @model_validator(mode="after")
    def bounds_and_starts(self) -> NativeRecoveryConfig:
        lo, hi = np.asarray(self.lower_parameters_SI), np.asarray(self.upper_parameters_SI)
        numerical.starts_from_bounds(lo, hi, self.initial_bound_fractions)
        a, b = self.fit_wavelength_bounds_m
        if not np.isfinite([a, b, self.relative_solution_tolerance]).all() or not 0 < a < b:
            raise ValueError("positive increasing metre fit bounds required")
        if (
            len(set(self.fit_arms)) != len(self.fit_arms)
            or not np.isfinite(self.fixed_shapes).all()
            or np.any(np.asarray(self.fixed_shapes) < lo[4:])
            or np.any(np.asarray(self.fixed_shapes) > hi[4:])
        ):
            raise ValueError("unique arms and fixed shapes inside declared bounds required")
        return self


@dataclass(frozen=True)
class RecoveryInputs:
    arrays: dict[str, Any]
    rows: list[dict[str, Any]]
    profiles: dict[str, dict[str, Any]]
    models: dict[str, GeneralSpectrometerModel]
    physical_bindings: list[dict[str, Any]]
    sources: list[dict[str, str]]
    reference_payload: dict[str, Any]
    reference_predictions: dict[str, Any]
    reference_directory: Path


def _load(path: Path, config: NativeRecoveryConfig) -> RecoveryInputs:
    root = (path.parent / config.feature_comparison_directory).resolve()
    if not previous.inspect_feature_comparison(root)["status"].startswith("completed"):
        raise ValueError("completed frozen feature comparison required")
    p = _read(root / previous.MANIFEST)
    native._check_sources(p["source_bindings"])
    with np.load(root / "paired-inputs.npz", allow_pickle=False) as saved:
        arrays = {k: saved[k].copy() for k in saved.files}
    with np.load(root / "predictions.npz", allow_pickle=False) as saved:
        predictions = {k: saved[k].copy() for k in saved.files}
    lp = _read(Path(p["cohort"]["dataset_directory"]) / local.MANIFEST)
    if lp["target_names"] != list(TARGET_NAMES) or lp["target_units"] != list(TARGET_UNITS):
        raise ValueError("six SI targets required")
    rows = [dict(r) for r in lp["sample_records"]]
    n = len(rows)
    if any(arrays[k].shape[0] != n for k in ("eligible_for_model", "targets_SI", "frozen_split")):
        raise ValueError("paired source slot alignment mismatch")
    arrays["recovery_requested"] = arrays["eligible_for_model"] & (
        arrays["frozen_split"] == config.selected_split
    )
    if not arrays["recovery_requested"].any():
        raise ValueError("selected split has no qualified observations")
    lookup = {
        (int(arrays["source_dataset_index"][i]), int(arrays["source_sample_index"][i])): i
        for i in range(n)
    }
    profiles: dict[str, dict[str, Any]] = {}
    models = {}
    bindings = []
    for plan in p["cohort"]["source_plan_directories"]:
        bindings += _read(Path(plan) / shared.MANIFEST)["source_bindings"]
    for si, common_root in enumerate(lp["config"]["source_common_band_directories"]):
        c = _read(Path(common_root) / common.MANIFEST)
        for domain in c["profiles"]:
            name, inst = domain["profile_id"], domain["instrument"]
            if file_sha256(domain["native_array_path"]) != domain["native_array_sha256"]:
                raise ValueError("native observation hash mismatch")
            with np.load(domain["native_array_path"], allow_pickle=False) as saved:
                chunk = {k: saved[k].copy() for k in saved.files}
            global_indices = np.asarray(
                [lookup[(si, int(j))] for j in chunk["sample_indices"]], dtype=np.int64
            )
            for k in ("targets_SI", "exposure_s", "source_physical_groups"):
                if not np.array_equal(chunk[k], arrays[k][global_indices]):
                    raise ValueError("native/paired source identity mismatch: " + k)
            if not np.all(arrays["profile_id"][global_indices] == name):
                raise ValueError("native instrument identity mismatch")
            if name not in profiles:
                if file_sha256(inst["instrument_config_path"]) != inst["instrument_config_sha256"]:
                    raise ValueError("instrument configuration hash mismatch")
                model = load_general_spectrometer_config(inst["instrument_config_path"]).model
                if not np.array_equal(model.pixel_edges_m, chunk["pixel_edges_m"]):
                    raise ValueError("loaded nominal instrument/native edges mismatch")
                models[name] = model
                profiles[name] = dict(
                    instrument=inst,
                    pixel_centers_m=chunk["pixel_centers_m"],
                    pixel_edges_m=chunk["pixel_edges_m"],
                    chunks=[],
                )
            elif profiles[name]["instrument"] != inst or not np.array_equal(
                profiles[name]["pixel_edges_m"], chunk["pixel_edges_m"]
            ):
                raise ValueError("instrument alias or native grid changed")
            profiles[name]["chunks"].append(dict(chunk, global_sample_index=global_indices))
    keys = (
        "spectra_counts",
        "sigma_counts",
        "feature_mask",
        "cpu_expected_counts",
        "exposure_s",
        "targets_SI",
        "global_sample_index",
    )
    for name, profile in profiles.items():
        chunks = profile.pop("chunks")
        profile.update({k: np.concatenate([c[k] for c in chunks], axis=0) for k in keys})
        x = profile["pixel_centers_m"]
        a, b = config.fit_wavelength_bounds_m
        profile["geometry_mask"] = (x >= a) & (x < b)
        if int(profile["geometry_mask"].sum()) < config.minimum_fit_pixels:
            raise ValueError("insufficient fixed geometry fit pixels: " + name)
    paths = [
        path,
        Path(__file__).resolve(),
        Path(forward_module.__file__).resolve(),
        Path(numerical.__file__).resolve(),
        Path(joint_module.__file__).resolve(),
        Path(multistart_module.__file__).resolve(),
        Path(wls_module.__file__).resolve(),
        Path(auditor_module.__file__).resolve(),
        Path(affine_module.__file__).resolve(),
        Path(continuum_module.__file__).resolve(),
        Path(instrument_module.__file__).resolve(),
        Path(atomic_m1_line_radiance.__code__.co_filename).resolve(),
        Path(__file__).resolve().parents[3] / "workflows/run_native_recovery.py",
    ]
    paths += [v for v in root.rglob("*") if v.is_file()]
    sources = p["source_bindings"] + [
        dict(path=str(v.resolve()), sha256=file_sha256(v)) for v in paths
    ]
    sources += [dict(path=r["path"], sha256=r["sha256"]) for r in bindings]
    sources = list({r["path"]: dict(path=r["path"], sha256=r["sha256"]) for r in sources}.values())
    native._check_sources(sources)
    return RecoveryInputs(arrays, rows, profiles, models, bindings, sources, p, predictions, root)


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("recovery artifact escape")
        if p.is_file() and p.name not in {MANIFEST, STATE, "recovery.pending.json"}:
            result[p.relative_to(root).as_posix()] = file_sha256(p)
    return result


def _state(root: Path, s: dict[str, Any], phase: str | None = None) -> None:
    if phase is not None:
        s["phase"] = phase
        s["history"].append(dict(phase=phase, timestamp_utc=_now()))
    s["content_sha256"] = native._digest({k: v for k, v in s.items() if k != "content_sha256"})
    pending = root / "recovery.pending.json"
    with pending.open("wb") as f:
        f.write(_canonical(s) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    replace_with_retry(pending, root / STATE)


def inspect_native_recovery(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    s = _read(root / STATE)
    if (
        s["directory"] != str(root)
        or s["method"] != METHOD
        or s["content_sha256"]
        != native._digest({k: v for k, v in s.items() if k != "content_sha256"})
    ):
        raise ValueError("recovery state identity/checksum mismatch")
    if s["status"] != "running" and s["artifacts"] != _inventory(root):
        raise ValueError("recovery artifact inventory/hash mismatch")
    if s["status"].startswith("completed") and file_sha256(root / MANIFEST) != s["manifest_sha256"]:
        raise ValueError("recovery manifest hash mismatch")
    if s["status"] == "failed" and not s["error"]:
        raise ValueError("failed recovery requires error")
    return s


def _snapshot(profile: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in profile.items() if k != "instrument"}


def _audit(data: RecoveryInputs, name: str, backend: NativeForward) -> list[dict[str, Any]]:
    profile = data.profiles[name]
    records = []
    seen = set()
    for j, gi in enumerate(profile["global_sample_index"]):
        row = data.rows[int(gi)]
        exposure = float(profile["exposure_s"][j])
        key = (row["source_physical_group"], exposure)
        if key in seen:
            continue
        seen.add(key)
        try:
            fast = backend.predict_counts_SI(profile["targets_SI"][j], exposure)
            audit = numerical.backend_agreement(
                profile["cpu_expected_counts"][j],
                fast,
                profile["geometry_mask"],
                data.models[name].dark_rate_counts_s * exposure,
            )
        except Exception as e:
            audit = dict(
                status="numerical_failed",
                relative_l2_signal_difference=None,
                active_max_relative_signal_difference=None,
                error=dict(type=type(e).__name__, message=str(e)),
            )
        records.append(
            dict(
                profile_id=name,
                global_sample_index=int(gi),
                source_physical_group=row["source_physical_group"],
                exposure_s=exposure,
                **audit,
            )
        )
    return records


def _scale(data: RecoveryInputs) -> tuple[numerical.FloatArray, numerical.FloatArray]:
    a = data.arrays
    mask = a["eligible_for_model"] & (a["frozen_split"] == "train")
    w = ridge.group_weights(a["source_physical_groups"][mask])
    truth = a["targets_SI"][mask]
    mean = w @ truth
    scale = np.sqrt(w @ ((truth - mean) ** 2))
    if np.any(scale <= 0):
        raise ValueError("nonconstant six training targets required")
    return np.asarray(mean), np.asarray(scale)


def _metrics(data: RecoveryInputs, estimates: dict[str, Any]) -> dict[str, Any]:
    a = data.arrays
    selected = a["recovery_requested"]
    mean, scale = _scale(data)
    result = {}
    values = {}
    for i, arm in enumerate(estimates["arm_id"].tolist()):
        values["physical_" + arm] = estimates["estimated_parameters_SI"][i]
    for i, arm in enumerate(data.reference_predictions["arm_id"].tolist()):
        values["ridge_" + arm] = data.reference_predictions["predictions_SI"][i]
    values["train_mean"] = np.broadcast_to(mean, a["targets_SI"].shape)
    for key, pred in values.items():
        result[key] = dict(
            requested_count=int(selected.sum()),
            finite_prediction_count=int(np.isfinite(pred[selected]).all(axis=1).sum()),
            all_requested=group_metrics(
                a["targets_SI"][selected],
                pred[selected],
                scale,
                a["source_physical_groups"][selected],
            )
            if np.isfinite(pred[selected]).all()
            else None,
            by_profile={
                name: group_metrics(
                    a["targets_SI"][selected & (a["profile_id"] == name)],
                    pred[selected & (a["profile_id"] == name)],
                    scale,
                    a["source_physical_groups"][selected & (a["profile_id"] == name)],
                )
                if np.isfinite(pred[selected & (a["profile_id"] == name)]).all()
                else None
                for name in data.profiles
                if (selected & (a["profile_id"] == name)).any()
            },
        )
    return result


def _csv(rows: list[dict[str, Any]]) -> bytes:
    return table._csv(
        rows,
        [
            "arm",
            "global_sample_index",
            "profile_id",
            "case_id",
            "source_physical_group",
            "frozen_split",
            "upstream_status",
            "recovery_requested",
            "status",
            "fit_pixel_count",
            "successful_attempts",
            "best_attempt_index",
            "best_on_boundary",
            "inconsistent_solutions",
            "maximum_scaled_solution_separation",
            "data_chi_square",
            "error_type",
            "error_message",
        ],
    )


def _report(p: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    lines = [
        "# " + ("多仪器有界物理恢复" if zh else "Bounded multi-instrument physical recovery"),
        "",
        (
            "原生计数拟合，仅模拟开发对照。激发温度不是电子温度；收敛不等于准确。"
            if zh
            else "Native-count fitting on simulation development data. "
            "Excitation temperature is not electron temperature; convergence is not accuracy."
        ),
        "",
        f"Requested observations: {p['requested_observation_count']}; "
        f"groups: {p['requested_physical_group_count']}; "
        f"attempts: {p['optimizer_attempt_count']}; slots: {len(p['sample_records'])}.",
        "",
        (
            "固定 650–950 nm 几何；保存 sigma 条件 WLS，非精确泊松似然或后验区间。"
            "模拟真值仅用于 CPU 入场核对与事后误差，不作初值。"
            "物理拟合保留原生像素，比压缩特征使用更多谱形信息，且使用声明域边界，不能把差异仅归于算法。"
            if zh
            else "Fixed 650–950 nm geometry; stored-sigma conditional WLS, "
            "not exact Poisson likelihood or posterior intervals. Truth is used only for CPU "
            "admission checks and subsequent errors, never initialization. Native fitting "
            "retains more shape information than compressed features and uses declared domain "
            "bounds; differences are not purely algorithmic."
        ),
        "",
        "| Model | Finite/requested | Score | T RMSE / K | Sigma RMSE / pm |",
        "|---|---:|---:|---:|---:|",
    ]
    for key in sorted(p["comparison_metrics"]):
        r = p["comparison_metrics"][key]
        m = r["all_requested"]
        lines.append(
            f"| {key} | {r['finite_prediction_count']}/{r['requested_count']} | "
            + (
                f"{m['score']:.6f} | {m['rmse_SI'][0]:.3f} | {m['rmse_SI'][2] * 1e12:.6f} |"
                if m
                else "unavailable | — | — |"
            )
        )
    lines += [
        "",
        (
            "全部拟合臂与优化尝试保留，触边和初值分歧分别记录。不删除失败后重算总体误差。"
            "CPU 核对限于保存工况和拟合波段，不证明连续参数域或实验泛化。"
            if zh
            else "All arms/attempts remain, with boundaries and start disagreement "
            "separately recorded. Aggregate errors are not recomputed after deleting failures. "
            "CPU checks cover saved conditions and fit band, "
            "not the continuous parameter domain or experimental generalization."
        ),
        "",
        "![Target comparison](target-comparison.png)",
        "",
        "![Physical parity](physical-parity.png)",
        "",
    ]
    return "\n".join(lines)


def _plot(root: Path, data: RecoveryInputs, p: dict[str, Any], estimates: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = (
        "Excitation T / K",
        "Effective column / m⁻²",
        "Intrinsic sigma / m",
        "Background / W m⁻² sr⁻¹ m⁻¹",
        "Response tilt / 1",
        "Background slope / 1",
    )
    keys = ["ridge_common_only__instrument_aware", "ridge_common_plus_local__instrument_aware"]
    keys = [k for k in keys if k in p["comparison_metrics"]] + [
        "physical_" + a for a in p["config"]["fit_arms"]
    ]
    colors = ("#24558C", "#238176", "#B5493F", "#795894")
    with plt.rc_context(
        {
            "font.size": 9,
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    ):
        fig, axes = plt.subplots(2, 3, figsize=(12, 7))
        for t, ax in enumerate(axes.flat):
            for j, key in enumerate(keys):
                m = p["comparison_metrics"][key]["all_requested"]
                if m:
                    ax.bar(j, m["normalized_rmse"][t], color=colors[j % 4])
                else:
                    ax.text(j, 0, "failed", rotation=90)
            ax.axhline(
                p["comparison_metrics"]["train_mean"]["all_requested"]["normalized_rmse"][t],
                ls="--",
                color="#555555",
            )
            ax.set_xticks(
                range(len(keys)),
                [
                    k.replace("ridge_", "")
                    .replace("__instrument_aware", " + meta")
                    .replace("physical_", "")
                    for k in keys
                ],
                rotation=25,
                ha="right",
            )
            ax.set_xlim(-0.65, len(keys) - 0.35)
            ax.set_ylim(bottom=0)
            ax.set_title(labels[t])
            ax.set_ylabel("RMSE / train group SD")
            ax.grid(axis="y", alpha=0.15)
        fig.suptitle("Development comparison: native bounded WLS versus compressed-feature Ridge")
        fig.tight_layout(rect=(0, 0, 1, 0.94))
        fig.savefig(root / "target-comparison.png", dpi=170)
        plt.close(fig)
        fig, axes = plt.subplots(2, 3, figsize=(12, 7))
        selected = data.arrays["recovery_requested"]
        display = np.asarray([1, 1e10, 1e-12, 1e4, 1, 1])
        truth = data.arrays["targets_SI"][selected] / display
        titles = (
            "Excitation T / K",
            "Effective column / 10¹⁰ m⁻²",
            "Intrinsic sigma / pm",
            "Background / 10⁴ W m⁻² sr⁻¹ m⁻¹",
            labels[4],
            labels[5],
        )
        for t, ax in enumerate(axes.flat):
            values = [truth[:, t]]
            for i, arm in enumerate(estimates["arm_id"].tolist()):
                y = estimates["estimated_parameters_SI"][i, selected, t] / display[t]
                usable = np.isfinite(y)
                if usable.any():
                    ax.scatter(
                        truth[usable, t],
                        y[usable],
                        label=arm,
                        color=colors[2 + i % 2],
                        s=25,
                        alpha=0.7,
                    )
                    values.append(y[usable])
            v = np.concatenate(values)
            lo, hi = float(v.min()), float(v.max())
            pad = max((hi - lo) * 0.06, 1e-6 * max(1, abs(lo)))
            ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], ls="--", color="#555555")
            ax.set_xlim(lo - pad, hi + pad)
            ax.set_ylim(lo - pad, hi + pad)
            ax.locator_params(nbins=5)
            ax.set_xlabel("Simulated truth")
            ax.set_ylabel("Bounded fitted value")
            ax.set_title(titles[t])
            ax.grid(alpha=0.15)
        handles, labs = axes.flat[0].get_legend_handles_labels()
        fig.legend(handles, labs, loc="lower center", ncol=2)
        fig.suptitle(
            "Native physical fits: range/boundary flags retained; convergence is not accuracy"
        )
        fig.tight_layout(rect=(0, 0.05, 1, 0.94))
        fig.savefig(root / "physical-parity.png", dpi=170)
        plt.close(fig)


def run_native_recovery(
    config_path: str | Path, directory: str | Path, *, progress: Callable[[str], None] | None = None
) -> Path:
    path, root = Path(config_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite native recovery")
    config = NativeRecoveryConfig.model_validate(yaml.safe_load(path.read_bytes()))
    data = _load(path, config)
    if (
        any(Path(r["path"]).is_relative_to(root) for r in data.sources)
        or root.is_relative_to(data.reference_directory)
        or data.reference_directory.is_relative_to(root)
    ):
        raise ValueError("recovery output overlaps bound source")
    root.mkdir(parents=True, exist_ok=False)
    (root / "native").mkdir()
    (root / "backend").mkdir()
    state: dict[str, Any] = dict(
        method=METHOD,
        directory=str(root),
        status="running",
        history=[],
        phase="freeze_inputs",
        error=None,
        manifest_sha256=None,
        duration_s=None,
        artifacts={},
    )
    start = perf_counter()
    _state(root, state, "freeze_inputs")

    def phase(message: str) -> None:
        _state(root, state, message)
        if progress:
            progress(message)

    lo, hi = np.asarray(config.lower_parameters_SI), np.asarray(config.upper_parameters_SI)
    starts = numerical.starts_from_bounds(lo, hi, config.initial_bound_fractions)
    try:
        for name, profile in data.profiles.items():
            np.savez_compressed(root / f"native/{name}.npz", **_snapshot(profile))
        np.savez_compressed(
            root / "cohort.npz",
            **{
                k: data.arrays[k]
                for k in (
                    "targets_SI",
                    "exposure_s",
                    "profile_id",
                    "source_physical_groups",
                    "frozen_split",
                    "eligible_for_model",
                    "recovery_requested",
                )
            },
        )
        inp = dict(
            config_path=str(path),
            config=config.model_dump(mode="json"),
            source_bindings=data.sources,
            target_names=list(TARGET_NAMES),
            target_units=list(TARGET_UNITS),
            initial_parameters_SI=starts.tolist(),
            requested_global_indices=np.flatnonzero(data.arrays["recovery_requested"]).tolist(),
            reference_manifest_sha256=file_sha256(data.reference_directory / previous.MANIFEST),
            native_snapshot_hashes={
                name: file_sha256(root / f"native/{name}.npz") for name in data.profiles
            },
        )
        (root / INPUTS).write_bytes(_canonical(inp) + b"\n")
        backends: dict[str, NativeForward | None] = {}
        admissions: dict[str, Any] = {}
        backend: NativeForward | None = None
        for name in data.profiles:
            phase("build_and_audit_backend_" + name)
            try:
                backend = _build_backend(data.models[name], data.physical_bindings, lo, hi)
                np.savez_compressed(
                    root / f"backend/{name}.npz",
                    corner_unit_rate_counts_s=backend.corner_unit_rate_counts_s,
                )
                records = _audit(data, name, backend)
                admitted = bool(records) and all(r["status"] == "within_tolerance" for r in records)
                admissions[name] = dict(
                    status="admitted" if admitted else "outside_tolerance",
                    audit_records=records,
                    error=None,
                    corner_path=f"backend/{name}.npz",
                    corner_sha256=file_sha256(root / f"backend/{name}.npz"),
                    new_cpu_corner_evaluation_count=backend.new_cpu_corner_evaluation_count,
                    geometry_pixel_count=int(data.profiles[name]["geometry_mask"].sum()),
                )
                backends[name] = backend if admitted else None
            except Exception as e:
                backends[name] = None
                admissions[name] = dict(
                    status="backend_build_failed",
                    audit_records=[],
                    error=dict(type=type(e).__name__, message=str(e)),
                    corner_path=None,
                    corner_sha256=None,
                    new_cpu_corner_evaluation_count=None,
                    geometry_pixel_count=int(data.profiles[name]["geometry_mask"].sum()),
                )
        admission = dict(
            input_manifest_sha256=file_sha256(root / INPUTS),
            backend_profiles=admissions,
            optimizer_started_at_freeze=False,
            relative_l2_tolerance=RELATIVE_L2_TOLERANCE,
            active_max_relative_tolerance=ACTIVE_MAX_RELATIVE_TOLERANCE,
        )
        (root / ADMISSION).write_bytes(_canonical(admission) + b"\n")
        phase("backend_admission_frozen_then_recovery")
        estimates = np.full((len(config.fit_arms), len(data.rows), 6), np.nan)
        records = []
        attempts = []
        profile_predictions = {
            name: np.full(
                (len(config.fit_arms), p["spectra_counts"].shape[0], p["spectra_counts"].shape[1]),
                np.nan,
            )
            for name, p in data.profiles.items()
        }
        positions = {
            int(gi): (name, j)
            for name, p in data.profiles.items()
            for j, gi in enumerate(p["global_sample_index"])
        }
        for ai, arm in enumerate(config.fit_arms):
            for i, source in enumerate(data.rows):
                requested = bool(data.arrays["recovery_requested"][i])
                name, j = positions[i]
                profile = data.profiles[name]
                row = dict(
                    source,
                    arm=arm,
                    upstream_status=source["status"],
                    recovery_requested=requested,
                    status="not_selected"
                    if data.arrays["eligible_for_model"][i]
                    else "excluded_" + source["local_eligibility_reason"],
                    fit_pixel_count=0,
                    estimated_physical=None,
                    successful_attempts=0,
                    best_attempt_index=None,
                    best_on_boundary=None,
                    inconsistent_solutions=None,
                    maximum_scaled_solution_separation=None,
                    data_chi_square=None,
                    error_type=None,
                    error_message=None,
                )
                if requested:
                    mask = profile["geometry_mask"] & profile["feature_mask"][j]
                    row["fit_pixel_count"] = int(mask.sum())
                    backend = backends[name]
                    if backend is None:
                        row.update(
                            status="backend_not_admitted", error_message=admissions[name]["status"]
                        )
                    elif int(mask.sum()) < config.minimum_fit_pixels:
                        row.update(
                            status="insufficient_pixels",
                            error_message="fixed usable geometry below minimum",
                        )
                    else:
                        phase(f"fit_{arm}_global_slot_{i}")
                        try:
                            fit, pred = fit_observation_SI(
                                profile["spectra_counts"][j],
                                profile["sigma_counts"][j],
                                mask,
                                float(profile["exposure_s"][j]),
                                backend.predict_counts_SI,
                                lo,
                                hi,
                                starts,
                                arm=arm,
                                fixed_shapes=config.fixed_shapes,
                                full_well_counts=data.models[name].full_well_counts,
                                relative_solution_tolerance=config.relative_solution_tolerance,
                            )
                            row.update(fit["row"])
                            attempts += [
                                dict(a, arm=arm, global_sample_index=i, profile_id=name)
                                for a in fit["attempts"]
                            ]
                            profile_predictions[name][ai, j] = pred
                            if row["estimated_physical"] is not None:
                                estimates[ai, i] = row["estimated_physical"]
                        except Exception as e:
                            row.update(
                                status="fit_failed",
                                error_type=type(e).__name__,
                                error_message=str(e),
                            )
                records.append(row)
        arrays = dict(
            estimated_parameters_SI=estimates,
            arm_id=np.asarray(config.fit_arms),
            recovery_requested=data.arrays["recovery_requested"],
            targets_SI=data.arrays["targets_SI"],
        )
        np.savez_compressed(root / "estimates.npz", **arrays)
        for name, pred in profile_predictions.items():
            np.savez_compressed(root / f"native/fitted.{name}.npz", predicted_counts=pred)
        (root / "recovery-index.csv").write_bytes(_csv(records))
        payload = dict(
            schema_version="1.0.0",
            method=METHOD,
            run_id=config.run_id,
            config_path=str(path),
            config=config.model_dump(mode="json"),
            source_bindings=data.sources,
            input_manifest_sha256=file_sha256(root / INPUTS),
            admission_manifest_sha256=file_sha256(root / ADMISSION),
            backend_profiles=admissions,
            sample_records=records,
            optimizer_attempts=attempts,
            requested_observation_count=int(data.arrays["recovery_requested"].sum()),
            requested_physical_group_count=int(
                np.unique(
                    data.arrays["source_physical_groups"][data.arrays["recovery_requested"]]
                ).size
            ),
            optimizer_attempt_count=len(attempts),
            new_cpu_propagation_count=sum(
                r["new_cpu_corner_evaluation_count"] or 0 for r in admissions.values()
            ),
            failed_cpu_corner_builds_have_unknown_partial_count=any(
                r["status"] == "backend_build_failed" for r in admissions.values()
            ),
            new_noise_draw_count=0,
            model_training_performed=False,
            evaluation_ready=False,
            initialization_policy="declared_bound_fractions_no_truth_or_ridge_initialization",
            weight_policy="stored_sigma_independent_native_pixels_conditional_WLS_not_posterior",
            target_names=list(TARGET_NAMES),
            target_units=list(TARGET_UNITS),
            status_counts=dict(Counter(r["status"] for r in records)),
            comparison_metrics=_metrics(data, arrays),
            replay_chi_square_tolerance=dict(rtol=1e-10, atol=1e-8),
            reference_manifest_sha256=inp["reference_manifest_sha256"],
            parameter_bounds_relative_replay_tolerance=1e-12,
            software=dict(
                python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__
            ),
        )
        _plot(root, data, payload, arrays)
        for lang in ("zh", "en"):
            (root / f"native-recovery.{lang}.md").write_text(
                _report(payload, lang), encoding="utf-8"
            )
        native._check_sources(data.sources)
        payload["output_hashes"] = _inventory(root)
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        failures = any(
            r["recovery_requested"]
            and r["status"] not in {"converged", "boundary_limited", "inconsistent_solutions"}
            for r in records
        )
        state.update(
            status="completed_with_failures" if failures else "completed",
            manifest_sha256=file_sha256(root / MANIFEST),
        )
        phase("finished")
    except BaseException as e:
        state.update(status="failed", error=dict(type=type(e).__name__, message=str(e)))
        raise
    finally:
        state.update(duration_s=perf_counter() - start, artifacts=_inventory(root))
        _state(root, state)
    return root


def validate_native_recovery(directory: str | Path) -> None:
    """Integrity, saved basis, admission, attempt objectives and metrics; never optimize/CPU."""
    root = Path(directory).resolve()
    if not inspect_native_recovery(root)["status"].startswith("completed"):
        raise ValueError("completed recovery required")
    p, inp, admission = (_read(root / f) for f in (MANIFEST, INPUTS, ADMISSION))
    native._check_sources(p["source_bindings"])
    config = NativeRecoveryConfig.model_validate(
        yaml.safe_load(Path(p["config_path"]).read_bytes())
    )
    data = _load(Path(p["config_path"]), config)
    if (
        config.model_dump(mode="json") != p["config"]
        or inp["config"] != p["config"]
        or data.sources != p["source_bindings"]
        or inp["source_bindings"] != p["source_bindings"]
        or p["input_manifest_sha256"] != file_sha256(root / INPUTS)
        or p["admission_manifest_sha256"] != file_sha256(root / ADMISSION)
        or admission["input_manifest_sha256"] != p["input_manifest_sha256"]
        or admission["optimizer_started_at_freeze"]
        or admission["backend_profiles"] != p["backend_profiles"]
        or p["output_hashes"] != _inventory(root)
        or p["initialization_policy"] != "declared_bound_fractions_no_truth_or_ridge_initialization"
    ):
        raise ValueError("recovery input/admission freeze contract mismatch")
    lo, hi = np.asarray(config.lower_parameters_SI), np.asarray(config.upper_parameters_SI)
    starts = numerical.starts_from_bounds(lo, hi, config.initial_bound_fractions)
    if (
        starts.tolist() != inp["initial_parameters_SI"]
        or np.flatnonzero(data.arrays["recovery_requested"]).tolist()
        != inp["requested_global_indices"]
    ):
        raise ValueError("declared initialization/request inventory mismatch")
    backends: dict[str, NativeForward | None] = {}
    backend: NativeForward | None = None
    for name, profile in data.profiles.items():
        table._equal_arrays(root / f"native/{name}.npz", _snapshot(profile))
        record = p["backend_profiles"][name]
        if record["status"] == "backend_build_failed":
            if not record["error"]:
                raise ValueError("failed backend requires error")
            backends[name] = None
            continue
        if (
            record["corner_path"] != f"backend/{name}.npz"
            or file_sha256(root / record["corner_path"]) != record["corner_sha256"]
        ):
            raise ValueError("native continuum basis binding mismatch")
        with np.load(root / record["corner_path"], allow_pickle=False) as saved:
            corners = saved["corner_unit_rate_counts_s"]
        backend = _build_backend(
            data.models[name], data.physical_bindings, lo, hi, corners_counts_s=corners
        )
        if backend.new_cpu_corner_evaluation_count != 0:
            raise ValueError("replay must not propagate CPU corners")
        audit = _audit(data, name, backend)
        if audit != record["audit_records"] or (record["status"] == "admitted") != (
            bool(audit) and all(r["status"] == "within_tolerance" for r in audit)
        ):
            raise ValueError("saved CPU admission replay mismatch")
        backends[name] = backend if record["status"] == "admitted" else None
    estimates = np.full((len(config.fit_arms), len(data.rows), 6), np.nan)
    pred_arrays = {
        name: np.full(
            (len(config.fit_arms), q["spectra_counts"].shape[0], q["spectra_counts"].shape[1]),
            np.nan,
        )
        for name, q in data.profiles.items()
    }
    positions = {
        int(gi): (name, j)
        for name, q in data.profiles.items()
        for j, gi in enumerate(q["global_sample_index"])
    }
    if len(p["sample_records"]) != len(config.fit_arms) * len(data.rows):
        raise ValueError("full recovery slot inventory mismatch")
    for ai, arm in enumerate(config.fit_arms):
        for i, source in enumerate(data.rows):
            r = p["sample_records"][ai * len(data.rows) + i]
            name, j = positions[i]
            q = data.profiles[name]
            requested = bool(data.arrays["recovery_requested"][i])
            backend = backends[name]
            if (
                r["arm"] != arm
                or r["global_sample_index"] != i
                or r["profile_id"] != name
                or r["upstream_status"] != source["status"]
                or r["recovery_requested"] != requested
            ):
                raise ValueError("recovery row/source identity mismatch")
            attempts = [
                a
                for a in p["optimizer_attempts"]
                if a["arm"] == arm and a["global_sample_index"] == i
            ]
            if not requested or backend is None:
                if attempts or r["estimated_physical"] is not None:
                    raise ValueError("unrequested/unadmitted optimization")
                continue
            mask = q["geometry_mask"] & q["feature_mask"][j]
            dimension = 6 if arm == "joint_shapes" else 4
            if attempts:
                if len(attempts) != len(starts):
                    raise ValueError("optimizer attempt inventory mismatch")
                for k, attempt in enumerate(attempts):
                    if (
                        attempt["attempt_index"] != k
                        or attempt["initial_encoded_parameters"]
                        != encode_joint_parameters(starts[k])[:dimension].tolist()
                    ):
                        raise ValueError("optimizer declared start replay mismatch")
                    if attempt["encoded_parameters"] is not None:
                        encoded = np.asarray(attempt["encoded_parameters"])
                        physical = decode_joint_parameters(
                            encoded if dimension == 6 else np.r_[encoded, config.fixed_shapes]
                        )
                        prediction = backend.predict_counts_SI(physical, float(q["exposure_s"][j]))
                        residual = (prediction[mask] - q["spectra_counts"][j, mask]) / q[
                            "sigma_counts"
                        ][j, mask]
                        chi = float(residual @ residual)
                        if not np.isclose(chi, attempt["data_chi_square"], rtol=1e-10, atol=1e-8):
                            raise ValueError("saved attempt objective replay mismatch")
                successes = [a for a in attempts if a["status"] == "success"]
                if successes:
                    best = min(successes, key=lambda a: a["data_chi_square"])
                    encoded = np.asarray(best["encoded_parameters"])
                    value = decode_joint_parameters(
                        encoded if dimension == 6 else np.r_[encoded, config.fixed_shapes]
                    )
                    if (
                        r["best_attempt_index"] != best["attempt_index"]
                        or r["successful_attempts"] != len(successes)
                        or not np.array_equal(value, np.asarray(r["estimated_physical"]))
                    ):
                        raise ValueError("saved best-attempt estimate replay mismatch")
                    bound_atol_SI = 1e-12 * np.maximum(np.abs(lo), np.abs(hi))
                    if np.any(value < lo - bound_atol_SI) or np.any(value > hi + bound_atol_SI):
                        raise ValueError("recovery parameter bounds mismatch")
                    boundary = bool(any(best["active_bounds"]))
                    scales = np.r_[np.ones(4), hi[4:] - lo[4:]][:dimension]
                    separation = max(
                        [
                            float(
                                np.max(
                                    np.abs(
                                        np.asarray(a["encoded_parameters"])
                                        - np.asarray(b["encoded_parameters"])
                                    )
                                    / scales
                                )
                            )
                            for a in successes
                            for b in successes
                        ]
                    )
                    inconsistent = separation > config.relative_solution_tolerance
                    status = (
                        "boundary_limited"
                        if boundary
                        else "inconsistent_solutions"
                        if inconsistent
                        else "converged"
                    )
                    if (
                        r["status"] != status
                        or r["best_on_boundary"] != boundary
                        or r["inconsistent_solutions"] != inconsistent
                        or r["maximum_scaled_solution_separation"] != separation
                    ):
                        raise ValueError("boundary/start-disagreement status replay mismatch")
                    estimates[ai, i] = value
                    pred_arrays[name][ai, j] = backend.predict_counts_SI(
                        value, float(q["exposure_s"][j])
                    )
                elif r["estimated_physical"] is not None:
                    raise ValueError("failed attempts cannot have an estimate")
    arrays = dict(
        estimated_parameters_SI=estimates,
        arm_id=np.asarray(config.fit_arms),
        recovery_requested=data.arrays["recovery_requested"],
        targets_SI=data.arrays["targets_SI"],
    )
    table._equal_arrays(root / "estimates.npz", arrays)
    for name, pred in pred_arrays.items():
        table._equal_arrays(root / f"native/fitted.{name}.npz", dict(predicted_counts=pred))
    if p["comparison_metrics"] != _metrics(data, arrays) or (
        root / "recovery-index.csv"
    ).read_bytes() != _csv(p["sample_records"]):
        raise ValueError("recovery metrics/index replay mismatch")
    for lang in ("zh", "en"):
        if (root / f"native-recovery.{lang}.md").read_text("utf-8") != _report(p, lang):
            raise ValueError("bilingual recovery summary mismatch")
