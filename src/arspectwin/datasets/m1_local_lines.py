"""Frozen native local-feature export, joined to existing common-band row identities."""

from __future__ import annotations

import csv
import io
import os
import platform
from collections import Counter
from dataclasses import dataclass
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
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.learn import m1_common_ridge as assembly
from arspectwin.learn import native_local_lines as numerical
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "local-lines.manifest.json"
STATE = "local-lines.state.json"
ARRAYS = "local-lines.npz"
METHOD = "bound_native_local_linear_contrasts_with_common_local_conditional_covariance"


class LocalLineExportConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    export_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    source_common_band_directories: tuple[Path, ...] = Field(min_length=1, max_length=16)
    wavelength_medium: Literal["air", "vacuum"]
    projection_mode: numerical.LocalMode = "native_centers"
    write_fractional_ablation: bool = True
    fwhm_half_width_factor: float = Field(default=2.0, gt=0)
    pixel_half_width_factor: float = Field(default=2.0, gt=0)
    core_fraction: float = Field(default=0.25, gt=0, lt=1)
    side_inner_factor: float = Field(default=2.0, gt=1)
    side_outer_factor: float = Field(default=3.0, gt=1)
    pixel_covariance_policy: Literal["independent_native_pixels_conditional_on_stored_sigma"]
    figure_line_index: int = Field(default=3, ge=0)

    @model_validator(mode="after")
    def policies(self) -> LocalLineExportConfig:
        if (
            len(set(self.source_common_band_directories))
            != len(self.source_common_band_directories)
            or self.side_outer_factor <= self.side_inner_factor
            or self.projection_mode == "fractional_uniform"
            and self.write_fractional_ablation
        ):
            raise ValueError("unique sources, ordered sidebands and nonduplicate ablation required")
        return self


@dataclass(frozen=True)
class LocalLineDataset:
    payload: dict[str, Any]
    arrays: dict[str, Any]
    geometries: dict[str, dict[str, Any]]
    previews: dict[str, dict[str, Any]]

    def view(self, *, eligible_only: bool = False) -> dict[str, Any]:
        indices = (
            np.flatnonzero(self.arrays["eligible_for_model"])
            if eligible_only
            else np.arange(self.payload["sample_count"])
        )
        return {
            k: self.arrays[k][indices].copy()
            for k in (
                "local_rate_counts_s",
                "local_covariance_counts2_s2",
                "local_valid_mask",
                "local_feature_status",
                "common_band_rate_counts_s",
                "common_local_covariance_counts2_s2",
                "targets_SI",
                "exposure_s",
                "source_physical_groups",
                "frozen_split",
                "profile_id",
                "eligible_for_model",
            )
        }


def _config(path: Path) -> LocalLineExportConfig:
    c = LocalLineExportConfig.model_validate(yaml.safe_load(path.read_bytes()))
    roots = tuple((path.parent / r).resolve() for r in c.source_common_band_directories)
    if len(set(roots)) != len(roots):
        raise ValueError("source aliases resolve to duplicate datasets")
    return c.model_copy(update=dict(source_common_band_directories=roots))


def _line_catalog(plan: dict[str, Any], medium: str) -> dict[str, Any]:
    records = {}
    for role in ("atomic_snapshot", "line_selection"):
        found = [r for r in plan["source_bindings"] if r.get("role") == role]
        if len(found) != 1:
            raise ValueError("unique bound atomic/selection input required")
        records[role] = found[0]
    native._check_sources(list(records.values()))
    atomic = load_atomic_snapshot(records["atomic_snapshot"]["path"])
    selection = load_line_selection(records["line_selection"]["path"])
    lines = match_line_selection(atomic.snapshot, selection)
    if any(t.wavelength_medium != medium for t in lines):
        raise ValueError("catalog/native wavelength medium mismatch; no implicit conversion")
    return dict(
        catalog_type="bound_selected_transitions_not_new_line_screen",
        line_ids=[t.transition_id for t in lines],
        line_centers_m=[t.wavelength_nm * 1e-9 for t in lines],
        wavelength_medium=medium,
        selection_id=selection.selection_id,
        selection_review_status=selection.review_status,
        atomic_snapshot_id=atomic.snapshot.snapshot_id,
        atomic_sources=[s.model_dump(mode="json") for s in atomic.snapshot.sources],
        source_records=records,
    )


