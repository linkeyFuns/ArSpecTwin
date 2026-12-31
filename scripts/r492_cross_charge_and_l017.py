"""R4.9.2 WP3: 18-condition ADF11 comparison, top-10 cross-charge audit, and L017 probe report."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_transition_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r42_external_verification import _parse_adf11_blocks
from scripts.r47_ce_excitation_calibration import TE_GRID
from scripts.r47_cross_charge_closure import (
    cosine_similarity,
    mcelroy_config_to_fac,
    parse_expanded_mixing,
)
from scripts.r48_external_comparison import adf11_model_rows
from scripts.r48_mixed_charge_closure import norm_config
from scripts.r49_mixed_charge_identity import IDENTITY_CRITERIA, MAPPED_LOWER_CONFIGS, TARGETS

IP_EV = 15.7596119
PRIORITY_PAIRS = (
    ("ArI:T01", "ArII:T01"),
    ("ArI:T01", "ArII:T02"),
    ("ArI:T02", "ArII:T01"),
    ("ArI:T03", "ArII:T01"),
    ("ArI:T07", "ArII:T01"),
    ("ArI:T15", "ArII:T02"),
    ("ArI:AKD82_F019", "ArII:T01"),
    ("ArI:AKD82_F020", "ArII:T01"),
    ("ArI:AKD82_F052", "ArII:T01"),
    ("ArI:CRV13_19d_tj8_r0", "ArII:T01"),
)


def audit_priority_cross_charge(dataset: AtomicKineticDataset) -> list[dict[str, Any]]:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    by_pair: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for proc in dataset.processes:
        f_sp, t_sp = levels[proc.from_level_id].species, levels[proc.to_level_id].species
        if {f_sp, t_sp} == {"ArI", "ArII"}:
            pair = (
                (proc.from_level_id, proc.to_level_id)
                if f_sp == "ArI"
                else (proc.to_level_id, proc.from_level_id)
            )
            by_pair[pair].append(proc)
    rows: list[dict[str, Any]] = []
    for neutral, ion in PRIORITY_PAIRS:
        members = by_pair.get((neutral, ion), [])
        ci = [p for p in members if p.kind == "ionization"]
        tbr = [p for p in members if p.recombination_mechanism == "three_body"]
        rr = [p for p in members if p.recombination_mechanism == "radiative"]
        dr = [p for p in members if p.recombination_mechanism == "dielectronic"]
        gap = (levels[ion].energy_eV + IP_EV) - levels[neutral].energy_eV
        max_db_err = None
        if ci and tbr:
            errs = []
            for te, k_ci, k_tbr in zip(TE_GRID, ci[0].values, tbr[0].values, strict=True):
                if k_ci > 0 and k_tbr > 0:
                    ref = three_body_from_ionization(
                        k_ci, te, ionization_energy_eV=gap,
                        neutral_statistical_weight=levels[neutral].degeneracy,
                        ion_statistical_weight=levels[ion].degeneracy,
                    )
                    errs.append(abs(k_tbr / ref - 1.0))
            max_db_err = max(errs) if errs else None
        rows.append({
            "neutral": neutral,
            "ion": ion,
            "gap_eV": gap,
            "counts": {"ci": len(ci), "tbr": len(tbr), "rr": len(rr), "dr": len(dr)},
            "sources": sorted({p.source_id for p in members}),
            "ci_1eV": ci[0].values[0] if ci else None,
            "rr_1eV": rr[0].values[0] if rr else None,
            "max_tbr_balance_rel_error": max_db_err,
            "dr_present": bool(dr),
        })
    return rows


def evaluate_l017_probe(probe_prefix: Path) -> dict[str, Any]:
    parsed = load_parsed_source(default_raw_path())[0]
    mc = {lv.index: lv for lv in parsed.levels}
    levs = {x["index"]: x for x in parse_fac_levels(probe_prefix.with_suffix(".lev"))}
    mix = parse_expanded_mixing(probe_prefix.with_suffix(".mix"))
    trs = parse_fac_transition_table(probe_prefix.with_suffix(".tr"))
    mc_groups: dict[tuple[str, int, str], list[Any]] = defaultdict(list)
    for lv in parsed.levels:
        if lv.index <= 73:
            fc = mcelroy_config_to_fac(lv.configuration)
            if fc in MAPPED_LOWER_CONFIGS:
                mc_groups[(fc, int(round(lv.j_value * 2)), lv.parity)].append(lv)
    fac_groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for item in levs.values():
        if item["configuration"] in ("3p5", *MAPPED_LOWER_CONFIGS):
            fac_groups[(item["configuration"], int(item["two_j"]), item["parity"])].append(item)
    lower_map: dict[int, int] = {}
    for key, mlist in mc_groups.items():
        flist = fac_groups.get(key, [])
        if len(mlist) == len(flist):
            for ml, fl in zip(
                sorted(mlist, key=lambda x: x.excitation_energy_eV),
                sorted(flist, key=lambda x: x["energy_eV"]),
                strict=True,
            ):
                lower_map[fl["index"]] = ml.index
    targets_out = []
    for sid, mc_idx in TARGETS:
        lv = mc[mc_idx]
        fc = mcelroy_config_to_fac(lv.configuration)
        tj = int(round(lv.j_value * 2))
        mc_fam: dict[str, float] = defaultdict(float)
        mc_det: dict[int, float] = defaultdict(float)
        mc_tot = 0.0
        for tr in parsed.transitions:
            if tr.upper_index == mc_idx and tr.einstein_a_s > 0:
                lfc = mcelroy_config_to_fac(mc[tr.lower_index].configuration)
                if lfc:
                    mc_fam[norm_config(lfc)] += float(tr.einstein_a_s)
                mc_det[tr.lower_index] += float(tr.einstein_a_s)
                mc_tot += float(tr.einstein_a_s)
        cands = sorted(
            [
                x for x in levs.values()
                if x["configuration"] == fc and x["two_j"] == tj and x["parity"] == lv.parity
            ],
            key=lambda x: x["energy_eV"],
        )
        cand_rows = []
        for c in cands:
            idx = c["index"]
            comps = mix.get(idx, {}).get("components", {})
            tw = sum(v * v for v in comps.values())
            pur = (
                sum(v * v for k, v in comps.items() if k.split("|", 1)[0] == norm_config(fc)) / tw
                if tw > 0 else 0.0
            )
            fam: dict[str, float] = defaultdict(float)
            det: dict[int, float] = defaultdict(float)
            tot = 0.0
            for tr in trs:
                if tr["upper_index"] == idx and tr["a_s"] > 0 and tr["lower_index"] in levs:
                    fam[norm_config(levs[tr["lower_index"]]["configuration"])] += tr["a_s"]
                    ml = lower_map.get(tr["lower_index"])
                    if ml is not None:
                        det[ml] += tr["a_s"]
                    tot += tr["a_s"]
            ratio = tot / mc_tot if mc_tot > 0 else 0.0
            off = float(c["energy_eV"]) - float(lv.excitation_energy_eV)
            fcos = cosine_similarity(mc_fam, fam)
            dcos = cosine_similarity(mc_det, det)
            qual = bool(
                pur >= IDENTITY_CRITERIA["minimum_mixing_purity"]
                and fcos >= IDENTITY_CRITERIA["minimum_e1_branch_family_cosine"]
                and dcos >= IDENTITY_CRITERIA["minimum_e1_detailed_cosine"]
                and IDENTITY_CRITERIA["total_a_ratio_min"]
                <= ratio <= IDENTITY_CRITERIA["total_a_ratio_max"]
                and abs(off) <= IDENTITY_CRITERIA["maximum_abs_energy_offset_eV"]
            )
            cand_rows.append({
                "fac_index": idx, "energy_eV": c["energy_eV"], "energy_offset_eV": off,
                "mixing_purity": pur, "family_cosine": fcos, "detailed_cosine": dcos,
                "total_a_ratio": ratio, "qualifies_identity": qual,
            })
        n_qual = sum(1 for r in cand_rows if r["qualifies_identity"])
        targets_out.append({
            "state_id": sid,
            "status": "admitted_research_identity" if n_qual == 1 else "unresolved",
            "candidates": cand_rows,
        })
    return {
        "probe_prefix": probe_prefix.as_posix(),
        "lev_sha256": sha256_file(probe_prefix.with_suffix(".lev")),
        "mix_sha256": sha256_file(probe_prefix.with_suffix(".mix")),
        "tr_sha256": sha256_file(probe_prefix.with_suffix(".tr")),
        "mapped_lower_levels": len(lower_map),
        "identity_criteria": IDENTITY_CRITERIA,
        "targets": targets_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument(
        "--r491-dataset", type=Path,
        default=Path("outputs/r4-9-1/qualified/crv13_mcelroy45_r491_ar1_ar2_candidate/dataset.json"),
    )
    parser.add_argument(
        "--v3-dataset", type=Path,
        default=Path("outputs/r4-9-2/variants/r492_v3_rydberg_full/dataset.json"),
    )
    parser.add_argument(
        "--r492-dataset", type=Path,
        default=Path("outputs/r4-9-2/candidate/crv13_mcelroy45_r492_physics_candidate/dataset.json"),
    )
    parser.add_argument("--scd", type=Path, default=Path("data/raw/open_adas/scd89_ar.dat"))
    parser.add_argument("--acd", type=Path, default=Path("data/raw/open_adas/acd89_ar.dat"))
    parser.add_argument(
        "--l017-probe", type=Path, default=Path("outputs/r4-9-2/fac-l017-probe/l017probe"),
    )
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9-2/cross-charge-and-l017.json"),
    )
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"refusing to overwrite output: {args.out}")

    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    r491 = AtomicKineticDataset.model_validate_json(args.r491_dataset.read_bytes())
    v3 = AtomicKineticDataset.model_validate_json(args.v3_dataset.read_bytes())
    r492 = AtomicKineticDataset.model_validate_json(args.r492_dataset.read_bytes())

    scd_te, scd_ne, scd = _parse_adf11_blocks(args.scd.read_text(encoding="utf-8"))
    acd_te, acd_ne, acd = _parse_adf11_blocks(args.acd.read_text(encoding="utf-8"))
    if not np.allclose(scd_te, acd_te) or not np.allclose(scd_ne, acd_ne):
        raise ValueError("ADF11 scd/acd grids differ")

    adf11_rows = []
    adf11_summary = {}
    for name, ds in (
        ("frozen_mcelroy45", base.dataset),
        ("r491_candidate", r491),
        ("r492_v3_rydberg_full", v3),
        ("r492_physics_candidate", r492),
    ):
        print(f"ADF11 18-condition comparison: {name}", flush=True)
        rows = adf11_model_rows(name, ds, scd, acd, (scd_te, scd_ne))
        adf11_rows.extend(rows)
        adf11_summary[name] = {
            "max_charge_fraction_abs_diff": max(r["max_charge_fraction_abs_diff"] for r in rows),
            "mean_charge_fraction_abs_diff": float(
                np.mean([r["max_charge_fraction_abs_diff"] for r in rows])
            ),
            "max_abs_log10_ar2_ar1": max(abs(r["log10_ratio_ar2_ar1"]) for r in rows),
            "low_density_1eV_1e16_ArII": next(
                r["model_fractions"]["ArII"]
                for r in rows if math.isclose(r["te_eV"], 1.0) and math.isclose(r["ne_m3"], 1e16)
            ),
            "low_density_1eV_1e16_ADF11_ArII": next(
                r["adas_adf11_fractions"]["ArII"]
                for r in rows if math.isclose(r["te_eV"], 1.0) and math.isclose(r["ne_m3"], 1e16)
            ),
        }

    payload = {
        "schema_version": "r4.9.2-cross-charge-and-l017/1",
        "research_only": True,
        "production_admission": False,
        "adf11_reference_sha256": {
            "scd": sha256_file(args.scd), "acd": sha256_file(args.acd),
        },
        "adf11_summary": adf11_summary,
        "adf11_rows": adf11_rows,
        "priority_cross_charge_audit": audit_priority_cross_charge(r492),
        "l017_bounded_probe": evaluate_l017_probe(args.l017_probe),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "adf11_summary": adf11_summary,
        "l017_status": [
            (t["state_id"], t["status"]) for t in payload["l017_bounded_probe"]["targets"]
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
