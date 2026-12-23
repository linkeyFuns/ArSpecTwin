"""P1-00 scientific baseline audit for instrument-aware identifiability research.

This script audits the historical ATM-03 dataset design and builds a controlled
single-factor matrix plus instrument/credibility/reliability summaries. It does
not modify production physics, solvers, tolerances or gates; all outputs remain
local E3 theoretical/synthetic artefacts.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import yaml

from arspectwin.forward import forward_spectrum
from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.instrument.general import GeneralSpectrometerModel, build_generic_silicon_oes_model
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.tau import synthetic_test_optical_depth

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "p1" / "p1_research_baseline_v0.1.0.yaml"
DEFAULT_ATM03_RUN = (
    ROOT / "outputs" / "atm03-aligned-theory-full-v0.1.0" / "runs" / "5df7a0ef05d8"
)
DEFAULT_INVERSION_RUN = (
    ROOT / "outputs" / "atm03-inversion-study-v0.1.0" / "runs" / "f3a4b5c6d7e8"
)
DEFAULT_BLIND_RUN = (
    ROOT / "outputs" / "atm03-blind-robustness-v0.1.0" / "runs" / "b5c6d7e8f9a0"
)
OUTPUT_BASE = ROOT / "outputs" / "p1-baseline-audit-v0.1.0"


@dataclasses.dataclass(frozen=True)
class _P1RadianceSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any
    component_tag: str = "p1-baseline-audit"


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected mapping in {path}")
    return payload


def _finite_csv_cell(label: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite value in CSV field {label}: {number}")
        return repr(number)
    text = str(value)
    if "\n" in text or "\r" in text:
        raise ValueError(f"newline in CSV field {label}")
    return text


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing to write empty CSV: {path}")
    columns = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in rows:
            missing = [key for key in columns if key not in row]
            if missing:
                raise ValueError(f"missing CSV columns {missing} for {path}")
            writer.writerow([_finite_csv_cell(key, row[key]) for key in columns])


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False,
    )
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def _optional_float(text: Any) -> float | None:
    if text is None:
        return None
    value = str(text).strip()
    if not value:
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite numeric value: {text}")
    return number


def _read_sample_index(run_dir: Path) -> list[dict[str, str]]:
    path = run_dir / "sample_index.csv"
    if not path.is_file():
        raise FileNotFoundError(f"ATM-03 sample_index.csv missing: {path}")
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if len(rows) != 144:
        raise ValueError(f"expected 144 ATM-03 sample rows, got {len(rows)}")
    return rows


def _inventory_density(row: dict[str, str]) -> float:
    neutral = _optional_float(row.get("neutral_argon_density_m3"))
    total = _optional_float(row.get("total_argon_m3"))
    value = neutral if neutral is not None else total
    if value is None or value <= 0.0:
        raise ValueError(f"missing positive argon inventory for {row.get('sample_id')}")
    return value


def classify_physical_feasibility(
    row: dict[str, Any], config: dict[str, Any],
) -> dict[str, Any]:
    domain = config["model_domain"]
    te = float(row["electron_temperature_eV"])
    ne = float(row["electron_density_m3"])
    inventory = _inventory_density(row)
    ratio = ne / inventory
    bounds = config["physical_feasibility"]
    physical_max = float(bounds["physical_feasible_max_ne_over_inventory"])
    conditioned_max = float(bounds["conditioned_max_ne_over_inventory"])
    te_min = float(domain["temperature_min_eV"])
    te_max = float(domain["temperature_max_eV"])
    ne_min = float(domain["density_min_m3"])
    ne_max = float(domain["density_max_m3"])
    in_domain = te_min <= te <= te_max and ne_min <= ne <= ne_max
    reasons: list[str] = []
    if not in_domain:
        category = "outside_model_applicability"
        reasons.append("outside_declared_temperature_or_density_domain")
    elif ratio <= physical_max:
        category = "physical_feasible"
        reasons.append("ne_not_above_declared_argon_inventory")
    elif ratio <= conditioned_max:
        category = "conditioned_external_electron_density"
        reasons.append("external_ne_above_inventory_within_one_decade")
    else:
        category = "nonphysical_limit"
        reasons.append("external_ne_above_inventory_by_more_than_one_decade")
    return {
        "sample_id": str(row["sample_id"]),
        "layer": str(row["layer"]),
        "split": str(row["split"]),
        "electron_temperature_eV": te,
        "electron_density_m3": ne,
        "argon_inventory_m3": inventory,
        "ne_over_argon_inventory": ratio,
        "within_model_applicability": in_domain,
        "physical_feasibility_category": category,
        "reasons": ";".join(reasons),
    }


def _physical_group_key(row: dict[str, str], fields: list[str]) -> str:
    return "|".join(str(row.get(field, "")).strip() for field in fields)


def _group_order_key(seed: int, group_id: str, size: int) -> tuple[int, str]:
    digest = hashlib.sha256(f"{seed}|{group_id}".encode()).hexdigest()
    return (-size, digest)


def assign_group_isolated_split(
    rows: list[dict[str, str]],
    config: dict[str, Any],
) -> dict[str, Any]:
    policy = config["split_policy"]
    fields = [str(field) for field in policy["physical_group_fields"]]
    seed = int(policy["deterministic_seed"])
    fractions = {
        "train_fraction": float(policy["train_fraction"]),
        "validation_fraction": float(policy["validation_fraction"]),
    }
    group_sizes: dict[str, int] = {}
    for row in rows:
        group_id = _physical_group_key(row, fields)
        group_sizes[group_id] = group_sizes.get(group_id, 0) + 1
    total = float(len(rows))
    target = {
        "train": float(fractions["train_fraction"]) * total,
        "validation": float(fractions["validation_fraction"]) * total,
        "blind": (1.0 - float(fractions["train_fraction"])
                  - float(fractions["validation_fraction"])) * total,
    }
    current_counts = {"train": 0, "validation": 0, "blind": 0}
    group_to_split: dict[str, str] = {}
    order = sorted(
        group_sizes,
        key=lambda gid: _group_order_key(seed, gid, group_sizes[gid]),
    )
    candidates = list(order)
    if len(order) >= 3:
        group_to_split[order[-1]] = "blind"
        current_counts["blind"] += group_sizes[order[-1]]
        group_to_split[order[-2]] = "validation"
        current_counts["validation"] += group_sizes[order[-2]]
        candidates = list(order[:-2])
    for group_id in candidates:
        split_order = ("train", "validation", "blind")
        chosen = max(
            split_order,
            key=lambda split: (
                target[split] - current_counts[split],
                -split_order.index(split),
            ),
        )
        group_to_split[group_id] = chosen
        current_counts[chosen] += group_sizes[group_id]
    assigned = {
        str(row["sample_id"]): group_to_split[_physical_group_key(row, fields)]
        for row in rows
    }
    group_splits: dict[str, set[str]] = {}
    for row in rows:
        group_splits.setdefault(
            _physical_group_key(row, fields), set(),
        ).add(assigned[str(row["sample_id"])])
    leaking = sorted(group_id for group_id, splits in group_splits.items() if len(splits) > 1)
    split_counts = {
        split: sum(value == split for value in assigned.values())
        for split in ("train", "validation", "blind")
    }
    return {
        "group_fields": fields,
        "group_count": len(group_sizes),
        "split_counts": split_counts,
        "groups_spanning_splits": leaking,
        "group_isolated": not leaking,
    }


def _normalized_parameter_vector(row: dict[str, str]) -> np.ndarray:
    te = float(row["electron_temperature_eV"])
    ne = float(row["electron_density_m3"])
    return np.array([(te - 1.0) / 3.5, (math.log10(ne) - 15.0) / 7.0], dtype=np.float64)


def audit_split_isolation(
    rows: list[dict[str, str]], config: dict[str, Any],
) -> dict[str, Any]:
    policy = config["split_policy"]
    fields = [str(field) for field in policy["physical_group_fields"]]
    group_splits: dict[str, set[str]] = {}
    group_rows: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        group_id = _physical_group_key(row, fields)
        group_splits.setdefault(group_id, set()).add(str(row["split"]))
        group_rows.setdefault(group_id, []).append(row)
    spanning = {
        group_id: sorted(splits)
        for group_id, splits in group_splits.items() if len(splits) > 1
    }
    layer_splits: dict[str, dict[str, int]] = {}
    for row in rows:
        layer = str(row["layer"])
        split = str(row["split"])
        layer_splits.setdefault(layer, {"train": 0, "validation": 0, "blind": 0})
        layer_splits[layer][split] += 1
    blind_rows = [row for row in rows if row["split"] == "blind"]
    train_or_validation = [row for row in rows if row["split"] != "blind"]
    neighbor_rows: list[dict[str, Any]] = []
    for blind_row in blind_rows:
        layer = blind_row["layer"]
        vector = _normalized_parameter_vector(blind_row)
        candidates = [row for row in train_or_validation if row["layer"] == layer]
        if not candidates:
            continue
        distances = [
            (
                float(np.linalg.norm(vector - _normalized_parameter_vector(row))),
                row,
            )
            for row in candidates
        ]
        distance, nearest = min(distances, key=lambda item: item[0])
        neighbor_rows.append({
            "sample_id": str(blind_row["sample_id"]),
            "layer": layer,
            "nearest_non_blind_sample_id": str(nearest["sample_id"]),
            "nearest_non_blind_split": str(nearest["split"]),
            "normalized_distance": distance,
        })
    return {
        "current_split_group_fields": fields,
        "current_layer_split_counts": layer_splits,
        "current_groups_spanning_splits": spanning,
        "current_groups_spanning_split_count": len(spanning),
        "current_group_count": len(group_splits),
        "blind_cases_with_non_blind_neighbor_count": len(neighbor_rows),
        "blind_case_count": len(blind_rows),
        "blind_neighbors": neighbor_rows,
        "group_isolated_policy_preview": assign_group_isolated_split(rows, config),
        "note": (
            "Historical ATM-03 splits used sample_id hashing and are not physical "
            "group-isolated; the preview shows group-isolated assignment for future P1 data."
        ),
    }


def _build_instrument(spec: dict[str, Any]) -> GeneralSpectrometerModel:
    return build_generic_silicon_oes_model(
        exposure_s=float(spec["exposure_s"]),
        conversion_counts_m2_sr_per_joule=float(spec["conversion_counts_m2_sr_per_joule"]),
        ilsf_fwhm_m=float(spec["ilsf_fwhm_nm"]) * 1e-9,
        dark_rate_counts_s=float(spec["dark_rate_counts_s"]),
        read_noise_std_counts=float(spec["read_noise_std_counts"]),
        full_well_counts=float(spec["full_well_counts"]),
        wavelength_min_m=float(spec["wavelength_min_nm"]) * 1e-9,
        wavelength_max_m=float(spec["wavelength_max_nm"]) * 1e-9,
        pixel_count=int(spec["pixel_count"]),
        adc_bits=int(spec["adc_bits"]),
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def instrument_sampling_metrics(
    spec: dict[str, Any], instrument: GeneralSpectrometerModel,
) -> dict[str, Any]:
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    spacing_nm = np.diff(edges) * 1e9
    fwhm_nm = float(spec["ilsf_fwhm_nm"])
    mean_spacing = float(np.mean(spacing_nm))
    samples_per_fwhm = fwhm_nm / mean_spacing
    return {
        "model_id": str(spec["model_id"]),
        "wavelength_min_nm": float(spec["wavelength_min_nm"]),
        "wavelength_max_nm": float(spec["wavelength_max_nm"]),
        "pixel_count": int(spec["pixel_count"]),
        "ilsf_fwhm_nm": fwhm_nm,
        "mean_pixel_spacing_nm": mean_spacing,
        "min_pixel_spacing_nm": float(np.min(spacing_nm)),
        "max_pixel_spacing_nm": float(np.max(spacing_nm)),
        "samples_per_fwhm": samples_per_fwhm,
        "sampling_ratio_min": float(spec["sampling_ratio_min"]),
        "sampling_adequate": bool(samples_per_fwhm >= float(spec["sampling_ratio_min"])),
    }


def _reference_counts_for_instrument(
    dataset: Any,
    steady: Any,
    instrument: GeneralSpectrometerModel,
    *,
    line_of_sight_m: float,
) -> dict[str, Any]:
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=float(edges[0]),
        upper_m=float(edges[-1]),
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=float(np.max(np.asarray(instrument.ilsf_fwhm_m))),
    )
    spectra = compute_atm01_spectra(
        dataset,
        steady.state_ids,
        steady.population_m3,
        wavelength_m,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    mixed = spectra.mixed
    source = _P1RadianceSource(
        wavelength_m=np.asarray(spectra.wavelength_m, dtype=np.float64),
        spectral_density_W_m2_sr_m=np.asarray(
            mixed.spectral_density_W_m2_sr_m, dtype=np.float64,
        ),
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=mixed.photon_energy_convention,
    )
    grid = SpectralGridDeclaration(
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=mixed.photon_energy_convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE,
    )
    spectrum = spectrum_v2(source, grid=grid)
    tau = synthetic_test_optical_depth(
        spectra.wavelength_m,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=0.0,
        source_id="p1-baseline-audit-zero-tau",
        confirm_test_only=True,
    )
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument, rng=None)
    observation = forward.instrument_observation
    if observation is None:
        raise ValueError("reference forward produced no instrument observation")
    counts = np.asarray(observation.expected_linear_counts, dtype=np.float64)
    pixel_centers_nm = np.asarray(observation.pixel_centers_m, dtype=np.float64) * 1e9
    in_visible_band = (pixel_centers_nm >= 740.0) & (pixel_centers_nm <= 860.0)
    band_counts = counts[in_visible_band]
    if band_counts.size == 0:
        band_counts = counts
    peak = float(np.max(band_counts))
    return {
        "source_grid_points": int(np.asarray(wavelength_m).size),
        "expected_counts_sum": float(np.sum(counts)),
        "expected_counts_peak": peak,
        "pixels_above_half_peak_in_740_860nm": int(np.count_nonzero(band_counts >= 0.5 * peak)),
        "pixels_in_740_860nm": int(band_counts.size),
    }


def audit_instruments(
    config: dict[str, Any],
    dataset: Any,
    steady: Any,
    reference: dict[str, Any],
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for name, spec in config["instruments"].items():
        instrument = _build_instrument(spec)
        metrics = instrument_sampling_metrics(spec, instrument)
        metrics["reference_case_forward"] = _reference_counts_for_instrument(
            dataset,
            steady,
            instrument,
            line_of_sight_m=float(reference["line_of_sight_m"]),
        )
        results[name] = metrics
    return results


def _credibility_summary(
    run_dir: Path, sample_rows: list[dict[str, str]],
) -> dict[str, Any]:
    line_path = run_dir / "line_radiances.csv"
    if not line_path.is_file():
        raise FileNotFoundError(f"line_radiances.csv missing: {line_path}")
    layer_by_sample = {row["sample_id"]: row["layer"] for row in sample_rows}
    per_sample: dict[str, dict[str, float]] = {}
    with line_path.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            sample_id = row["sample_id"]
            radiance = float(row["integrated_line_radiance_W_m2_sr"])
            cred = str(row["label_mask"]).strip().lower() == "true"
            entry = per_sample.setdefault(sample_id, {
                "credible_radiance": 0.0,
                "total_radiance": 0.0,
                "credible_lines": 0.0,
                "masked_lines": 0.0,
            })
            entry["total_radiance"] += radiance
            if cred:
                entry["credible_radiance"] += radiance
                entry["credible_lines"] += 1
            else:
                entry["masked_lines"] += 1
    per_layer: dict[str, list[dict[str, float]]] = {}
    for sample_id, entry in per_sample.items():
        layer = layer_by_sample.get(sample_id, "unknown")
        total = entry["total_radiance"]
        fraction = entry["credible_radiance"] / total if total > 0.0 else 0.0
        per_layer.setdefault(layer, []).append({
            "sample_id": sample_id,
            **entry,
            "credible_radiance_fraction": fraction,
            "masked_radiance_fraction": 1.0 - fraction,
        })
    summary: dict[str, Any] = {}
    for layer, entries in sorted(per_layer.items()):
        fractions = [item["credible_radiance_fraction"] for item in entries]
        masked = [item["masked_radiance_fraction"] for item in entries]
        summary[layer] = {
            "sample_count": len(entries),
            "mean_credible_radiance_fraction": float(np.mean(fractions)),
            "min_credible_radiance_fraction": float(np.min(fractions)),
            "max_credible_radiance_fraction": float(np.max(fractions)),
            "mean_masked_radiance_fraction": float(np.mean(masked)),
            "max_masked_radiance_fraction": float(np.max(masked)),
            "mean_credible_line_count": float(np.mean(
                [item["credible_lines"] for item in entries]
            )),
            "mean_masked_line_count": float(np.mean(
                [item["masked_lines"] for item in entries]
            )),
        }
    return summary


def _reliability_calibration(inversion_run: Path, blind_run: Path) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "note": (
            "Read-only aggregation of prior local ATM-03 synthetic runs; no gate "
            "thresholds were relaxed. Evidence remains E3."
        ),
        "sources": {},
    }
    inversion_csv = inversion_run / "inversion_results.csv"
    if not inversion_csv.is_file():
        raise FileNotFoundError(f"required local inversion run missing: {inversion_csv}")
    if inversion_csv.is_file():
        rows = list(csv.DictReader(inversion_csv.open(encoding="utf-8")))
        same = [row for row in rows if row["mode"] == "same_model"]
        cross = [row for row in rows if row["mode"] != "same_model"]
        summary["sources"]["inversion_results"] = str(inversion_csv.relative_to(ROOT))
        summary["same_model_cases"] = {
            "case_count": len(same),
            "converged": sum(row["status"] == "converged" for row in same),
            "caution_clustered_signs": sum(
                "clustered_residual_signs" in row["caution_reasons"] for row in same
            ),
            "engine_accepted": sum(
                str(row["accepted"]).lower() == "true" for row in same
            ),
        }
        summary["cross_model_cases"] = [
            {
                "case_id": row["case_id"],
                "status": row["status"],
                "temperature_relative_error": _optional_float(row["temperature_relative_error"]),
                "density_relative_error": _optional_float(row["density_relative_error"]),
                "reliability_verdict": row["reliability_verdict"],
                "engine_accepted": str(row["accepted"]).lower() == "true",
            }
            for row in cross
        ]
    blind_csv = blind_run / "blind_robustness_results.csv"
    if not blind_csv.is_file():
        raise FileNotFoundError(f"required local blind run missing: {blind_csv}")
    if blind_csv.is_file():
        rows = list(csv.DictReader(blind_csv.open(encoding="utf-8")))
        summary["sources"]["blind_robustness_results"] = str(blind_csv.relative_to(ROOT))
        groups: dict[str, dict[str, Any]] = {}
        for row in rows:
            group = row["study_group"]
            entry = groups.setdefault(group, {
                "case_count": 0,
                "converged": 0,
                "engine_accepted": 0,
                "rejected": 0,
                "caution": 0,
                "max_temperature_relative_error": None,
                "max_density_relative_error": None,
            })
            entry["case_count"] += 1
            entry["converged"] += int(row["status"] == "converged")
            entry["engine_accepted"] += int(str(row["engine_accepted"]).lower() == "true")
            entry["rejected"] += int(row["reliability_verdict"] == "rejected_unreliable_diagnostic")
            entry["caution"] += int(row["reliability_verdict"] == "caution_elevated_residuals")
            for field, key in (
                ("temperature_relative_error", "max_temperature_relative_error"),
                ("density_relative_error", "max_density_relative_error"),
            ):
                value = _optional_float(row[field])
                if value is not None:
                    current = entry[key]
                    entry[key] = value if current is None else max(current, value)
        summary["blind_group_counts"] = groups
    return summary


def _public_eedf_lines(
    loaded: Any,
    *,
    distribution_name: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    energy_gap_convention: str,
    case_id: str,
) -> dict[str, Any]:
    specs = build_atm02_distributions(reference_temperature_eV)
    distribution = next(item for item in specs if item.name == distribution_name)
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id=case_id,
        energy_gap_convention=energy_gap_convention,  # type: ignore[arg-type]
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=neutral_argon_density_m3,
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(650.0e-9, 1200.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    return {
        "distribution_name": distribution.name,
        "energy_gap_convention": energy_gap_convention,
        "neutral_argon_density_m3": neutral_argon_density_m3,
        "electron_density_m3": electron_density_m3,
        "mean_energy_eV": float(distribution.mean_energy_eV),
        "line_radiance_by_transition": dict(case.line_radiance_by_transition),
        "source_bindings": len(loaded.source_bindings),
    }


def _aligned_line_vector(
    dataset: Any,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    total_argon_m3: float,
) -> tuple[np.ndarray, list[str]]:
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        total_argon_m3=total_argon_m3,
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
    )
    visible = [
        row for row in table
        if row["species"] == "ArI"
        and "resonance_escape" not in str(row["transition_id"])
        and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
    ]
    visible.sort(key=lambda row: float(row["wavelength_nm"]))
    return (
        np.asarray(
            [float(row["integrated_line_radiance_W_m2_sr"]) for row in visible],
            dtype=np.float64,
        ),
        [str(row["transition_id"]) for row in visible],
    )


def _public_line_vector(
    loaded: Any,
    line_map: dict[str, float],
) -> tuple[np.ndarray, list[str]]:
    transitions = {
        item.transition_id: item
        for item in loaded.atomic_loaded.snapshot.transitions
        if item.transition_id in line_map
    }
    ordered = sorted(transitions.values(), key=lambda item: float(item.wavelength_nm))
    return (
        np.asarray([float(line_map[item.transition_id]) for item in ordered], dtype=np.float64),
        [str(item.transition_id) for item in ordered],
    )


def _aligned_p1_counts(
    dataset: Any,
    steady: Any,
    instrument: GeneralSpectrometerModel,
    *,
    tau_scale: float,
) -> np.ndarray:
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=float(edges[0]),
        upper_m=float(edges[-1]),
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=float(np.max(np.asarray(instrument.ilsf_fwhm_m))),
    )
    spectra = compute_atm01_spectra(
        dataset,
        steady.state_ids,
        steady.population_m3,
        wavelength_m,
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    source = _P1RadianceSource(
        wavelength_m=np.asarray(spectra.wavelength_m, dtype=np.float64),
        spectral_density_W_m2_sr_m=np.asarray(
            spectra.mixed.spectral_density_W_m2_sr_m, dtype=np.float64,
        ),
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=spectra.mixed.photon_energy_convention,
    )
    grid = SpectralGridDeclaration(
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=spectra.mixed.photon_energy_convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE,
    )
    spectrum = spectrum_v2(source, grid=grid)
    tau = synthetic_test_optical_depth(
        spectra.wavelength_m,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=tau_scale,
        source_id="p1-baseline-audit-tau-factor",
        confirm_test_only=True,
    )
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument, rng=None)
    observation = forward.instrument_observation
    if observation is None:
        raise ValueError("aligned P1 forward produced no instrument observation")
    return np.asarray(observation.expected_linear_counts, dtype=np.float64)


def single_factor_matrix(
    config: dict[str, Any],
    dataset: Any,
    instrument_p1: GeneralSpectrometerModel,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar_default = float(reference["total_argon_m3"])
    baseline_public = next(
        case for case in config["single_factor_matrix"]["cases"]
        if case["case_id"] == "baseline_public_15state_maxwellian_atomic"
    )
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    public_cache: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    vectors: dict[str, np.ndarray] = {}
    transitions: dict[str, list[str]] = {}
    for case in config["single_factor_matrix"]["cases"]:
        case_id = str(case["case_id"])
        model = str(case["model"])
        n_ar = float(case["neutral_argon_density_m3"])
        if model == "public_ar1_15state_eedf":
            public_data = _public_eedf_lines(
                loaded,
                distribution_name=str(case["distribution_family"]),
                reference_temperature_eV=te,
                electron_density_m3=ne,
                neutral_argon_density_m3=n_ar,
                energy_gap_convention=str(case["energy_gap_convention"]),
                case_id=case_id,
            )
            vector, ids = _public_line_vector(
                loaded, public_data["line_radiance_by_transition"],
            )
            public_cache[case_id] = public_data
            transitions[case_id] = ids
        elif model == "aligned_23state_nominal":
            vector, ids = _aligned_line_vector(
                dataset,
                electron_temperature_eV=te,
                electron_density_m3=ne,
                total_argon_m3=n_ar,
            )
            transitions[case_id] = ids
        elif model == "aligned_23state_rate_mismatch":
            assumptions = dataclasses.replace(
                ATM01Assumptions(),
                ionization_scale=float(case["ionization_scale"]),
                stepwise_ionization_scale=float(case["stepwise_ionization_scale"]),
                tbr_scale=float(case["tbr_scale"]),
                tbr_mode=str(case["tbr_mode"]),
            ).validated()
            dataset_rate = build_atm01_dataset(assumptions)
            vector, ids = _aligned_line_vector(
                dataset_rate,
                electron_temperature_eV=te,
                electron_density_m3=ne,
                total_argon_m3=n_ar,
            )
            transitions[case_id] = ids
        else:
            raise ValueError(f"unsupported single-factor model: {model}")
        vectors[case_id] = vector
        rows.append({
            "case_id": case_id,
            "model": model,
            "baseline_case_id": str(baseline_public["case_id"])
            if model == "public_ar1_15state_eedf" else "baseline_aligned_23state_nominal",
            "distribution_family": str(case.get("distribution_family", "")),
            "energy_gap_convention": str(case.get("energy_gap_convention", "")),
            "neutral_argon_density_m3": n_ar,
            "electron_temperature_eV": te,
            "electron_density_m3": ne,
            "line_count": int(vector.size),
            "line_radiance_sum_W_m2_sr": float(np.sum(vector)),
            "transition_ids_match": False,
            "total_signal_ratio": None,
            "fixed_relative_l2": None,
            "normalized_shape_relative_l2": None,
            "comparison_basis": "",
        })
    row_by_id = {row["case_id"]: row for row in rows}
    aligned_ids = transitions["baseline_aligned_23state_nominal"]
    public_ids = transitions["baseline_public_15state_maxwellian_atomic"]
    row_by_id["baseline_aligned_23state_nominal"]["transition_ids_match"] = (
        aligned_ids == public_ids
    )
    aligned_base = vectors["baseline_aligned_23state_nominal"]
    for case_id in ("factor_aligned_rate_ion_scale3_tbr10", "factor_aligned_neutral_density_high"):
        metrics = signal_response(aligned_base, vectors[case_id])
        row_by_id[case_id].update({
            "transition_ids_match": transitions[case_id] == aligned_ids,
            "total_signal_ratio": float(metrics["total_signal_ratio"]),
            "fixed_relative_l2": float(metrics["fixed_relative_l2"]),
            "normalized_shape_relative_l2": float(metrics["normalized_shape_relative_l2"]),
            "comparison_basis": "same_aligned_23state_common_ArI_4p_lines",
        })
    public_base = vectors["baseline_public_15state_maxwellian_atomic"]
    for case_id in (
        "factor_public_eedf_druyvesteyn",
        "factor_public_eedf_bimaxwellian",
        "factor_public_gap_nominal_threshold",
    ):
        metrics = signal_response(public_base, vectors[case_id])
        row_by_id[case_id].update({
            "transition_ids_match": transitions[case_id] == public_ids,
            "total_signal_ratio": float(metrics["total_signal_ratio"]),
            "fixed_relative_l2": float(metrics["fixed_relative_l2"]),
            "normalized_shape_relative_l2": float(metrics["normalized_shape_relative_l2"]),
            "comparison_basis": "same_public_15state_common_ArI_lines",
        })
    cross_metrics = signal_response(public_base, aligned_base)
    row_by_id["baseline_aligned_23state_nominal"].update({
        "total_signal_ratio": float(cross_metrics["total_signal_ratio"]),
        "fixed_relative_l2": float(cross_metrics["fixed_relative_l2"]),
        "normalized_shape_relative_l2": float(cross_metrics["normalized_shape_relative_l2"]),
        "comparison_basis": "public_15state_vs_aligned_23state_combined_topology_rate_reference",
    })
    tau_cfg = config["single_factor_matrix"]["optical_depth_factor"]
    steady_ref = solve_atm01_steady(
        dataset,
        electron_temperature_eV=te,
        electron_density_m3=ne,
        total_argon_m3=n_ar_default,
    )
    counts_tau0 = _aligned_p1_counts(
        dataset, steady_ref, instrument_p1, tau_scale=0.0,
    )
    counts_tau = _aligned_p1_counts(
        dataset,
        steady_ref,
        instrument_p1,
        tau_scale=float(tau_cfg["tau_scale"]),
    )
    dark = 0.2
    tau_metrics = signal_response(counts_tau0, counts_tau, dark=dark)
    optical_depth_summary = {
        "case_id": str(tau_cfg["case_id"]),
        "baseline": str(tau_cfg["baseline"]),
        "tau_scale": float(tau_cfg["tau_scale"]),
        "instrument": "p1_visible_nir",
        "metric_basis": "expected_instrument_counts_minus_declared_dark",
        "total_signal_ratio": float(tau_metrics["total_signal_ratio"]),
        "fixed_relative_l2": float(tau_metrics["fixed_relative_l2"]),
        "normalized_shape_relative_l2": float(tau_metrics["normalized_shape_relative_l2"]),
        "note": str(tau_cfg["note"]),
    }
    return rows, optical_depth_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--atm03-run", type=Path, default=DEFAULT_ATM03_RUN)
    parser.add_argument("--inversion-run", type=Path, default=DEFAULT_INVERSION_RUN)
    parser.add_argument("--blind-run", type=Path, default=DEFAULT_BLIND_RUN)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = OUTPUT_BASE / "runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"P1 baseline audit run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _load_yaml(config_path)
    if config.get("evidence_level") != "E3":
        raise ValueError("P1 baseline config must declare E3")
    atm03_run = arguments.atm03_run.resolve()
    started = time.perf_counter()
    sample_rows = _read_sample_index(atm03_run)
    verification_path = atm03_run / "verification.json"
    verification_bytes = verification_path.read_bytes()
    verification = json.loads(verification_bytes.decode("utf-8"))
    if verification.get("frozen_contract_v2_blob") != "7a450905fba892d1a7f920458a69256384c46160":
        raise ValueError("ATM-03 verification frozen contract blob mismatch")
    expected_sha = str(config["input_atm03"]["verification_sha256"])
    actual_sha = hashlib.sha256(verification_bytes).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError(
            f"ATM-03 verification SHA-256 mismatch: {actual_sha} != {expected_sha}"
        )
    expected_run_id = str(config["input_atm03"]["run_id"])
    if verification.get("run_id") not in (None, expected_run_id):
        raise ValueError("ATM-03 verification run_id does not match P1 input config")
    output_dir.mkdir(parents=True, exist_ok=False)
    feasibility_rows = [
        classify_physical_feasibility(row, config) for row in sample_rows
    ]
    _write_csv(output_dir / "physical_feasibility_audit.csv", feasibility_rows)
    feasibility_counts: dict[str, int] = {}
    for row in feasibility_rows:
        key = str(row["physical_feasibility_category"])
        feasibility_counts[key] = feasibility_counts.get(key, 0) + 1
    split_audit = audit_split_isolation(sample_rows, config)
    _write_json(output_dir / "split_isolation_audit.json", split_audit)
    reference = config["reference_case"]
    dataset = build_atm01_dataset()
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=float(reference["electron_temperature_eV"]),
        electron_density_m3=float(reference["electron_density_m3"]),
        total_argon_m3=float(reference["total_argon_m3"]),
    )
    instrument_audit = audit_instruments(config, dataset, steady, reference)
    _write_json(output_dir / "instrument_audit.json", instrument_audit)
    p1_instrument = _build_instrument(config["instruments"]["p1_visible_nir"])
    factor_rows, optical_depth_summary = single_factor_matrix(
        config, dataset, p1_instrument,
    )
    _write_csv(output_dir / "single_factor_matrix.csv", factor_rows)
    _write_json(output_dir / "optical_depth_factor.json", optical_depth_summary)
    credibility = _credibility_summary(atm03_run, sample_rows)
    _write_json(output_dir / "credibility_mask_audit.json", credibility)
    reliability = _reliability_calibration(
        arguments.inversion_run.resolve(), arguments.blind_run.resolve(),
    )
    _write_json(output_dir / "reliability_calibration.json", reliability)
    elapsed = time.perf_counter() - started
    summary = {
        "study_id": str(config["study_id"]),
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "layer_d": "BLOCKED",
        "m2_eedf": "unreviewed",
        "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
        "atm03_run": {
            "path": str(atm03_run.relative_to(ROOT)),
            "config_sha256": verification.get("config_sha256"),
            "case_count": verification.get("case_count"),
            "split_counts": verification.get("split_counts"),
        },
        "physical_feasibility_counts": feasibility_counts,
        "split_isolation": split_audit,
        "instrument_audit": instrument_audit,
        "credibility_mask_audit": credibility,
        "single_factor_matrix": factor_rows,
        "optical_depth_factor": optical_depth_summary,
        "reliability_calibration": reliability,
        "total_elapsed_s": elapsed,
        "model_identity_reference": str(reference["model_family"]),
    }
    _write_json(output_dir / "baseline_audit_summary.json", summary)
    _write_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "atm03_run": str(atm03_run.relative_to(ROOT)),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "physical_feasibility_counts": feasibility_counts,
        "split_groups_spanning": split_audit["current_groups_spanning_split_count"],
        "instrument_sampling": {
            name: {
                "samples_per_fwhm": item["samples_per_fwhm"],
                "sampling_adequate": item["sampling_adequate"],
            }
            for name, item in instrument_audit.items()
        },
        "single_factor_rows": len(factor_rows),
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
