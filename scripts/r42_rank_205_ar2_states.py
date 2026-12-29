# ruff: noqa: E501
"""Rank the 205 non-mapped McElroy Ar II states by population and 200-1100 nm spectral impact."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

from arspectwin.atomic.mcelroy_product import (  # noqa: E402
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
)
from arspectwin.kinetics.atomic_dataset_solver import (  # noqa: E402
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402
from arspectwin.spectra.cr_observables import thin_line_radiances  # noqa: E402

ASSET_ROOT = Path("outputs/r4-1-restored")
OUT_PATH = Path("reports/r4-2/ar2-205-priority-ranking.json")
CASES = (
    (1.0, 1e18),
    (1.5, 1e17),
    (2.0, 1e17),
    (3.0, 1e17),
)
TOTAL_AR2_M3 = 1e18
LOS_M = 0.05


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    m45 = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=ASSET_ROOT)
    m250 = load_cr_research_model("crv13_mcelroy250_internal_ar2", asset_root=ASSET_ROOT)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    mapped_indices = {
        int(row["mcelroy_index"]) for row in mapping_rows_from_audit(m45.dataset, parsed)
    }
    ds = m250.dataset
    level_by_id = {lv.level_id: lv for lv in ds.snapshot.levels}
    new_ids = {
        f"ArII:MC2024:L{lv.index:03d}"
        for lv in parsed.levels
        if int(lv.index) not in mapped_indices
    }
    assert len(new_ids) == 205, f"expected 205 non-mapped states, got {len(new_ids)}"

    stats: dict[str, dict[str, float]] = {
        lid: {
            "max_population_share": 0.0,
            "max_emission_200_1100_share": 0.0,
            "max_cascade_to_mapped_share": 0.0,
        }
        for lid in new_ids
    }
    mapped_ids = {f"ArII:MC2024:L{i:03d}" for i in mapped_indices}

    case_summaries: list[dict[str, Any]] = []
    for te, ne in CASES:
        solved = solve_cr_condition(
            ds, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR2_M3,
        )
        require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
        pops = solved["population_m3"]
        rad = thin_line_radiances(ds, pops, line_of_sight_m=LOS_M)
        em_by_upper: dict[str, float] = defaultdict(float)
        total_vis = 0.0
        cascade_by_upper: dict[str, float] = defaultdict(float)
        total_cascade = 0.0
        for tr in ds.snapshot.transitions:
            if 200.0 <= float(tr.wavelength_nm) <= 1100.0:
                val = rad[tr.transition_id]
                em_by_upper[tr.upper_level_id] += val
                total_vis += val
            if tr.upper_level_id in new_ids and tr.lower_level_id in mapped_ids:
                flux = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s)
                cascade_by_upper[tr.upper_level_id] += flux
                total_cascade += flux
        new_pop_total = sum(float(pops[lid]) for lid in new_ids)
        new_em_total = sum(em_by_upper[lid] for lid in new_ids)
        case_summaries.append({
            "te_eV": te,
            "ne_m3": ne,
            "new_205_population_share": new_pop_total / TOTAL_AR2_M3,
            "new_205_emission_200_1100_share": new_em_total / max(total_vis, 1e-300),
            "total_vis_radiance_W_m2_sr": total_vis,
        })
        for lid in new_ids:
            ps = float(pops[lid]) / TOTAL_AR2_M3
            es = em_by_upper[lid] / max(total_vis, 1e-300)
            cs = cascade_by_upper[lid] / max(total_cascade, 1e-300)
            st = stats[lid]
            if ps > st["max_population_share"]:
                st["max_population_share"] = ps
            if es > st["max_emission_200_1100_share"]:
                st["max_emission_200_1100_share"] = es
            if cs > st["max_cascade_to_mapped_share"]:
                st["max_cascade_to_mapped_share"] = cs

    ranked = sorted(
        (
            {
                "level_id": lid,
                "energy_eV": level_by_id[lid].energy_eV,
                "configuration": level_by_id[lid].configuration,
                "term": level_by_id[lid].term,
                "j_value": level_by_id[lid].j_value,
                "degeneracy": level_by_id[lid].degeneracy,
                **vals,
                "composite_score": (
                    0.5 * vals["max_emission_200_1100_share"]
                    + 0.3 * vals["max_population_share"]
                    + 0.2 * vals["max_cascade_to_mapped_share"]
                ),
            }
            for lid, vals in stats.items()
        ),
        key=lambda row: -row["composite_score"],
    )
    report = {
        "schema_version": "r4.2-ar2-205-priority-ranking/1",
        "raw_adf04_sha256": raw_sha,
        "mapped_count": len(mapped_indices),
        "non_mapped_count": len(new_ids),
        "cases": case_summaries,
        "top_25": ranked[:25],
        "full_ranking_count": len(ranked),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {report['elapsed_s']} s; top1={ranked[0]['level_id']} score={ranked[0]['composite_score']:.4e}")


if __name__ == "__main__":
    main()
