"""Generate the ATM-03 theoretical spectral pilot dataset from its YAML config.

The pilot contains 72 synthetic E2/E3 cases: 24 aligned 23-state Te-ne cases,
24 independent-TBR charge-rate sensitivity cases, and 24 public Ar I 15-state
EEDF-shape cases. All outputs go to an independent local run directory; no raw
or restricted data are copied into the repository.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import itertools
import json
import math
import re
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import yaml

from arspectwin.forward import forward_spectrum
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    build_atm01_instrument,
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)
from arspectwin.simulate.ar_eedf_theory import (
    atomic_line_radiances,
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.ar_numerical_audit import (
    SteadyAuditThresholds,
    audit_steady_convergence,
    independent_equilibrated_matrix_solution,
)
from arspectwin.simulate.coupled_cr_experiment import evaluate_coupled_cr_experiment
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.tau import synthetic_test_optical_depth

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "datasets" / "atm03_aligned_theory_pilot_v0.1.0.yaml"
RUN_ID_RE = re.compile(r"^[0-9a-f]{12}$")
ALIGNED_LAYER_FAMILIES = frozenset({
    "aligned_23state_maxwellian",
    "aligned_23state_charge_sensitivity",
})
EEDF_MODEL_FAMILY = "public_ar1_15state_eedf"


def _cell_text(item: Any) -> Any:
    if item is None:
        return ""
    if isinstance(item, (bool, np.bool_)):
        return "true" if bool(item) else "false"
    if isinstance(item, (int, np.integer)):
        return int(item)
    if isinstance(item, (float, np.floating)):
        numeric = float(item)
        if not math.isfinite(numeric):
            return ""
        return format(numeric, ".17g")
    return item


def _save_table(destination: Path, records: list[dict[str, Any]]) -> None:
    if not records:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    columns = list(records[0].keys())
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for record in records:
            writer.writerow([_cell_text(record.get(column)) for column in columns])


def _save_document(destination: Path, payload: Any) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False,
    )
    destination.write_text(rendered + "\n", encoding="utf-8", newline="\n")


@dataclasses.dataclass(frozen=True)
class _VacuumRadianceSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any


def load_pilot_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("pilot config must be a mapping")
    required = {
        "dataset_id", "status", "evidence_level", "model", "spectral_observation",
        "pilot_layers", "total_case_count", "sample_identity", "trusted_targets",
        "output", "pilot_acceptance",
    }
    missing = required - payload.keys()
    if missing:
        raise ValueError(f"pilot config missing keys: {sorted(missing)}")
    if not str(payload["dataset_id"]).startswith("atm03-aligned-theory-"):
        raise ValueError("unexpected ATM-03 dataset_id")
    if payload["status"] != "initialized_not_generated":
        raise ValueError("pilot config must start in initialized_not_generated state")
    return payload


def _deterministic_split(sample_id: str, seed: int, split_rule: dict[str, Any]) -> str:
    digest = hashlib.sha256(f"{seed}|{sample_id}".encode()).digest()
    fraction = int.from_bytes(digest[:8], "big") / float(2**64)
    train = float(split_rule["train_fraction"])
    validation = float(split_rule["validation_fraction"])
    if fraction < train:
        return "train"
    if fraction < train + validation:
        return "validation"
    return "blind"


def expand_pilot_cases(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Expand the Cartesian pilot layers into deterministic sample identities."""

    seed = int(config["sample_identity"]["deterministic_seed"])
    split_rule = config["sample_identity"]["split_rule"]
    identity_format = str(config["sample_identity"]["format"])
    expanded: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for layer in config["pilot_layers"]:
        name = str(layer["name"])
        model_family = str(layer["model_family"])
        factors = layer["factors"]
        overrides = dict(factors.get("assumption_overrides") or {})
        keys = [key for key in factors if key != "assumption_overrides"]
        combinations = list(itertools.product(*(factors[key] for key in keys)))
        if len(combinations) != int(layer["case_count"]):
            raise ValueError(
                f"layer {name} factor product {len(combinations)} != case_count"
            )
        for index, values in enumerate(combinations):
            factor_values = dict(zip(keys, values, strict=True))
            sample_id = identity_format.format(layer=name, index=index)
            if sample_id in seen_ids:
                raise ValueError(f"duplicate sample_id: {sample_id}")
            seen_ids.add(sample_id)
            expanded.append({
                "sample_id": sample_id,
                "layer": name,
                "model_family": model_family,
                "layer_index": index,
                "split": _deterministic_split(sample_id, seed, split_rule),
                "factors": factor_values,
                "assumption_overrides": dict(overrides),
            })
    if len(expanded) != int(config["total_case_count"]):
        raise ValueError("expanded case count does not match total_case_count")
    return expanded


def _assumptions_from_config(
    base_section: dict[str, Any],
    overrides: dict[str, Any],
) -> ATM01Assumptions:
    field_names = {item.name for item in dataclasses.fields(ATM01Assumptions)}
    values = {
        key: value
        for key, value in base_section.items()
        if key in field_names
    }
    values.update({
        key: value
        for key, value in overrides.items()
        if key in field_names
    })
    for key, value in list(values.items()):
        if key != "tbr_mode":
            values[key] = float(value)
    return dataclasses.replace(ATM01Assumptions(), **values).validated()


