# ruff: noqa: E501
"""R4.2 single-factor sensitivity & T03 substitution audit for FAC ionization gaps.

Uses the C-source-verified FAC MaxwellRate unit (1e-16 m^3/s per printed value) from
``reports/r4-2/fac-unit-verification.json``. Does NOT modify any frozen dataset on disk.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess  # noqa: E402
from arspectwin.kinetics.atomic_dataset_solver import (  # noqa: E402
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402
from arspectwin.spectra.cr_observables import (  # noqa: E402
    band_radiance_sum,
    key_line_radiances_checked,
    thin_line_radiances,
)

ASSET_ROOT = Path("outputs/r4-1-restored")
FAC_T03 = Path("reports/r4-1/fac-t03.json")
FAC_INV = Path("reports/r4-1/fac-inventory.json")
OUT_PATH = Path("reports/r4-2/fac-gap-single-factor.json")
TOTAL_AR_M3 = 1e18
LOS_M = 0.05
STD_CASES = (
    ("strict-fixed", "fixed_ne", 1.0, 1e18),
    ("strict-quasineutral", "quasineutral", 1.0, None),
    ("restricted-fixed", "fixed_ne", 1.5, 1e17),
)
NINE_STATES = (
    "ArII:T03",
    "ArII:AKD87_4D4F72",
    "ArII:AKD87_4D4D52",
    "ArII:AKD87_4D4D32",
    "ArII:AKD87_4D2F72",
    "ArII:AKD87_4D4F52",
    "ArII:AKD87_5S2P32",
    "ArII:AKD87_4D4P52",
    "ArII:AKD87_4D2F52",
)


def _solve_summary(ds: AtomicKineticDataset, mode: str, te: float, ne: float | None) -> dict[str, Any]:
    solved = solve_cr_condition(ds, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3)
    require_solution_acceptance(solved["solution_acceptance"], mode=mode)
    rad = thin_line_radiances(ds, solved["population_m3"], line_of_sight_m=LOS_M)
    band = band_radiance_sum(ds, rad, min_nm=200.0, max_nm=1100.0)
    kl, _, _ = key_line_radiances_checked(ds, rad)
    return {"fractions": solved["fractions"], "ne_m3": solved["ne_m3"], "band_200_1100": band, "key_lines": kl}


def _delta(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    return {
        "max_fraction_change_pp": 100.0 * max(abs(cand["fractions"][s] - base["fractions"][s]) for s in ("ArI", "ArII", "ArIII")),
        "band_200_1100_rel_diff": abs(cand["band_200_1100"] - base["band_200_1100"]) / max(base["band_200_1100"], 1e-300),
        "key_line_rel_diff": {
            k: abs(cand["key_lines"][k] - base["key_lines"][k]) / max(base["key_lines"][k], 1e-300)
            for k in base["key_lines"] if k in cand["key_lines"]
        },
    }


def _replace_processes(ds: AtomicKineticDataset, updates: dict[str, tuple[float, ...]]) -> AtomicKineticDataset:
    new_procs = tuple(
        p.model_copy(update={"values": updates[p.process_id]}) if p.process_id in updates else p
        for p in ds.processes
    )
    return ds.model_copy(update={"processes": new_procs})


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    m45 = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=ASSET_ROOT)
    ds = m45.dataset

    baselines = {cid: _solve_summary(ds, mode, te, ne) for cid, mode, te, ne in STD_CASES}

    # 1. Classify the 14 missing FAC branches from inventory
    inv = json.loads(FAC_INV.read_text(encoding="utf-8"))
    branches = inv.get("branches", [])
    missing_14 = [b for b in branches if b.get("matching_block_count", 0) == 0]
    branch_classification = [
        {
            "branch": b.get("branch"),
            "source_configuration": b.get("source_configuration"),
            "target_configuration": b.get("target_configuration"),
            "dense_fac_indices": b.get("dense_fac_indices"),
            "r42_status": "source_absent_requires_extended_fac_ci_run",
        }
        for b in missing_14
    ]

    # 2. Single-factor: T03 verified-unit (1e-16) substitution check
    t03_data = json.loads(FAC_T03.read_text(encoding="utf-8"))
    t03_channels = {ch["target"]: ch for ch in t03_data.get("channels", [])}
    t03_updates: dict[str, tuple[float, ...]] = {}
    t03_matched_ids: list[str] = []
    for p in ds.processes:
        if p.from_level_id == "ArII:T03" and p.kind == "ionization" and p.to_level_id in t03_channels:
            ch = t03_channels[p.to_level_id]
            k_by_t = {float(row["temperature_eV"]): float(row["k_assuming_m3_s"]) for row in ch["temperatures"]}
            new_vals = tuple(k_by_t.get(float(t), float(v)) for t, v in zip(p.grid_eV, p.values, strict=True))
            t03_updates[p.process_id] = new_vals
            t03_matched_ids.append(p.process_id)
        elif p.to_level_id == "ArII:T03" and p.kind == "recombination" and p.recombination_mechanism == "three_body" and p.from_level_id in t03_channels:
            ch = t03_channels[p.from_level_id]
            b_by_t = {float(row["temperature_eV"]): float(row["beta_assuming_m6_s"]) for row in ch["temperatures"]}
            new_vals = tuple(b_by_t.get(float(t), float(v)) for t, v in zip(p.grid_eV, p.values, strict=True))
            t03_updates[p.process_id] = new_vals
            t03_matched_ids.append(p.process_id)

    t03_results: dict[str, Any] = {}
    if t03_updates:
        ds_t03 = _replace_processes(ds, t03_updates)
        for cid, mode, te, ne in STD_CASES:
            t03_results[cid] = _delta(baselines[cid], _solve_summary(ds_t03, mode, te, ne))

    # 3. Single-factor: 9 Ar II states x10 bounding perturbation on existing ionization/TBR rates
    nine_set = set(NINE_STATES)
    scale_10_updates: dict[str, tuple[float, ...]] = {}
    for p in ds.processes:
        is_nine_ion = p.kind == "ionization" and p.from_level_id in nine_set
        is_nine_tbr = (
            p.kind == "recombination"
            and p.recombination_mechanism == "three_body"
            and p.to_level_id in nine_set
        )
        if is_nine_ion or is_nine_tbr:
            scale_10_updates[p.process_id] = tuple(float(v) * 10.0 for v in p.values)

    nine_results: dict[str, Any] = {}
    if scale_10_updates:
        ds_nine = _replace_processes(ds, scale_10_updates)
        for cid, mode, te, ne in STD_CASES:
            nine_results[cid] = _delta(baselines[cid], _solve_summary(ds_nine, mode, te, ne))

    # 4. Also save the T03 unit verification cross-check record
    report = {
        "schema_version": "r4.2-fac-gap-single-factor/1",
        "model_id": "crv13_mcelroy45_explicit_560",
        "model_sha256": m45.entry["dataset_sha256"],
        "fac_unit_verified": "1e-16 m^3/s per printed .cir column 3 value (verified in FAC 1.1.5 interpolation.c)",
        "missing_14_branch_count": len(branch_classification),
        "missing_14_classification": branch_classification,
        "t03_substitution": {
            "matched_process_count": len(t03_matched_ids),
            "matched_process_ids": t03_matched_ids,
            "mapping_note": "Configuration and J match; energy-order offset ~0.44 eV for T03 requires independent review before admission.",
            "deltas": t03_results,
        },
        "nine_states_x10_bounding_perturbation": {
            "perturbed_process_count": len(scale_10_updates),
            "deltas": nine_results,
        },
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {report['elapsed_s']} s; t03_matched={len(t03_matched_ids)} nine_perturbed={len(scale_10_updates)}")


if __name__ == "__main__":
    main()
