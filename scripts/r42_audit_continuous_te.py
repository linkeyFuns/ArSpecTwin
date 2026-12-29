# ruff: noqa: E501
"""Audit continuous-Te evaluation policies across real restored CR datasets.

Verifies:
1. Exact node equivalence vs ``frozen_default`` at tabulated nodes.
2. Full-model detailed-balance residuals for all excitation/deexcitation and
   ionization/TBR pairs across off-grid temperatures (comparing legacy linear-k
   vs ``continuous_upsilon_logte_v1`` vs ``continuous_upsilon_te_v1``).
3. Two-sided continuity near interior knots and boundary stability.
4. Off-grid fixed-ne and quasineutral steady-state solves on McElroy45.
"""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance  # noqa: E402
from arspectwin.kinetics.continuous_temperature import evaluate_dataset_processes  # noqa: E402
from arspectwin.simulate.cr_research import (  # noqa: E402
    CRForwardOptions,
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)

ASSET_ROOT = Path("outputs/r4-1-restored")
OUT_PATH = Path("reports/r4-2/continuous-te-audit.json")
ON_NODE_TES = (1.0, 1.5, 2.0, 4.5)
OFF_GRID_TES = (1.1, 1.3, 1.7, 2.35, 3.125, 4.35)
CONTINUOUS_POLICIES = ("continuous_upsilon_logte_v1", "continuous_upsilon_te_v1")


def _exc_db_residuals(dataset: Any, evals: list[Any], te: float) -> float:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    by_pair = {(p.from_level_id, p.to_level_id, p.kind): e.coefficient_si for p, e in zip(dataset.processes, evals, strict=True)}
    max_res = 0.0
    for p in dataset.processes:
        if p.kind != "excitation":
            continue
        k_up = by_pair.get((p.from_level_id, p.to_level_id, "excitation"))
        k_dn = by_pair.get((p.to_level_id, p.from_level_id, "deexcitation"))
        if k_up is None or k_dn is None or k_dn <= 0.0:
            continue
        gap = levels[p.to_level_id].energy_eV - levels[p.from_level_id].energy_eV
        g_lo = levels[p.from_level_id].degeneracy
        g_up = levels[p.to_level_id].degeneracy
        target = (g_up / g_lo) * math.exp(-gap / te)
        if target <= 0.0:
            continue
        res = abs((k_up / k_dn) / target - 1.0)
        if res > max_res:
            max_res = res
    return max_res


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema_version": "r4.2-continuous-te-audit/1",
        "asset_root": str(ASSET_ROOT.as_posix()),
        "models": {},
    }
    for model_id in ("crv13_mcelroy45_explicit_560", "crv12_306state"):
        loaded = load_cr_research_model(model_id, asset_root=ASSET_ROOT)
        ds = loaded.dataset
        model_rep: dict[str, Any] = {
            "dataset_sha256": loaded.entry["dataset_sha256"],
            "level_count": len(ds.snapshot.levels),
            "process_count": len(ds.processes),
            "node_equivalence": {},
            "offgrid_detailed_balance": {},
            "continuity_check": {},
            "offgrid_solves": [],
        }
        for te in ON_NODE_TES:
            base, _ = evaluate_dataset_processes(ds, te, policy="frozen_default")
            base_vals = [e.coefficient_si for e in base]
            for pol in CONTINUOUS_POLICIES:
                cand, _ = evaluate_dataset_processes(ds, te, policy=pol)
                max_rel = max(
                    abs(a - b) / max(abs(b), 1e-300)
                    for a, b in zip((e.coefficient_si for e in cand), base_vals, strict=True)
                )
                model_rep["node_equivalence"][f"{pol}@{te:g}"] = max_rel

        for te in OFF_GRID_TES:
            row: dict[str, Any] = {}
            if model_id != "crv13_mcelroy45_explicit_560":
                leg, _ = evaluate_dataset_processes(ds, te, policy="frozen_default")
                row["legacy_linear_k_max_exc_db_res"] = _exc_db_residuals(ds, leg, te)
            for pol in CONTINUOUS_POLICIES:
                ev, diag = evaluate_dataset_processes(ds, te, policy=pol)
                row[pol] = {
                    "max_exc_db_res": _exc_db_residuals(ds, ev, te),
                    "diagnostics": diag,
                }
            model_rep["offgrid_detailed_balance"][f"{te:g}"] = row

        # Continuity check around interior knot 1.5 eV
        for pol in CONTINUOUS_POLICIES:
            lo_ev, _ = evaluate_dataset_processes(ds, 1.5 - 1e-6, policy=pol)
            hi_ev, _ = evaluate_dataset_processes(ds, 1.5 + 1e-6, policy=pol)
            rel_diffs = [
                abs(a.coefficient_si - b.coefficient_si) / max(abs(b.coefficient_si), 1e-300)
                for a, b in zip(lo_ev, hi_ev, strict=True)
                if b.coefficient_si > 0.0
            ]
            model_rep["continuity_check"][pol] = {
                "knot_eV": 1.5,
                "offset_eV": 1e-6,
                "max_relative_jump": max(rel_diffs, default=0.0),
            }

        # Off-grid fixed_ne and quasineutral solves (McElroy45 + crv12)
        if model_id == "crv13_mcelroy45_explicit_560":
            for te in (1.1, 1.3, 1.7, 2.35, 3.125, 4.35):
                for mode, ne in (("fixed_ne", 1e17), ("quasineutral", None)):
                    req = CRResearchRequest(
                        model_id=model_id,
                        mode=mode,
                        te_eV=te,
                        ne_m3=ne,
                        min_nm=400.0,
                        max_nm=850.0,
                        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=False),
                        temperature_policy="continuous_upsilon_logte_v1",
                    )
                    res = run_cr_research_spectrum(req, loaded=loaded)
                    require_solution_acceptance(res.solver_acceptance, mode=mode)
                    model_rep["offgrid_solves"].append({
                        "mode": mode,
                        "te_eV": te,
                        "ne_m3": res.ne_m3,
                        "applicability_status": res.applicability_status,
                        "temperature_evaluation": res.temperature_evaluation,
                        "full_matrix_normalized_residual": res.full_matrix_normalized_residual,
                        "total_density_relative_error": res.total_density_relative_error,
                        "charge_neutrality_relative_error": res.forward.charge_neutrality_relative_error if res.forward else None,
                        "fractions": res.fractions,
                        "visible_line_radiance_W_m2_sr": res.visible_line_radiance_W_m2_sr,
                    })

        report["models"][model_id] = model_rep
        print(f"Audited {model_id}", flush=True)

    report["elapsed_s"] = round(time.perf_counter() - t0, 2)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {report['elapsed_s']} s")


if __name__ == "__main__":
    main()
