# ruff: noqa: E501
"""Offline R2.1 study of McElroy ADF04 type-3 interpolation.

Production entry points never import this script. All variant spectra are tagged
as unvalidated research outputs, with the original dataset kept in memory unchanged.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.interpolate import PchipInterpolator

from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.kinetic_data import KineticProcess
from arspectwin.atomic.mcelroy_product import (
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
)
from arspectwin.kinetics.rate_evaluation import (
    MCELROY_SOURCE_ID,
    RateEvaluation,
    evaluate_kinetic_process,
)
from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)

NODES = np.arange(1.0, 4.51, 0.25)
METHODS = ("linear-te", "linear-log-te", "pchip-log-log")
MODEL45 = "crv13_mcelroy45_explicit_560"
MODEL250 = "crv13_mcelroy250_internal_ar2"
SAMPLE = (1.3, 1.7, 2.35, 4.35)
VERSION = "r2.1-adf04-paired-anchored/1"


@dataclass(frozen=True)
class Pairs:
    excitation: tuple[KineticProcess, ...]
    deexcitation: tuple[KineticProcess, ...]
    upsilon: np.ndarray
    gap: np.ndarray
    g_low: np.ndarray
    g_high: np.ndarray
    source_sha256: str = ""


def interpolate(x: np.ndarray, y: np.ndarray, points: np.ndarray, method: str) -> np.ndarray:
    if np.any(~np.isfinite(points)) or np.any(points < x[0]) or np.any(points > x[-1]):
        raise ValueError("effective collision strength interpolation requires bracketed temperatures")
    if method == "pchip-log-log":
        if np.any(y <= 0):
            raise ValueError("logarithmic PCHIP requires positive source strengths")
        return np.exp(PchipInterpolator(np.log(x), np.log(y), axis=1, extrapolate=False)(np.log(points)))
    if method == "linear-log-te":
        x, points = np.log(x), np.log(points)
    elif method != "linear-te":
        raise ValueError(f"unknown interpolation: {method}")
    right = np.clip(np.searchsorted(x, points, side="right"), 1, len(x) - 1)
    left = right - 1
    weight = (points - x[left]) / (x[right] - x[left])
    return y[:, left] * (1 - weight) + y[:, right] * weight


def paired_rates(pairs: Pairs, strengths: np.ndarray, temperatures: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    factor = 8.629e-12 * strengths / np.sqrt(temperatures / KELVIN_TO_EV)
    up = factor * np.exp(-pairs.gap[:, None] / temperatures) / pairs.g_low[:, None]
    down = factor / pairs.g_high[:, None]
    if not (np.isfinite(up).all() and np.isfinite(down).all() and (up >= 0).all() and (down >= 0).all()):
        raise ValueError("invalid SI collision coefficient")
    return up, down


def scalar_reference(strength: float, te: float, gap: float, degeneracy: float) -> float:
    """Independent log-domain evaluation using the cm³/s constant and explicit SI conversion."""
    if strength == 0:
        return 0.0
    log_rate = (
        math.log(8.629e-6) + math.log(strength) - math.log(degeneracy)
        - math.log(te / KELVIN_TO_EV) / 2 - gap / te
    )
    return math.exp(log_rate) / 1_000_000


def distribution(errors: np.ndarray) -> dict[str, float]:
    p50, p95, p99 = np.percentile(errors, (50, 95, 99))
    return {"p50": float(p50), "p95": float(p95), "p99": float(p99), "max": float(np.max(errors))}


def relative_error(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.abs(a - b) / np.maximum(np.abs(b), np.finfo(float).tiny)


def mapped_pairs(loaded: LoadedCRResearchModel, parsed) -> Pairs:
    levels = {row.index: row for row in parsed.levels}
    if loaded.entry["model_id"] == MODEL45:
        lookup = {row["state_id"]: row["mcelroy_index"] for row in mapping_rows_from_audit(loaded.dataset, parsed)}
    else:
        lookup = {f"ArII:MC2024:L{index:03d}": index for index in levels}
    transitions = {(row.lower_index, row.upper_index): row for row in parsed.transitions}
    processes = [p for p in loaded.dataset.processes if p.source_id == MCELROY_SOURCE_ID]
    excitation = tuple(p for p in processes if p.kind == "excitation")
    reverse = {(p.to_level_id, p.from_level_id): p for p in processes if p.kind == "deexcitation"}
    if len(reverse) != len(excitation) or len(processes) != 2 * len(excitation):
        raise ValueError("paired source processes do not cover every collisional direction")
    deexcitation = tuple(reverse[(p.from_level_id, p.to_level_id)] for p in excitation)
    ends = [(lookup[p.from_level_id], lookup[p.to_level_id]) for p in excitation]
    strengths = np.asarray([transitions[key].effective_collision_strengths for key in ends])
    gap = np.asarray([levels[upper].excitation_energy_eV - levels[lower].excitation_energy_eV for lower, upper in ends])
    g_low = np.asarray([levels[lower].degeneracy for lower, _ in ends])
    g_high = np.asarray([levels[upper].degeneracy for _, upper in ends])
    if np.any(gap <= 0) or not all(np.array_equal(p.grid_eV, NODES) for p in processes):
        raise ValueError("chemical level gaps or frozen temperature tables differ from the registered scope")
    return Pairs(excitation, deexcitation, strengths, gap, g_low, g_high)


def leave_one_node_out(native: np.ndarray, strengths: np.ndarray, method: str) -> dict[str, object]:
    errors = []
    within = []
    for position in range(1, len(native) - 1):
        kept = np.arange(len(native)) != position
        point = native[position]
        prediction = interpolate(native[kept], strengths[:, kept], np.asarray([point]), method)[:, 0]
        error = relative_error(prediction, strengths[:, position])
        errors.append(error)
        if NODES[0] <= point <= NODES[-1]:
            within.append(error)
    return {
        "interior_node_count": len(errors),
        "interior_nodes_in_research_interval": len(within),
        "all_interior_relative_upsilon_errors": distribution(np.concatenate(errors)),
        "research_interval_relative_upsilon_errors": distribution(np.concatenate(within)),
    }


def write_json(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(data, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")


def prototype_identities(spectrum: dict, method: str, pairs: Pairs) -> tuple[str, str, str]:
    """Bind a research evaluation to the model, all rates and observation settings."""
    if len(pairs.source_sha256) != 64 or any(c not in "0123456789abcdef" for c in pairs.source_sha256):
        raise ValueError("prototype requires a verified raw source SHA-256")
    digest = sha256()
    digest.update(pairs.source_sha256.encode("ascii"))
    for array in (pairs.upsilon, pairs.gap, pairs.g_low, pairs.g_high):
        normalized = np.asarray(array, dtype="<f8", order="C")
        digest.update(str(normalized.shape).encode("ascii"))
        digest.update(normalized.tobytes())
    for process in pairs.excitation:
        digest.update(process.process_id.encode("utf-8") + b"\0")
    source_identity = digest.hexdigest()

    def identity(value: object) -> str:
        return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

    request = spectrum["input"]
    condition = identity({
        "schema": "r2.2-prototype-condition/1", "policy": VERSION, "method": method,
        "dataset_sha256": spectrum["dataset_sha256"], "source_identity": source_identity,
        **{key: request[key] for key in ("mode", "te_eV", "ne_m3", "total_ar_m3")},
    })
    observation = identity({"schema": "r2.2-prototype-observation/1", "condition": condition, "request": request})
    return condition, observation, source_identity


def variant_spectrum(
    loaded: LoadedCRResearchModel, pairs: Pairs, coefficients: tuple[np.ndarray, np.ndarray],
    method: str, te: float, column: int,
) -> dict:
    if not NODES[0] <= te <= NODES[-1]:
        raise ValueError("prototype is limited to the published model interval")
    model = loaded.entry["model_id"]
    up, down = coefficients
    rates = {
        p.process_id: float(array[i, column])
        for processes, array in ((pairs.excitation, up), (pairs.deexcitation, down))
        for i, p in enumerate(processes)
    }

    def research_rate(process: KineticProcess, temperature: float, *, allow_extrapolation: bool = False) -> RateEvaluation:
        if process.source_id != MCELROY_SOURCE_ID or temperature in NODES:
            return evaluate_kinetic_process(process, temperature, allow_extrapolation=allow_extrapolation)
        if temperature != te or allow_extrapolation:
            raise ValueError("offline coefficients are valid only for the declared condition")
        return RateEvaluation(
            process.process_id, rates[process.process_id], "m3/s", 1, te,
            interpolation=f"{VERSION}:{method}", extrapolation_used=False,
        )

    request = CRResearchRequest(
        model_id=model, mode="fixed_ne", te_eV=te, ne_m3=1e17,
        total_ar_m3=1e18 if model == MODEL45 else 3e17, include_lines=False,
    )
    with (
        patch("arspectwin.kinetics.atomic_dataset_solver.evaluate_kinetic_process", research_rate),
        patch("arspectwin.simulate.cr_metrics.evaluate_kinetic_process", research_rate),
    ):
        spectrum = run_cr_research_spectrum(request, loaded=loaded).model_dump(mode="json")
    baseline_condition = spectrum["condition_identity"]
    baseline_observation = spectrum["observation_identity"]
    condition, observation, source_identity = prototype_identities(spectrum, method, pairs)
    spectrum["condition_identity"] = condition
    spectrum["observation_identity"] = observation
    spectrum["temperature_evaluation"] = f"{VERSION}:{method}"
    spectrum["warnings"] = [
        warning for warning in spectrum["warnings"]
        if not warning.startswith("McElroy 碰撞速率仅接受")
    ]
    spectrum["warnings"].append(
        "Offline prototype uses a research-only continuous-temperature evaluator; "
        "production McElroy models accept tabulated nodes only."
    )
    return {
        "prototype_identity": observation,
        "baseline_condition_identity": baseline_condition,
        "baseline_observation_identity": baseline_observation,
        "source_data_identity": source_identity,
        "raw_source_sha256": pairs.source_sha256,
        "scientific_status": "FROZEN_NODE_RESEARCH_REPLAY" if te in NODES else "UNVALIDATED_OFFGRID_RESEARCH_ONLY",
        "method": method,
        "result": spectrum,
    }


def audit_model(loaded: LoadedCRResearchModel, parsed, output: Path, source_sha256: str) -> dict:
    pairs = replace(mapped_pairs(loaded, parsed), source_sha256=source_sha256)
    native = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
    frozen_up = np.asarray([p.values_si() for p in pairs.excitation])
    frozen_down = np.asarray([p.values_si() for p in pairs.deexcitation])
    frozen_strength = interpolate(native, pairs.upsilon, NODES, "linear-te")
    up, down = paired_rates(pairs, frozen_strength, NODES)
    frozen_residual = max(relative_error(up, frozen_up).max(), relative_error(down, frozen_down).max())
    if frozen_residual > 1e-12:
        raise ValueError("independent calculation failed to reconstruct the frozen tables")
    # Preserve both raw and frozen-assembly knots. The latter are not used in
    # leave-one-source-node-out scoring, which would otherwise leak information.
    knots = np.unique(np.concatenate((native, NODES)))
    knot_values = interpolate(native, pairs.upsilon, knots, "linear-te")
    points = np.unique(np.concatenate((np.round(np.linspace(1, 4.5, 71), 12), NODES, SAMPLE)))
    samples = np.searchsorted(points, SAMPLE)
    node_columns = np.searchsorted(points, NODES)

    node = 1.5
    native_result = run_cr_research_spectrum(CRResearchRequest(
        model_id=loaded.entry["model_id"], mode="fixed_ne", te_eV=node, ne_m3=1e17,
        total_ar_m3=1e18 if loaded.entry["model_id"] == MODEL45 else 3e17, include_lines=False,
    ), loaded=loaded).model_dump(mode="json")
    replay = variant_spectrum(loaded, pairs, (up, down), "linear-te", node, 2)["result"]
    differences = sorted(key for key in native_result if key not in {"timings_s", "temperature_evaluation", "condition_identity",
                                        "observation_identity", "warnings"}
                         and native_result[key] != replay[key])
    if differences:
        raise ValueError(f"frozen-node spectrum changed: {differences}")

    methods = {}
    for method in METHODS:
        strengths = interpolate(knots, knot_values, points, method)
        up, down = paired_rates(pairs, strengths, points)
        node_residual = max(relative_error(up[:, node_columns], frozen_up).max(),
                            relative_error(down[:, node_columns], frozen_down).max())
        predicted_down = up * (pairs.g_low / pairs.g_high)[:, None] * np.exp(pairs.gap[:, None] / points)
        balance = relative_error(down, predicted_down).max()
        independent = 0.0
        for column in samples:
            te = float(points[column])
            up_ref = np.asarray([
                scalar_reference(float(strength), te, float(gap), float(g))
                for strength, gap, g in zip(strengths[:, column], pairs.gap, pairs.g_low, strict=True)
            ])
            down_ref = np.asarray([
                scalar_reference(float(strength), te, 0, float(g))
                for strength, g in zip(strengths[:, column], pairs.g_high, strict=True)
            ])
            independent = max(independent, relative_error(up[:, column], up_ref).max(),
                              relative_error(down[:, column], down_ref).max())
        if max(balance, node_residual, independent) > 1e-12:
            raise ValueError(f"{method} failed an existing equation consistency tolerance")
        spectra = []
        for column in samples:
            te = float(points[column])
            result = variant_spectrum(loaded, pairs, (up, down), method, te, int(column))
            name = f"{loaded.entry['model_id']}-{method}-{te:g}.json"
            write_json(output / name, result)
            metrics = result["result"]
            spectra.append({
                "file": name, "te_eV": te, "identity": result["prototype_identity"],
                "fractions": metrics["fractions"], "visible_W_m2_sr": metrics["visible_line_radiance_W_m2_sr"],
                "solver_residual": metrics["full_matrix_normalized_residual"], "key_lines": metrics["key_lines"],
            })
        methods[method] = {
            "frozen_node_max_relative_rate_error": float(node_residual),
            "detailed_balance_max_relative_rate_error": float(balance),
            "independent_scalar_max_relative_rate_error": float(independent),
            "cross_validation": leave_one_node_out(native, pairs.upsilon, method),
            "exploratory_spectra": spectra,
        }
        print(loaded.entry["model_id"], method, "complete", flush=True)
    return {
        "dataset_sha256": loaded.entry["dataset_sha256"], "model_load_seconds": loaded.load_s,
        "paired_channels": len(pairs.excitation), "frozen_nodes_eV": NODES.tolist(),
        "source_native_temperatures_eV": native.tolist(), "tested_temperatures_eV": points.tolist(),
        "source_linear_frozen_reconstruction_max_relative_error": float(frozen_residual),
        "frozen_node_spectral_replay": {"te_eV": node, "unequal_scientific_fields": differences},
        "methods": methods,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-adf04", type=Path, default=default_raw_path())
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    parsed, source_sha = load_parsed_source(args.raw_adf04)
    summary = {}
    for model in (MODEL45, MODEL250):
        loaded = load_cr_research_model(model, asset_root=args.asset_root)
        summary[model] = audit_model(loaded, parsed, args.output, source_sha)
        del loaded
    write_json(args.output / "temperature-audit.json", {
        "status": "OFFLINE_RESEARCH_PROTOTYPE", "evaluation_version": VERSION, "source_sha256": source_sha,
        "temperature_extrapolation": False, "models": summary,
    })


if __name__ == "__main__":
    main()