def _audit_thresholds(config: dict[str, Any]) -> SteadyAuditThresholds:
    raw = config["model"]["numerical_audit_thresholds"]
    return SteadyAuditThresholds(
        canonical_clip_tolerance_fraction=float(
            raw["canonical_clip_tolerance_fraction"]
        ),
        credible_population_fraction=float(raw["credible_population_fraction"]),
        line_radiance_floor_fraction=float(raw["line_radiance_floor_fraction"]),
        relative_error_tolerance=float(raw["relative_error_tolerance"]),
    )


def _check_instrument(config: dict[str, Any]) -> Any:
    instrument = build_atm01_instrument()
    cfg = config["spectral_observation"]["instrument"]
    if int(instrument.pixel_edges_m.size - 1) != int(cfg["pixel_count"]):
        raise ValueError("configured instrument pixel_count disagrees with builder")
    if abs(float(np.max(instrument.ilsf_fwhm_m)) * 1e9 - float(cfg["ilsf_fwhm_nm"])) > 1e-12:
        raise ValueError("configured instrument ilsf_fwhm_nm disagrees with builder")
    if abs(float(instrument.exposure_s) - float(cfg["exposure_s"])) > 1e-12:
        raise ValueError("configured instrument exposure_s disagrees with builder")
    if abs(
        float(instrument.conversion_counts_m2_sr_per_joule)
        - float(cfg["conversion_counts_m2_sr_per_joule"])
    ) > 1e-12:
        raise ValueError("configured instrument conversion disagrees with builder")
    if abs(float(instrument.dark_rate_counts_s) - float(cfg["dark_rate_counts_s"])) > 1e-12:
        raise ValueError("configured instrument dark rate disagrees with builder")
    if abs(float(instrument.read_noise_std_counts) - float(cfg["read_noise_std_counts"])) > 1e-12:
        raise ValueError("configured instrument read noise disagrees with builder")
    if abs(float(instrument.full_well_counts) - float(cfg["full_well_counts"])) > 1e-12:
        raise ValueError("configured instrument full well disagrees with builder")
    if int(instrument.adc_bits) != int(cfg["adc_bits"]):
        raise ValueError("configured instrument adc_bits disagrees with builder")
    return instrument


def _prepare_aligned_case(
    config: dict[str, Any],
    case: dict[str, Any],
) -> dict[str, Any]:
    factors = case["factors"]
    base = config["model"]["baseline_assumptions"]
    overrides = dict(case["assumption_overrides"])
    te = float(factors["electron_temperature_eV"])
    ne = float(factors["electron_density_m3"])
    total_argon = float(factors.get("total_argon_m3", base["total_argon_m3"]))
    for key in ("ionization_scale", "tbr_scale"):
        if key in factors:
            overrides[key] = factors[key]
    assumptions = _assumptions_from_config(base, overrides)
    dataset = build_atm01_dataset(assumptions)
    return {
        "assumptions": assumptions,
        "dataset": dataset,
        "electron_temperature_eV": te,
        "electron_density_m3": ne,
        "total_argon_m3": total_argon,
        "assumption_overrides": {key: overrides[key] for key in sorted(overrides)},
    }


def _prepare_eedf_case(
    loaded: Any,
    config: dict[str, Any],
    case: dict[str, Any],
) -> dict[str, Any]:
    factors = case["factors"]
    family = str(factors["distribution_family"])
    reference_temperature = float(factors["reference_temperature_eV"])
    ne = float(factors["electron_density_m3"])
    gap = str(factors["energy_gap_convention"])
    neutral_density = float(
        factors.get(
            "neutral_argon_density_m3",
            config["model"]["baseline_assumptions"]["total_argon_m3"],
        )
    )
    matching = [
        spec for spec in build_atm02_distributions(reference_temperature)
        if spec.name == family
    ]
    if len(matching) != 1:
        raise ValueError(f"unknown EEDF distribution family: {family}")
    lower_nm, upper_nm = config["spectral_observation"]["wavelength_range_nm"]
    return {
        "distribution_spec": matching[0],
        "reference_temperature_eV": reference_temperature,
        "electron_density_m3": ne,
        "energy_gap_convention": gap,
        "neutral_argon_density_m3": neutral_density,
        "source_bounds_m": (float(lower_nm) * 1e-9, float(upper_nm) * 1e-9),
    }