def _geometry(
    a: dict[str, Any],
    instrument: dict[str, Any],
    lines: np.ndarray,
    config: LocalLineExportConfig,
    mode: numerical.LocalMode,
) -> numerical.LocalGeometry:
    nominal = np.asarray(instrument["ilsf_fwhm_m"], float)
    grid = np.asarray(instrument["ilsf_wavelength_m"], float)
    if grid.ndim != 1 or grid.shape != nominal.shape or len(grid) < 2 or (np.diff(grid) <= 0).any():
        raise ValueError("ordered nominal ILSF metadata required")
    if (lines < grid[0]).any() or (lines > grid[-1]).any():
        raise ValueError("line outside nominal ILSF interpolation domain")
    return numerical.make_local_geometry(
        a["pixel_edges_m"],
        lines,
        np.interp(lines, grid, nominal),
        mode=mode,
        **{
            k: getattr(config, k)
            for k in (
                "fwhm_half_width_factor",
                "pixel_half_width_factor",
                "core_fraction",
                "side_inner_factor",
                "side_outer_factor",
            )
        },
    )


def _geometry_arrays(g: numerical.LocalGeometry, prefix: str = "") -> dict[str, Any]:
    return {prefix + k: np.asarray(getattr(g, k)) for k in g.__dataclass_fields__}


