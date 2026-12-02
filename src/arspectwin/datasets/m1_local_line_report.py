"""Saved-array local-window display and conditional covariance diagnostics only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_local_lines as local
from arspectwin.learn.native_local_lines import REGIONS
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "local-line-report.manifest.json"


def write_local_line_report(directory: str | Path, output: str | Path) -> Path:
    """Read frozen arrays without reprojecting, generating, sampling, fitting or training."""
    root, target = Path(directory).resolve(), Path(output).resolve()
    local.inspect_local_lines(root)
    p = _read(root / local.MANIFEST)
    paths = [f for f in root.rglob("*") if f.is_file()] + [Path(__file__).resolve()]
    bindings = list({r["path"]: r for r in p["source_bindings"]}.values())
    bindings += [dict(path=str(f.resolve()), sha256=file_sha256(f)) for f in paths]
    if (
        target.is_relative_to(root)
        or root.is_relative_to(target)
        or any(Path(r["path"]).is_relative_to(target) for r in bindings)
    ):
        raise ValueError("local-line report output overlaps a frozen input")
    if target.exists():
        raise FileExistsError(target)
    native._check_sources(bindings)
    with np.load(root / local.ARRAYS, allow_pickle=False) as saved:
        a = {k: saved[k] for k in saved.files}
    first = _read(Path(p["config"]["source_common_band_directories"][0]) / common.MANIFEST)
    line = p["config"]["figure_line_index"]
    profiles: list[dict[str, Any]] = []
    previews = []
    for profile in p["profiles"]:
        name = profile["profile_id"]
        with np.load(root / profile["geometry_file"], allow_pickle=False) as g:
            geometry = {k: g[k] for k in g.files}
        source_profile = next(v for v in first["profiles"] if v["profile_id"] == name)
        with np.load(source_profile["native_array_path"], allow_pickle=False) as source:
            indices = source["sample_indices"]
            refs = [
                i
                for i, si in enumerate(indices)
                if first["sample_records"][int(si)]["case_id"] == "reference"
                and first["sample_records"][int(si)]["noise_mode"] == "off"
            ]
            edges = source["pixel_edges_m"]
            bounds = geometry["requested_bounds_m"][line]
            visible = np.flatnonzero((edges[1:] > bounds[2, 0]) & (edges[:-1] < bounds[3, 1]))
            if len(visible):
                lo, hi = int(visible[0]), int(visible[-1]) + 1
                display_edges = edges[lo : hi + 1] * 1e9
                density = (
                    (
                        source["cpu_expected_counts"][refs[0], lo:hi]
                        / source["exposure_s"][refs[0]]
                        / (np.diff(display_edges))
                    )
                    if refs
                    else None
                )
            else:
                display_edges, density = np.array([]), None
            previews.append((name, bounds * 1e9, display_edges, density))
            native_count = len(edges) - 1
        mask = a["profile_id"] == name
        relative_eigenvalues, correlations = [], []
        for i in np.flatnonzero(mask & a["eligible_for_model"]):
            c, v, x = (
                a["common_band_covariance_counts2_s2"][i],
                a["local_covariance_counts2_s2"][i],
                a["common_local_covariance_counts2_s2"][i],
            )
            joint = np.block([[c, x], [x.T, v]])
            eig = np.linalg.eigvalsh(joint)
            relative_eigenvalues.append(float(eig[0] / max(np.max(np.abs(eig)), 1e-300)))
            corr = x / np.sqrt(np.diag(c))[:, None] / np.sqrt(np.diag(v))[None, :]
            correlations.append(float(np.nanmax(np.abs(corr))))
        native_values = a["local_cpu_expected_rate_counts_s"][mask]
        alternate = a.get("fractional_local_cpu_expected_rate_counts_s")
        max_delta = (
            float(np.nanmax(np.abs(alternate[mask] - native_values)))
            if alternate is not None and np.isfinite(native_values).any()
            else None
        )
        counts = geometry["region_pixel_counts"]
        profiles.append(
            dict(
                profile_id=name,
                sample_count=int(mask.sum()),
                eligible_row_count=int((mask & a["eligible_for_model"]).sum()),
                display_pixel_count=len(visible),
                native_pixel_count=native_count,
                half_width_m=geometry["half_width_m"].tolist(),
                region_pixel_count_min=counts.min(axis=0).tolist(),
                region_pixel_count_max=counts.max(axis=0).tolist(),
                selected_lines_with_neighbor_center_in_support=int(
                    (geometry["neighbor_center_counts"] > 0).any(axis=1).sum()
                ),
                negative_observed_feature_count=int((a["local_rate_counts_s"][mask] < 0).sum()),
                maximum_common_local_abs_correlation=max(correlations, default=None),
                minimum_joint_covariance_relative_eigenvalue=min(
                    relative_eigenvalues, default=None
                ),
                fractional_native_max_expected_abs_difference_counts_s=max_delta,
            )
        )
    native._check_sources(bindings)
    target.mkdir(parents=True)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(
        len(previews),
        1,
        figsize=(12.8, 3.1 * len(previews)),
        squeeze=False,
        constrained_layout=True,
    )
    for ax, (name, bounds, display_edges, density) in zip(axes[:, 0], previews, strict=True):
        if density is not None and np.isfinite(density).any():
            ax.stairs(density, display_edges, color="#24577A", label="Saved reference expectation")
            ax.set_ylim(0, float(np.nanmax(density)) * 1.3)
        else:
            ax.text(0.5, 0.5, "Reference unavailable / failure retained", transform=ax.transAxes)
        for region_index, (lo, hi) in enumerate(bounds):
            color = (
                "#B77430" if region_index == 1 else "#91A7B3" if region_index == 0 else "#949CA3"
            )
            ax.axvspan(lo, hi, alpha=0.25, color=color, label=REGIONS[region_index])
        ax.axvline(p["catalog"]["line_centers_m"][line] * 1e9, color="#333333", ls="--", lw=1)
        ax.set(
            xlim=(bounds[2, 0], bounds[3, 1]),
            xlabel="Wavelength / nm",
            ylabel="Expected native count density\ncounts s$^{-1}$ nm$^{-1}$",
            title=f"{name} | fixed catalog line, visible native pixels only",
        )
        ax.grid(alpha=0.18)
        ax.legend(fontsize=8, ncol=5, loc="upper right")
    fig.suptitle(
        "Nominal local windows | separate axes; no interpolation or radiance recovery", fontsize=13
    )
    fig.savefig(target / "local-windows.png", dpi=170)
    plt.close(fig)
    receipt = dict(
        status="completed",
        created_utc=_now(),
        source_bindings=bindings,
        source_manifest_sha256=file_sha256(root / local.MANIFEST),
        sample_count=p["sample_count"],
        complete_row_count=p["complete_row_count"],
        eligible_row_count=p["eligible_row_count"],
        profiles=profiles,
        fixed_figure_line_index=line,
        covariance_psd_relative_tolerance=1e-12,
        covariance_scope="conditional stored native sigma; not model/calibration uncertainty",
        new_feature_projection_count=0,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_training_fit_count=0,
        output_hashes={"local-windows.png": file_sha256(target / "local-windows.png")},
    )
    native._check_sources(bindings)
    (target / MANIFEST).write_bytes(_canonical(receipt) + b"\n")
    return target
