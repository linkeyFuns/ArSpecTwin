# ruff: noqa: E501
"""R2.2 offline mixed-knot cross-validation and channel-weighted checks."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.rate_evaluation import (
    MCELROY_SOURCE_ID,
    RateEvaluation,
    evaluate_kinetic_process,
)
from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.spectra.cr_observables import KEY_LINES
from scripts.r2_1_gap_inventory import verify_evidence
from scripts.r2_1_temperature_study import (
    METHODS,
    MODEL45,
    MODEL250,
    NODES,
    VERSION,
    interpolate,
    mapped_pairs,
    paired_rates,
    prototype_identities,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (1.3, 1.7, 2.35, 4.35)


def stats(value: np.ndarray) -> dict[str, float]:
    return dict(zip(("p50", "p95", "p99", "max"), map(float, np.percentile(value, (50, 95, 99, 100))), strict=True))


def weighted_quantile(values: np.ndarray, weights: np.ndarray) -> dict[str, float | None]:
    valid = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not np.any(valid):
        return {"p50": None, "p95": None, "p99": None, "max": None, "total_weight": 0.0}
    values, weights = values[valid], weights[valid]
    order = np.argsort(values)
    values, weights = values[order], weights[order]
    cumulative = np.cumsum(weights)
    return {
        **{name: float(values[min(np.searchsorted(cumulative, frac * cumulative[-1]), len(values) - 1)])
           for name, frac in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99))},
        "max": float(values[-1]), "total_weight": float(cumulative[-1]),
    }


def mixed_holdout(native: np.ndarray, ups: np.ndarray, method: str) -> tuple[np.ndarray, list[float]]:
    rows = []
    points = []
    for i, te in enumerate(native):
        if not (NODES[0] <= te <= NODES[-1]) or i == 0 or i == len(native) - 1:
            continue
        keep = np.arange(len(native)) != i
        source, strengths = native[keep], ups[:, keep]
        # Reconstruct every derived assembly knot from the training-only source.
        # Leaving frozen assembly values unchanged would leak the held source value.
        derived = interpolate(source, strengths, NODES, "linear-te")
        knots = np.unique(np.concatenate((source, NODES)))
        original = {float(value): j for j, value in enumerate(source)}
        generated = {float(value): j for j, value in enumerate(NODES)}
        columns = [strengths[:, original[float(x)]] if float(x) in original else derived[:, generated[float(x)]]
                   for x in knots]
        actual = interpolate(knots, np.column_stack(columns), np.array([te]), method)[:, 0]
        rows.append(np.abs(actual - ups[:, i]) / np.maximum(ups[:, i], np.finfo(float).tiny))
        points.append(float(te))
    return np.asarray(rows), points


def save(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def conditions(root: Path) -> dict[str, dict[str, dict]]:
    files = {
        "strict-fixed": (MODEL45, "strict-fixed.cli.json"),
        "strict-quasineutral": (MODEL45, "strict-quasineutral.cli.json"),
        "restricted-fixed": (MODEL45, "restricted-fixed.cli.json"),
        "internal-fixed": (MODEL250, "smoke-mcelroy250.cli.json"),
    }
    by_model: dict[str, dict[str, dict]] = {MODEL45: {}, MODEL250: {}}
    for name, (model, filename) in files.items():
        result = json.loads((root / filename).read_bytes())
        if result.get("model_id") != model:
            raise ValueError(f"wrong reference model in {filename}: expected {model}")
        by_model[model][name] = result
    return by_model


def build_weights(pairs, result: dict, upper_ids: set[str]) -> tuple[np.ndarray, np.ndarray]:
    pops = result["populations_m3"]
    te, ne = result["input"]["te_eV"], result["ne_m3"]
    flux = np.array([
        ne * (pops[exc.from_level_id] * evaluate_kinetic_process(exc, te).coefficient_si
              + pops[dec.from_level_id] * evaluate_kinetic_process(dec, te).coefficient_si)
        for exc, dec in zip(pairs.excitation, pairs.deexcitation, strict=True)
    ])
    # Direct feeding into an identified line's upper level is a proxy, not
    # a radiative-yield derivative or a full cascade sensitivity.
    key = np.array([
        ne * pops[p.from_level_id] * evaluate_kinetic_process(p, te).coefficient_si
        if p.to_level_id in upper_ids else 0.0
        for p in pairs.excitation
    ])
    return flux, key


def bind_quasineutral(result: dict, loaded, pairs, te: float, method: str) -> dict:
    """Attach versioned identity and scoped warnings to an offline result."""
    request = CRResearchRequest(model_id=MODEL45, mode="quasineutral", te_eV=te, ne_m3=None,
                                total_ar_m3=1e18, include_lines=False).model_dump(mode="json")
    envelope = {"input": request, "dataset_sha256": loaded.entry["dataset_sha256"]}
    condition, observation, source = prototype_identities(envelope, method, pairs)
    return {
        **result, "input": request, "dataset_sha256": loaded.entry["dataset_sha256"],
        "raw_source_sha256": pairs.source_sha256, "source_data_identity": source,
        "condition_identity": condition, "observation_identity": observation,
        "temperature_evaluation": f"{VERSION}:{method}",
        "warnings": [
            "Offline prototype uses a research-only continuous-temperature evaluator; "
            "production McElroy models accept tabulated nodes only.",
            "Unvalidated off-grid calculation; no model-specific truncation evidence applies.",
        ],
    }


def quasineutral(loaded, pairs, parsed, te: float, method: str) -> dict:
    if not NODES[0] <= te <= NODES[-1] or te in NODES:
        raise ValueError("quasineutral prototype requires an off-grid temperature within the research interval")
    native = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
    knots = np.unique(np.concatenate((native, NODES)))
    knot_strength = interpolate(native, pairs.upsilon, knots, "linear-te")
    strength = interpolate(knots, knot_strength, np.asarray([te]), method)
    up, down = paired_rates(pairs, strength, np.asarray([te]))
    table = {p.process_id: float(arr[index, 0]) for group, arr in
             ((pairs.excitation, up), (pairs.deexcitation, down)) for index, p in enumerate(group)}

    def evaluator(process, temperature, *, allow_extrapolation=False):
        if process.source_id != MCELROY_SOURCE_ID:
            return evaluate_kinetic_process(process, temperature, allow_extrapolation=allow_extrapolation)
        if temperature != te or allow_extrapolation:
            raise ValueError("offline research coefficient used outside its condition")
        return RateEvaluation(process.process_id, table[process.process_id], "m3/s", 1, te,
                              interpolation="R2.2-offline:" + method)

    request = CRResearchRequest(model_id=MODEL45, mode="quasineutral", te_eV=te, ne_m3=None,
                                total_ar_m3=1e18, include_lines=False)
    with (
        patch("arspectwin.kinetics.atomic_dataset_solver.evaluate_kinetic_process", evaluator),
        patch("arspectwin.simulate.cr_metrics.evaluate_kinetic_process", evaluator),
    ):
        result = run_cr_research_spectrum(request, loaded=loaded).model_dump(mode="json")
    if not result["solver_acceptance"] or not all(result["solver_acceptance"].values()):
        raise ValueError(f"quasineutral numerical acceptance failed at {te:g} eV for {method}")
    return bind_quasineutral({
        "mode": "quasineutral", "te_eV": te, "method": method, "unvalidated_offgrid": True,
        "ne_m3": result["ne_m3"], "fractions": result["fractions"], "key_lines": result["key_lines"],
        "visible_W_m2_sr": result["visible_line_radiance_W_m2_sr"],
        "solver_acceptance": result["solver_acceptance"], "full_matrix_normalized_residual": result["full_matrix_normalized_residual"],
        "populations_m3": result["populations_m3"], "theory_wavelength_nm": result["theory_wavelength_nm"],
        "theory_radiance_W_m2_sr_nm": result["theory_radiance_W_m2_sr_nm"],
    }, loaded, pairs, te, method)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-adf04", default=default_raw_path(), type=Path)
    parser.add_argument("--release-evidence", default=ROOT / "reports/r2-release-9055045", type=Path)
    parser.add_argument("--skip-quasineutral", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    parsed, source_sha = load_parsed_source(args.raw_adf04)
    native = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
    evidence = conditions(args.release_evidence)
    report = {
        "status": "OFFLINE_METHOD_RESEARCH", "source_sha256": source_sha,
        "protocol": "Source holdout followed by recomputation of all 15 derived assembly knots, then mixed-knot candidate evaluation.",
        "warning": "Key-line endpoint excitation weighting is a direct-feeding proxy; it does not include cascade or coupled level-population response.",
        "models": {}, "quasineutral_exploratory_spectra": [],
    }
    for model in (MODEL45, MODEL250):
        loaded = load_cr_research_model(model, asset_root=args.asset_root)
        pairs = replace(mapped_pairs(loaded, parsed), source_sha256=source_sha)
        if len(pairs.excitation) != (990 if model == MODEL45 else 31118):
            raise ValueError(f"unexpected verified collision pair count for {model}")
        upper = {item.upper_level_id for item in loaded.dataset.snapshot.transitions
                 if item.transition_id in {line["transition_id"] for line in KEY_LINES.values()}}
        by_case = {}
        expected = {
            "strict-fixed": {"mode": "fixed_ne", "te_eV": 1.0, "ne_m3": 1e18, "total_ar_m3": 1e18},
            "strict-quasineutral": {"mode": "quasineutral", "te_eV": 1.0, "ne_m3": None, "total_ar_m3": 1e18},
            "restricted-fixed": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18},
            "internal-fixed": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 3e17},
        }
        for name, result in evidence[model].items():
            verify_evidence(loaded, result, expected[name])
            by_case[name] = {
                "te_eV": result["input"]["te_eV"], "mode": result["input"]["mode"],
                "ne_m3": result["ne_m3"], "condition_identity": result["condition_identity"],
                "weights": build_weights(pairs, result, upper),
            }
        methods = {}
        knots = np.unique(np.concatenate((native, NODES)))
        knot_strength = interpolate(native, pairs.upsilon, knots, "linear-te")
        # Both sides of all interior assembly nodes and ADF04 knots within the
        # research range. The small offset is a diagnostic, not an error bound.
        interior = knots[(knots > NODES[0]) & (knots < NODES[-1])]
        epsilon = 1e-8
        probes = np.sort(np.concatenate((interior - epsilon, interior, interior + epsilon)))
        for method in METHODS:
            errors, te = mixed_holdout(native, pairs.upsilon, method)
            rows = {}
            for name, condition in by_case.items():
                flux, key = condition["weights"]
                rows[name] = {
                    "gross_pair_flux_weighted": weighted_quantile(errors.ravel(), np.tile(flux, len(te))),
                    "direct_key_line_feeding_weighted": weighted_quantile(errors.ravel(), np.tile(key, len(te))),
                    "reference_te_eV": condition["te_eV"], "reference_mode": condition["mode"],
                    "reference_ne_m3": condition["ne_m3"], "condition_identity": condition["condition_identity"],
                }
            strengths = interpolate(knots, knot_strength, probes, method)
            up, down = paired_rates(pairs, strengths, probes)
            middle = np.arange(1, len(probes), 3)
            # Interior native/frozen knots are far apart relative to epsilon.
            if not np.allclose(probes[middle], interior, rtol=0, atol=1e-14):
                raise ValueError("continuity probe temperatures overlap")
            excursions = []
            for rates in (up, down):
                center = rates[:, middle]
                for index in (middle - 1, middle + 1):
                    excursions.append(np.abs(rates[:, index] - center) /
                                      np.maximum(center, np.finfo(float).tiny))
            methods[method] = {
                "unweighted": stats(errors.ravel()), "per_reference_condition": rows,
                "two_sided_continuity_diagnostic": {
                    "offset_eV": epsilon, "interior_knot_count": len(interior),
                    "relative_rate_changes": stats(np.concatenate(excursions, axis=1).ravel()),
                },
            }
        report["models"][model] = {
            "dataset_sha256": loaded.entry["dataset_sha256"], "pairs": len(pairs.excitation),
            "held_out_temperatures_eV": te, "candidate_methods": methods,
        }
        if model == MODEL45 and not args.skip_quasineutral:
            for sample in SAMPLES:
                for method in METHODS:
                    result = quasineutral(loaded, pairs, parsed, sample, method)
                    fname = f"quasi-{method}-{sample:g}.json"
                    save(args.output / fname, result)
                    report["quasineutral_exploratory_spectra"].append({
                        key: result[key] for key in ("te_eV", "method", "ne_m3", "fractions", "visible_W_m2_sr",
                                                      "solver_acceptance", "full_matrix_normalized_residual",
                                                      "condition_identity", "observation_identity", "source_data_identity",
                                                      "raw_source_sha256", "warnings")
                    })
                    print("quasineutral", sample, method, flush=True)
        del loaded, pairs
    save(args.output / "validation.json", report)


if __name__ == "__main__":
    main()
