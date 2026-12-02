"""Plots and analytic held-out comparison for saved local temperature nodes."""

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.identifiability.deterministic_spectrum_distance import compare_saved_spectra
from arspectwin.kinetics.ngfsrdw_stepwise import OnsetPolicy
from workflows.build_m2_ngfsrdw_comparison import _csv

POLICIES: tuple[OnsetPolicy, OnsetPolicy] = ("zero_onset", "clipped_table")


def expand_saved_candidates(
    base: dict[str, Any], temperatures: tuple[float, ...], lines: Any, counts: Any
) -> tuple[Any, Any, Any, Any]:
    old = np.asarray(base["temperature_eV"])
    new = np.asarray(temperatures)
    if (
        new.ndim != 1
        or not np.isfinite(new).all()
        or np.any(new <= 0)
        or len(set(new)) != len(new)
        or 2.5 in new
        or 2.5 in old
        or set(new) & set(old)
        or np.shape(lines) != (len(new), 2, base["candidate_line_radiance"].shape[-1])
        or np.shape(counts) != (len(new), 2, base["candidate_expected_counts"].shape[-1])
        or not np.isfinite(lines).all()
        or not np.isfinite(counts).all()
        or np.any(np.asarray(lines) < 0)
        or np.any(np.asarray(counts) < 0)
    ):
        raise ValueError("distinct non-query nodes and matching finite arrays required")
    axis = np.concatenate([old, new])
    order = np.argsort(axis)
    expanded_lines = np.concatenate(
        [base["candidate_line_radiance"], np.swapaxes(lines, 0, 1)], axis=1
    )
    expanded_counts = np.concatenate(
        [base["candidate_expected_counts"], np.swapaxes(counts, 0, 1)], axis=1
    )
    ids = np.array([[f"local-{p}-{te:g}" for te in new] for p in POLICIES])
    all_ids = np.concatenate([base["candidate_ids"], ids], axis=1)
    return axis[order], expanded_lines[:, order], expanded_counts[:, order], all_ids[:, order]


def write_outputs(
    root: Path, arrays: dict[str, Any], base: dict[str, Any], dark: float
) -> list[dict[str, Any]]:
    temperatures, lines, counts, ids = expand_saved_candidates(
        base,
        tuple(arrays["temperature_eV"]),
        arrays["line_radiance_W_m2_sr"],
        arrays["expected_linear_counts"],
    )
    pixels = arrays["pixel_centers_m"]
    if not np.array_equal(pixels, base["pixel_centers_m"]):
        raise ValueError("exact held-out pixel axis required")
    rows: list[dict[str, Any]] = []
    for domain, query, candidates, offset in (
        ("line_radiance", base["query_line_radiance"], lines, 0.0),
        ("pixel_counts", base["query_expected_counts"], counts, dark),
    ):
        for p, policy in enumerate(POLICIES):
            for i, te in enumerate(temperatures):
                distance = compare_saved_spectra(query[p], candidates[p, i], dark_counts=offset)
                for mode in ("fixed", "profiled"):
                    rows.append(
                        dict(
                            onset_policy=policy,
                            domain=domain,
                            mode=mode,
                            temperature_eV=float(te),
                            candidate_id=str(ids[p, i]),
                            brightness_scale=1.0 if mode == "fixed" else distance.brightness_scale,
                            raw_sse=getattr(distance, mode + "_sse"),
                            relative_l2=getattr(distance, mode + "_relative_l2"),
                        )
                    )
    for policy in POLICIES:
        for domain in ("line_radiance", "pixel_counts"):
            for mode in ("fixed", "profiled"):
                group = [
                    r
                    for r in rows
                    if (r["onset_policy"], r["domain"], r["mode"]) == (policy, domain, mode)
                ]
                for rank, row in enumerate(
                    sorted(group, key=lambda r: (r["raw_sse"], r["candidate_id"])), 1
                ):
                    row["rank"] = rank
    _csv(root / "holdout-scores.csv", rows)
    np.savez_compressed(
        root / "holdout.npz",
        temperature_eV=temperatures,
        candidate_ids=ids,
        candidate_line_radiance=lines,
        candidate_expected_counts=counts,
        query_line_radiance=base["query_line_radiance"],
        query_expected_counts=base["query_expected_counts"],
        known_dark_counts=np.array(dark),
    )
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for t, te in enumerate(arrays["temperature_eV"]):
        for p, policy in enumerate(POLICIES):
            axes[t, 0].plot(
                arrays["source_wavelength_m"] * 1e9,
                arrays["source_spectral_density_W_m2_sr_m"][t, p] * 1e-9,
                label=policy,
                lw=0.8,
            )
            axes[t, 1].plot(
                pixels * 1e9, arrays["expected_linear_counts"][t, p], label=policy, lw=0.8
            )
        axes[t, 0].set(title=f"Direct Te={te:g} eV: source", ylabel="W m^-2 sr^-1 nm^-1")
        axes[t, 1].set(title=f"Direct Te={te:g} eV: detector", ylabel="Expected counts / pixel")
        for ax in axes[t]:
            ax.set(xlabel="Air wavelength / nm")
            ax.legend(fontsize=8)
    for extension in ("png", "svg"):
        fig.savefig(root / f"local-nodes.{extension}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for d, domain in enumerate(("line_radiance", "pixel_counts")):
        for p, policy in enumerate(POLICIES):
            for mode in ("fixed", "profiled"):
                group = sorted(
                    [
                        r
                        for r in rows
                        if (r["domain"], r["onset_policy"], r["mode"]) == (domain, policy, mode)
                    ],
                    key=lambda r: r["temperature_eV"],
                )
                axes[d, p].plot(temperatures, [r["relative_l2"] for r in group], "o-", label=mode)
            axes[d, p].set(
                title=f"{policy} / {domain}",
                xlabel="Candidate Te / eV",
                ylabel="Residual L2 / query signal L2",
                yscale="log",
            )
            axes[d, p].legend()
    for extension in ("png", "svg"):
        fig.savefig(root / f"local-holdout.{extension}", dpi=170)
    plt.close(fig)
    return rows