def build_local_line_dataset(config_path: str | Path) -> LocalLineDataset:
    """Consume saved native arrays; no CPU forward call, noise sampling or training."""
    path = Path(config_path).resolve()
    config = _config(path)
    datasets = [common.load_common_band_dataset(r) for r in config.source_common_band_directories]
    plans = [
        _read(Path(d.payload["config"]["source_plan_directory"]) / shared.MANIFEST)
        for d in datasets
    ]
    catalogs = [_line_catalog(p, config.wavelength_medium) for p in plans]
    if any(c != catalogs[0] for c in catalogs):
        raise ValueError("cross-source local-line catalog mismatch")
    if any(d.payload["wavelength_medium"] != config.wavelength_medium for d in datasets):
        raise ValueError("common/native/local wavelength medium mismatch")
    data = assembly.assemble_inputs(datasets, [p["source_context_id"] for p in plans])
    catalog = catalogs[0]
    lines = np.asarray(catalog["line_centers_m"], float)
    if config.figure_line_index >= len(lines):
        raise ValueError("fixed figure line index outside bound catalog")
    n, b, q = data.payload["sample_count"], data.arrays["rate_counts_s"].shape[1], 5 * len(lines)
    renamed = dict(
        rate_counts_s="common_band_rate_counts_s",
        sigma_counts_s="common_band_sigma_counts_s",
        covariance_counts2_s2="common_band_covariance_counts2_s2",
        valid_mask="common_band_valid_mask",
        feature_status="common_band_feature_status",
    )
    arrays = {renamed.get(k, k): v.copy() for k, v in data.arrays.items()}
    arrays.update(
        local_rate_counts_s=np.full((n, q), np.nan),
        local_sigma_counts_s=np.full((n, q), np.nan),
        local_covariance_counts2_s2=np.full((n, q, q), np.nan),
        common_local_covariance_counts2_s2=np.full((n, b, q), np.nan),
        local_valid_mask=np.zeros((n, q), bool),
        local_feature_status=np.full((n, q), "upstream_failed", dtype="U32"),
        local_cpu_expected_rate_counts_s=np.full((n, q), np.nan),
        local_partial_rate_counts_s=np.full((n, q), np.nan),
        common_eligible_for_model=data.arrays["eligible_for_model"].copy(),
    )
    if config.write_fractional_ablation:
        for name in ("rate_counts_s", "sigma_counts_s", "covariance_counts2_s2"):
            shape = (n, q, q) if name == "covariance_counts2_s2" else (n, q)
            arrays["fractional_local_" + name] = np.full(shape, np.nan)
        arrays["fractional_local_valid_mask"] = np.zeros((n, q), bool)
        arrays["fractional_local_feature_status"] = np.full((n, q), "upstream_failed", dtype="U32")
        arrays["fractional_local_cpu_expected_rate_counts_s"] = np.full((n, q), np.nan)
    geometries: dict[str, dict[str, Any]] = {}
    previews: dict[str, dict[str, Any]] = {}
    profiles: dict[str, dict[str, Any]] = {}
    offset = 0
    for source_index, d in enumerate(datasets):
        for profile in d.payload["profiles"]:
            with np.load(profile["native_array_path"], allow_pickle=False) as stored:
                a = {k: stored[k] for k in stored.files}
            profile_id = profile["profile_id"]
            global_indices = offset + a["sample_indices"]
            g = _geometry(a, profile["instrument"], lines, config, config.projection_mode)
            values = numerical.extract_local_lines(
                g, a["spectra_counts"], a["sigma_counts"], a["feature_mask"], a["exposure_s"]
            )
            failed = np.array(
                [
                    d.payload["sample_records"][int(i)]["status"]
                    not in {"sampled", "saturation_limited"}
                    for i in a["sample_indices"]
                ]
            )
            local_valid = values.valid & ~failed[:, None]
            for key, value in (
                ("local_rate_counts_s", values.rate_counts_s),
                ("local_sigma_counts_s", values.sigma_counts_s),
                ("local_partial_rate_counts_s", values.partial_rate_counts_s),
            ):
                arrays[key][global_indices] = np.where(failed[:, None], np.nan, value)
            arrays["local_covariance_counts2_s2"][global_indices] = np.where(
                failed[:, None, None], np.nan, values.covariance_counts2_s2
            )
            arrays["local_valid_mask"][global_indices] = local_valid
            arrays["local_feature_status"][global_indices] = values.status
            arrays["local_feature_status"][global_indices[failed]] = "upstream_failed"
            expected = a["cpu_expected_counts"] @ g.operator.T / a["exposure_s"][:, None]
            arrays["local_cpu_expected_rate_counts_s"][global_indices] = np.where(
                local_valid, expected, np.nan
            )
            w = d.geometries[profile_id]["weights"]
            variance = np.where(a["feature_mask"], a["sigma_counts"], 0.0) ** 2
            for i, gi in enumerate(global_indices):
                cross = (w * variance[i][None, :]) @ g.operator.T / a["exposure_s"][i] ** 2
                arrays["common_local_covariance_counts2_s2"][gi] = np.where(
                    arrays["common_band_valid_mask"][gi, :, None] & local_valid[i, None, :],
                    cross,
                    np.nan,
                )
            geometry_data = _geometry_arrays(g)
            if config.write_fractional_ablation:
                alternate = _geometry(a, profile["instrument"], lines, config, "fractional_uniform")
                v = numerical.extract_local_lines(
                    alternate,
                    a["spectra_counts"],
                    a["sigma_counts"],
                    a["feature_mask"],
                    a["exposure_s"],
                )
                for name in ("rate_counts_s", "sigma_counts_s", "covariance_counts2_s2"):
                    value = getattr(v, name)
                    fmask = failed[:, None, None] if value.ndim == 3 else failed[:, None]
                    arrays["fractional_local_" + name][global_indices] = np.where(
                        fmask, np.nan, value
                    )
                arrays["fractional_local_valid_mask"][global_indices] = v.valid & ~failed[:, None]
                arrays["fractional_local_feature_status"][global_indices] = v.status
                arrays["fractional_local_feature_status"][global_indices[failed]] = (
                    "upstream_failed"
                )
                arrays["fractional_local_cpu_expected_rate_counts_s"][global_indices] = np.where(
                    v.valid & ~failed[:, None],
                    a["cpu_expected_counts"] @ alternate.operator.T / a["exposure_s"][:, None],
                    np.nan,
                )
                geometry_data.update(_geometry_arrays(alternate, "fractional_"))
            if profile_id in geometries:
                for key, value in geometry_data.items():
                    old = geometries[profile_id][key]
                    equal = (
                        np.array_equal(value, old, equal_nan=True)
                        if value.dtype.kind in "fc"
                        else np.array_equal(value, old)
                    )
                    if not equal:
                        raise ValueError("same profile has different local geometry across batches")
            else:
                geometries[profile_id] = geometry_data
                profiles[profile_id] = dict(
                    profile_id=profile_id,
                    instrument=profile["instrument"],
                    geometry_file=f"geometry/{profile_id}.npz",
                    half_width_m=g.half_width_m.tolist(),
                    region_pixel_counts=g.region_pixel_counts.tolist(),
                    neighbor_center_counts=g.neighbor_center_counts.tolist(),
                    geometry_invalid_count=int((~g.valid).sum()),
                )
            references = [
                i
                for i, si in enumerate(a["sample_indices"])
                if d.payload["sample_records"][int(si)]["case_id"] == "reference"
                and d.payload["sample_records"][int(si)]["noise_mode"] == "off"
            ]
            if source_index == 0 and references:
                ri = references[0]
                previews[profile_id] = dict(
                    pixel_edges_m=a["pixel_edges_m"].copy(),
                    expected_rate_counts_s=a["cpu_expected_counts"][ri] / a["exposure_s"][ri],
                    reference_sample_index=int(global_indices[ri]),
                    source_failed=bool(failed[ri]),
                )
        offset += d.payload["sample_count"]
    arrays["eligible_for_model"] &= arrays["local_valid_mask"].all(axis=1)
    rows = []
    for i, source_row in enumerate(data.rows):
        complete = bool(arrays["local_valid_mask"][i].all())
        rows.append(
            dict(
                source_row,
                local_feature_row_status=(
                    "upstream_failed"
                    if source_row["status"] not in {"sampled", "saturation_limited"}
                    else "ready"
                    if complete
                    else "incomplete_local_features"
                ),
                local_valid_feature_count=int(arrays["local_valid_mask"][i].sum()),
                common_eligible_for_model=bool(arrays["common_eligible_for_model"][i]),
                local_eligible_for_model=bool(arrays["eligible_for_model"][i]),
                local_eligibility_reason=(
                    "eligible"
                    if arrays["eligible_for_model"][i]
                    else "incomplete_local_features"
                    if not complete
                    else source_row.get(
                        "baseline_eligibility_reason", source_row["eligibility_reason"]
                    )
                ),
            )
        )
    source_bindings = [r for d in datasets for r in d.payload["source_bindings"]]
    source_paths = [
        path,
        Path(__file__).resolve(),
        Path(numerical.__file__).resolve(),
        Path(assembly.__file__).resolve(),
    ]
    source_paths += [
        p for r in config.source_common_band_directories for p in r.rglob("*") if p.is_file()
    ]
    source_bindings += [dict(path=str(p.resolve()), sha256=file_sha256(p)) for p in source_paths]
    bindings = list(
        {r["path"]: dict(path=r["path"], sha256=r["sha256"]) for r in source_bindings}.values()
    )
    native._check_sources(bindings)
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        export_id=config.export_id,
        config_path=str(path),
        config=config.model_dump(mode="json"),
        source_bindings=bindings,
        source_plan_directories=[d.payload["config"]["source_plan_directory"] for d in datasets],
        cohort=data.payload,
        catalog=catalog,
        sample_count=n,
        feature_count=q,
        feature_kinds=list(numerical.KINDS),
        region_names=list(numerical.REGIONS),
        feature_names=[
            f"{line}__{kind}" for line in catalog["line_ids"] for kind in numerical.KINDS
        ],
        feature_units=["counts/s"] * q,
        covariance_unit="counts^2/s^2",
        sample_records=rows,
        profiles=[profiles[k] for k in sorted(profiles)],
        physical_group_count=data.payload["physical_group_count"],
        eligible_row_count=int(arrays["eligible_for_model"].sum()),
        complete_row_count=int(arrays["local_valid_mask"].all(axis=1).sum()),
        row_status_counts=dict(
            sorted(Counter(r["local_feature_row_status"] for r in rows).items())
        ),
        eligible_split_counts={
            s: int(((arrays["frozen_split"] == s) & arrays["eligible_for_model"]).sum())
            for s in ("train", "validation", "test")
        },
        target_names=data.payload["target_names"],
        target_units=data.payload["target_units"],
        projection_mode=config.projection_mode,
        background_policy=(
            "two-sideband affine native-count-density interpolation; not true continuum"
        ),
        moment_policy=(
            "signed pixel-centre u/u^2 weights; u=(centre-line)/nominal_window_half_width"
        ),
        neighbor_policy=(
            "record other selected-line centres in actual support; no isolation claim or drop"
        ),
        invalid_policy=(
            "all dependent native pixels required; NaN values/covariance and explicit status"
        ),
        covariance_scope=(
            "stored-sigma independent-pixel conditional; "
            "full cross-feature and common-local blocks; "
            "no systematic/model-error inference"
        ),
        figures=dict(
            source="saved_arrays_only",
            line_index=config.figure_line_index,
            preview="first-source fixed reference/noise-off; all rows in feature heatmaps",
        ),
        evaluation_ready=False,
        model_training_performed=False,
        software=dict(python=platform.python_version(), numpy=np.__version__),
        numerical_reference_tolerance=dict(rtol=1e-12, atol_counts_s=1e-12),
        saved_array_replay_tolerance="exact_same_source_same_batch",
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
    )
    return LocalLineDataset(payload, arrays, geometries, previews)


