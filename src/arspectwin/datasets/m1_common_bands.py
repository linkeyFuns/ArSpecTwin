"""Source-bound common-band features from saved shared-instrument plans; no forward calls."""

from __future__ import annotations

import csv
import io
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_instrument as native
from arspectwin.learn import common_bands as numerical
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "common-bands.manifest.json"
STATE = "common-bands.state.json"
ARRAYS = "common-bands.npz"
METHOD = "saved_native_integrated_counts_to_common_bands_with_conditional_covariance"


class CommonBandExportConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    export_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    source_plan_directory: Path
    wavelength_medium: Literal["air", "vacuum"]
    band_edges_m: tuple[float, ...] = Field(min_length=2, max_length=65)
    projection_mode: numerical.ProjectionMode = "fractional_overlap"
    write_whole_pixel_ablation: bool = True
    pixel_covariance_policy: Literal["independent_native_pixels_conditional_on_stored_sigma"]

    @model_validator(mode="after")
    def geometry_contract(self) -> CommonBandExportConfig:
        edges = np.asarray(self.band_edges_m)
        if not np.isfinite(edges).all() or np.any(edges <= 0) or np.any(np.diff(edges) <= 0):
            raise ValueError("positive increasing SI band edges required")
        if self.projection_mode == "whole_pixels" and self.write_whole_pixel_ablation:
            raise ValueError("whole-pixel primary mode requires its duplicate ablation disabled")
        return self


@dataclass(frozen=True)
class CommonBandDataset:
    payload: dict[str, Any]
    arrays: dict[str, Any]
    geometries: dict[str, dict[str, Any]]

    def view(self, *, eligible_only: bool = False) -> dict[str, Any]:
        """Copies, never zero-imputed; default retains all original slots."""
        indices = (
            np.flatnonzero(self.arrays["eligible_for_model"])
            if eligible_only
            else np.arange(self.payload["sample_count"])
        )
        return {
            key: self.arrays[key][indices].copy()
            for key in (
                "sample_indices",
                "rate_counts_s",
                "sigma_counts_s",
                "covariance_counts2_s2",
                "valid_mask",
                "feature_status",
                "targets_SI",
                "exposure_s",
                "profile_id",
                "source_physical_groups",
                "frozen_split",
                "eligible_for_model",
            )
        }


def _config(path: Path) -> CommonBandExportConfig:
    config = CommonBandExportConfig.model_validate(yaml.safe_load(path.read_bytes()))
    return config.model_copy(
        update=dict(source_plan_directory=(path.parent / config.source_plan_directory).resolve())
    )


def _destination(config: CommonBandExportConfig, root: Path) -> None:
    source = config.source_plan_directory
    if root == source or root.is_relative_to(source) or source.is_relative_to(root):
        raise ValueError("common-band destination overlaps frozen source plan")


def _geometry_arrays(geometry: numerical.BandGeometry, prefix: str = "") -> dict[str, Any]:
    return {
        prefix + name: getattr(geometry, name).copy()
        for name in (
            "pixel_edges_m",
            "band_edges_m",
            "weights",
            "contributing_width_m",
            "covered_width_m",
            "domain_coverage_fraction",
            "effective_bounds_m",
            "native_bounds_m",
        )
    }


