"""Calculate state-resolved Ar I ground ↔ Ar II anchor sensitivity with FAC 1.1.5."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from math import exp
from pathlib import Path

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_rr_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.atomic.mcelroy_product import write_provenance
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import SourceRecord
from arspectwin.simulate.cr_research import (
    MCELROY45_MODEL_ID,
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV

GRID = tuple(1.0 + i / 4 for i in range(15))
GROUND = "ArI:T01"
G1, G2, T03 = "ArII:T01", "ArII:T02", "ArII:T03"
SOURCE = "r44-fac-1.1.5-ar1-anchor"


def find_anchor_levels(path: Path) -> dict[str, dict]:
    fac = parse_fac_levels(path)
    codes = {
        GROUND: ("3p6", 0, "even"),
        G1: ("3p5", 3, "odd"),
        G2: ("3p5", 1, "odd"),
        T03: ("3s1", 1, "even"),
    }
    selected = {}
    for state, code in codes.items():
        matches = [lv for lv in fac if (lv["configuration"], lv["two_j"], lv["parity"]) == code]
        if state == T03:
            # Only the low 3s-hole eigenstate is in the NIST T03 excitation
            # range. The other mixed 2S-like eigenstate lies ~27.61 eV up.
            matches = [
                lv for lv in matches if 12.0 < lv["energy_eV"] - selected[G1]["energy_eV"] < 15.0
            ]
        if len(matches) != 1:
            raise ValueError(f"ambiguous FAC anchor identity for {state}")
        selected[state] = matches[0]
    return selected


def mixing_weights(path: Path) -> dict[int, float]:
    lines = path.read_text().split("Mixing Coefficients", 1)[1].splitlines()
    return {
        int(line.split()[1]): float(lines[i + 1].split()[-2]) ** 2
        for i, line in enumerate(lines)
        if line.startswith("#")
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--fac32", required=True, type=Path)
    parser.add_argument("--fac64", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    fac = args.fac64
    states = find_anchor_levels(fac / "anchor.lev")
    if states != find_anchor_levels(args.fac32 / "anchor.lev"):
        raise ValueError("FAC grids have different endpoint identities")
    weights = mixing_weights(fac / "anchor.mix")
    indices = {state: lv["index"] for state, lv in states.items()}
    pairs = {(indices[GROUND], indices[state]) for state in (G1, G2, T03)}
    rates = {}
    rr_thresholds = {}
    for n, root in ((32, args.fac32), (64, fac)):
        rows = [
            row
            for row in parse_fac_rr_table(root / f"anchor-{n}.rr")
            if (row["lower_index"], row["upper_index"]) in pairs
        ]
        identities = {(row["lower_index"], row["upper_index"]) for row in rows}
        if (
            identities != pairs or len(rows) != len(pairs)
            or any(len(row["rows"]) != n for row in rows)
        ):
            raise ValueError("incomplete FAC reference RR grids")
        rr_thresholds[n] = {row["upper_index"]: row["threshold_eV"] for row in rows}
        rates[n] = {
            row["upper_index"]: tuple(row["rate_coefficients_m3_s"])
            for row in rr_maxwellian_rates(rows, list(GRID))
        }
    if rr_thresholds[32] != rr_thresholds[64]:
        raise ValueError("FAC reference RR grids have inconsistent thresholds")
    ci = [
        row
        for row in parse_fac_rate_table(fac / "anchor.cir")
        if (row["lower_index"], row["upper_index"]) == (indices[GROUND], indices[T03])
    ]
    if len(ci) != 1 or tuple(row[0] for row in ci[0]["rows"]) != GRID:
        raise ValueError("missing state-resolved 15-node FAC CI block")
    ion = tuple(row[2] * 1e-16 for row in ci[0]["rows"])
    levels = {level.level_id: level for level in base.dataset.snapshot.levels}
    neutral_weight = levels[GROUND].degeneracy
    ion_weight = levels[T03].degeneracy
    if (neutral_weight, ion_weight) != tuple(states[s]["two_j"] + 1 for s in (GROUND, T03)):
        raise ValueError("FAC and frozen endpoint statistical weights disagree")
    # Preserve the FAC threshold for the explicitly FAC-native sensitivity control.
    threshold = ci[0]["threshold_eV"]
    model_threshold = (
        AR_I_IONIZATION_EV + levels[T03].energy_eV - levels[GROUND].energy_eV
    )
    beta = tuple(
        three_body_from_ionization(
            k,
            t,
            ionization_energy_eV=threshold,
            neutral_statistical_weight=neutral_weight,
            ion_statistical_weight=ion_weight,
        )
        for k, t in zip(ion, GRID, strict=True)
    )
    files = {
        "fac": {
            name: sha256_file(fac / name)
            for name in ("anchor.lev", "anchor.mix", "anchor.cir", "anchor-64.rr")
        },
        "rr32": {
            name: sha256_file(args.fac32 / name) for name in ("anchor.lev", "anchor-32.rr")
        },
    }
    fac_timestamp = next(
        int(line.split("=", 1)[1])
        for line in (fac / "anchor.lev").read_text().splitlines()
        if line.startswith("TSess")
    )
    src = SourceRecord.model_validate(
        {
            "source_id": SOURCE,
            "source_version": "FAC 1.1.5 explicit ground anchors",
            "access_date": datetime.fromtimestamp(fac_timestamp, tz=UTC).date(),
            "source_hash": "sha256:"
            + hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
            "license_status": "unknown",
        }
    )
    old = base.dataset.processes
    duplicate = [p for p in old if {p.from_level_id, p.to_level_id} == {GROUND, T03}]
    if duplicate:
        raise ValueError("a process already connects the neutral ground and T03")
    for case in ("ground_rr_only", "t03_ci_tbr_rr_only"):
        if case == "ground_rr_only":
            processes = tuple(
                p.model_copy(
                    update={"values": rates[64][indices[p.from_level_id]], "source_id": SOURCE}
                )
                if p.recombination_mechanism == "radiative"
                and p.to_level_id == GROUND
                and p.from_level_id in (G1, G2)
                and p.grid_eV == GRID
                else p
                for p in old
            )
            if sum(a != b for a, b in zip(old, processes, strict=True)) != 2:
                raise ValueError("expected two pre-existing Ar I ground RR processes")
        else:
            common = {"axis": "electron_temperature_eV", "grid_eV": GRID, "source_id": SOURCE}
            processes = old + (
                KineticProcess(
                    **common,
                    process_id="r44fac:ion:ArI:T01->ArII:T03",
                    kind="ionization",
                    quantity="maxwellian_rate",
                    unit="m3/s",
                    from_level_id=GROUND,
                    to_level_id=T03,
                    values=ion,
                ),
                KineticProcess(
                    **common,
                    process_id="r44fac:tbr:ArII:T03->ArI:T01",
                    kind="recombination",
                    quantity="maxwellian_three_body_rate",
                    unit="m6/s",
                    recombination_mechanism="three_body",
                    from_level_id=T03,
                    to_level_id=GROUND,
                    values=beta,
                ),
                KineticProcess(
                    **common,
                    process_id="r44fac:rr:ArII:T03->ArI:T01",
                    kind="recombination",
                    quantity="maxwellian_rate",
                    unit="m3/s",
                    recombination_mechanism="radiative",
                    from_level_id=T03,
                    to_level_id=GROUND,
                    values=rates[64][indices[T03]],
                ),
            )
        label = f"crv13_r44_{case}_control"
        snapshot = {
            **dict(base.dataset.snapshot),
            "snapshot_id": label,
            "sources": base.dataset.snapshot.sources + (src,),
        }
        ds = AtomicKineticDataset.model_validate(
            {**dict(base.dataset), "snapshot": snapshot, "processes": processes},
        )
        folder = args.out / label
        folder.mkdir()
        path = folder / "dataset.json"
        path.write_text(ds.model_dump_json() + "\n", encoding="utf-8", newline="\n")
        write_provenance(ds, folder / "provenance.csv")
        entry = {
            **base.entry,
            "model_id": label,
            "version_label": label,
            "evidence_summary": None,
            "dataset_sha256": sha256_file(path),
            "production_admission": False,
            "t03_balance": {
                "fac_threshold_eV": threshold,
                "target_threshold_eV": model_threshold,
                "neutral_statistical_weight": neutral_weight,
                "ion_statistical_weight": ion_weight,
                "nodes": [
                    {"te_eV": t, "fac_to_target_inverse_ratio_at_same_ci": (
                        exp((threshold - model_threshold) / t)
                    )}
                    for t in GRID
                ],
                "status": "FAC_native_sensitivity_only_pending_target_energy_consistent_rates",
            },
            "scientific_warnings": ["FAC anchor sensitivity control pending scientific approval."],
        }
        model = LoadedCRResearchModel(entry, ds, "local_research_control", 0)
        metadata = {
            "model_id": label,
            "dataset_sha256": entry["dataset_sha256"],
            "parent_sha256": base.entry["dataset_sha256"],
            "provenance_sha256": sha256_file(folder / "provenance.csv"),
            "input_sha256": files,
            "level_count": len(ds.snapshot.levels),
            "process_count": len(ds.processes),
            "production_admission": False,
            "states": {
                k: {**v, "leading_configuration_component_weight": weights[v["index"]]}
                for k, v in states.items()
            },
            "rr_32_to_64_max_relative_diff": {
                state: max(
                    abs(a / b - 1)
                    for a, b in zip(
                        rates[32][indices[state]], rates[64][indices[state]], strict=True
                    )
                )
                for state in (G1, G2, T03)
            },
        }
        (folder / "manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        for ne in (1e16, 1e18):
            request = CRResearchRequest(
                model_id=label,
                te_eV=1.0,
                ne_m3=ne,
                min_nm=200,
                max_nm=1100,
                include_lines=False,
                forward=CRForwardOptions(),
            )
            result = run_cr_research_spectrum(request, loaded=model)
            (folder / f"ne-{ne:.0e}.json").write_text(result.model_dump_json(), encoding="utf-8")
            print(case, ne, result.fractions, flush=True)


if __name__ == "__main__":
    main()