def _guard(payload: dict[str, Any], root: Path) -> None:
    dirs = payload["config"]["source_common_band_directories"] + payload["source_plan_directories"]
    if any(root.is_relative_to(Path(d)) or Path(d).is_relative_to(root) for d in dirs) or any(
        Path(s["path"]).is_relative_to(root) for s in payload["source_bindings"]
    ):
        raise ValueError("local-feature output overlaps a frozen source")


def _inventory(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("local-feature artifact escape")
        if path.is_file() and path.name not in {MANIFEST, STATE, "local-lines.pending.json"}:
            hashes[path.relative_to(root).as_posix()] = file_sha256(path)
    return hashes


def _write_state(root: Path, state: dict[str, Any]) -> None:
    state["content_sha256"] = native._digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    )
    temporary = root / "local-lines.pending.json"
    with temporary.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(temporary, root / STATE)


def _csv(payload: dict[str, Any]) -> bytes:
    stream = io.StringIO(newline="")
    fields = [
        "global_sample_index",
        "source_dataset_index",
        "source_sample_index",
        "profile_id",
        "case_id",
        "noise_mode",
        "source_physical_group",
        "frozen_split",
        "status",
        "local_feature_row_status",
        "local_valid_feature_count",
        "common_eligible_for_model",
        "local_eligible_for_model",
        "local_eligibility_reason",
        "cross_source_duplicate_of_global_index",
    ]
    writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(payload["sample_records"])
    return stream.getvalue().encode("utf-8")