def build_common_band_dataset(config_path: str | Path) -> CommonBandDataset:
    """Validate saved inputs once and project; no model, optimizer or detector sampler."""
    path = Path(config_path).resolve()
    config = _config(path)
    root = config.source_plan_directory
    state = shared.validate_shared_design(root)
    if state["status"] not in {"completed", "completed_with_failures"}:
        raise ValueError("terminal shared plan with a saved native dataset required")
    plan = _read(root / shared.MANIFEST)
    source = _read(root / "dataset" / native.MANIFEST)
    partitions = _read(root / shared.PARTITIONS)
    split_map = {r["sample_index"]: r["split"] for r in partitions["rows"]}
    native.check_group_partitions(source["sample_records"], split_map)
    binding_paths = [Path(r["path"]) for r in plan["source_bindings"]]
    binding_paths += [Path(r["path"]) for r in source["source_bindings"]]
    binding_paths += [root / r["path"] for r in state["artifacts"]]
    binding_paths += [
        root / shared.STATE,
        path,
        Path(__file__).resolve(),
        Path(numerical.__file__).resolve(),
    ]
    bindings = [
        dict(path=str(p.resolve()), sha256=file_sha256(p)) for p in sorted(set(binding_paths))
    ]
    n, b = source["sample_count"], len(config.band_edges_m) - 1
    arrays: dict[str, Any] = dict(
        band_edges_m=np.asarray(config.band_edges_m),
        sample_indices=np.arange(n, dtype=np.int64),
        rate_counts_s=np.full((n, b), np.nan),
        sigma_counts_s=np.full((n, b), np.nan),
        covariance_counts2_s2=np.full((n, b, b), np.nan),
        valid_mask=np.zeros((n, b), bool),
        feature_status=np.full((n, b), "upstream_failed", dtype="U32"),
        partial_rate_counts_s=np.full((n, b), np.nan),
        usable_width_m=np.zeros((n, b)),
        partial_covariance_counts2_s2=np.full((n, b, b), np.nan),
        cpu_expected_rate_counts_s=np.full((n, b), np.nan),
        targets_SI=np.full((n, 6), np.nan),
        exposure_s=np.full(n, np.nan),
        profile_id=np.full(n, "", dtype="U40"),
        source_physical_groups=np.full(n, "", dtype="U71"),
        frozen_split=np.full(n, "", dtype="U10"),
        eligible_for_model=np.zeros(n, bool),
    )
    if config.write_whole_pixel_ablation:
        arrays.update(
            whole_pixel_rate_counts_s=np.full((n, b), np.nan),
            whole_pixel_cpu_expected_rate_counts_s=np.full((n, b), np.nan),
            whole_pixel_sigma_counts_s=np.full((n, b), np.nan),
            whole_pixel_covariance_counts2_s2=np.full((n, b, b), np.nan),
            whole_pixel_valid_mask=np.zeros((n, b), bool),
        )
    geometries: dict[str, dict[str, Any]] = {}
    profiles: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = [{} for _ in range(n)]
    occupied: set[int] = set()
    for domain in source["domains"]:
        profile_id = domain["profile_id"]
        if domain["instrument"]["wavelength_medium"] != config.wavelength_medium:
            raise ValueError("common-band wavelength medium differs from native instrument")
        with np.load(root / "dataset" / domain["array_file"], allow_pickle=False) as stored:
            a = {k: stored[k] for k in stored.files}
        indices = a["sample_indices"]
        if occupied.intersection(indices.tolist()):
            raise ValueError("duplicate native sample indices")
        occupied.update(indices.tolist())
        geometry = numerical.make_band_geometry(
            a["pixel_edges_m"], np.asarray(config.band_edges_m), mode=config.projection_mode
        )
        features = numerical.extract_common_bands(
            geometry, a["spectra_counts"], a["sigma_counts"], a["feature_mask"], a["exposure_s"]
        )
        ideal = numerical.extract_common_bands(
            geometry,
            a["cpu_expected_counts"],
            a["sigma_counts"],
            a["feature_mask"],
            a["exposure_s"],
        )
        for feature_key, name in (
            ("rate_counts_s", "rate_counts_s"),
            ("sigma_counts_s", "sigma_counts_s"),
            ("covariance_counts2_s2", "covariance_counts2_s2"),
            ("valid_mask", "valid"),
            ("feature_status", "status"),
            ("usable_width_m", "usable_width_m"),
            ("partial_rate_counts_s", "partial_rate_counts_s"),
            ("partial_covariance_counts2_s2", "partial_covariance_counts2_s2"),
        ):
            arrays[feature_key][indices] = getattr(features, name)
        arrays["cpu_expected_rate_counts_s"][indices] = ideal.rate_counts_s
        for key in ("targets_SI", "exposure_s", "source_physical_groups"):
            arrays[key][indices] = a[key]
        arrays["profile_id"][indices] = profile_id
        geometry_data = _geometry_arrays(geometry)
        if config.write_whole_pixel_ablation:
            whole = numerical.make_band_geometry(
                a["pixel_edges_m"], np.asarray(config.band_edges_m), mode="whole_pixels"
            )
            alternate = numerical.extract_common_bands(
                whole, a["spectra_counts"], a["sigma_counts"], a["feature_mask"], a["exposure_s"]
            )
            alternate_ideal = numerical.extract_common_bands(
                whole,
                a["cpu_expected_counts"],
                a["sigma_counts"],
                a["feature_mask"],
                a["exposure_s"],
            )
            for destination, name in (
                ("whole_pixel_rate_counts_s", "rate_counts_s"),
                ("whole_pixel_sigma_counts_s", "sigma_counts_s"),
                ("whole_pixel_covariance_counts2_s2", "covariance_counts2_s2"),
                ("whole_pixel_valid_mask", "valid"),
            ):
                arrays[destination][indices] = getattr(alternate, name)
            arrays["whole_pixel_cpu_expected_rate_counts_s"][indices] = (
                alternate_ideal.rate_counts_s
            )
            geometry_data.update(_geometry_arrays(whole, "whole_pixel_"))
        geometries[profile_id] = geometry_data
        profiles.append(
            dict(
                profile_id=profile_id,
                geometry_file="geometry/" + profile_id + ".npz",
                native_array_path=str(root / "dataset" / domain["array_file"]),
                native_array_sha256=file_sha256(root / "dataset" / domain["array_file"]),
                instrument=domain["instrument"],
                native_pixel_count=len(a["pixel_centers_m"]),
            )
        )
        for local, global_index in enumerate(indices.tolist()):
            upstream = source["sample_records"][global_index]
            if upstream["sample_index"] != global_index or upstream["profile_id"] != profile_id:
                raise ValueError("native row/index identity mismatch")
            failed = upstream["status"] not in {"sampled", "saturation_limited"}
            if failed:
                arrays["feature_status"][global_index] = "upstream_failed"
            complete = bool(features.valid[local].all()) and not failed
            eligible = complete and upstream["eligible_for_model"]
            arrays["eligible_for_model"][global_index] = eligible
            arrays["frozen_split"][global_index] = split_map[global_index]
            reason = (
                upstream["eligibility_reason"]
                if not upstream["eligible_for_model"]
                else "eligible"
                if eligible
                else "incomplete_common_bands"
            )
            rows[global_index] = dict(
                upstream,
                native_split=upstream["split"],
                frozen_split=split_map[global_index],
                native_eligible_for_model=upstream["eligible_for_model"],
                eligible_for_model=eligible,
                eligibility_reason=reason,
                valid_feature_count=int(features.valid[local].sum()),
                feature_row_status="upstream_failed"
                if failed
                else "ready"
                if complete
                else "incomplete_features",
            )
    if occupied != set(range(n)) or any(not row for row in rows):
        raise ValueError("common features must preserve the exact native slot inventory")
    native._check_sources(bindings)
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        source_binding="verified_file_bound",
        config_path=str(path),
        config=config.model_dump(mode="json"),
        export_id=config.export_id,
        source_plan_id=plan["plan_id"],
        source_dataset_manifest_sha256=file_sha256(root / "dataset" / native.MANIFEST),
        source_bindings=bindings,
        projection_mode=config.projection_mode,
        wavelength_medium=config.wavelength_medium,
        band_edges_m=list(config.band_edges_m),
        feature_names=[f"band_{i:03d}_integrated_rate_counts_s" for i in range(b)],
        feature_units=["counts/s"] * b,
        covariance_unit="counts^2/s^2",
        profiles=profiles,
        sample_records=rows,
        sample_count=n,
        feature_count=b,
        eligible_row_count=int(arrays["eligible_for_model"].sum()),
        physical_group_count=source["physical_group_count"],
        target_names=source["target_names"],
        target_units=source["target_units"],
        constant_target_names=source["constant_target_names"],
        row_status_counts=dict(sorted(Counter(r["feature_row_status"] for r in rows).items())),
        pixel_covariance_policy=config.pixel_covariance_policy,
        edge_assumption=(
            "uniform integrated-count density inside native pixels; "
            "whole-pixel ablation omits crossing pixels"
        ),
        scope=(
            "exposure-normalized detector counts including dark/background/response/ILSF; "
            "no radiance recovery or resolution homogenization"
        ),
        response_tilt_policy=(
            "same configured fraction is defined at each instrument's own response-curve endpoints"
        ),
        invalid_policy=(
            "complete contributing-pixel support required; "
            "NaN invalid values and covariance rows/columns; "
            "partial sums are diagnostics only"
        ),
        covariance_scope=(
            "conditional on stored sigma and independent native pixels; "
            "includes shared-pixel covariance, "
            "excludes calibration/systematic/subpixel-model uncertainty"
        ),
        evaluation_ready=False,
        model_training_performed=False,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
    )
    return CommonBandDataset(payload, arrays, geometries)


