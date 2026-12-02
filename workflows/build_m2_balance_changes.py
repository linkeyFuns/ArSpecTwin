"""Attribute saved joint-condition balances; no rate averaging or population solve."""

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.population_balance_change import compare_population_balances
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_te2p5_forward_20261025_v0.1.1"
ZERO = ROOT / "reports/m2_joint_condition_20261028_v0.1.1"
CLIPPED = ROOT / "reports/m2_joint_policy_20261030_v0.1.0"


def build(output: Path) -> dict[str, Any]:
    sources = []
    for parent, name in (
        (BASE, "te2p5.manifest.json"),
        (ZERO, "joint-condition.manifest.json"),
        (CLIPPED, "joint-policy.manifest.json"),
    ):
        _, bound = checked_parent(parent, name)
        sources.extend(bound)
    sources.extend(
        pin(ROOT / p)
        for p in (
            "workflows/build_m2_balance_changes.py",
            "src/arspectwin/kinetics/population_balance_change.py",
            "src/arspectwin/kinetics/rate_population_change.py",
            "src/arspectwin/kinetics/population_flux_budget.py",
            "tests/test_population_balance_change.py",
        )
    )
    sources = merge_sources(sources)
    cases = {}
    for key, path, policy in (
        ("base_zero", BASE, "zero_onset"),
        ("base_clipped", BASE, "clipped_table"),
        ("joint_zero", ZERO / "joint", None),
        ("joint_clipped", CLIPPED / "joint", None),
    ):
        with np.load(path / "spectra.npz", allow_pickle=False) as saved:
            i = list(saved["onset_policies"]).index(policy) if policy else None
            states = tuple(str(x) for x in saved["state_ids"])
            pop = saved["population_fraction"].copy()
            matrix = saved["matrix_s"].copy()
            if i is not None:
                pop, matrix = pop[i], matrix[i]
        processes = tuple(
            RateProcess(
                r["process_id"],
                r["from_state"],
                r["to_state"] or None,
                float(r["rate_s"]),
                r["process_group"],
                r["process_type"],
            )
            for r in _rows(path / "processes.csv")
            if policy is None or r["onset_policy"] == policy
        )
        if len(states) != 15 or len(processes) != 139:
            raise ValueError("registered 15-state/139-process cases required")
        np.testing.assert_array_equal(assemble_rate_matrix(states, processes).matrix_s, matrix)
        cases[key] = (states, pop, processes, matrix)
    root = output.resolve()
    safe_output(root, [BASE, ZERO, CLIPPED])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        population_solves=0,
        new_rate_averages=0,
        full_spectrum_forwards=0,
    )
    name = "balance-changes.manifest.json"
    atomic_json(root / name, manifest)
    try:
        edges, balances, populations, checks = [], [], [], []
        for label, a, b in (
            ("zero_joint_vs_base", "base_zero", "joint_zero"),
            ("clipped_joint_vs_base", "base_clipped", "joint_clipped"),
            ("joint_policy_contrast", "joint_zero", "joint_clipped"),
        ):
            s0, p0, r0, m0 = cases[a]
            s1, p1, r1, m1 = cases[b]
            if s0 != s1:
                raise ValueError("exact state alignment required")
            result = compare_population_balances(s0, p0, r0, p1, r1)
            for row in result.processes:
                data = asdict(row)
                change = data.pop("change")
                edges.append(dict(comparison=label, **data, **change))
            for j, state_row in enumerate(result.states):
                balances.append(dict(comparison=label, **asdict(state_row)))
                populations.append(
                    dict(
                        comparison=label,
                        state_id=state_row.state_id,
                        before_fraction=float(p0[j]),
                        after_fraction=float(p1[j]),
                        ratio=float(p1[j] / p0[j]),
                    )
                )
            # Independent matrix-vector check of signed process sums at each endpoint.
            v0, v1 = m0 @ p0, m1 @ p1
            for actual, expected in (
                ([r.net_before_s for r in result.states], v0),
                ([r.net_after_s for r in result.states], v1),
            ):
                np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=1e-12)
            # Arithmetic comparison tolerance, not a new physical acceptance gate.
            np.testing.assert_allclose(
                [r.delta_net_s for r in result.states],
                [r.rate_component_s + r.population_component_s for r in result.states],
                atol=1e-12,
                rtol=1e-12,
            )
            checks.append(
                dict(
                    comparison=label,
                    process_count=len(result.processes),
                    max_decomposition_error_s=max(
                        abs(r.decomposition_error_s) for r in result.states
                    ),
                    max_endpoint_residual_s=float(max(abs(v0).max(), abs(v1).max())),
                )
            )
        _csv(root / "process-changes.csv", edges)
        _csv(root / "state-balances.csv", balances)
        _csv(root / "population-ratios.csv", populations)
        atomic_json(
            root / "summary.json",
            dict(checks=checks, comparisons=3, cases=4, source_bindings=len(sources)),
        )
        parallel_check(sources)
        outputs = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != name}
        manifest.update(status="completed", output_hashes=outputs, checks=checks)
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / name, manifest)
        return manifest
    except Exception as exc:
        manifest.update(status="failed", error=str(exc))
        atomic_json(root / name, manifest)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.output)
