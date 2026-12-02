"""Read-only expansion completion evidence and scalable figures from saved arrays."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _read
from workflows.audit_shared_expansion import compare_designs

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PREVIEW_CASE_IDS = ("reference", "joint-0000", "joint-0004", "joint-0008", "joint-0012")
COLORS = ("#374151", "#25577E", "#B17638", "#4F7768", "#795878")
SPLIT_COLORS = dict(train="#25577E", validation="#B17638", test="#4F7768")
CONSERVATION_RELATIVE_TOLERANCE = 1e-12


def normalized_coverage(plan: dict[str, Any]) -> tuple[NDArray[np.float64], list[dict[str, Any]]]:
    """Declared-domain coordinates, including the fixed reference; no sample-minmax scaling."""
    values = np.column_stack(
        (
            np.asarray([r["targets_SI"] for r in plan["case_design"]]),
            [r["exposure_s"] for r in plan["profiles"][0]["cases"]],
        )
    )
    coordinates = np.empty_like(values)
    summaries = []
    for column, bounds in enumerate(plan["joint_design"]["config"]["parameter_ranges"]):
        lo, hi = bounds["lower"], bounds["upper"]
        x = values[:, column]
        if bounds["scale"] == "log":
            coordinates[:, column] = (np.log(x) - np.log(lo)) / (np.log(hi) - np.log(lo))
        else:
            coordinates[:, column] = (x - lo) / (hi - lo)
        summaries.append(
            dict(
                name=bounds["name"],
                unit=plan["joint_design"]["parameter_units"][column],
                scale=bounds["scale"],
                declared_lower_SI=lo,
                declared_upper_SI=hi,
                observed_min_SI=float(x.min()),
                observed_max_SI=float(x.max()),
                constant=bool(np.ptp(x) == 0),
            )
        )
    return coordinates, summaries


def _native_arrays(root: Path, payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result = {}
    for domain in payload["domains"]:
        with np.load(root / "dataset" / domain["array_file"], allow_pickle=False) as saved:
            result[domain["profile_id"]] = {k: saved[k] for k in saved.files}
    return result


def _references(
    old: dict[str, Any],
    new: dict[str, Any],
    old_arrays: dict[str, dict[str, Any]],
    new_arrays: dict[str, dict[str, Any]],
    group: str,
    profiles: list[str],
) -> list[dict[str, Any]]:
    summaries = []
    for profile in profiles:
        pairs = []
        for payload in (old, new):
            rows = [
                r
                for r in payload["sample_records"]
                if r["profile_id"] == profile
                and r["source_physical_group"] == group
                and r["noise_mode"] == "off"
            ]
            if len(rows) != 1:
                raise ValueError(
                    "reference matching requires exactly one group/profile/noise-off row"
                )
            pairs.append(rows[0])
        a, b = pairs
        result = dict(
            profile_id=profile,
            source_physical_group=group,
            old_sample_index=a["sample_index"],
            new_sample_index=b["sample_index"],
            old_status=a["status"],
            new_status=b["status"],
            comparison_status="upstream_failed",
            maximum_abs_expected_count_difference=None,
            relative_tolerance=0.0,
            absolute_tolerance_counts=0.0,
        )
        if all(row["status"] in {"sampled", "saturation_limited"} for row in pairs):
            left, right = old_arrays[profile], new_arrays[profile]
            i, j = a["domain_row_index"], b["domain_row_index"]
            equal = (
                a["exposure_s"] == b["exposure_s"]
                and np.array_equal(left["pixel_edges_m"], right["pixel_edges_m"])
                and np.array_equal(left["targets_SI"][i], right["targets_SI"][j])
                and np.array_equal(left["cpu_expected_counts"][i], right["cpu_expected_counts"][j])
                and np.array_equal(left["spectra_counts"][i], right["spectra_counts"][j])
            )
            if not equal:
                raise ValueError("unchanged reference differs across saved batches")
            result.update(
                comparison_status="exact_match",
                maximum_abs_expected_count_difference=float(
                    np.max(np.abs(left["cpu_expected_counts"][i] - right["cpu_expected_counts"][j]))
                ),
            )
        summaries.append(result)
    return summaries


def _band_summaries(data: common.CommonBandDataset) -> list[dict[str, Any]]:
    a, p = data.arrays, data.payload
    result = []
    for profile in p["profiles"]:
        name = profile["profile_id"]
        indices = np.flatnonzero(a["profile_id"] == name)
        with np.load(profile["native_array_path"], allow_pickle=False) as saved:
            edges = saved["pixel_edges_m"]
            lo, hi = a["band_edges_m"][[0, -1]]
            crop = np.maximum(0.0, np.minimum(edges[1:], hi) - np.maximum(edges[:-1], lo))
            crop /= np.diff(edges)
            direct = (
                np.where(saved["feature_mask"], saved["spectra_counts"], 0.0)
                @ crop
                / saved["exposure_s"]
            )
        full = a["valid_mask"][indices].all(axis=1)
        totals = a["rate_counts_s"][indices].sum(axis=1)
        errors = np.abs(totals[full] - direct[full]) / np.maximum(
            np.abs(direct[full]), np.finfo(float).tiny
        )
        maximum = float(errors.max()) if errors.size else None
        if maximum is not None and maximum > CONSERVATION_RELATIVE_TOLERANCE:
            raise ValueError("integrated-count conservation exceeds declared tolerance")
        covariance = a["covariance_counts2_s2"][indices]
        diagonal = np.diagonal(covariance, axis1=1, axis2=2)
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = covariance / np.sqrt(diagonal[:, :, None] * diagonal[:, None, :])
        corr[:, np.arange(p["feature_count"]), np.arange(p["feature_count"])] = np.nan
        finite = np.abs(corr[np.isfinite(corr)])
        rows = [
            r for r in p["sample_records"] if r["profile_id"] == name and r["noise_mode"] == "off"
        ]
        local = [r["sample_index"] for r in rows]
        baseline = a["cpu_expected_rate_counts_s"][local]
        alternate = a["whole_pixel_cpu_expected_rate_counts_s"][local]
        good = np.isfinite(baseline) & np.isfinite(alternate) & (np.abs(baseline) > 0)
        differences = np.abs(alternate[good] - baseline[good]) / np.abs(baseline[good])
        result.append(
            dict(
                profile_id=name,
                sample_count=len(indices),
                complete_slot_count=int(full.sum()),
                eligible_row_count=int(a["eligible_for_model"][indices].sum()),
                conservation_max_relative_error=maximum,
                maximum_abs_whole_pixel_relative_difference=float(differences.max())
                if differences.size
                else None,
                maximum_abs_offdiagonal_correlation=float(finite.max()) if finite.size else None,
            )
        )
    return result


def _plot(
    output: Path,
    old: dict[str, Any],
    new: dict[str, Any],
    dataset: dict[str, Any],
    arrays: dict[str, dict[str, Any]],
    features: common.CommonBandDataset,
    preview: list[str],
) -> None:
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    left, _ = normalized_coverage(old)
    right, _ = normalized_coverage(new)
    labels = [
        "Excitation temperature",
        "Upper-state column",
        "Intrinsic Gaussian sigma",
        "Source background",
        "Response tilt",
        "Background slope",
        "Exposure",
    ]
    fig, axes = plt.subplots(2, 4, figsize=(13.5, 6.8), constrained_layout=True)
    for column, ax in enumerate(axes.flat):
        if column == len(labels):
            ax.axis("off")
            counts = Counter(r["split"] for r in new["case_design"])
            ax.text(
                0,
                0.95,
                f"NEW: {len(right) - 1} joint points + reference\n"
                f"OLD: {len(left) - 1} joint points\n\n"
                f"New groups: {counts['train']} train / "
                f"{counts['validation']} validation / {counts['test']} test\n\n"
                "Colors: frozen group split\nOpen circles: preceding batch\n"
                "Black square: fixed train reference\n\n"
                "Coordinates use declared linear/log ranges.\n"
                "No measured distribution or benchmark claim.",
                transform=ax.transAxes,
                va="top",
                fontsize=10,
                linespacing=1.5,
            )
            continue
        for split in SPLIT_COLORS:
            keep = np.asarray([r["split"] == split for r in new["case_design"]])[1:]
            ax.scatter(
                np.arange(1, len(right))[keep],
                right[1:, column][keep],
                color=SPLIT_COLORS[split],
                marker="o",
                s=28,
                label=split,
                zorder=3,
            )
        ax.scatter(
            -np.arange(1, len(left)),
            left[1:, column],
            facecolors="none",
            edgecolors="#737D87",
            s=32,
            label="old joints",
            zorder=3,
        )
        ax.scatter(0, right[0, column], c="#374151", marker="s", s=40, zorder=4)
        ax.set_ylim(-0.05, 1.05)
        ax.axvline(0, color="#737D87", lw=0.7, alpha=0.5)
        ax.set_title(labels[column], loc="left")
        ax.set_xlabel("Old (-) / reference (0) / new (+) index")
        ax.set_ylabel("Declared-range coordinate")
        ax.grid(axis="y", alpha=0.2)
    axes[0, 0].legend(fontsize=8, ncol=2)
    fig.suptitle("Expanded shared joint design | configured simulation domain", fontsize=14)
    fig.savefig(output / "condition-coverage.png", dpi=170)
    plt.close(fig)

    profiles = [r["profile_id"] for r in new["profiles"]]
    fig, axes = plt.subplots(
        len(profiles),
        2,
        figsize=(13.5, 3.1 * len(profiles)),
        constrained_layout=True,
        squeeze=False,
    )
    for pi, name in enumerate(profiles):
        a = arrays[name]
        rows = [
            r
            for r in dataset["sample_records"]
            if r["profile_id"] == name and r["noise_mode"] == "off"
        ]
        for col, bounds in enumerate(((650.0, 950.0), (749.5, 752.5))):
            ax = axes[pi, col]
            pixel_nm = a["pixel_centers_m"] * 1e9
            keep = (pixel_nm >= bounds[0]) & (pixel_nm <= bounds[1])
            for ci, case in enumerate(preview):
                row = next(r for r in rows if r["case_id"] == case)
                y = a["cpu_expected_counts"][row["domain_row_index"]] / row["exposure_s"]
                ax.step(pixel_nm[keep], y[keep], where="mid", c=COLORS[ci], lw=1.0, label=case)
                if col == 1:
                    ax.plot(pixel_nm[keep], y[keep], ".", color=COLORS[ci], ms=3)
            ax.set(
                title=name,
                xlabel="Air wavelength / nm",
                ylabel="Expected counts per native pixel / s",
                xlim=bounds,
            )
            ax.grid(alpha=0.2)
    axes[0, 0].legend(ncol=3, fontsize=8)
    fig.suptitle(
        "Saved expected spectra | predeclared case subset, not outcome-selected\n"
        "Native sampling retained; includes dark/background; no interpolation",
        fontsize=13,
    )
    fig.savefig(output / "native-spectra.png", dpi=170)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 4.7), constrained_layout=True)
    names = [r["case_id"] for r in new["case_design"]]
    for pi, name in enumerate(profiles):
        rows = [r for r in dataset["case_records"] if r["profile_id"] == name]
        y = [r.get("coarse_fine_relative_l2") for r in rows]
        ax.plot(
            np.arange(len(names)),
            [np.nan if v is None else v for v in y],
            ".-",
            c=COLORS[pi + 1],
            lw=0.7,
            label=name,
        )
    tolerance = new["joint_design"]["config"]["grid_relative_tolerance"]
    ax.axhline(tolerance, c="#374151", ls="--", lw=1, label=f"Declared tolerance {tolerance:g}")
    ax.set_xticks(np.arange(len(names)), ["Ref"] + [f"J{i}" for i in range(len(names) - 1)])
    ax.set_ylabel("Coarse/fine relative L2 count difference")
    ax.set_title("All planned cases | missing values remain missing; not experimental accuracy")
    ax.grid(axis="y", alpha=0.2)
    ax.legend(fontsize=9, ncol=2)
    fig.savefig(output / "grid-qc.png", dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(
        len(profiles), 1, figsize=(12, 2.7 * len(profiles)), constrained_layout=True, squeeze=False
    )
    a, p = features.arrays, features.payload
    centers_nm = (a["band_edges_m"][:-1] + a["band_edges_m"][1:]) * 0.5e9
    for pi, name in enumerate(profiles):
        ax = axes[pi, 0]
        for ci, case in enumerate(preview):
            row = next(
                r
                for r in p["sample_records"]
                if r["profile_id"] == name and r["case_id"] == case and r["noise_mode"] == "off"
            )
            ax.step(
                centers_nm,
                a["cpu_expected_rate_counts_s"][row["sample_index"]],
                where="mid",
                color=COLORS[ci],
                lw=1.1,
                label=case,
            )
        ax.set(title=name, xlabel="Air band center / nm", ylabel="Integrated band counts / s")
        ax.grid(alpha=0.2)
    axes[0, 0].legend(ncol=3, fontsize=8)
    fig.suptitle(
        "Saved common-band expected features | predeclared case subset\n"
        "Shared band geometry does not homogenize response or resolution",
        fontsize=13,
    )
    fig.savefig(output / "common-band-features.png", dpi=170)
    plt.close(fig)


def report(
    old_directory: Path,
    new_directory: Path,
    feature_directory: Path,
    admission_directory: Path,
    destination: Path,
) -> dict[str, Any]:
    old_root, new_root, feature_root, admission_root, output = (
        p.resolve()
        for p in (old_directory, new_directory, feature_directory, admission_directory, destination)
    )
    if any(
        output.is_relative_to(p) or p.is_relative_to(output)
        for p in (old_root, new_root, feature_root, admission_root)
    ):
        raise ValueError("report destination must not overlap frozen inputs")
    if output.exists():
        raise FileExistsError("refusing to overwrite expansion report")
    admission = _read(admission_root / "expansion-admission.manifest.json")
    native._check_sources(admission["source_bindings"])
    checkpoint_path = admission_root / "prepared-state-checkpoint.json"
    if file_sha256(checkpoint_path) != admission["checkpoint_sha256"]:
        raise ValueError("admission checkpoint hash drift")
    checkpoint = _read(checkpoint_path)
    if Path(checkpoint["plan_state"]["plan_directory"]).resolve() != new_root or checkpoint[
        "plan_state"
    ]["manifest_sha256"] != file_sha256(new_root / shared.MANIFEST):
        raise ValueError("admission checkpoint belongs to a different expansion plan")
    if admission["admission_status"] != "accepted_before_cpu" or (
        checkpoint["plan_state"]["status"] != "prepared"
        or any(r["state"]["status"] != "queued" for r in checkpoint["job_states"])
    ):
        raise ValueError("recorded pre-CPU prepared checkpoint required")
    features = common.load_common_band_dataset(feature_root)  # Includes new-plan saved replay.
    if Path(features.payload["config"]["source_plan_directory"]).resolve() != new_root:
        raise ValueError("features do not refer to the expansion plan")
    if not features.payload["config"]["write_whole_pixel_ablation"]:
        raise ValueError("boundary ablation required for expansion report")
    old_state = shared.validate_shared_design(old_root)
    new_state = _read(new_root / shared.STATE)
    if any(
        s["status"] not in {"completed", "completed_with_failures"} for s in (old_state, new_state)
    ):
        raise ValueError("two terminal plans required")
    old, new = (_read(r / shared.MANIFEST) for r in (old_root, new_root))
    comparison = compare_designs(old, new)
    if admission["comparison"] != comparison:
        raise ValueError("completion design differs from pre-CPU admission")
    old_data, new_data = (_read(r / "dataset" / native.MANIFEST) for r in (old_root, new_root))
    old_arrays, new_arrays = _native_arrays(old_root, old_data), _native_arrays(new_root, new_data)
    profiles = [r["profile_id"] for r in new["profiles"]]
    group = next(
        r["source_physical_group"] for r in new["case_design"] if r["case_id"] == "reference"
    )
    references = _references(old_data, new_data, old_arrays, new_arrays, group, profiles)
    _, coverage = normalized_coverage(new)
    summaries = []
    for profile in new["profiles"]:
        rows = [r for r in new_data["case_records"] if r["profile_id"] == profile["profile_id"]]
        finite = [
            r["coarse_fine_relative_l2"]
            for r in rows
            if r.get("coarse_fine_relative_l2") is not None
        ]
        summaries.append(
            dict(
                profile_id=profile["profile_id"],
                instrument=profile["instrument"],
                case_count=len(rows),
                case_status_counts=dict(Counter(r["status"] for r in rows)),
                maximum_coarse_fine_relative_l2=max(finite) if finite else None,
                saturated_pixel_count=sum(r.get("saturated_pixel_count", 0) or 0 for r in rows),
                job_duration_s=next(
                    r["duration_s"]
                    for r in new_state["jobs"]
                    if r["profile_id"] == profile["profile_id"]
                ),
            )
        )
    sources = list(admission["source_bindings"]) + list(features.payload["source_bindings"])
    for root in (old_root, feature_root, admission_root):
        sources.extend(
            dict(path=str(p), sha256=file_sha256(p)) for p in sorted(root.rglob("*")) if p.is_file()
        )
    sources.append(dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__)))
    sources = list({r["path"]: r for r in sources}.values())
    native._check_sources(sources)
    preview = [
        name for name in PREVIEW_CASE_IDS if name in {r["case_id"] for r in new["case_design"]}
    ]
    bands = _band_summaries(features)
    result = dict(
        schema_version="1.0.0",
        recorded_status=new_state["status"],
        old_plan_directory=str(old_root),
        new_plan_directory=str(new_root),
        feature_directory=str(feature_root),
        admission_directory=str(admission_root),
        comparison=comparison,
        result=new_state["result"],
        duration_s=new_state["duration_s"],
        cumulative_inventory=dict(
            raw_slot_count=old_data["sample_count"] + new_data["sample_count"],
            eligible_row_count=old_data["eligible_row_count"] + new_data["eligible_row_count"],
            physical_group_count=comparison["combined_physical_group_count"],
            repeated_reference_noise_off_slot_count=len(profiles),
            scope="inventory across separate batches; no merged dataset written or rows discarded",
        ),
        feature_summary={
            k: features.payload[k]
            for k in (
                "sample_count",
                "feature_count",
                "eligible_row_count",
                "physical_group_count",
                "row_status_counts",
                "evaluation_ready",
                "model_training_performed",
            )
        },
        reference_comparisons=references,
        parameter_coverage=coverage,
        instrument_summaries=summaries,
        band_summaries=bands,
        failed_case_records=[r for r in new_data["case_records"] if r["status"] != "ready"],
        failed_sample_records=[r for r in new_data["sample_records"] if r["status"] != "sampled"],
        preview_case_ids=preview,
        preview_policy=(
            "fixed index subset declared in code before completion, not outcome-selected"
        ),
        conservation_relative_tolerance=CONSERVATION_RELATIVE_TOLERANCE,
        source_bindings=sources,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        interpretation=(
            "Configured M1 simulation coverage and numerical consistency only; "
            "not experimental accuracy, an electron-temperature model, "
            "resolution homogenization or a generalization benchmark"
        ),
    )
    output.mkdir(parents=True, exist_ok=False)
    _plot(output, old, new, new_data, new_arrays, features, preview)
    native._check_sources(sources)
    result["output_hashes"] = {p.name: file_sha256(p) for p in sorted(output.glob("*.png"))}
    (output / "expansion-summary.manifest.json").write_bytes(_canonical(result) + b"\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "old_directory",
        "new_directory",
        "feature_directory",
        "admission_directory",
        "output_directory",
    ):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    summary = report(
        args.old_directory,
        args.new_directory,
        args.feature_directory,
        args.admission_directory,
        args.output_directory,
    )
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "recorded_status",
                    "comparison",
                    "result",
                    "feature_summary",
                    "band_summaries",
                )
            },
            ensure_ascii=True,
        )
    )