def _inventory(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("common-band artifact escape")
        if path.is_file() and path.name not in {STATE, MANIFEST, "common-bands.pending.json"}:
            hashes[path.relative_to(root).as_posix()] = file_sha256(path)
    return hashes


def _write_state(root: Path, state: dict[str, Any]) -> None:
    state["content_sha256"] = native._digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    )
    temporary = root / "common-bands.pending.json"
    with temporary.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(temporary, root / STATE)


def _csv(payload: dict[str, Any]) -> bytes:
    stream = io.StringIO(newline="")
    fields = [
        "sample_index",
        "profile_id",
        "case_id",
        "noise_mode",
        "source_physical_group",
        "native_split",
        "frozen_split",
        "feature_row_status",
        "valid_feature_count",
        "eligible_for_model",
        "eligibility_reason",
        "exposure_s",
        "status",
    ]
    writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(payload["sample_records"])
    return stream.getvalue().encode("utf-8")


def _markdown(payload: dict[str, Any], lang: str) -> str:
    intro = (
        "# M1 跨仪器共同波段特征\n\n"
        "保存全部原观测槽位与预冻结物理分组。特征是波段积分计数率，不是谱辐亮度、"
        "本征线宽或分辨率统一后的光谱。边界拆分假定像素内计数密度恒定；"
        "完整像素消融保存实际支持区间。缺失特征为 NaN，不填零进入建模。"
        "协方差基于保存 sigma 与原像素条件独立假设，不包含标定、系统或像素内近似误差。\n\n"
        if lang == "zh"
        else "# M1 cross-instrument common-band features\n\n"
        "All native slots and frozen physical-group partitions retained. Features are integrated "
        "detector count rates, not radiance, intrinsic width or resolution-homogenized spectra. "
        "Fractional edges assume uniform count density inside a native pixel; whole-pixel "
        "ablation retains actual support. Invalid features remain NaN, never zero-imputed. "
        "Covariance is conditional on stored sigma and independent native pixels; calibration, "
        "systematic and subpixel-approximation uncertainty are excluded.\n\n"
    )
    return (
        intro + f"Export: `{payload['export_id']}`\n\n"
        f"{payload['sample_count']} slots · {payload['feature_count']} bands · "
        f"{payload['eligible_row_count']} eligible rows · "
        f"{payload['physical_group_count']} groups\n\n"
        f"Projection: `{payload['projection_mode']}`; evaluation_ready=false; no training.\n\n"
        "[Index](sample-index.csv) · [Manifest](common-bands.manifest.json) · "
        "[Arrays](common-bands.npz)\n"
    )


