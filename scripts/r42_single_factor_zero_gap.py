# ruff: noqa: E501
"""R4.2 single-factor comparison for the 7 equal-energy Ar II collisional_mixing pairs."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

import numpy as np  # noqa: E402

from arspectwin.atomic.mcelroy_product import (  # noqa: E402
    build_mcelroy250_internal_dataset,
    default_raw_path,
    load_parsed_source,
)
from arspectwin.kinetics.atomic_dataset_solver import (  # noqa: E402
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402
from arspectwin.spectra.cr_observables import thin_line_radiances  # noqa: E402

ASSET_ROOT = Path("outputs/r4-1-restored")
OUT_PATH = Path("reports/r4-2/single-factor-equal-energy.json")
TES = (1.0, 1.5, 2.0, 3.0)
NES = (1e16, 1e17, 1e18)
TOTAL_AR2_M3 = 1e18
LOS_M = 0.05


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    m10 = load_cr_research_model("crv13_m10_explicit_560", asset_root=ASSET_ROOT)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    ds_base, audit_base = build_mcelroy250_internal_dataset(
        m10.dataset, parsed, raw_sha, include_zero_gap=False,
    )
    ds_mix, audit_mix = build_mcelroy250_internal_dataset(
        m10.dataset, parsed, raw_sha, include_zero_gap=True,
    )
    mix_procs = [p for p in ds_mix.processes if p.kind == "collisional_mixing"]
    assert len(mix_procs) == 14, f"expected 14 zero-gap directed processes, got {len(mix_procs)}"

    rows: list[dict[str, Any]] = []
    for te in TES:
        for ne in NES:
            s_base = solve_cr_condition(
                ds_base, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR2_M3,
            )
            s_mix = solve_cr_condition(
                ds_mix, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR2_M3,
            )
            require_solution_acceptance(s_base["solution_acceptance"], mode="fixed_ne")
            require_solution_acceptance(s_mix["solution_acceptance"], mode="fixed_ne")
            p_base = np.asarray(s_base["population_array_m3"], dtype=np.float64)
            p_mix = np.asarray(s_mix["population_array_m3"], dtype=np.float64)
            pop_l1_frac = float(np.sum(np.abs(p_mix - p_base)) / TOTAL_AR2_M3)

            r_base = thin_line_radiances(ds_base, s_base["population_m3"], line_of_sight_m=LOS_M)
            r_mix = thin_line_radiances(ds_mix, s_mix["population_m3"], line_of_sight_m=LOS_M)
            vis_ids = [
                t.transition_id for t in ds_base.snapshot.transitions
                if 200.0 <= float(t.wavelength_nm) <= 1100.0
            ]
            sum_base = sum(r_base[tid] for tid in vis_ids)
            sum_mix = sum(r_mix[tid] for tid in vis_ids)
            band_rel = abs(sum_mix - sum_base) / max(sum_base, 1e-300)
            line_l1_rel = (
                sum(abs(r_mix[tid] - r_base[tid]) for tid in vis_ids) / max(sum_base, 1e-300)
            )
            # Check max rel diff on strong lines (>= 1% of peak)
            peak = max((r_base[tid] for tid in vis_ids), default=0.0)
            strong_diffs = [
                abs(r_mix[tid] - r_base[tid]) / r_base[tid]
                for tid in vis_ids if peak > 0.0 and r_base[tid] >= 0.01 * peak
            ]
            rows.append({
                "te_eV": te,
                "ne_m3": ne,
                "population_l1_fraction": pop_l1_frac,
                "band_200_1100_rel_diff": band_rel,
                "line_l1_rel_diff": line_l1_rel,
                "max_strong_line_rel_diff": max(strong_diffs, default=0.0),
                "base_residual": s_base["full_matrix_normalized_residual"],
                "mix_residual": s_mix["full_matrix_normalized_residual"],
            })
            print(
                f"Te={te:g} ne={ne:.0e} pop_l1={pop_l1_frac:.3e} "
                f"band_rel={band_rel:.3e} max_strong={max(strong_diffs, default=0.0):.3e}",
                flush=True,
            )

    report = {
        "schema_version": "r4.2-single-factor-equal-energy/1",
        "raw_adf04_sha256": raw_sha,
        "base_process_count": len(ds_base.processes),
        "mix_process_count": len(ds_mix.processes),
        "zero_gap_directed_process_count": len(mix_procs),
        "zero_gap_pairs": audit_mix["equal_energy_collision_audit"],
        "conditions": rows,
        "summary": {
            "max_population_l1_fraction": max(r["population_l1_fraction"] for r in rows),
            "max_band_200_1100_rel_diff": max(r["band_200_1100_rel_diff"] for r in rows),
            "max_strong_line_rel_diff": max(r["max_strong_line_rel_diff"] for r in rows),
        },
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {report['elapsed_s']} s")


if __name__ == "__main__":
    main()
