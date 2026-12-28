# ruff: noqa: E501
"""Generate a local, frozen-node CR model parameter scan for research."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)

MODELS = ("crv12_306state", "crv13_m10_explicit_560", "crv13_mcelroy45_explicit_560")
TEMPERATURES = (1.0, 1.5, 2.0)
DENSITIES = (1e16, 1e17, 1e18)
WIDTHS = (0.2, 1.0)
VERSION = "r2.2-frozen-grid-scan/1"


def name(model: str, te: float, ne: float, width: float) -> str:
    return f"{model}-te{te:g}-ne{ne:.0e}-fwhm{width:g}.json"


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def emit(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def worker(model: str, root: Path, output: Path) -> None:
    loaded = load_cr_research_model(model, asset_root=root)
    if loaded.resolution_mode != "explicit_asset_root":
        raise ValueError("scan requires the explicit restored asset root")
    for te, ne in itertools.product(TEMPERATURES, DENSITIES):
        first = None
        for width in WIDTHS:
            request = CRResearchRequest(
                model_id=model, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=1e18,
                min_nm=200.0, max_nm=1100.0, pixel_count=4096, instrument_fwhm_nm=width,
                include_lines=True,
            )
            result = run_cr_research_spectrum(request, loaded=loaded)
            if not result.lines or any(value is False for value in result.solver_acceptance.values()):
                raise ValueError(f"missing spectrum or numerical failure: {model}, {te:g}, {ne:g}")
            if result.production_admission or not result.research_only:
                raise ValueError("scan requires the registered research-only model")
            if first is not None and (
                first.condition_identity != result.condition_identity
                or first.observation_identity == result.observation_identity
                or first.theory_radiance_W_m2_sr_nm != result.theory_radiance_W_m2_sr_nm
            ):
                raise ValueError("instrument width altered the fixed physical condition or source")
            path = output / name(model, te, ne, width)
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(result.model_dump_json() + "\n")
            print(model, te, ne, width, result.applicability_status, flush=True)
            first = result


def positive_delta(a: float, b: float) -> dict[str, float | None]:
    return {"absolute": b - a, "relative_to_first": (b / a - 1) if a > 0 else None}


def generate_index(output: Path, commit: str) -> None:
    rows = []
    minimal = {}
    for model, te, ne, width in itertools.product(MODELS, TEMPERATURES, DENSITIES, WIDTHS):
        path = output / name(model, te, ne, width)
        result = json.loads(path.read_bytes())
        wavelengths = np.asarray(result["theory_wavelength_nm"], dtype=float)
        radiance = np.asarray(result["theory_radiance_W_m2_sr_nm"], dtype=float)
        counts = np.asarray(result["instrument_expected_counts"], dtype=float)
        if (len(result["lines"]) != result["line_count"] or not np.isfinite(radiance).all()
                or not np.isfinite(counts).all() or np.any(radiance < 0) or np.any(counts < 0)):
            raise ValueError(f"invalid arrays or incomplete line list: {path}")
        key = (model, te, ne, width)
        compact = {field: result[field] for field in (
            "instrument_pixel_nm", "visible_line_radiance_W_m2_sr", "fractions",
            "applicability_status", "key_lines",
        )}
        minimal[key] = (wavelengths, radiance, counts, compact)
        rows.append({
            "file": path.name, "sha256": digest(path), "bytes": path.stat().st_size,
            "model_id": model, "dataset_sha256": result["dataset_sha256"], "input": result["input"],
            "condition_identity": result["condition_identity"], "observation_identity": result["observation_identity"],
            "source_versions": result["source_versions"], "temperature_evaluation": result["temperature_evaluation"],
            "applicability_basis": result["applicability_basis"], "applicability_status": result["applicability_status"],
            "truncation_passed": result["truncation_passed"], "failed_criteria": result["failed_criteria"],
            "observed_truncation_differences": result["observed_truncation_differences"],
            "warnings": result["warnings"], "solver_acceptance": result["solver_acceptance"],
            "fractions": result["fractions"], "key_lines": result["key_lines"], "line_count": result["line_count"],
            "visible_line_radiance_W_m2_sr": result["visible_line_radiance_W_m2_sr"],
        })
    comparisons = []
    sensitivity = []
    for te, ne, width in itertools.product(TEMPERATURES, DENSITIES, WIDTHS):
        for a, b in itertools.combinations(MODELS, 2):
            xa, ya, ca, ra = minimal[a, te, ne, width]
            xb, yb, cb, rb = minimal[b, te, ne, width]
            if not np.array_equal(xa, xb) or ra["instrument_pixel_nm"] != rb["instrument_pixel_nm"]:
                raise ValueError("comparison coordinates differ")
            shape_source = float(np.abs(ya / ya.sum() - yb / yb.sum()).sum() / 2)
            shape_instrument = float(np.abs(ca / ca.sum() - cb / cb.sum()).sum() / 2)
            comparisons.append({
                "te_eV": te, "ne_m3": ne, "fwhm_nm": width, "ordered_models": [a, b],
                "source_normalized_total_variation": shape_source,
                "instrument_normalized_total_variation": shape_instrument,
                "visible_radiance": positive_delta(ra["visible_line_radiance_W_m2_sr"], rb["visible_line_radiance_W_m2_sr"]),
                "fractions_absolute_difference": {key: rb["fractions"][key] - ra["fractions"][key] for key in ("ArI", "ArII", "ArIII")},
                "quality": [ra["applicability_status"], rb["applicability_status"]],
            })
    for model, width in itertools.product(MODELS, WIDTHS):
        for axis, values in (("te_eV", TEMPERATURES), ("ne_m3", DENSITIES)):
            fixed_values = DENSITIES if axis == "te_eV" else TEMPERATURES
            for fixed in fixed_values:
                for x0, x1 in zip(values, values[1:], strict=False):
                    te0, ne0 = (x0, fixed) if axis == "te_eV" else (fixed, x0)
                    te1, ne1 = (x1, fixed) if axis == "te_eV" else (fixed, x1)
                    r0 = minimal[model, te0, ne0, width][3]
                    r1 = minimal[model, te1, ne1, width][3]
                    k0 = {row["name"]: row["radiance_W_m2_sr"] for row in r0["key_lines"]}
                    k1 = {row["name"]: row["radiance_W_m2_sr"] for row in r1["key_lines"]}
                    sensitivity.append({
                        "model_id": model, "axis": axis, "from": x0, "to": x1,
                        "fixed_value": fixed, "fwhm_nm": width,
                        "visible_radiance": positive_delta(r0["visible_line_radiance_W_m2_sr"], r1["visible_line_radiance_W_m2_sr"]),
                        "key_line_radiances": {key: positive_delta(k0[key], k1[key]) for key in k0 if k0[key] is not None and k1.get(key) is not None},
                        "quality": [r0["applicability_status"], r1["applicability_status"]],
                    })
    emit(output / "scan-index.json", {
        "version": VERSION, "base_code_commit": commit, "scan_script_sha256": digest(Path(__file__)), "purpose": "research only; no experimental uncertainty or production admission",
        "grid": {"temperature_eV": TEMPERATURES, "electron_density_m3": DENSITIES, "instrument_fwhm_nm": WIDTHS,
                 "total_ar_m3": 1e18, "vacuum_band_nm": [200, 1100], "instrument_pixels": 4096},
        "uncertainty_evidence": {
            "same_source_truncation": "per-condition observed_truncation_differences where available",
            "data_source_change": "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json",
            "continuous_temperature_interpolation": "not applicable to frozen nodes; off-grid study evaluated separately",
            "experimental_uncertainty": "not estimated",
        },
        "limitations": ["0.2 nm FWHM is undersampled at 4096 pixels over 900 nm",
                        "differences represent theoretical model and numerical sensitivity, not experimental uncertainty",
                        "same-source truncation, source sensitivity and temperature interpolation are separate evidence"],
        "results": rows, "pairwise_model_comparisons": comparisons, "adjacent_parameter_sensitivity": sensitivity,
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker", choices=MODELS)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.asset_root, args.output)
        return
    args.output.mkdir(parents=True, exist_ok=False)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    for model in MODELS:
        subprocess.run([
            sys.executable, "-m", "scripts.r2_2_parameter_scan", "--worker", model,
            "--asset-root", str(args.asset_root), "--output", str(args.output),
        ], check=True)
    generate_index(args.output, commit)


if __name__ == "__main__":
    main()
