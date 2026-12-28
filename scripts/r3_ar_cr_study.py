"""Verify restored Ar assets and produce a narrow-window study with traceable figures."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.simulate.cr_model_registry import (
    condition_identity,
    get_asset_entry,
    load_data_manifest,
)
from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    CRResearchResult,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from scripts.r2_2_parameter_scan import DENSITIES, TEMPERATURES
from scripts.r2_2_parameter_scan import name as scan_name

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

M45 = "crv13_mcelroy45_explicit_560"
MODELS = ("crv12_306state", "crv13_m10_explicit_560", "crv13_mcelroy250_internal_ar2", M45)
ROOT = Path(__file__).resolve().parents[1]


def write_json(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def audit_assets(root: Path) -> tuple[dict[str, Any], LoadedCRResearchModel]:
    manifest = load_data_manifest()
    audit = {}
    for model_id in MODELS:
        entry = get_asset_entry(manifest, model_id)
        restored = root / entry["canonical_relpath"]
        provenance = restored.with_name("provenance.csv")
        provenance_sha = sha256_file(provenance)
        if provenance_sha != entry["provenance"]["sha256"]:
            raise ValueError(f"provenance SHA-256 mismatch for {model_id}")
        model = load_cr_research_model(model_id, asset_root=root)
        if model.resolution_mode != "explicit_asset_root":
            raise ValueError(f"explicit asset root required for {model_id}")
        data = model.dataset
        if len(data.processes) != model.entry["process_count"]:
            raise ValueError(f"registry process count differs from verified dataset for {model_id}")
        audit[model_id] = {
            "dataset_sha256": model.entry["dataset_sha256"],
            "provenance_sha256": provenance_sha,
            "levels": len(data.snapshot.levels),
            "radiative_transitions": len(data.snapshot.transitions),
            "kinetic_processes": dict(Counter(process.kind for process in data.processes)),
            "source_versions": {
                item.source_id: item.source_version for item in data.snapshot.sources
            },
            "source_summary": model.entry.get("source_summary"),
            "warnings": model.entry.get("scientific_warnings", []),
        }
    return audit, model


def resolved_study(
    strict: CRResearchResult,
    model: LoadedCRResearchModel,
    output: Path,
) -> tuple[dict[str, CRResearchResult], dict[str, float]]:
    params = strict.input.model_dump()
    conditions = {
        "strict-python": params,
        "fine-pixels": {**params, "pixel_count": strict.input.pixel_count * 2},
        "wider-instrument": {**params, "instrument_fwhm_nm": 0.45},
        "quasineutral": {**params, "mode": "quasineutral", "ne_m3": None},
    }
    results = {}
    for label, condition in conditions.items():
        result = run_cr_research_spectrum(CRResearchRequest.model_validate(condition), loaded=model)
        path = output / f"{label}.json"
        with path.open("x", encoding="utf-8") as stream:
            stream.write(result.model_dump_json() + "\n")
        results[label] = result
        print(label, result.applicability_status, flush=True)
    strict_python = results["strict-python"]
    if strict.model_dump(exclude={"timings_s"}) != strict_python.model_dump(exclude={"timings_s"}):
        raise ValueError("CLI and Python results differ")
    for key in ("fine-pixels", "wider-instrument"):
        other = results[key]
        if (
            other.condition_identity != strict.condition_identity
            or other.observation_identity == strict.observation_identity
            or other.populations_m3 != strict.populations_m3
            or other.theory_wavelength_nm != strict.theory_wavelength_nm
            or other.theory_radiance_W_m2_sr_nm != strict.theory_radiance_W_m2_sr_nm
        ):
            raise ValueError(f"instrument-only change altered the physical source: {key}")
    coarse = np.asarray(strict.instrument_expected_counts)
    fine = np.asarray(results["fine-pixels"].instrument_expected_counts).reshape(-1, 2).sum(axis=1)
    peak = float(np.max(coarse))
    if peak <= 0 or not np.allclose(coarse, fine, rtol=1e-9, atol=peak * 1e-10):
        raise ValueError("fine-pixel counts do not integrate back to coarse-pixel counts")
    if results["wider-instrument"].instrument_expected_counts == strict.instrument_expected_counts:
        raise ValueError("instrument FWHM change did not change the observation")
    return results, {
        "fwhm_pixels": strict.input.instrument_fwhm_nm
        * strict.input.pixel_count
        / (strict.input.max_nm - strict.input.min_nm),
        "coarse_total_counts": float(coarse.sum()),
        "fine_total_counts": float(fine.sum()),
        "pixel_rebin_max_abs_count_difference": float(np.max(np.abs(coarse - fine))),
    }


def verified_scan_row(
    index_path: Path, row: dict[str, Any], assets: dict[str, Any]
) -> dict[str, Any]:
    """Read plotted quantities from a hash-checked result with matching identities."""
    filename = row["file"]
    if not isinstance(filename, str) or Path(filename).name != filename or "\\" in filename:
        raise ValueError("scan result must be a filename within the index directory")
    path = (index_path.parent / filename).resolve()
    if path.parent != index_path.parent.resolve() or sha256_file(path) != row["sha256"]:
        raise ValueError(f"scan result hash or location mismatch: {filename}")
    result = json.loads(path.read_bytes())
    request = CRResearchRequest.model_validate(result["input"])
    model_id = request.model_id
    if model_id not in assets or row["model_id"] != model_id or result["model_id"] != model_id:
        raise ValueError(f"scan model mismatch: {filename}")
    expected = CRResearchRequest(
        model_id=model_id, mode="fixed_ne", te_eV=request.te_eV, ne_m3=request.ne_m3,
        total_ar_m3=1e18, min_nm=200, max_nm=1100, pixel_count=4096,
        instrument_fwhm_nm=1.0, include_lines=True,
    )
    if (
        request.ne_m3 is None or request.te_eV not in TEMPERATURES
        or request.ne_m3 not in DENSITIES or request != expected
        or filename != scan_name(model_id, request.te_eV, request.ne_m3, 1.0)
    ):
        raise ValueError(f"scan condition mismatch: {filename}")
    digest = assets[model_id]["dataset_sha256"]
    if result["dataset_sha256"] != digest or row["dataset_sha256"] != digest:
        raise ValueError(f"scan dataset mismatch: {filename}")
    for field in (
        "input", "condition_identity", "observation_identity", "source_versions",
        "key_lines", "fractions", "applicability_status", "line_count",
    ):
        if row[field] != result[field]:
            raise ValueError(f"scan {field} mismatch: {filename}")
    if result["source_versions"] != assets[model_id]["source_versions"]:
        raise ValueError(f"scan source versions mismatch: {filename}")
    condition = condition_identity(
        model_id=model_id, dataset_sha256=digest, mode=request.mode,
        te_eV=request.te_eV, ne_m3=request.ne_m3, total_ar_m3=request.total_ar_m3,
    )
    observation = hashlib.sha256(
        f"cr-research/1:{digest}:{request.model_dump_json()}".encode()
    ).hexdigest()
    if result["condition_identity"] != condition or result["observation_identity"] != observation:
        raise ValueError(f"scan scientific identity mismatch: {filename}")
    return result


def plot(
    scan_index: Path,
    results: dict[str, CRResearchResult],
    assets: dict[str, Any],
    output: Path,
) -> dict[str, Any]:
    index = json.loads(scan_index.read_bytes())
    if (index["grid"]["temperature_eV"] != list(TEMPERATURES)
            or index["grid"]["electron_density_m3"] != list(DENSITIES)):
        raise ValueError("scan grid differs from the verified research grid")
    cases = {
        (item["model_id"], item["input"]["te_eV"], item["input"]["ne_m3"]): item
        for item in index["results"]
        if item["input"]["instrument_fwhm_nm"] == 1.0
    }
    temperatures = index["grid"]["temperature_eV"]
    densities = index["grid"]["electron_density_m3"]
    temp_cases = [cases[M45, temp, 1e18] for temp in temperatures]
    density_cases = [cases[M45, 1.0, density] for density in densities]
    comparison_cases = [cases[model, 1.5, 1e17] for model in (MODELS[1], M45)]
    verified = {
        item["file"]: verified_scan_row(scan_index, item, assets)
        for item in (*temp_cases, *density_cases, *comparison_cases)
    }
    model_spectra = [verified[item["file"]] for item in comparison_cases]
    temp_results = [verified[item["file"]] for item in temp_cases]
    density_results = [verified[item["file"]] for item in density_cases]
    style = json.loads(
        (ROOT / "docs/assets/academic_figure_style_20261030/profile.json").read_bytes(),
    )
    blue, orange, gray = (style["colors"][name] for name in ("blue", "orange", "gray"))
    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": style["sizes_pt"]["body"],
            "mathtext.fontset": "custom",
            "mathtext.rm": "Times New Roman",
            "mathtext.it": "Times New Roman:italic",
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "lines.linewidth": 0.75,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, axes = plt.subplots(3, 2, figsize=(150 / 25.4, 153 / 25.4), layout="constrained")
    source = results["strict-python"]
    for data, label, color, line in (
        (source, "Fixed density", blue, "-"),
        (results["quasineutral"], "Quasineutral", orange, "--"),
    ):
        axes[0, 0].plot(
            data.theory_wavelength_nm,
            data.theory_radiance_W_m2_sr_nm,
            label=label,
            color=color,
            linestyle=line,
        )
    axes[0, 0].set(
        xlabel="Vacuum wavelength (nm)", ylabel=r"Radiance (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)"
    )
    for ai, entries, xs in (
        (axes[0, 1], temp_results, temperatures),
        (axes[1, 0], density_results, densities),
    ):
        for name, label, color, line in (
            ("ArI_811p75", "Ar I 811.75 nm", blue, "o-"),
            ("ArII_480p74", "Ar II 480.74 nm", orange, "s--"),
        ):
            ys = [
                next(v["radiance_W_m2_sr"] for v in e["key_lines"] if v["name"] == name)
                for e in entries
            ]
            ai.semilogy(xs, ys, line, label=label, color=color, markersize=3)
        ai.set_ylabel(r"Line radiance (W m$^{-2}$ sr$^{-1}$)")
    axes[0, 1].set_xlabel(r"Electron temperature, $T_{\mathrm{e}}$ (eV)")
    axes[1, 0].set(xlabel=r"Electron density, $n_{\mathrm{e}}$ (m$^{-3}$)", xscale="log")
    for species, label, color, line in (
        ("ArI", "Ar I", blue, "o-"),
        ("ArII", "Ar II", orange, "s--"),
        ("ArIII", "Ar III", gray, "^:"),
    ):
        axes[1, 1].plot(
            temperatures,
            [e["fractions"][species] for e in temp_results],
            line,
            label=label,
            color=color,
            markersize=3,
        )
    axes[1, 1].set(
        xlabel=r"Electron temperature, $T_{\mathrm{e}}$ (eV)", ylabel="Charge-state fraction"
    )
    for label, color, line in (("strict-python", blue, "-"), ("wider-instrument", orange, "--")):
        row = results[label]
        axes[2, 0].plot(
            row.instrument_pixel_nm,
            row.instrument_expected_counts,
            line,
            color=color,
            label=f"{row.input.instrument_fwhm_nm:g} nm FWHM",
        )
    axes[2, 0].set(xlabel="Vacuum wavelength (nm)", ylabel="Simulated counts per pixel")
    for row, label, color, line in zip(
        model_spectra, ("M10", "McElroy45"), (blue, orange), ("-", "--"), strict=True
    ):
        x = np.asarray(row["theory_wavelength_nm"])
        y = np.asarray(row["theory_radiance_W_m2_sr_nm"])
        band = (x >= 479.5) & (x <= 481.5)
        axes[2, 1].plot(x[band], y[band], line, color=color, label=label)
    axes[2, 1].set(
        xlabel="Vacuum wavelength (nm)", ylabel=r"Radiance (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)"
    )
    for i, axis in enumerate(axes.flat):
        axis.text(1, 1.02, chr(ord("a") + i), transform=axis.transAxes, ha="right",
                  fontweight="bold")
        if i in (0, 4):
            axis.legend(frameon=False, loc="center", bbox_to_anchor=(0.56, 0.72), fontsize=8)
        else:
            axis.legend(frameon=False, loc="best", fontsize=8)
    for axis in (axes[0, 0], axes[2, 0], axes[2, 1]):
        axis.ticklabel_format(axis="y", style="sci", scilimits=(0, 0), useMathText=True)
    for extension in ("svg", "pdf", "png"):
        fig.savefig(output / f"ar-cr-study.{extension}", dpi=300)
    plt.close(fig)
    return {
        "scan_index_sha256": sha256_file(scan_index),
        "temperature_cases": temp_cases,
        "density_cases": density_cases,
        "model_comparison_cases": [cases[model, 1.5, 1e17] for model in (MODELS[1], M45)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--strict-cli", type=Path, required=True)
    parser.add_argument("--scan-index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    assets, model = audit_assets(args.asset_root)
    _, raw_hash = load_parsed_source(default_raw_path())
    write_json(
        args.output / "asset-audit.json", {"models": assets, "mcelroy_adf04_sha256": raw_hash}
    )
    strict = CRResearchResult.model_validate_json(args.strict_cli.read_bytes())
    results, pixels = resolved_study(strict, model, args.output)
    figure_inputs = plot(args.scan_index, results, assets, args.output)
    write_json(
        args.output / "study-index.json",
        {
            "strict_cli_sha256": sha256_file(args.strict_cli),
            "files": {label: sha256_file(args.output / f"{label}.json") for label in results},
            "instrument_consistency": pixels,
            "figure_inputs": figure_inputs,
        },
    )


if __name__ == "__main__":
    main()
