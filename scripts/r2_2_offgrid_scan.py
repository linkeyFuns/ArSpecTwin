# ruff: noqa: E501
"""Generate an explicitly offline, unvalidated McElroy45 off-grid spectral scan."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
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
from scripts.r2_1_temperature_study import (
    MODEL45,
    NODES,
    VERSION,
    interpolate,
    mapped_pairs,
    paired_rates,
    prototype_identities,
)

TEMPERATURES = (1.1, 1.4, 1.9)
WIDTHS = (0.5, 1.0)
METHOD = "linear-te"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("fixed_ne", "quasineutral"))
    parser.add_argument("--temperature", action="append", type=float, help="Off-grid Te in eV. Repeat to scan.")
    parser.add_argument("--electron-density", action="append", type=float, help="Fixed electron density in m^-3.")
    parser.add_argument("--raw-adf04", default=default_raw_path(), type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    parsed, raw_sha = load_parsed_source(args.raw_adf04)
    loaded = load_cr_research_model(MODEL45, asset_root=args.asset_root)
    if loaded.resolution_mode != "explicit_asset_root":
        raise ValueError("an explicitly restored asset root is required")
    pairs = replace(mapped_pairs(loaded, parsed), source_sha256=raw_sha)
    native = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
    knots = np.unique(np.concatenate((native, NODES)))
    strengths = interpolate(native, pairs.upsilon, knots, "linear-te")
    if args.mode == "quasineutral" and args.electron_density:
        parser.error("--electron-density is applicable only in fixed_ne mode")
    densities = (args.electron_density or (1e17, 1e18)) if args.mode == "fixed_ne" else (None,)
    rows = []
    for te in args.temperature or TEMPERATURES:
        if te in NODES or te < NODES[0] or te > NODES[-1]:
            raise ValueError("scan temperatures must be off-grid and inside the interpolation interval")
        values = interpolate(knots, strengths, np.array([te]), METHOD)
        up, down = paired_rates(pairs, values, np.array([te]))
        rates = {p.process_id: float(array[index, 0])
                 for group, array in ((pairs.excitation, up), (pairs.deexcitation, down))
                 for index, p in enumerate(group)}

        def evaluate(process, temperature, *, allow_extrapolation=False, _te=te, _rates=rates):
            if process.source_id != MCELROY_SOURCE_ID:
                return evaluate_kinetic_process(process, temperature, allow_extrapolation=allow_extrapolation)
            if temperature != _te or allow_extrapolation:
                raise ValueError("offline coefficients are valid only for the requested temperature")
            return RateEvaluation(process.process_id, _rates[process.process_id], "m3/s", 1, _te,
                                  interpolation=f"{VERSION}:{METHOD}")

        for ne in densities:
            previous = None
            for width in WIDTHS:
                request = CRResearchRequest(model_id=MODEL45, mode=args.mode, te_eV=te, ne_m3=ne,
                    total_ar_m3=1e18, min_nm=200, max_nm=1100, pixel_count=4096,
                    instrument_fwhm_nm=width, include_lines=True)
                with (patch("arspectwin.kinetics.atomic_dataset_solver.evaluate_kinetic_process", evaluate),
                      patch("arspectwin.simulate.cr_metrics.evaluate_kinetic_process", evaluate)):
                    result = run_cr_research_spectrum(request, loaded=loaded).model_dump(mode="json")
                if len(result["lines"]) != result["line_count"] or not result["lines"]:
                    raise ValueError("complete line output is required")
                condition, observation, source = prototype_identities(result, METHOD, pairs)
                result["condition_identity"], result["observation_identity"] = condition, observation
                result["temperature_evaluation"] = f"{VERSION}:{METHOD}"
                result["warnings"] = [warning for warning in result["warnings"]
                                      if not warning.startswith("McElroy 碰撞速率仅接受")]
                result["warnings"].append("Offline unvalidated off-grid prototype. Production uses frozen nodes.")
                if previous and (previous["condition_identity"] != condition
                        or previous["observation_identity"] == observation
                        or previous["theory_radiance_W_m2_sr_nm"] != result["theory_radiance_W_m2_sr_nm"]):
                    raise ValueError("instrument configuration changed the physical source")
                envelope = {"scientific_status": "UNVALIDATED_OFFGRID_RESEARCH_ONLY", "method": METHOD,
                    "raw_source_sha256": raw_sha, "source_data_identity": source, "result": result}
                name = f"{args.mode}-te{te:g}-ne{ne if ne else 'derived'}-width{width:g}.json"
                path = args.output / name
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    json.dump(envelope, stream, ensure_ascii=False, allow_nan=False)
                    stream.write("\n")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                rows.append({"file": name, "sha256": digest, "bytes": path.stat().st_size,
                    "input": result["input"], "dataset_sha256": result["dataset_sha256"],
                    "condition_identity": condition, "observation_identity": observation,
                    "applicability_status": result["applicability_status"],
                    "failed_criteria": result["failed_criteria"], "warnings": result["warnings"],
                    "solver_acceptance": result["solver_acceptance"], "fractions": result["fractions"],
                    "key_lines": result["key_lines"], "line_count": result["line_count"]})
                previous = result
                print(name, result["applicability_status"], flush=True)
    index = {"status": "UNVALIDATED_OFFGRID_RESEARCH_ONLY", "method": METHOD,
        "raw_source_sha256": raw_sha, "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "limitations": ["offline patched evaluator", "no off-grid truncation acceptance", "0.5 nm instrument width sampled over 900 nm on 4096 pixels"],
        "results": rows}
    with (args.output / "index.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(index, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
