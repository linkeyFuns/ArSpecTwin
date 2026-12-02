"""Optional16-state assembly using saved joint cases and ground-ionization rates."""

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.neutral_ion import IonizationChannel, assemble_neutral_ion_network
from arspectwin.kinetics.system import RateProcess
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_balance_changes import CLIPPED, ROOT, ZERO
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

RATES = ROOT / "reports/m2_ground_ionization_20261031_v0.1.0"
ION = "ar-ii-aggregate-pool"


def build(output: Path) -> dict[str, Any]:
    sources = []
    for parent, name in (
        (RATES, "ground-ionization.manifest.json"),
        (ZERO, "joint-condition.manifest.json"),
        (CLIPPED, "joint-policy.manifest.json"),
    ):
        _, bound = checked_parent(parent, name)
        sources.extend(bound)
    sources.extend(
        pin(ROOT / p)
        for p in (
            "src/arspectwin/kinetics/neutral_ion.py",
            "src/arspectwin/kinetics/particle_balance.py",
            "tests/test_neutral_ion.py",
            "workflows/build_m2_neutral_ion_assembly.py",
        )
    )
    sources = merge_sources(sources)
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [RATES, ZERO, CLIPPED])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        population_solves=0,
        full_spectrum_forwards=0,
        new_rate_averages=0,
        default_promoted=False,
        human_review_granted=False,
        return_rates_invented=False,
    )
    path = root / "neutral-ion.manifest.json"
    atomic_json(path, m)
    try:
        summaries: list[dict[str, Any]] = []
        records: list[dict[str, Any]] = []
        arrays: dict[str, Any] = {}
        rate_rows = _rows(RATES / "rates.csv")
        for i, (policy, parent) in enumerate((("zero_onset", ZERO), ("clipped_table", CLIPPED))):
            config = read_json(parent / "joint/request.snapshot.json")["config"]
            if config != dict(
                schema_version="1.0.0",
                temperature_eV=2.5,
                electron_density_m3=2e16,
                beta_1s4=0.02,
                beta_1s2=0.2,
                onset_policy=policy,
            ):
                raise ValueError("exact saved joint coordinates required")
            selected = [
                r
                for r in rate_rows
                if float(r["temperature_eV"]) == 2.5 and r["onset_policy"] == policy
            ]
            if len(selected) != 1:
                raise ValueError("one exact policy/temperature rate required")
            coefficient = float(selected[0]["rate_coefficient_m3_s"])
            processes = tuple(
                RateProcess(
                    r["process_id"],
                    r["from_state"],
                    r["to_state"] or None,
                    float(r["rate_s"]),
                    r["process_group"],
                    r["process_type"],
                )
                for r in _rows(parent / "joint/processes.csv")
            )
            with np.load(parent / "joint/spectra.npz", allow_pickle=False) as saved:
                ids = tuple(str(s) for s in saved["state_ids"])
                matrix, fraction = saved["matrix_s"].copy(), saved["population_fraction"].copy()
            network = assemble_neutral_ion_network(
                ids,
                processes,
                ion_state_id=ION,
                electron_density_m3=2e16,
                ionization_channels=(
                    IonizationChannel(
                        "ground-ionization:" + policy,
                        "ar-i-ground",
                        coefficient,
                        str(RATES / "ground-ionization.manifest.json"),
                    ),
                ),
            )
            if len(ids) != 15 or len(processes) != 139:
                raise ValueError("saved15-state139-process neutral base required")
            g = ids.index("ar-i-ground")
            frequency = coefficient * 2e16
            expected = np.zeros((16, 16))
            expected[:15, :15] = matrix
            expected[g, g] -= frequency
            expected[15, g] += frequency
            np.testing.assert_array_equal(network.system.matrix_s, expected)
            assert network.processes[:139] == processes and not network.return_channels
            columns = expected.astype(np.longdouble).sum(axis=0)
            scale = abs(expected.astype(np.longdouble)).sum(axis=0)
            assert np.all(abs(columns) <= 100 * np.finfo(float).eps * np.maximum(scale, 1))
            arrays[f"matrix_{i}_s"] = expected
            arrays[f"state_ids_{i}"] = np.array(network.system.state_ids)
            summaries.append(
                dict(
                    onset_policy=policy,
                    temperature_eV=2.5,
                    electron_density_m3=2e16,
                    beta_1s4=0.02,
                    beta_1s2=0.2,
                    states=16,
                    processes=140,
                    return_processes=0,
                    coefficient_m3_s=coefficient,
                    frequency_s=frequency,
                    max_abs_column_sum_s=float(max(abs(columns))),
                    initial_event_rate_per_nucleus_s=float(fraction[g] * frequency),
                    initial_fraction_origin="saved neutral fractions; initially zero ion fraction",
                    stationary_solution_computed=False,
                )
            )
            records.extend(dict(onset_policy=policy, **asdict(p)) for p in network.processes)
        np.savez_compressed(root / "matrices.npz", **arrays)
        _csv(root / "processes.csv", records)
        atomic_json(
            root / "summary.json",
            dict(
                cases=summaries,
                electron_density_prescribed=True,
                charge_balance_solved=False,
                energy_balance_solved=False,
                actual_nonzero_neutral_steady_state=False,
            ),
        )
        parallel_check(sources)
        m.update(
            status="completed",
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p != path},
        )
        m["content_sha256"] = digest(m)
        atomic_json(path, m)
        return m
    except Exception as exc:
        m.update(status="failed", error=str(exc))
        atomic_json(path, m)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