def _eedf_credibility_rows(
    *,
    sample_id: str,
    layer: str,
    model_family: str,
    split: str,
    case: Any,
    atomic: AtomicSnapshot,
    reference_population: np.ndarray,
    reference_residual: float,
    state_ids: tuple[str, ...],
    canonical_population: np.ndarray,
    line_of_sight_m: float,
    thresholds: SteadyAuditThresholds,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    total = float(np.sum(canonical_population))
    max_pop = float(np.max(canonical_population))
    clip_floor = thresholds.canonical_clip_tolerance_fraction * max_pop
    credible_floor = thresholds.credible_population_fraction * max_pop
    level_lookup = {level.level_id: level for level in atomic.levels}
    state_rows: list[dict[str, Any]] = []
    mask_rows: list[dict[str, Any]] = []
    for index, state_id in enumerate(state_ids):
        canonical_value = float(canonical_population[index])
        reference_value = float(reference_population[index])
        level = level_lookup.get(state_id)
        energy = 0.0 if level is None else float(level.energy_eV)
        degeneracy = 1 if level is None else int(level.degeneracy)
        absolute_error = abs(canonical_value - reference_value)
        relative_error = absolute_error / max(abs(reference_value), credible_floor)
        reasons: list[str] = []
        if canonical_value <= clip_floor:
            reasons.append("canonical_at_or_below_solver_clip_floor")
        elif canonical_value <= credible_floor or reference_value <= credible_floor:
            reasons.append("below_credible_population_floor")
        if relative_error > thresholds.relative_error_tolerance:
            reasons.append("relative_error_exceeds_tolerance")
        if reference_value < 0.0:
            reasons.append("negative_reference_population")
        credibility = "credible" if not reasons else "undecidable"
        state_rows.append({
            "sample_id": sample_id,
            "layer": layer,
            "model_family": model_family,
            "split": split,
            "state_id": state_id,
            "energy_eV": energy,
            "degeneracy": degeneracy,
            "population_m3": canonical_value,
            "reference_population_m3": reference_value,
            "fraction_of_total": canonical_value / total,
            "absolute_error_m3": absolute_error,
            "relative_error_scaled": relative_error,
            "solver_clip_floor_m3": clip_floor,
            "credible_population_floor_m3": credible_floor,
            "reference_relative_residual": reference_residual,
            "credibility": credibility,
            "reasons": ";".join(reasons),
            "label_mask": credibility == "credible",
        })
        mask_rows.append({
            "sample_id": sample_id,
            "layer": layer,
            "split": split,
            "entity_type": "state",
            "entity_id": state_id,
            "credibility": credibility,
            "reasons": ";".join(reasons),
            "label_mask": credibility == "credible",
        })
    canonical_by_id = dict(zip(state_ids, canonical_population.tolist(), strict=True))
    reference_by_id = dict(zip(state_ids, reference_population.tolist(), strict=True))
    canonical_lines = atomic_line_radiances(
        atomic, canonical_by_id, line_of_sight_m=line_of_sight_m,
    )
    reference_lines = atomic_line_radiances(
        atomic, reference_by_id, line_of_sight_m=line_of_sight_m,
    )
    max_line = max(canonical_lines.values()) if canonical_lines else 0.0
    line_floor = thresholds.line_radiance_floor_fraction * max_line
    line_rows: list[dict[str, Any]] = []
    transition_lookup = {item.transition_id: item for item in atomic.transitions}
    for transition_id, canonical_radiance in canonical_lines.items():
        reference_radiance = reference_lines[transition_id]
        transition = transition_lookup[transition_id]
        absolute_error = abs(canonical_radiance - reference_radiance)
        relative_error = absolute_error / max(abs(reference_radiance), line_floor)
        upper_index = state_ids.index(transition.upper_level_id)
        reasons = []
        if canonical_radiance <= line_floor:
            reasons.append("below_line_radiance_floor")
        if float(canonical_population[upper_index]) <= credible_floor:
            reasons.append("upper_population_below_credible_floor")
        if relative_error > thresholds.relative_error_tolerance:
            reasons.append("relative_error_exceeds_tolerance")
        credibility = "credible" if not reasons else "undecidable"
        line_rows.append({
            "sample_id": sample_id,
            "layer": layer,
            "model_family": model_family,
            "split": split,
            "transition_id": transition_id,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "wavelength_nm": float(transition.wavelength_nm),
            "integrated_line_radiance_W_m2_sr": canonical_radiance,
            "reference_radiance_W_m2_sr": reference_radiance,
            "absolute_error_W_m2_sr": absolute_error,
            "relative_error_scaled": relative_error,
            "line_radiance_floor_W_m2_sr": line_floor,
            "credibility": credibility,
            "reasons": ";".join(reasons),
            "label_mask": credibility == "credible",
        })
        mask_rows.append({
            "sample_id": sample_id,
            "layer": layer,
            "split": split,
            "entity_type": "line",
            "entity_id": transition_id,
            "credibility": credibility,
            "reasons": ";".join(reasons),
            "label_mask": credibility == "credible",
        })
    del case
    return state_rows, line_rows, mask_rows


def generate_pilot_dataset(
    config_path: Path = DEFAULT_CONFIG,
    *,
    run_id: str | None = None,
    layers: tuple[str, ...] | None = None,
    max_cases_per_layer: int | None = None,
    output_root_override: Path | None = None,
) -> dict[str, Any]:
    start_time = time.perf_counter()
    config = load_pilot_config(config_path)
    all_cases = expand_pilot_cases(config)
    if layers is not None:
        allowed = set(layers)
        all_cases = [case for case in all_cases if case["layer"] in allowed]
    if max_cases_per_layer is not None:
        kept: list[dict[str, Any]] = []
        per_layer: dict[str, int] = {}
        for case in all_cases:
            count = per_layer.get(case["layer"], 0)
            if count < max_cases_per_layer:
                kept.append(case)
                per_layer[case["layer"]] = count + 1
        all_cases = kept
    if not all_cases:
        raise ValueError("no pilot cases selected")
    split_rule = config["sample_identity"]["split_rule"]
    identity_seed = int(config["sample_identity"]["deterministic_seed"])
    for case in all_cases:
        case["split"] = _deterministic_split(case["sample_id"], identity_seed, split_rule)
    resolved_run_id = run_id or uuid4().hex[:12]
    if not RUN_ID_RE.fullmatch(resolved_run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_base = (
        output_root_override
        if output_root_override is not None
        else ROOT / str(config["output"]["root_relative_path"]) / "runs"
    )
    output_root = output_base / resolved_run_id
    if output_root.exists():
        raise FileExistsError(f"pilot run directory already exists: {output_root}")
    output_root.mkdir(parents=True, exist_ok=False)
    thresholds = _audit_thresholds(config)
    instrument = _check_instrument(config)
    base = config["model"]["baseline_assumptions"]
    line_of_sight = float(base["line_of_sight_m"])
    seeds = [int(item) for item in config["spectral_observation"]["noise"]["seeds"]]
    if len(seeds) < 2:
        raise ValueError("pilot config requires two noise seeds")
    sigma = float(config["spectral_observation"]["broadening"]["gaussian_sigma_nm"]) * 1e-9
    gamma = float(config["spectral_observation"]["broadening"]["lorentz_hwhm_nm"]) * 1e-9
    lower_nm, upper_nm = config["spectral_observation"]["wavelength_range_nm"]

    state_rows_all: list[dict[str, Any]] = []
    line_rows_all: list[dict[str, Any]] = []
    mask_rows_all: list[dict[str, Any]] = []
    sample_rows: list[dict[str, Any]] = []
    aligned_spectra: list[np.ndarray] = []
    aligned_ar_i: list[np.ndarray] = []
    aligned_ar_ii: list[np.ndarray] = []
    aligned_ids: list[str] = []
    aligned_wavelength: np.ndarray | None = None
    aligned_expected: list[np.ndarray] = []
    aligned_sampled_1: list[np.ndarray] = []
    aligned_sampled_2: list[np.ndarray] = []
    aligned_centers: np.ndarray | None = None
    eedf_spectra: list[np.ndarray] = []
    eedf_ids: list[str] = []
    eedf_wavelength: np.ndarray | None = None
    eedf_expected: list[np.ndarray] = []
    eedf_sampled_1: list[np.ndarray] = []
    eedf_sampled_2: list[np.ndarray] = []
    eedf_centers: np.ndarray | None = None
    aligned_dataset_identity: str | None = None
    eedf_loaded: Any | None = None
    eedf_public_bindings: list[dict[str, str]] = []
    worst_steady_residual = 0.0
    worst_conservation_error = 0.0

    for case in all_cases:
        sample_id = str(case["sample_id"])
        layer = str(case["layer"])
        model_family = str(case["model_family"])
        split = str(case["split"])
        if model_family in ALIGNED_LAYER_FAMILIES:
            prepared = _prepare_aligned_case(config, case)
            assumptions = prepared["assumptions"]
            dataset = prepared["dataset"]
            te = float(prepared["electron_temperature_eV"])
            ne = float(prepared["electron_density_m3"])
            total_argon = float(prepared["total_argon_m3"])
            if aligned_dataset_identity is None:
                aligned_dataset_identity = atm01_model_identity(dataset)
            steady = solve_atm01_steady(
                dataset,
                electron_temperature_eV=te,
                electron_density_m3=ne,
                total_argon_m3=total_argon,
            )
            worst_steady_residual = max(worst_steady_residual, steady.residual_relative)
            worst_conservation_error = max(
                worst_conservation_error, steady.conservation_relative_error,
            )
            audit_states, audit_lines = audit_steady_convergence(
                dataset,
                electron_temperature_values_eV=(te,),
                electron_density_values_m3=(ne,),
                total_argon_m3=total_argon,
                line_of_sight_m=line_of_sight,
                thresholds=thresholds,
            )
            state_audit = {row["state_id"]: row for row in audit_states}
            line_audit = {row["transition_id"]: row for row in audit_lines}
            total_population = float(np.sum(steady.population_m3))
            levels = {level.level_id: level for level in dataset.snapshot.levels}
            for index, state_id in enumerate(steady.state_ids):
                audit = state_audit[state_id]
                level = levels[state_id]
                state_rows_all.append({
                    "sample_id": sample_id,
                    "layer": layer,
                    "model_family": model_family,
                    "split": split,
                    "state_id": state_id,
                    "energy_eV": float(level.energy_eV),
                    "degeneracy": int(level.degeneracy),
                    "population_m3": float(steady.population_m3[index]),
                    "reference_population_m3": float(audit["reference_population_m3"]),
                    "fraction_of_total": float(steady.population_m3[index]) / total_population,
                    "absolute_error_m3": float(audit["absolute_error_m3"]),
                    "relative_error_scaled": float(audit["relative_error_scaled"]),
                    "solver_clip_floor_m3": float(audit["solver_clip_floor_m3"]),
                    "credible_population_floor_m3": float(
                        audit["credible_population_floor_m3"]
                    ),
                    "reference_relative_residual": float(
                        audit["reference_relative_residual"]
                    ),
                    "credibility": str(audit["credibility"]),
                    "reasons": str(audit["reasons"]),
                    "label_mask": audit["credibility"] == "credible",
                })
                mask_rows_all.append({
                    "sample_id": sample_id,
                    "layer": layer,
                    "split": split,
                    "entity_type": "state",
                    "entity_id": state_id,
                    "credibility": str(audit["credibility"]),
                    "reasons": str(audit["reasons"]),
                    "label_mask": audit["credibility"] == "credible",
                })
            line_table = atm01_line_table(
                dataset, steady.state_ids, steady.population_m3,
                line_of_sight_m=line_of_sight,
            )
            for row in line_table:
                transition_id = str(row["transition_id"])
                audit = line_audit[transition_id]
                line_rows_all.append({
                    "sample_id": sample_id,
                    "layer": layer,
                    "model_family": model_family,
                    "split": split,
                    "transition_id": transition_id,
                    "upper_level_id": str(row["upper_level_id"]),
                    "lower_level_id": str(row["lower_level_id"]),
                    "wavelength_nm": float(row["wavelength_nm"]),
                    "integrated_line_radiance_W_m2_sr": float(
                        row["integrated_line_radiance_W_m2_sr"]
                    ),
                    "reference_radiance_W_m2_sr": float(
                        audit["reference_radiance_W_m2_sr"]
                    ),
                    "absolute_error_W_m2_sr": float(audit["absolute_error_W_m2_sr"]),
                    "relative_error_scaled": float(audit["relative_error_scaled"]),
                    "line_radiance_floor_W_m2_sr": float(
                        audit["line_radiance_floor_W_m2_sr"]
                    ),
                    "credibility": str(audit["credibility"]),
                    "reasons": str(audit["reasons"]),
                    "label_mask": audit["credibility"] == "credible",
                })
                mask_rows_all.append({
                    "sample_id": sample_id,
                    "layer": layer,
                    "split": split,
                    "entity_type": "line",
                    "entity_id": transition_id,
                    "credibility": str(audit["credibility"]),
                    "reasons": str(audit["reasons"]),
                    "label_mask": audit["credibility"] == "credible",
                })
            if aligned_wavelength is None:
                aligned_wavelength = build_atm01_source_grid(
                    dataset,
                    lower_m=float(lower_nm) * 1e-9,
                    upper_m=float(upper_nm) * 1e-9,
                    gaussian_sigma_m=sigma,
                    lorentz_hwhm_m=gamma,
                    sampling_fwhm_m=float(np.max(np.asarray(instrument.ilsf_fwhm_m))),
                )
            spectra = compute_atm01_spectra(
                dataset, steady.state_ids, steady.population_m3, aligned_wavelength,
                line_of_sight_m=line_of_sight,
                gaussian_sigma_m=sigma,
                lorentz_hwhm_m=gamma,
            )
            aligned_ids.append(sample_id)
            aligned_spectra.append(np.asarray(
                spectra.mixed.spectral_density_W_m2_sr_m, dtype=np.float64,
            ))
            aligned_ar_i.append(np.asarray(
                spectra.ar_i.spectral_density_W_m2_sr_m, dtype=np.float64,
            ))
            aligned_ar_ii.append(np.asarray(
                spectra.ar_ii.spectral_density_W_m2_sr_m, dtype=np.float64,
            ))
            spec = build_atm01_experiment_spec(
                experiment_id=sample_id,
                mode="steady",
                electron_temperature_eV=te,
                electron_density_m3=ne,
                total_argon_m3=total_argon,
                assumptions=assumptions,
                instrument_model=instrument,
            )
            prediction_1 = evaluate_coupled_cr_experiment(spec, None, seed=seeds[0])
            prediction_2 = evaluate_coupled_cr_experiment(spec, None, seed=seeds[1])
            if aligned_centers is None:
                aligned_centers = np.asarray(prediction_1.pixel_centers_m, dtype=np.float64)
            aligned_expected.append(np.asarray(
                prediction_1.expected_counts, dtype=np.float64,
            ))
            aligned_sampled_1.append(np.asarray(
                prediction_1.sampled_counts, dtype=np.float64,
            ))
            aligned_sampled_2.append(np.asarray(
                prediction_2.sampled_counts, dtype=np.float64,
            ))
            dimless = None
            sample_rows.append({
                "sample_id": sample_id,
                "layer": layer,
                "model_family": model_family,
                "split": split,
                "electron_temperature_eV": te,
                "electron_density_m3": ne,
                "total_argon_m3": total_argon,
                "neutral_argon_density_m3": dimless,
                "mean_energy_eV": 1.5 * te,
                "distribution_family": "maxwellian_reference",
                "reference_temperature_eV": dimless,
                "energy_gap_convention": dimless,
                "ionization_scale": float(
                    prepared["assumption_overrides"].get("ionization_scale", 1.0)
                ),
                "tbr_scale": float(
                    prepared["assumption_overrides"].get("tbr_scale", 1.0)
                ),
                "tbr_mode": str(assumptions.tbr_mode),
                "state_rows": len(steady.state_ids),
                "credible_state_rows": sum(
                    1 for row in state_rows_all
                    if row["sample_id"] == sample_id and row["label_mask"]
                ),
                "undecidable_state_rows": sum(
                    1 for row in state_rows_all
                    if row["sample_id"] == sample_id and not row["label_mask"]
                ),
                "line_rows": len(line_table),
                "credible_line_rows": sum(
                    1 for row in line_rows_all
                    if row["sample_id"] == sample_id and row["label_mask"]
                ),
                "undecidable_line_rows": sum(
                    1 for row in line_rows_all
                    if row["sample_id"] == sample_id and not row["label_mask"]
                ),
                "max_population_relative_error": max(
                    float(row["relative_error_scaled"])
                    for row in state_rows_all if row["sample_id"] == sample_id
                ),
                "max_line_relative_error": max(
                    float(row["relative_error_scaled"])
                    for row in line_rows_all if row["sample_id"] == sample_id
                ),
                "steady_relative_residual": float(steady.residual_relative),
                "conservation_relative_error": float(steady.conservation_relative_error),
            })
        elif model_family == EEDF_MODEL_FAMILY:
            if eedf_loaded is None:
                repository = M2PublicSourceRepository.for_project_root(ROOT)
                eedf_loaded = repository.load_public_inputs()
                eedf_public_bindings = [
                    {"role": item.role, "path": item.path, "sha256": item.sha256}
                    for item in eedf_loaded.source_bindings
                ]
            prepared = _prepare_eedf_case(eedf_loaded, config, case)
            distribution_spec = prepared["distribution_spec"]
            eedf_bounds = (
                float(instrument.pixel_edges_m[0]),
                float(instrument.pixel_edges_m[-1]),
            )
            paper_case = run_public_15state_eedf_case(
                eedf_loaded,
                distribution_spec.distribution,
                distribution_name=distribution_spec.name,
                case_id=sample_id,
                energy_gap_convention=prepared["energy_gap_convention"],
                electron_density_m3=float(prepared["electron_density_m3"]),
                neutral_argon_density_m3=float(prepared["neutral_argon_density_m3"]),
                line_of_sight_m=line_of_sight,
                wavelength_medium=WavelengthMedium.VACUUM,
                source_bounds_m=eedf_bounds,
                sampling_fwhm_m=0.10e-9,
                intrinsic_gaussian_sigma_pm=20.0,
                source_grid_points=501,
            )
            atomic = eedf_loaded.atomic_loaded.snapshot
            system = paper_case.result.solution.network.system
            state_ids = tuple(system.state_ids)
            canonical_population = np.asarray(
                paper_case.result.solution.population.population_m3, dtype=np.float64,
            )
            reference_population, reference_residual = (
                independent_equilibrated_matrix_solution(
                    system.matrix_s,
                    total_population=float(prepared["neutral_argon_density_m3"]),
                )
            )
            eedf_states, eedf_lines, eedf_masks = _eedf_credibility_rows(
                sample_id=sample_id,
                layer=layer,
                model_family=model_family,
                split=split,
                case=paper_case,
                atomic=atomic,
                reference_population=reference_population,
                reference_residual=reference_residual,
                state_ids=state_ids,
                canonical_population=canonical_population,
                line_of_sight_m=line_of_sight,
                thresholds=thresholds,
            )
            state_rows_all.extend(eedf_states)
            line_rows_all.extend(eedf_lines)
            mask_rows_all.extend(eedf_masks)
            waveform = np.asarray(paper_case.result.source_wavelength_m, dtype=np.float64)
            density = np.asarray(
                paper_case.result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64,
            )
            if eedf_wavelength is None:
                eedf_wavelength = waveform
            elif not np.allclose(eedf_wavelength, waveform, rtol=0.0, atol=1e-18):
                raise ValueError("EEDF pilot source wavelength grids differ")
            eedf_ids.append(sample_id)
            eedf_spectra.append(density)
            source = _VacuumRadianceSource(
                wavelength_m=waveform,
                spectral_density_W_m2_sr_m=density,
                wavelength_medium=WavelengthMedium.VACUUM,
                photon_energy_convention=paper_case.result.intrinsic.photon_energy_convention,
            )
            grid = SpectralGridDeclaration(
                wavelength_medium=WavelengthMedium.VACUUM,
                photon_energy_convention=paper_case.result.intrinsic.photon_energy_convention,
                spectral_density_unit=SpectralDensityUnit.PER_METRE,
            )
            spectrum = spectrum_v2(source, grid=grid)
            tau = synthetic_test_optical_depth(
                waveform,
                wavelength_medium=WavelengthMedium.VACUUM,
                scale=0.0,
                source_id="atm03-pilot-zero-tau",
                confirm_test_only=True,
            )
            observations = []
            for noise_seed in seeds[:2]:
                forward = forward_spectrum(
                    spectrum, tau, instrument_model=instrument,
                    rng=np.random.default_rng(noise_seed),
                )
                observation = forward.instrument_observation
                if observation is None:
                    raise ValueError("EEDF forward produced no instrument observation")
                observations.append(observation)
            if eedf_centers is None:
                eedf_centers = np.asarray(observations[0].pixel_centers_m, dtype=np.float64)
            eedf_expected.append(np.asarray(
                observations[0].expected_linear_counts, dtype=np.float64,
            ))
            eedf_sampled_1.append(np.asarray(observations[0].counts, dtype=np.float64))
            eedf_sampled_2.append(np.asarray(observations[1].counts, dtype=np.float64))
            steady_residual = float(paper_case.result.solution.population.relative_residual)
            worst_steady_residual = max(worst_steady_residual, steady_residual)
            sample_rows.append({
                "sample_id": sample_id,
                "layer": layer,
                "model_family": model_family,
                "split": split,
                "electron_temperature_eV": float(prepared["reference_temperature_eV"]),
                "electron_density_m3": float(prepared["electron_density_m3"]),
                "total_argon_m3": float(prepared["neutral_argon_density_m3"]),
                "neutral_argon_density_m3": float(prepared["neutral_argon_density_m3"]),
                "mean_energy_eV": 1.5 * float(prepared["reference_temperature_eV"]),
                "distribution_family": distribution_spec.name,
                "reference_temperature_eV": float(prepared["reference_temperature_eV"]),
                "energy_gap_convention": str(prepared["energy_gap_convention"]),
                "ionization_scale": None,
                "tbr_scale": None,
                "tbr_mode": None,
                "state_rows": len(state_ids),
                "credible_state_rows": sum(1 for row in eedf_states if row["label_mask"]),
                "undecidable_state_rows": sum(
                    1 for row in eedf_states if not row["label_mask"]
                ),
                "line_rows": len(eedf_lines),
                "credible_line_rows": sum(1 for row in eedf_lines if row["label_mask"]),
                "undecidable_line_rows": sum(
                    1 for row in eedf_lines if not row["label_mask"]
                ),
                "max_population_relative_error": max(
                    float(row["relative_error_scaled"]) for row in eedf_states
                ),
                "max_line_relative_error": max(
                    float(row["relative_error_scaled"]) for row in eedf_lines
                ),
                "steady_relative_residual": steady_residual,
                "conservation_relative_error": float(
                    paper_case.result.solution.normalization_rel_error
                ),
            })
        else:
            raise ValueError(f"unsupported pilot model family: {model_family}")

    _save_table(output_root / "sample_index.csv", sample_rows)
    _save_table(output_root / "populations.csv", state_rows_all)
    _save_table(output_root / "line_radiances.csv", line_rows_all)
    _save_table(output_root / "credibility_mask.csv", mask_rows_all)
    spectra_payload: dict[str, Any] = {}
    if aligned_wavelength is not None:
        if len({array.shape for array in aligned_spectra}) != 1:
            raise ValueError("aligned spectra have inconsistent shapes")
        spectra_payload.update({
            "aligned_sample_ids": np.asarray(aligned_ids),
            "aligned_wavelength_m": aligned_wavelength,
            "aligned_mixed_spectral_density_W_m2_sr_m": np.asarray(aligned_spectra),
            "aligned_ar_i_spectral_density_W_m2_sr_m": np.asarray(aligned_ar_i),
            "aligned_ar_ii_spectral_density_W_m2_sr_m": np.asarray(aligned_ar_ii),
        })
    if eedf_wavelength is not None:
        spectra_payload.update({
            "eedf_sample_ids": np.asarray(eedf_ids),
            "eedf_wavelength_m": eedf_wavelength,
            "eedf_spectral_density_W_m2_sr_m": np.asarray(eedf_spectra),
        })
    np.savez_compressed(output_root / "spectra.npz", **spectra_payload)
    observation_payload: dict[str, Any] = {}
    if aligned_expected:
        if aligned_centers is None:
            raise ValueError("missing aligned instrument pixel centers")
        observation_payload.update({
            "aligned_sample_ids": np.asarray(aligned_ids),
            "aligned_pixel_centers_m": aligned_centers,
            "aligned_expected_counts": np.asarray(aligned_expected),
            "aligned_sampled_counts_seed101": np.asarray(aligned_sampled_1),
            "aligned_sampled_counts_seed102": np.asarray(aligned_sampled_2),
        })
    if eedf_expected:
        if eedf_centers is None:
            raise ValueError("missing EEDF instrument pixel centers")
        observation_payload.update({
            "eedf_sample_ids": np.asarray(eedf_ids),
            "eedf_pixel_centers_m": eedf_centers,
            "eedf_expected_counts": np.asarray(eedf_expected),
            "eedf_sampled_counts_seed101": np.asarray(eedf_sampled_1),
            "eedf_sampled_counts_seed102": np.asarray(eedf_sampled_2),
        })
    np.savez_compressed(
        output_root / "instrument_observations.npz", **observation_payload,
    )
    config_bytes = config_path.read_bytes()
    config_sha = "sha256:" + hashlib.sha256(config_bytes).hexdigest()
    _save_document(output_root / "config.snapshot.json", {
        "dataset_id": config["dataset_id"],
        "run_id": resolved_run_id,
        "config_sha256": config_sha,
        "config": config,
        "aligned_dataset_identity_sha256": aligned_dataset_identity,
        "eedf_public_bindings": eedf_public_bindings,
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
    })
    sample_ids = [row["sample_id"] for row in sample_rows]
    split_sets = {
        name: sorted(row["sample_id"] for row in sample_rows if row["split"] == name)
        for name in ("train", "validation", "blind")
    }
    split_union = set().union(*map(set, split_sets.values()))
    disjoint = (
        sum(len(value) for value in split_sets.values())
        == len(split_union) == len(sample_ids)
    )
    state_undecidable = sum(1 for row in state_rows_all if not row["label_mask"])
    line_undecidable = sum(1 for row in line_rows_all if not row["label_mask"])
    mask_consistent = (
        all(bool(row["label_mask"]) == (row["credibility"] == "credible")
            for row in mask_rows_all)
        and all(bool(row["label_mask"]) == (row["credibility"] == "credible")
                for row in state_rows_all)
        and all(bool(row["label_mask"]) == (row["credibility"] == "credible")
                for row in line_rows_all)
    )
    try:
        display_output_root = str(output_root.relative_to(ROOT))
    except ValueError:
        display_output_root = output_root.name
    verification = {
        "dataset_id": config["dataset_id"],
        "run_id": resolved_run_id,
        "output_root": display_output_root,
        "partial_run": len(sample_rows) != int(config["total_case_count"]),
        "case_count": len(sample_rows),
        "configured_total_case_count": int(config["total_case_count"]),
        "layer_case_counts": {
            layer["name"]: sum(1 for row in sample_rows if row["layer"] == layer["name"])
            for layer in config["pilot_layers"]
        },
        "split_counts": {key: len(value) for key, value in split_sets.items()},
        "splits_disjoint_and_complete": bool(disjoint),
        "sample_ids_unique": len(set(sample_ids)) == len(sample_ids),
        "state_rows": len(state_rows_all),
        "line_rows": len(line_rows_all),
        "credible_state_rows": len(state_rows_all) - state_undecidable,
        "undecidable_state_rows": state_undecidable,
        "credible_line_rows": len(line_rows_all) - line_undecidable,
        "undecidable_line_rows": line_undecidable,
        "credibility_labels_consistent": bool(mask_consistent),
        "undecidable_rows_retained_and_masked": bool(
            state_undecidable + line_undecidable > 0
            and all(
                not row["label_mask"] for row in mask_rows_all
                if row["credibility"] != "credible"
            )
        ),
        "worst_steady_relative_residual": worst_steady_residual,
        "worst_conservation_relative_error": worst_conservation_error,
        "aligned_dataset_identity_sha256": aligned_dataset_identity,
        "eedf_public_binding_count": len(eedf_public_bindings),
        "config_sha256": config_sha,
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "runtime_s": float(time.perf_counter() - start_time),
    }
    _save_document(output_root / "verification.json", verification)
    _save_document(output_root / "summary.json", {
        "dataset_id": config["dataset_id"],
        "run_id": resolved_run_id,
        "output_root": display_output_root,
        "case_count": len(sample_rows),
        "split_counts": verification["split_counts"],
        "credible_state_rows": verification["credible_state_rows"],
        "undecidable_state_rows": verification["undecidable_state_rows"],
        "credible_line_rows": verification["credible_line_rows"],
        "undecidable_line_rows": verification["undecidable_line_rows"],
        "runtime_s": verification["runtime_s"],
    })
    return verification


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--run-id", type=str, default=None)
    parser.add_argument("--layer", action="append", dest="layers", default=None)
    parser.add_argument("--max-cases-per-layer", type=int, default=None)
    arguments = parser.parse_args()
    result = generate_pilot_dataset(
        arguments.config,
        run_id=arguments.run_id,
        layers=tuple(arguments.layers) if arguments.layers else None,
        max_cases_per_layer=arguments.max_cases_per_layer,
    )
    print(json.dumps({
        "dataset_id": result["dataset_id"],
        "run_id": result["run_id"],
        "output_root": result["output_root"],
        "case_count": result["case_count"],
        "splits": result["split_counts"],
        "credible_state_rows": result["credible_state_rows"],
        "undecidable_state_rows": result["undecidable_state_rows"],
        "credible_line_rows": result["credible_line_rows"],
        "undecidable_line_rows": result["undecidable_line_rows"],
        "runtime_s": result["runtime_s"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
