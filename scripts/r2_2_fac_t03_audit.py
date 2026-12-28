"""Audit candidate T03 rates and calculate conditional three-body coefficients."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from scipy.constants import elementary_charge, h, m_e, pi

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.simulate.cr_research import load_cr_research_model
from scripts.run_crv13_m8_ar2_ionization import _chi_from_pair

TARGETS = {113: "ArIII:T01", 114: "ArIII:T02", 115: "ArIII:T03", 120: "ArIII:T04", 121: "ArIII:T05"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--fac-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    model = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=args.asset_root)
    levels = {level.level_id: level for level in model.dataset.snapshot.levels}
    fac_levels = {level["index"]: level for level in parse_fac_levels(args.fac_dir / "dense.lev")}
    source = fac_levels[2]
    if source["configuration"] != "3s1" or source["two_j"] != 1:
        raise ValueError("unexpected FAC source identity")
    rows = []
    for block in parse_fac_rate_table(args.fac_dir / "dense.cir"):
        if block["lower_index"] != 2 or block["upper_index"] not in TARGETS:
            continue
        target = TARGETS[block["upper_index"]]
        final = fac_levels[block["upper_index"]]
        model_final = levels[target]
        if final["configuration"] != "3p4" or final["degeneracy"] != model_final.degeneracy:
            raise ValueError(f"candidate terminal configuration or J differs: {target}")
        threshold = block["threshold_eV"]
        rates = []
        for temperature, _, printed in block["rows"]:
            coefficient = printed * 1e-16
            inverse = three_body_from_ionization(
                coefficient, temperature, ionization_energy_eV=threshold,
                neutral_statistical_weight=source["degeneracy"],
                ion_statistical_weight=final["degeneracy"],
            )
            independent = (
                source["degeneracy"] / (2 * final["degeneracy"])
                * (h * h / (2 * pi * m_e * elementary_charge * temperature)) ** 1.5
                * math.exp(threshold / temperature)
            )
            rates.append({
                "temperature_eV": temperature, "fac_printed_rate": printed,
                "k_assuming_m3_s": coefficient, "beta_assuming_m6_s": inverse,
                "detailed_balance_residual": abs(inverse / (coefficient * independent) - 1),
            })
        model_ion = next((p for p in model.dataset.processes if p.kind == "ionization"
                          and p.from_level_id == "ArII:T03" and p.to_level_id == target), None)
        model_tbr = next((p for p in model.dataset.processes if p.kind == "recombination"
                          and p.recombination_mechanism == "three_body"
                          and p.from_level_id == target and p.to_level_id == "ArII:T03"), None)
        threshold_model = None
        if model_ion and model_tbr:
            threshold_model = _chi_from_pair(
                model_ion.values, model_tbr.values, model_ion.grid_eV,
                levels["ArII:T03"].degeneracy, model_final.degeneracy,
            )
        rows.append({
            "target": target, "fac_level": final, "model_level": model_final.model_dump(),
            "threshold_eV": threshold, "model_threshold_from_legacy_pair_eV": threshold_model,
            "temperatures": rates,
        })
    if len(rows) != 5 or any(len(row["temperatures"]) != 8 for row in rows):
        raise ValueError("missing candidate T03 channels or temperature points")
    inputs = [args.fac_dir / name for name in ("dense.lev", "dense.cir", "dense.ci.b")]
    files = []
    for path in inputs:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        files.append({"path": str(path), "sha256": digest, "bytes": path.stat().st_size})
    result = {
        "status": "THEORETICAL_CANDIDATE_NOT_ADMITTED",
        "model_sha256": model.entry["dataset_sha256"], "fac_source": source,
        "model_source": levels["ArII:T03"].model_dump(), "fac_files": files,
        "rate_unit_assumption": "FAC printed rate multiplied by 1e-16; independently verify units",
        "mapping_warning": (
            "Configuration and J match; energy-order mapping needs independent review"
        ),
        "channels": rows,
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    point_count = sum(len(row["temperatures"]) for row in rows)
    print("Candidate channels", len(rows), "temperature points", point_count)


if __name__ == "__main__":
    main()
