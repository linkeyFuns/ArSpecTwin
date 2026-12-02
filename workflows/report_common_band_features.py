"""Compare saved common-band features; no spectra generation, fits or response correction."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as common
from arspectwin.simulate.m1_simulation_job import _canonical

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = ["#374151", "#25577E", "#B17638", "#4F7768", "#795878"]
CONSERVATION_RELATIVE_TOLERANCE = 1e-12


def report(
    directory: Path, destination: Path, *, reference_profile: str = "sampling-4096"
) -> dict[str, Any]:
    root, output = directory.resolve(), destination.resolve()
    if output.exists():
        raise FileExistsError("refusing to overwrite common-band report")
    if root == output or output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError("report overlaps frozen common-band export")
    data = common.load_common_band_dataset(root)
    source_plan = Path(data.payload["config"]["source_plan_directory"])
    if output.is_relative_to(source_plan) or source_plan.is_relative_to(output):
        raise ValueError("report overlaps source plan")
    arrays, payload = data.arrays, data.payload
    if (
        not payload["config"]["write_whole_pixel_ablation"]
        or payload["projection_mode"] != "fractional_overlap"
    ):
        raise ValueError("fractional projection with whole-pixel ablation required for this report")
    profiles = [r["profile_id"] for r in payload["profiles"]]
    if reference_profile not in profiles:
        raise ValueError("reference instrument is absent")
    rows = [r for r in payload["sample_records"] if r["noise_mode"] == "off"]
    grouped = {profile: [r for r in rows if r["profile_id"] == profile] for profile in profiles}
    reference = {(r["source_physical_group"], r["case_id"]): r for r in grouped[reference_profile]}
    if len(reference) != len(grouped[reference_profile]):
        raise ValueError("noise-off reference must identify unique physical case aliases")
    sources = list(payload["source_bindings"])
    sources.extend(
        dict(path=str(p.resolve()), sha256=file_sha256(p))
        for p in sorted(root.rglob("*"))
        if p.is_file()
    )
    sources.append(dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__)))
    sources = list({r["path"]: r for r in sources}.values())
    summaries, matched = [], []
    for profile in payload["profiles"]:
        name = profile["profile_id"]
        local = np.flatnonzero(arrays["profile_id"] == name)
        native_path = Path(profile["native_array_path"])
        with np.load(native_path, allow_pickle=False) as saved:
            edges = saved["pixel_edges_m"]
            lo, hi = arrays["band_edges_m"][[0, -1]]
            crop = np.maximum(
                0.0, np.minimum(edges[1:], hi) - np.maximum(edges[:-1], lo)
            ) / np.diff(edges)
            direct = (
                np.where(saved["feature_mask"], saved["spectra_counts"], 0.0)
                @ crop
                / saved["exposure_s"]
            )
        full = arrays["valid_mask"][local].all(axis=1)
        total = arrays["rate_counts_s"][local].sum(axis=1)
        errors = np.abs(total[full] - direct[full]) / np.maximum(
            np.abs(direct[full]), np.finfo(float).tiny
        )
        max_error = float(errors.max()) if errors.size else None
        if max_error is not None and max_error > CONSERVATION_RELATIVE_TOLERANCE:
            raise ValueError("common-band integrated-count conservation exceeds tolerance")
        diagonal = np.diagonal(arrays["covariance_counts2_s2"][local], axis1=1, axis2=2)
        denominator = np.sqrt(diagonal[:, :, None] * diagonal[:, None, :])
        with np.errstate(invalid="ignore", divide="ignore"):
            correlations = arrays["covariance_counts2_s2"][local] / denominator
        correlations[
            :, np.arange(payload["feature_count"]), np.arange(payload["feature_count"])
        ] = np.nan
        finite = np.abs(correlations[np.isfinite(correlations)])
        ablation_values = []
        for row in grouped[name]:
            index = row["sample_index"]
            baseline = arrays["cpu_expected_rate_counts_s"][index]
            whole = arrays["whole_pixel_cpu_expected_rate_counts_s"][index]
            good = np.isfinite(baseline) & np.isfinite(whole) & (np.abs(baseline) > 0)
            difference = np.full(payload["feature_count"], np.nan)
            difference[good] = (whole[good] - baseline[good]) / np.abs(baseline[good])
            ablation_values.extend(np.abs(difference[good]).tolist())
            key = (row["source_physical_group"], row["case_id"])
            if key not in reference:
                raise ValueError("instrument does not share the reference physical case")
            ref = arrays["cpu_expected_rate_counts_s"][reference[key]["sample_index"]]
            valid = np.isfinite(baseline) & np.isfinite(ref) & (np.abs(ref) > 0)
            relative = np.full(payload["feature_count"], np.nan)
            relative[valid] = (baseline[valid] - ref[valid]) / np.abs(ref[valid])
            matched.append(
                dict(
                    profile_id=name,
                    case_id=row["case_id"],
                    source_physical_group=row["source_physical_group"],
                    whole_minus_fractional_relative=[
                        float(v) if np.isfinite(v) else None for v in difference
                    ],
                    relative_to_reference=[float(v) if np.isfinite(v) else None for v in relative],
                )
            )
        summaries.append(
            dict(
                profile_id=name,
                native_pixel_count=profile["native_pixel_count"],
                sample_count=len(local),
                eligible_row_count=int(arrays["eligible_for_model"][local].sum()),
                conservation_max_relative_error=max_error,
                maximum_abs_offdiagonal_correlation=float(finite.max()) if finite.size else None,
                maximum_abs_whole_pixel_relative_difference=max(ablation_values)
                if ablation_values
                else None,
                complete_slot_count=int(full.sum()),
            )
        )
    output.mkdir(parents=True, exist_ok=False)
    centers_nm = (arrays["band_edges_m"][:-1] + arrays["band_edges_m"][1:]) * 0.5e9
    widths_nm = np.diff(arrays["band_edges_m"]) * 1e9
    width_label = (
        f"{widths_nm[0]:g} nm bands"
        if np.allclose(widths_nm, widths_nm[0], rtol=1e-12)
        else "variable-width bands"
    )
    medium = payload["wavelength_medium"].capitalize()
    case_names = list(dict.fromkeys(r["case_id"] for r in rows))
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(
        len(profiles),
        1,
        figsize=(12.5, 3.0 * len(profiles)),
        constrained_layout=True,
        squeeze=False,
    )
    for pi, profile in enumerate(profiles):
        ax = axes[pi, 0]
        for row in grouped[profile]:
            color = COLORS[case_names.index(row["case_id"]) % len(COLORS)]
            ax.step(
                centers_nm,
                arrays["cpu_expected_rate_counts_s"][row["sample_index"]],
                where="mid",
                color=color,
                label=row["case_id"],
                linewidth=1.2,
            )
        ax.set_title(profile, loc="left")
        ax.set_ylabel("Integrated band counts / s")
        ax.set_xlabel(f"{medium} band center / nm ({width_label})")
        ax.grid(alpha=0.22)
    axes[0, 0].legend(ncol=3, fontsize=8, loc="upper left")
    fig.suptitle(
        "Saved common-band expected features | includes dark and background\n"
        "Common geometry does not remove instrument response or ILSF differences",
        fontsize=13,
    )
    fig.savefig(output / "common-band-features.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(
        1, len(profiles), figsize=(5 * len(profiles), 4.5), constrained_layout=True, squeeze=False
    )
    for pi, profile in enumerate(profiles):
        ax = axes[0, pi]
        for row in matched:
            if row["profile_id"] == profile:
                color = COLORS[case_names.index(row["case_id"]) % len(COLORS)]
                ax.plot(
                    centers_nm,
                    [
                        np.nan if v is None else 100 * v
                        for v in row["whole_minus_fractional_relative"]
                    ],
                    color=color,
                    linewidth=1,
                    label=row["case_id"],
                )
        ax.axhline(0, color="#374151", linewidth=0.8)
        ax.set_title(profile, loc="left")
        ax.set_xlabel(f"{medium} band center / nm")
        ax.set_ylabel("(Whole pixel - fractional) / |fractional| / %")
        ax.grid(alpha=0.22)
    axes[0, 0].legend(fontsize=8, ncol=2)
    fig.suptitle(
        "Boundary-treatment ablation | omitted pixels change support, not a calibration error",
        fontsize=13,
    )
    fig.savefig(output / "boundary-ablation.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(
        1, len(profiles), figsize=(4.7 * len(profiles), 4.5), constrained_layout=True, squeeze=False
    )
    correlation_limit = max(
        [r["maximum_abs_offdiagonal_correlation"] or 0.0 for r in summaries] + [1e-12]
    )
    for pi, profile in enumerate(profiles):
        row = next(r for r in grouped[profile] if r["case_id"] == "reference")
        index = row["sample_index"]
        covariance = arrays["covariance_counts2_s2"][index]
        diagonal = np.diag(covariance)
        with np.errstate(invalid="ignore", divide="ignore"):
            correlation = covariance / np.sqrt(diagonal[:, None] * diagonal[None, :])
        # Hide unit diagonal to make weak shared-pixel correlation visible.
        np.fill_diagonal(correlation, np.nan)
        artist = axes[0, pi].imshow(
            correlation, vmin=0, vmax=correlation_limit, cmap="Blues", origin="lower"
        )
        axes[0, pi].set_title(profile, loc="left")
        axes[0, pi].set_xlabel("Band index")
        axes[0, pi].set_ylabel("Band index")
    fig.colorbar(
        artist, ax=axes.ravel().tolist(), label="Off-diagonal correlation (diagonal hidden)"
    )
    fig.suptitle(
        "Reference observation | conditional covariance from shared boundary pixels", fontsize=13
    )
    fig.savefig(output / "band-correlation.png", dpi=180)
    plt.close(fig)
    result = dict(
        schema_version="1.0.0",
        feature_directory=str(root),
        feature_count=payload["feature_count"],
        sample_count=payload["sample_count"],
        eligible_row_count=payload["eligible_row_count"],
        reference_profile=reference_profile,
        conservation_relative_tolerance=CONSERVATION_RELATIVE_TOLERANCE,
        summaries=summaries,
        matched_expected_comparisons=matched,
        source_bindings=sources,
        comparison_scope=(
            "instrument-dependent detector features, "
            "not equal-intensity or diagnostic-accuracy targets"
        ),
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        output_hashes={p.name: file_sha256(p) for p in sorted(output.glob("*.png"))},
    )
    for source in sources:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("common-band report source changed during plotting")
    (output / "common-band-report.manifest.json").write_bytes(_canonical(result) + b"\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    result = report(args.feature_directory, args.output_directory)
    print(
        json.dumps(
            dict(
                feature_count=result["feature_count"],
                sample_count=result["sample_count"],
                eligible_row_count=result["eligible_row_count"],
                summaries=result["summaries"],
            ),
            ensure_ascii=False,
        )
    )