def _markdown(p: dict[str, Any], lang: str) -> str:
    title = "M1 原生局部谱线特征" if lang == "zh" else "M1 native local-line features"
    intro = (
        "五类有符号探测器特征，不是本征宽度、单线真强度或标定辐亮度。窗口只依赖来源绑定谱线、"
        "名义 ILSF 和像素网格，真值不参与特征计算。侧带是局部仿射背景模板，可受邻线／谱翼影响。"
        "完整条件协方差及共同波段交叉块保留；缺失仍为 NaN，不填补。"
        if lang == "zh"
        else "Five signed detector features, not intrinsic width, true single-line intensity "
        "or calibrated "
        "radiance. Windows depend on bound lines, nominal ILSF and native pixels, not targets. "
        "Sidebands define an affine local template that can contain neighboring lines/wings. "
        "Full conditional covariance and common-band cross blocks are retained; "
        "missing values stay NaN."
    )
    lines = [
        f"# {title}",
        "",
        intro,
        "",
        f"- Export: `{p['export_id']}`",
        f"- Slots / complete / eligible: `{p['sample_count']} / {p['complete_row_count']} "
        f"/ {p['eligible_row_count']}`",
        f"- Physical groups: `{p['physical_group_count']}`",
        f"- Features: `{p['feature_count']}`; units `counts/s`",
        f"- Mode: `{p['projection_mode']}`; "
        f"fractional ablation: `{p['config']['write_fractional_ablation']}`",
        "- Eligible train/validation/test: "
        f"`{p['eligible_split_counts']['train']} / {p['eligible_split_counts']['validation']} "
        f"/ {p['eligible_split_counts']['test']}`",
        "- New forward / draws / fits / model training: `0 / 0 / 0 / False`",
        "",
        "![Native windows](local-windows.png)",
        "",
        "![Signed feature overview](local-feature-overview.png)",
        "",
        "[Arrays](local-lines.npz) · [Every row/status](sample-index.csv) · "
        "[Manifest](local-lines.manifest.json)",
        "",
    ]
    return "\n".join(lines)


