"""Compare two FAC capture bundles on the frozen CR network as sensitivity controls."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rr_table,
    parse_fac_transition_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV
from scripts.r44_fac_anchor_control import GRID, mixing_weights

TARGETS = {
    "ArI:T02": ("3p5.4s1", 4, "odd"),
    "ArI:AKD82_F021": ("3p5.3d1", 8, "odd"),
    "ArI:T07": ("3p5.4p1", 6, "even"),
    "ArII:T01": ("3p5", 3, "odd"),
    "ArII:T02": ("3p5", 1, "odd"),
}
BRANCHES = (("ArI:T07", "ArI:T02"), ("ArI:AKD82_F021", "ArI:T07"))
CAPTURE_TARGETS = ("ArI:T02", "ArI:AKD82_F021")
PARENTS = ("ArII:T01", "ArII:T02")


def identify(path: Path) -> dict[str, dict]:
    levels = parse_fac_levels(path)
    mapped = {}
    for state, key in TARGETS.items():
        matches = [
            level for level in levels
            if (level["configuration"], level["two_j"], level["parity"]) == key
        ]
        if len(matches) != 1:
            raise ValueError(f"non-unique config/J/parity for {state}")
        mapped[state] = matches[0]
    return mapped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--coarse", type=Path, required=True)
    parser.add_argument("--fine", type=Path, required=True)
    parser.add_argument("--grid-size", nargs=2, type=int, default=(32, 64))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    ds = model.dataset
    levels = {level.level_id: level for level in ds.snapshot.levels}
    coarse_count, fine_count = args.grid_size
    if coarse_count < 2 or fine_count <= coarse_count:
        raise ValueError("fine mesh must contain more points than the coarse mesh")
    mapped = identify(args.fine / "capture.lev")
    if mapped != identify(args.coarse / "capture.lev"):
        raise ValueError("FAC state identities differ between grids")
    mixing = mixing_weights(args.fine / "capture.mix")
    for state, fac_level in mapped.items():
        if fac_level["two_j"] + 1 != levels[state].degeneracy:
            raise ValueError(f"statistical weight differs for {state}")
    tr = parse_fac_transition_table(args.fine / "capture.tr")
    fingerprints = []
    for upper, lower in BRANCHES:
        ui, li = mapped[upper]["index"], mapped[lower]["index"]
        links = [t for t in tr if (t["upper_index"], t["lower_index"]) == (ui, li)]
        frozen = [
            t for t in ds.snapshot.transitions
            if (t.upper_level_id, t.lower_level_id) == (upper, lower)
        ]
        if len(links) != 1 or len(frozen) != 1 or links[0]["a_s"] <= 0:
            raise ValueError(f"unique positive E1 fingerprint missing for {upper} -> {lower}")
        fingerprints.append({
            "from": upper, "to": lower,
            "fac_A_s-1": links[0]["a_s"], "frozen_A_s-1": frozen[0].einstein_a_s,
        })
    keys = {(target, parent): (mapped[target]["index"], mapped[parent]["index"])
            for target in CAPTURE_TARGETS for parent in PARENTS}
    optional = ("ArI:AKD82_F021", "ArII:T02")
    rates = {}
    for count, root in ((coarse_count, args.coarse), (fine_count, args.fine)):
        blocks = [
            b for b in parse_fac_rr_table(root / "capture.rr")
            if (b["lower_index"], b["upper_index"]) in keys.values()
        ]
        observed = {(b["lower_index"], b["upper_index"]) for b in blocks}
        required = set(keys.values()) - {keys[optional]}
        if not required <= observed or len(blocks) != len(observed) or any(
            len(b["rows"]) != count for b in blocks
        ):
            raise ValueError("FAC grid lacks complete and unique required capture endpoints")
        rates[count] = {
            (r["lower_index"], r["upper_index"]): r
            for r in rr_maxwellian_rates(blocks, list(GRID))
        }
    if rates[coarse_count].keys() != rates[fine_count].keys():
        raise ValueError("FAC capture branches differ across grids")
    selected = {}
    channels = []
    for (target, parent), key in keys.items():
        if key not in rates[fine_count]:
            channels.append({
                "from": parent, "to": target,
                "status": "no_FAC_block_in_either_grid_frozen_channel_unchanged",
            })
            continue
        pair = rates[coarse_count][key], rates[fine_count][key]
        if pair[0]["threshold_eV"] != pair[1]["threshold_eV"]:
            raise ValueError("FAC capture thresholds differ across grids")
        threshold = pair[1]["threshold_eV"]
        level_difference = mapped[parent]["energy_eV"] - mapped[target]["energy_eV"]
        if abs(threshold - level_difference) > 1e-3:
            raise ValueError(f"FAC capture threshold does not agree with {(parent, target)}")
        frozen_threshold = (
            AR_I_IONIZATION_EV + levels[parent].energy_eV - levels[target].energy_eV
        )
        old = [
            p for p in ds.processes if (p.from_level_id, p.to_level_id) == (parent, target)
            and p.recombination_mechanism == "radiative"
        ]
        if len(old) != 1 or old[0].grid_eV != GRID:
            raise ValueError(f"expected one matching frozen RR table for {(parent, target)}")
        coarse, fine = (r["rate_coefficients_m3_s"] for r in pair)
        if min(*coarse, *fine) <= 0:
            raise ValueError("expected positive RR channels for independent comparison")
        selected[old[0].process_id] = tuple(fine)
        channels.append({
            "from": parent, "to": target, "baseline_source_id": old[0].source_id,
            "fac_binding_threshold_eV": threshold,
            "fac_level_difference_eV": level_difference,
            "frozen_binding_threshold_eV": frozen_threshold,
            "frozen_rates_m3_s": old[0].values, "fac_rates_m3_s": fine,
            "max_grid_relative_change": max(
                abs(a / b - 1) for a, b in zip(coarse, fine, strict=True)
            ),
        })
    rows = []
    line = next(t for t in ds.snapshot.transitions if t.transition_id == "rad:ArI:T07->ArI:T02")
    for target in (None, *CAPTURE_TARGETS):
        changed = ds.model_copy(update={"processes": tuple(
            p.model_copy(update={"values": selected[p.process_id]})
            if target == p.to_level_id and p.process_id in selected else p
            for p in ds.processes
        )})
        for ne in (1e16, 1e18):
            result = solve_atomic_kinetic_dataset(changed, te_eV=1, ne_m3=ne, total_ar_m3=1e18)
            require_solution_acceptance(result["solution_acceptance"], mode="fixed_ne")
            rows.append({
                "only_replace_RR_into": target, "te_eV": 1.0, "ne_m3": ne,
                "fractions": result["fractions"],
                "line_811p75_photons_m-3_s-1": (
                    line.einstein_a_s * result["population_m3"][line.upper_level_id]
                ),
            })
    output = {
        "scope": "Provisional cfg/J/parity and E1 matched RR sensitivity only. "
        "Energy offsets and source accuracy remain subject to scientific admission.",
        "parent_dataset_sha256": model.entry["dataset_sha256"],
        "grid_size": args.grid_size,
        "code_sha256": sha256_file(
            Path(__file__).with_name("fac_inputs") / "r45_low_state_rr.py"
        ),
        "assets_sha256": {
            label: {name: sha256_file(path / name) for name in (
                "capture.lev", "capture.mix", "capture.tr", "capture.rr",
            )}
            for label, path in (("coarse", args.coarse), ("fine", args.fine))
        },
        "mapped": {state: {
            **level, "dominant_weight": mixing[level["index"]],
            "frozen_excitation_eV": levels[state].energy_eV,
            "frozen_g": levels[state].degeneracy,
        } for state, level in mapped.items()},
        "E1_fingerprints": fingerprints, "channels": channels, "rows": rows,
    }
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(output, out, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
