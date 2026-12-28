# ruff: noqa: E501
"""Run the fixed R2.1 research examples through the released CR entry point."""

from __future__ import annotations

import argparse
import ctypes
import itertools
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)

MODELS = ("crv12_306state", "crv13_m10_explicit_560", "crv13_mcelroy45_explicit_560")
INTERNAL = "crv13_mcelroy250_internal_ar2"
CONDITIONS = {"low": (1.0, 1e18), "restricted": (1.5, 1e17), "restricted-window": (1.5, 1e17)}
FWHM = (0.2, 1.0)
LABELS = ("CR v1.2", "M10", "McElroy45")
ROOT = Path(__file__).resolve().parents[1]


def peak_resident_bytes() -> int:
    if os.name == "nt":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "peak_working_set", "working_set", "quota_peak_paged", "quota_paged",
                    "quota_peak_non_paged", "quota_non_paged", "pagefile", "peak_pagefile",
                )
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        data = Counters()
        data.size = ctypes.sizeof(data)
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(data), data.size):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(data.peak_working_set)
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value) * (1 if sys.platform == "darwin" else 1024)


def write_json(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def results_path(output: Path, model: str, condition: str, width: float) -> Path:
    return output / f"{model}-{condition}-{width:g}nm.json"


def run_model(model: str, asset_root: Path, output: Path) -> None:
    loaded = load_cr_research_model(model, asset_root=asset_root)
    if loaded.resolution_mode != "explicit_asset_root":
        raise RuntimeError("comparison requires an independently restored asset root")
    if model == INTERNAL:
        cases = [("internal", 1.5, 1e17, 3e17, FWHM[0])]
    else:
        cases = [(name, te, ne, 1e18, width) for name, (te, ne) in CONDITIONS.items() for width in FWHM]
    rows = []
    for name, te, ne, total, width in cases:
        band = {"min_nm": 470.0, "max_nm": 493.0, "pixel_count": 2048} if name == "restricted-window" else {
            "min_nm": 200.0, "max_nm": 1100.0, "pixel_count": 4096,
        }
        request = CRResearchRequest(
            model_id=model, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=total,
            instrument_fwhm_nm=width, **band,
        )
        result = run_cr_research_spectrum(request, loaded=loaded)
        if not result.lines or result.production_admission or not result.research_only:
            raise RuntimeError("expected a complete research spectrum with an explicit model")
        path = results_path(output, model, name, width)
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(result.model_dump_json() + "\n")
        rows.append({
            "file": path.name, "name": name, "input": request.model_dump(mode="json"),
            "dataset_sha256": result.dataset_sha256, "source_versions": result.source_versions,
            "applicability_status": result.applicability_status, "failed_criteria": result.failed_criteria,
            "line_count": result.line_count, "timings_seconds": result.timings_s,
            "process_peak_resident_bytes_so_far": peak_resident_bytes(),
        })
        print(model, name, width, result.applicability_status, flush=True)
        del result
    write_json(output / f"{model}-runtime.json", {
        "host_platform": platform.system(), "python": platform.python_version(),
        "process_peak_resident_bytes": peak_resident_bytes(), "cases": rows,
    })


def normalized_shape_distance(a: np.ndarray, b: np.ndarray) -> float:
    a_total, b_total = np.sum(a), np.sum(b)
    if not (a_total > 0 and b_total > 0):
        raise ValueError("shape-only distance requires nonzero spectra")
    return float(np.abs(a / a_total - b / b_total).sum() / 2)


def plot_spectra(data: dict, output: Path) -> None:
    profile = json.loads((ROOT / "docs/assets/academic_figure_style_20261030/profile.json").read_bytes())
    font_manager.findfont("Arial", fallback_to_default=False)
    font_manager.findfont("Times New Roman", fallback_to_default=False)
    plt.rcParams.update({
        "font.family": "Arial", "font.size": profile["sizes_pt"]["body"],
        "mathtext.fontset": "custom", "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic", "axes.linewidth": 0.7,
        "svg.fonttype": "none", "pdf.fonttype": 42, "axes.unicode_minus": False,
        "text.color": profile["colors"]["text"], "axes.labelcolor": profile["colors"]["text"],
        "figure.facecolor": profile["colors"]["paper"],
    })
    colors = [profile["colors"][item] for item in ("gray", "blue", "orange")]
    styles = (":", "--", "-")
    fig, axes = plt.subplots(3, 1, figsize=(150 / 25.4, 6.0), layout="constrained")
    zoom = (470, 493)
    detector_max = 0.0
    for model, label, color, style in zip(MODELS, LABELS, colors, styles, strict=True):
        result = data[("restricted", 0.2)][model]
        axes[0].plot(result["theory_wavelength_nm"], result["theory_radiance_W_m2_sr_nm"],
                     linestyle=style, color=color, linewidth=0.75, label=label)
        for axis, width in zip(axes[1:], FWHM, strict=True):
            result = data[("restricted-window", width)][model]
            wavelength = np.asarray(result["instrument_pixel_nm"])
            counts = np.asarray(result["instrument_expected_counts"])
            window = (wavelength >= zoom[0]) & (wavelength <= zoom[1])
            detector_max = max(detector_max, float(counts[window].max()))
            axis.plot(wavelength[window], counts[window], linestyle=style, color=color, linewidth=0.75)
    axes[0].set(xlim=(200, 1100), ylabel=r"Source radiance density" + "\n" + r"(W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)")
    axes[0].set_ylim(bottom=0)
    axes[0].legend(loc="upper center", frameon=False, fontsize=8, ncol=3)
    for axis, width in zip(axes[1:], FWHM, strict=True):
        axis.set(xlim=zoom, ylim=(0, 1.13 * detector_max), ylabel="Expected counts")
        axis.text(0.99, 0.88, f"FWHM {width:g} nm", va="top", ha="right", transform=axis.transAxes, fontsize=8)
    for axis, panel in zip(axes, ("a", "b", "c"), strict=True):
        axis.set_xlabel("Vacuum wavelength (nm)")
        axis.text(0.01, 0.97, panel, va="top", transform=axis.transAxes, fontweight="bold", fontsize=8)
        axis.spines[["right", "top"]].set_visible(False)
        axis.ticklabel_format(axis="y", style="sci", scilimits=(-2, 2), useMathText=True)
    for extension in ("svg", "pdf", "png"):
        fig.savefig(output / f"r2-1-spectrum-comparison.{extension}", dpi=300)
    plt.close(fig)


def summarize(output: Path) -> None:
    keep = (
        "dataset_sha256", "condition_identity", "observation_identity", "source_versions",
        "applicability_status", "failed_criteria", "warnings", "temperature_evaluation",
        "visible_line_radiance_W_m2_sr", "full_line_radiance_W_m2_sr", "fractions", "key_lines",
        "input", "solver_acceptance",
    )
    data = {}
    summary = []
    for condition in CONDITIONS:
        for width in FWHM:
            data[(condition, width)] = group = {}
            for model in MODELS:
                full = json.loads(results_path(output, model, condition, width).read_bytes())
                group[model] = {key: full[key] for key in (
                    *keep, "populations_m3", "theory_wavelength_nm", "theory_radiance_W_m2_sr_nm",
                    "instrument_pixel_nm", "instrument_expected_counts",
                )}
            common = sorted(set.intersection(*(set(result["populations_m3"]) for result in group.values())))
            comparisons = []
            for first, second in itertools.combinations(MODELS, 2):
                a, b = group[first], group[second]
                if a["theory_wavelength_nm"] != b["theory_wavelength_nm"] or a["instrument_pixel_nm"] != b["instrument_pixel_nm"]:
                    raise ValueError("model comparisons require aligned vacuum coordinates")
                counts_a = np.asarray(a["instrument_expected_counts"])
                counts_b = np.asarray(b["instrument_expected_counts"])
                source_distance = normalized_shape_distance(np.asarray(a["theory_radiance_W_m2_sr_nm"]),
                                                            np.asarray(b["theory_radiance_W_m2_sr_nm"]))
                comparisons.append({
                    "ordered_models": [first, second],
                    "charge_fraction_max_abs_change_pp": 100 * max(abs(a["fractions"][species] - b["fractions"][species])
                                                                    for species in ("ArI", "ArII", "ArIII")),
                    "source_shape_total_variation": source_distance,
                    "instrument_shape_total_variation": normalized_shape_distance(counts_a, counts_b),
                    "instrument_total_count_ratio_second_over_first": float(counts_b.sum() / counts_a.sum()),
                })
            states = sorted(common, key=lambda name: max(result["populations_m3"][name] for result in group.values()), reverse=True)
            summary.append({
                "case": condition, "fwhm_nm": width,
                "models": {model: {key: result[key] for key in keep} for model, result in group.items()},
                "pairwise_comparisons": comparisons, "states_with_shared_ids": len(common),
                "largest_20_shared_populations_m3": {
                    name: {model: result["populations_m3"][name] for model, result in group.items()} for name in states[:20]
                },
            })
        for model in MODELS:
            a = data[(condition, FWHM[0])][model]
            b = data[(condition, FWHM[1])][model]
            if (
                a["condition_identity"] != b["condition_identity"] or a["observation_identity"] == b["observation_identity"]
                or a["theory_radiance_W_m2_sr_nm"] != b["theory_radiance_W_m2_sr_nm"]
                or a["instrument_expected_counts"] == b["instrument_expected_counts"]
            ):
                raise ValueError("only the instrument response may change between FWHM settings")
    write_json(output / "comparison-summary.json", {
        "status": "THEORETICAL_COMPARISON_ONLY", "model_ids": MODELS,
        "note": "Normalized spectral distances omit brightness differences, noise and detector calibration.",
        "sampling": "0.2 nm FWHM is undersampled on the full band; the 470–493 nm window resolves both widths.",
        "cases": summary,
    })
    plot_spectra(data, output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--worker", choices=(*MODELS, INTERNAL))
    args = parser.parse_args()
    if args.worker:
        run_model(args.worker, args.asset_root, args.output)
        return
    args.output.mkdir(parents=True, exist_ok=False)
    for model in (*MODELS, INTERNAL):
        subprocess.run([
            sys.executable, "-m", "scripts.r2_1_research_examples", "--worker", model,
            "--asset-root", str(args.asset_root), "--output", str(args.output),
        ], check=True)
    summarize(args.output)


if __name__ == "__main__":
    main()
