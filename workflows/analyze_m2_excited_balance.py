"""Decompose changes of saved steady-state balance by rate process."""

import csv
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.kinetics.wall_edge_patches import edge_patch_processes
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_excited_return import ION, PARENT, Case, surfaces
from workflows.build_m2_ngfsrdw_comparison import _rows
from workflows.build_m2_te2p5_holdout import checked_parent

OLD = Path("reports/m2_multipatch_20261116_v0.1.0")
NEW = Path("reports/m2_excited_return_20261116_v0.1.0")
OUT = Path("reports/m2_excited_balance_20261119_v0.1.1")


def process_fluxes(ids, processes, population):
    result = {}
    indices = {x: i for i, x in enumerate(ids)}
    for p in processes:
        flux = p.rate_s * population[indices[p.from_state]]
        for state, sign in ((p.from_state, -1), (p.to_state, 1)):
            if state is not None:
                key = (state, p.process_id, p.process_group, p.from_state, p.to_state or "")
                if key in result:
                    raise ValueError("duplicate process contribution")
                result[key] = sign * flux
    return result


def main():
    bindings = []
    for directory, manifest in (
        (PARENT, "neutral-ion.manifest.json"),
        (OLD, "manifest.json"),
        (NEW, "manifest.json"),
    ):
        _, sources = checked_parent(directory, manifest)
        bindings.extend(sources)
    bindings = merge_sources([*bindings, pin(Path(__file__))])
    case = Case.model_validate(read_json(NEW / "request.json"))
    volume, edges = surfaces(case)
    branches = (
        ("ar-i-ground", 1 - case.excited_fraction),
        (case.excited_state_id, case.excited_fraction),
    )
    modified = tuple(replace(edge, neutral_branches=branches) for edge in edges)
    records = []
    for policy in ("zero_onset", "clipped_table"):
        processes = tuple(
            RateProcess(
                r["process_id"],
                r["from_state"],
                r["to_state"] or None,
                float(r["rate_s"]),
                r["process_group"],
                r["process_type"],
            )
            for r in _rows(PARENT / "processes.csv")
            if r["onset_policy"] == policy
        )
        with (
            np.load(OLD / f"{policy}.npz", allow_pickle=False) as old,
            np.load(NEW / f"{policy}.npz", allow_pickle=False) as new,
        ):
            ids = tuple(str(x) for x in old["state_ids"])
            if ids != tuple(str(x) for x in new["state_ids"]):
                raise ValueError("state order mismatch")
            p0 = processes + edge_patch_processes(
                ids, ion_state_id=ION, volume_m3=volume, edges=edges
            )
            p1 = processes + edge_patch_processes(
                ids, ion_state_id=ION, volume_m3=volume, edges=modified
            )
            np.testing.assert_array_equal(assemble_rate_matrix(ids, p0).matrix_s, old["matrix_s"])
            np.testing.assert_array_equal(assemble_rate_matrix(ids, p1).matrix_s, new["matrix_s"])
            f0, f1 = (
                process_fluxes(ids, p0, old["population_m3"]),
                process_fluxes(ids, p1, new["population_m3"]),
            )
            for key in sorted(f0.keys() | f1.keys()):
                before, after = f0.get(key, 0.0), f1.get(key, 0.0)
                records.append(
                    dict(
                        policy=policy,
                        state_id=key[0],
                        process_id=key[1],
                        group=key[2],
                        from_state=key[3],
                        to_state=key[4],
                        baseline=before,
                        modified=after,
                        delta=after - before,
                    )
                )
            for i, state in enumerate(ids):
                total = sum(
                    r["delta"] for r in records if r["policy"] == policy and r["state_id"] == state
                )
                target = (
                    new["matrix_s"] @ new["population_m3"] - old["matrix_s"] @ old["population_m3"]
                )[i]
                scale = sum(
                    abs(r["delta"])
                    for r in records
                    if r["policy"] == policy and r["state_id"] == state
                )
                if abs(total - target) > 1e-9 * max(scale, 1):
                    raise ValueError("process ledger does not match matrix balance")
    parallel_check(bindings)
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / "process_balance.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=bindings,
                output=pin(OUT / "process_balance.csv"),
                rows=len(records),
                population_solves=0,
                spectrum_forwards=0,
                rate_averages=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for policy in ("zero_onset", "clipped_table"):
        state = "ar-i-level-3f8779a39e95"
        selected = sorted(
            (r for r in records if r["policy"] == policy and r["state_id"] == state),
            key=lambda r: abs(r["delta"]),
            reverse=True,
        )
        print(
            policy, [(r["group"], r["from_state"], r["to_state"], r["delta"]) for r in selected[:5]]
        )


if __name__ == "__main__":
    main()
