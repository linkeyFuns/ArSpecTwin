"""Replay R2 node and R4.3 off-grid truncation gates with frozen model slices."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.run_r2_mcelroy_truncation import TRACKED, _conditions, _segment_row

OFFGRID = ((1.125, 1e16), (1.125, 1e18), (1.375, 1e17),
           (1.875, 1e18), (1.125, None), (1.875, None))


def load_frozen_cut(path: Path, expected_sha256: str) -> AtomicKineticDataset:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError(f"frozen truncation asset digest mismatch: {path.name}")
    return AtomicKineticDataset.model_validate_json(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--frozen-slices", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    full = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    base = get_model_entry(load_registry(), "crv12_306state")
    conditions = [(p["te_eV"], p["ne_m3"], "frozen_default") for p in _conditions()]
    conditions.extend((te, ne, policy) for te, ne in OFFGRID for policy in (
        "continuous_upsilon_logte_v1", "continuous_upsilon_te_v1",
    ))
    parent_levels = {p.level_id: p for p in full.dataset.snapshot.levels}
    parent_processes = {p.process_id: p for p in full.dataset.processes}
    parent_lines = {p.transition_id: p for p in full.dataset.snapshot.transitions}
    results: dict[str, list[dict[str, Any]]] = {}
    freeze_bytes = TRACKED.read_bytes()
    frozen = json.loads(freeze_bytes)["slice_models"]
    digests = {cut: frozen[f"McElroy45_{cut}"]["dataset_sha256"]
               for cut in ("C10", "E15", "E20")}
    if full.entry["dataset_sha256"] != digests["E20"]:
        raise ValueError("registered frozen E20 digest differs from the cutoff evidence")
    for cut in ("C10", "E15", "E20"):
        if cut == "E20":
            ds = full.dataset
        else:
            path = args.frozen_slices / f"McElroy45_{cut}_dataset.json"
            ds = load_frozen_cut(path, digests[cut])
            if not (
                all(parent_levels.get(p.level_id) == p for p in ds.snapshot.levels)
                and all(parent_processes.get(p.process_id) == p for p in ds.processes)
                and all(parent_lines.get(p.transition_id) == p for p in ds.snapshot.transitions)
            ):
                raise ValueError(f"{cut} differs from the frozen E20 common data")
        roles = state_roles_for_derived_dataset(base, ds)
        results[cut] = []
        for te, ne, policy in conditions:
            mode = "quasineutral" if ne is None else "fixed_ne"
            row = solve_and_measure(
                ds, roles=roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18,
                los_m=DEFAULT_LOS_M, temperature_policy=policy,
            )
            require_solution_acceptance(row["solution_acceptance"], mode=mode)
            results[cut].append(row)
        print(f"{cut}: {len(conditions)} numerically accepted", flush=True)
        del ds
    rows = []
    passes: Counter[str] = Counter()
    for i, (te, ne, policy) in enumerate(conditions):
        a = _segment_row(results["C10"][i], results["E15"][i])
        b = _segment_row(results["E15"][i], results["E20"][i])
        passed = a["all_criteria_met"] and b["all_criteria_met"]
        passes[policy] += int(passed)
        rows.append({
            "te_eV": te, "input_ne_m3": ne, "temperature_policy": policy, "passed": passed,
            "C10_to_E15": a, "E15_to_E20": b,
            "cut_diagnostics": {
                cut: {
                    "metastable_m3": {state: measured[i]["populations_m3"][state] for state in (
                        "ArI:T02", "ArI:T04", "ArII:T02",
                    )},
                    "gross_and_net_diagnostics": measured[i]["gross_and_net_diagnostics"],
                }
                for cut, measured in results.items()
            },
        })
    with args.out.open("x", encoding="utf-8") as output:
        json.dump({
            "frozen_evidence_sha256": hashlib.sha256(freeze_bytes).hexdigest(),
            "data_sha256": digests, "passes_by_policy": passes, "rows": rows,
        }, output, indent=2, allow_nan=False, default=lambda x: x.tolist())


if __name__ == "__main__":
    main()