def _plot(root: Path, built: LocalLineDataset) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    p, a = built.payload, built.arrays
    line = p["config"]["figure_line_index"]
    fig, axes = plt.subplots(
        len(p["profiles"]),
        1,
        figsize=(12.8, 3.1 * len(p["profiles"])),
        squeeze=False,
        constrained_layout=True,
    )
    for ax, profile in zip(axes[:, 0], p["profiles"], strict=True):
        name = profile["profile_id"]
        g = built.geometries[name]
        bounds = g["requested_bounds_m"][line] * 1e9
        if name in built.previews and not built.previews[name]["source_failed"]:
            v = built.previews[name]
            rate = v["expected_rate_counts_s"] / (np.diff(v["pixel_edges_m"]) * 1e9)
            ax.stairs(
                rate, v["pixel_edges_m"] * 1e9, color="#24577A", label="Saved reference expectation"
            )
        else:
            ax.text(
                0.5, 0.6, "Reference unavailable / source failure retained", transform=ax.transAxes
            )
        for index, (lo, hi) in enumerate(bounds):
            color = "#B77430" if index == 1 else "#91A7B3" if index == 0 else "#949CA3"
            ax.axvspan(lo, hi, alpha=0.25, color=color, label=numerical.REGIONS[index])
        ax.axvline(p["catalog"]["line_centers_m"][line] * 1e9, color="#333333", ls="--", lw=1)
        ax.set(
            xlim=(bounds[2, 0], bounds[3, 1]),
            xlabel="Wavelength / nm",
            ylabel="Expected native count density\ncounts s$^{-1}$ nm$^{-1}$",
            title=f"{name} | requested regions; actual whole-pixel support saved separately",
        )
        ax.grid(alpha=0.18)
        ax.legend(fontsize=8, ncol=5, loc="upper right")
    fig.suptitle(
        "Fixed reference and nominal local windows | not calibrated line intensity", fontsize=13
    )
    fig.savefig(root / "local-windows.png", dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(13, 9), constrained_layout=True)
    cmap = LinearSegmentedColormap.from_list(
        "signed", ["#24577A", "#F4F5F6", "#B77430"]
    ).with_extremes(bad="#DADDE0")
    for ax, kind in zip(axes, (0, 1, 3), strict=True):
        values = np.arcsinh(a["local_rate_counts_s"][:, kind::5].T / 1.0)
        limit = max(1.0, float(np.nanmax(np.abs(values)))) if np.isfinite(values).any() else 1.0
        im = ax.imshow(
            np.ma.masked_invalid(values),
            aspect="auto",
            origin="lower",
            cmap=cmap,
            vmin=-limit,
            vmax=limit,
            interpolation="nearest",
        )
        ax.set_yticks(
            np.arange(len(p["catalog"]["line_ids"])),
            [f"{x * 1e9:.3f}" for x in p["catalog"]["line_centers_m"]],
            fontsize=8,
        )
        ax.set(
            xlabel="Retained global observation slot",
            ylabel="Catalog wavelength / nm",
            title=numerical.KINDS[kind],
        )
        for i in np.flatnonzero(np.diff(a["source_dataset_index"])):
            ax.axvline(i + 0.5, color="#333333", ls="--", lw=0.8)
        fig.colorbar(im, ax=ax, label="asinh(rate / (1 counts s$^{-1}$))")
    fig.suptitle("All saved slots | grey = missing, not zero; dashed = batch boundary", fontsize=13)
    fig.savefig(root / "local-feature-overview.png", dpi=170)
    plt.close(fig)


