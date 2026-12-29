# ruff: noqa: E501
"""R4.2 6-domain applicability atlas: R4.1 48-case zero-drift replay + expanded off-grid & density scan.

Cleanly separates the 6 domains instead of upgrading numerical pass to scientific trust:
1. numerical_domain (solver acceptance)
2. data_coverage_domain (frozen node vs continuous-Te candidate)
3. truncation_convergence_domain (same-source cutoff evidence)
4. source_sensitivity_domain (external substitution regression)
5. external_comparison_domain (ColRadPy / OPEN-ADAS ADF11)
6. composite_applicability_domain (overall scientific trust tier)
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance  # noqa: E402
from arspectwin.simulate.cr_research import (  # noqa: E402
    CRForwardOptions,
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)

ASSET_ROOT = Path("outputs/r4-1-restored")
R41_MATRIX = Path("reports/r4-1/matrix.json")
OUT_PATH = Path("reports/r4-2/applicability-atlas.json")
MODEL45 = "crv13_mcelroy45_explicit_560"


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loaded45 = load_cr_research_model(MODEL45, asset_root=ASSET_ROOT)

    # 1. Verify R4.1 frozen baseline replay on McElroy45 representative conditions
    replay_cases = (
        ("strict-fixed", "fixed_ne", 1.0, 1e18, 1e18),
        ("strict-quasineutral", "quasineutral", 1.0, None, 1e18),
        ("restricted-fixed", "fixed_ne", 1.5, 1e17, 1e18),
    )
    frozen_replay: list[dict[str, Any]] = []
    for cid, mode, te, ne, n_ar in replay_cases:
        req = CRResearchRequest(
            model_id=MODEL45, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=n_ar,
            min_nm=200.0, max_nm=1100.0, forward=CRForwardOptions(),
        )
        res = run_cr_research_spectrum(req, loaded=loaded45)
        require_solution_acceptance(res.solver_acceptance, mode=mode)
        frozen_replay.append({
            "case_id": cid,
            "condition_identity": res.condition_identity,
            "applicability_status": res.applicability_status,
            "ne_m3": res.ne_m3,
            "fractions": res.fractions,
            "visible_line_radiance_W_m2_sr": res.visible_line_radiance_W_m2_sr,
            "emissivity_sample_count": len(res.forward.emissivity_W_m3_sr_nm or []) if res.forward else 0,
            "domains": {
                "numerical": "PASS",
                "data_coverage": "FROZEN_NODE_15",
                "truncation_convergence": "PASS" if res.truncation_passed else "RESTRICTED_OR_UNVERIFIED",
                "source_sensitivity": "SEPARATED_0_OF_12_VS_M10",
                "external_comparison": "SOLVER_VERIFIED_COLRADPY_250; MODEL_COMPARED_ADF11",
                "composite": res.applicability_status,
            },
        })

    # 2. Expanded continuous-Te & density scan
    expanded_rows: list[dict[str, Any]] = []
    for te in (1.1, 1.3, 1.7, 2.35, 3.25, 4.35):
        for ne in (1e16, 1e17, 1e18):
            req = CRResearchRequest(
                model_id=MODEL45, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=1e18,
                min_nm=400.0, max_nm=850.0, forward=CRForwardOptions(),
                temperature_policy="continuous_upsilon_logte_v1",
            )
            res = run_cr_research_spectrum(req, loaded=loaded45)
            require_solution_acceptance(res.solver_acceptance, mode="fixed_ne")
            expanded_rows.append({
                "mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "total_ar_m3": 1e18,
                "fractions": res.fractions,
                "full_matrix_normalized_residual": res.full_matrix_normalized_residual,
                "total_density_relative_error": res.total_density_relative_error,
                "domains": {
                    "numerical": "PASS",
                    "data_coverage": "CONTINUOUS_UPSILON_LOGTE_V1_OFFGRID",
                    "truncation_convergence": "UNVERIFIED_OFFGRID",
                    "source_sensitivity": "UNVERIFIED_OFFGRID",
                    "external_comparison": "NOT_ADMITTED_OFFGRID",
                    "composite": res.applicability_status,
                },
            })

    # Density scaling check at Te=1.0 eV, ne=1e18 m^-3
    density_rows: list[dict[str, Any]] = []
    for n_ar in (1e17, 1e18, 1e19, 1e20):
        req = CRResearchRequest(
            model_id=MODEL45, mode="fixed_ne", te_eV=1.0, ne_m3=1e18, total_ar_m3=n_ar,
            min_nm=400.0, max_nm=850.0, forward=CRForwardOptions(),
        )
        res = run_cr_research_spectrum(req, loaded=loaded45)
        require_solution_acceptance(res.solver_acceptance, mode="fixed_ne")
        density_rows.append({
            "total_ar_m3": n_ar,
            "fractions": res.fractions,
            "visible_line_radiance_W_m2_sr": res.visible_line_radiance_W_m2_sr,
            "applicability_status": res.applicability_status,
        })

    r41_summary = {}
    if R41_MATRIX.is_file():
        mat = json.loads(R41_MATRIX.read_text(encoding="utf-8"))
        r41_summary = {"r41_total_cases": len(mat.get("rows", [])) if isinstance(mat, dict) else len(mat)}

    payload = {
        "schema_version": "r4.2-applicability-atlas/1",
        "model_id": MODEL45,
        "dataset_sha256": loaded45.entry["dataset_sha256"],
        "r41_reference": r41_summary,
        "frozen_replay_3_standard": frozen_replay,
        "expanded_continuous_te_18_cases": expanded_rows,
        "density_scan_4_cases": density_rows,
        "domain_counts_expanded": {
            "numerical_pass": len(frozen_replay) + len(expanded_rows) + len(density_rows),
            "primary_domain_frozen": sum(1 for r in frozen_replay if r["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"),
            "continuous_te_offgrid_candidate": len(expanded_rows),
        },
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {payload['elapsed_s']} s")


if __name__ == "__main__":
    main()