def write_common_band_dataset(built: CommonBandDataset, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite common-band export")
    _destination(CommonBandExportConfig.model_validate(built.payload["config"]), root)
    if built.payload["source_binding"] != "verified_file_bound":
        raise ValueError("verified file-bound common features required")
    native._check_sources(built.payload["source_bindings"])
    if any(
        Path(r["path"]).resolve().is_relative_to(root) for r in built.payload["source_bindings"]
    ):
        raise ValueError("common-band output overlaps source files")
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        status="writing",
        directory=str(root),
        created_utc=_now(),
        error=None,
        duration_s=None,
        manifest_sha256=None,
        artifacts={},
    )
    _write_state(root, state)
    started = perf_counter()
    try:
        (root / "geometry").mkdir()
        np.savez_compressed(root / ARRAYS, **built.arrays)
        for profile in built.payload["profiles"]:
            np.savez_compressed(
                root / profile["geometry_file"], **built.geometries[profile["profile_id"]]
            )
        (root / "sample-index.csv").write_bytes(_csv(built.payload))
        for lang in ("zh", "en"):
            (root / f"common-bands.{lang}.md").write_text(
                _markdown(built.payload, lang), encoding="utf-8"
            )
        native._check_sources(built.payload["source_bindings"])
        payload = dict(built.payload, output_hashes=_inventory(root))
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        state.update(status="completed", manifest_sha256=file_sha256(root / MANIFEST))
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        state.update(duration_s=perf_counter() - started, artifacts=_inventory(root))
        _write_state(root, state)
    return root