def write_local_line_dataset(built: LocalLineDataset, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    _guard(built.payload, root)
    if root.exists():
        raise FileExistsError("refusing to overwrite local-feature dataset")
    native._check_sources(built.payload["source_bindings"])
    root.mkdir(parents=True)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        directory=str(root),
        status="writing",
        created_utc=_now(),
        error=None,
        manifest_sha256=None,
        duration_s=None,
        artifacts={},
    )
    started = perf_counter()
    _write_state(root, state)
    try:
        (root / "feature-inputs.manifest.json").write_bytes(_canonical(built.payload) + b"\n")
        (root / "geometry").mkdir()
        np.savez_compressed(root / ARRAYS, **built.arrays)
        for name, geometry in built.geometries.items():
            np.savez_compressed(root / f"geometry/{name}.npz", **geometry)
        (root / "sample-index.csv").write_bytes(_csv(built.payload))
        _plot(root, built)
        for lang in ("zh", "en"):
            (root / f"local-lines.{lang}.md").write_text(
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


def export_local_lines(config_path: str | Path, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite local-feature dataset")
    config = _config(Path(config_path).resolve())
    if any(
        root.is_relative_to(r) or r.is_relative_to(root)
        for r in config.source_common_band_directories
    ):
        raise ValueError("local-feature output overlaps source")
    return write_local_line_dataset(build_local_line_dataset(config_path), root)


def inspect_local_lines(directory: str | Path, *, verify_artifacts: bool = True) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["status"] not in {"writing", "completed", "failed"}
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
    ):
        raise ValueError("local-feature state identity/checksum mismatch")
    if verify_artifacts and state["status"] != "writing":
        if state["artifacts"] != _inventory(root):
            raise ValueError("local-feature artifact inventory/hash mismatch")
        if (
            state["status"] == "completed"
            and file_sha256(root / MANIFEST) != state["manifest_sha256"]
        ):
            raise ValueError("local-feature manifest hash mismatch")
    if state["status"] == "failed" and not state["error"]:
        raise ValueError("failed local-feature export must retain error")
    return state


def validate_local_lines(directory: str | Path) -> None:
    """Replay saved native linear algebra and metadata; never regenerate or train."""
    root = Path(directory).resolve()
    if inspect_local_lines(root)["status"] != "completed":
        raise ValueError("completed local-feature dataset required")
    p = _read(root / MANIFEST)
    native._check_sources(p["source_bindings"])
    built = build_local_line_dataset(p["config_path"])
    if (
        {k: v for k, v in p.items() if k != "output_hashes"} != built.payload
        or p["output_hashes"] != _inventory(root)
        or _read(root / "feature-inputs.manifest.json") != built.payload
    ):
        raise ValueError("local-feature source/metadata replay mismatch")
    common._equal_arrays(root / ARRAYS, built.arrays)
    for name, geometry in built.geometries.items():
        common._equal_arrays(root / f"geometry/{name}.npz", geometry)
    if (root / "sample-index.csv").read_bytes() != _csv(p):
        raise ValueError("local-feature CSV replay mismatch")
    for lang in ("zh", "en"):
        if (root / f"local-lines.{lang}.md").read_text("utf-8") != _markdown(p, lang):
            raise ValueError("local-feature bilingual report replay mismatch")


def load_local_line_dataset(directory: str | Path) -> LocalLineDataset:
    root = Path(directory).resolve()
    validate_local_lines(root)
    p = _read(root / MANIFEST)
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        a = {k: saved[k].copy() for k in saved.files}
    geometries = {}
    for profile in p["profiles"]:
        with np.load(root / profile["geometry_file"], allow_pickle=False) as saved:
            geometries[profile["profile_id"]] = {k: saved[k].copy() for k in saved.files}
    return LocalLineDataset(p, a, geometries, {})