def export_common_bands(config_path: str | Path, directory: str | Path) -> Path:
    root, path = Path(directory).resolve(), Path(config_path).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite common-band export")
    _destination(_config(path), root)
    return write_common_band_dataset(build_common_band_dataset(path), root)


def inspect_common_bands(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    if (
        state["schema_version"] != "1.0.0"
        or state["method"] != METHOD
        or state["directory"] != str(root)
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
        or state["status"] not in {"writing", "completed", "failed"}
    ):
        raise ValueError("common-band state identity/checksum mismatch")
    if state["status"] != "writing":
        if (
            state["artifacts"] != _inventory(root)
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
        ):
            raise ValueError("common-band artifact/duration mismatch")
        if state["status"] == "completed" and (
            state["error"] is not None or file_sha256(root / MANIFEST) != state["manifest_sha256"]
        ):
            raise ValueError("common-band manifest hash mismatch")
        if state["status"] == "failed" and not state["error"]:
            raise ValueError("common-band failure must preserve error")
    return state


def _equal_arrays(path: Path, expected: dict[str, Any]) -> None:
    with np.load(path, allow_pickle=False) as stored:
        if set(stored.files) != set(expected):
            raise ValueError("common-band array inventory replay mismatch")
        for key, value in expected.items():
            equal = (
                np.array_equal(stored[key], value, equal_nan=True)
                if value.dtype.kind in "fc"
                else np.array_equal(stored[key], value)
            )
            if stored[key].dtype != value.dtype or stored[key].shape != value.shape or not equal:
                raise ValueError("common-band array replay mismatch: " + key)


def validate_common_bands(directory: str | Path) -> None:
    """Replay only saved projections/design algebra, never CPU spectra, noise or training."""
    root = Path(directory).resolve()
    if inspect_common_bands(root)["status"] != "completed":
        raise ValueError("completed common-band export required")
    payload = _read(root / MANIFEST)
    native._check_sources(payload["source_bindings"])
    expected = build_common_band_dataset(payload["config_path"])
    if {k: v for k, v in payload.items() if k != "output_hashes"} != expected.payload or payload[
        "output_hashes"
    ] != _inventory(root):
        raise ValueError("common-band source/metadata replay mismatch")
    required = {ARRAYS, "sample-index.csv", "common-bands.zh.md", "common-bands.en.md"}
    required.update(p["geometry_file"] for p in payload["profiles"])
    if set(payload["output_hashes"]) != required:
        raise ValueError("common-band output inventory mismatch")
    _equal_arrays(root / ARRAYS, expected.arrays)
    for profile in payload["profiles"]:
        _equal_arrays(root / profile["geometry_file"], expected.geometries[profile["profile_id"]])
    if (root / "sample-index.csv").read_bytes() != _csv(payload):
        raise ValueError("common-band CSV replay mismatch")
    for lang in ("zh", "en"):
        if (root / f"common-bands.{lang}.md").read_text("utf-8") != _markdown(payload, lang):
            raise ValueError("common-band Markdown replay mismatch")


def load_common_band_dataset(directory: str | Path) -> CommonBandDataset:
    root = Path(directory).resolve()
    validate_common_bands(root)
    payload = _read(root / MANIFEST)
    with np.load(root / ARRAYS, allow_pickle=False) as stored:
        arrays = {k: stored[k].copy() for k in stored.files}
    geometries = {}
    for profile in payload["profiles"]:
        with np.load(root / profile["geometry_file"], allow_pickle=False) as stored:
            geometries[profile["profile_id"]] = {k: stored[k].copy() for k in stored.files}
    return CommonBandDataset(payload, arrays, geometries)
