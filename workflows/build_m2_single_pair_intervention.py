"""Four joint-coordinate interventions on one reversible4s mixing pair."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_balance_changes import BASE, CLIPPED, ZERO
from workflows.build_m2_mixing_perturbation import execute_case
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
PAIR = ("ar-i-level-6d4b0125ffa8", "ar-i-level-f4ac4537279e")
FACTORS = (0.8, 1.25)


def select_pair(processes: tuple[RateProcess, ...]) -> str:
    selected = [
        p
        for p in processes
        if (p.from_state, p.to_state) == PAIR and p.process_group == "electron_4s_mixing_up"
    ]
    if len(selected) != 1:
        raise ValueError("exact single registered upward4s pair required")
    return selected[0].process_id


def build(output: Path) -> dict[str, Any]:
    sources = []
    for parent, name in (
        (BASE, "te2p5.manifest.json"),
        (ZERO, "joint-condition.manifest.json"),
        (CLIPPED, "joint-policy.manifest.json"),
    ):
        _, bound = checked_parent(parent, name)
        sources.extend(bound)
    for relative in (
        "workflows/build_m2_single_pair_intervention.py",
        "workflows/build_m2_mixing_perturbation.py",
        "tests/test_single_pair_intervention.py",
    ):
        sources.append(pin(ROOT / relative))
    gallery = ROOT / "reports/m2_example_gallery_20261028_v0.1.0"
    _, bound = checked_parent(gallery, "examples.manifest.json")
    sources.extend(bound)
    sources = merge_sources(sources)
    spec = read_json(BASE / "request.snapshot.json")
    atomic = load_atomic_snapshot(Path(spec["atomic_path"])).snapshot
    four_s = tuple(s.level_id for s in atomic.levels if ".4s" in (s.configuration or ""))
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    dark = read_json(gallery / "cases.json")["dark_counts"]
    bases = {}
    for policy, directory in (("zero_onset", ZERO), ("clipped_table", CLIPPED)):
        child = directory / "joint"
        saved_request = read_json(child / "request.snapshot.json")
        config = saved_request["config"]
        if saved_request["spectrum_request"] != spec["spectrum_request"]:
            raise ValueError("identical saved spectrum and instrument requests required")
        if config != dict(
            schema_version="1.0.0",
            temperature_eV=2.5,
            electron_density_m3=2e16,
            beta_1s4=0.02,
            beta_1s2=0.2,
            onset_policy=policy,
        ):
            raise ValueError("exact saved joint coordinates required")
        processes = tuple(
            RateProcess(
                r["process_id"],
                r["from_state"],
                r["to_state"] or None,
                float(r["rate_s"]),
                r["process_group"],
                r["process_type"],
            )
            for r in _rows(child / "processes.csv")
        )
        with np.load(child / "spectra.npz", allow_pickle=False) as z:
            base = {k: z[k].copy() for k in z.files}
        states = tuple(str(s) for s in base["state_ids"])
        if len(states) != 15 or len(processes) != 139:
            raise ValueError("registered15-state139-process model required")
        np.testing.assert_array_equal(
            assemble_rate_matrix(states, processes).matrix_s, base["matrix_s"]
        )
        np.testing.assert_array_equal(
            base["transition_ids"], [t.transition_id for t in atomic.transitions]
        )
        bases[policy] = dict(base, state_ids=states, processes=processes, four_s=four_s)
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [BASE, ZERO, CLIPPED, gallery])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        population_solve_attempts=0,
        population_solves=0,
        full_spectrum_forward_attempts=0,
        full_spectrum_forwards=0,
        new_rate_averages=0,
        completed_cases=[],
        source_review_status="unreviewed",
    )
    manifest = root / "single-pair.manifest.json"
    atomic_json(manifest, m)
    try:
        plan: list[dict[str, Any]] = [
            dict(
                onset_policy=p,
                temperature_eV=2.5,
                scope="single_pair",
                factor=f,
                selected_up_process_ids=[select_pair(b["processes"])],
            )
            for p, b in bases.items()
            for f in FACTORS
        ]
        atomic_json(
            root / "request.snapshot.json",
            dict(
                pair_state_ids=PAIR,
                coordinates=dict(
                    temperature_eV=2.5, electron_density_m3=2e16, beta_1s4=0.02, beta_1s2=0.2
                ),
                cases=plan,
                interpretation="finite paired intervention; not cross-section uncertainty",
            ),
        )
        metrics, line_rows, pop_rows = [], [], []
        spectra = {(p, 1.0): b["expected_linear_counts"] for p, b in bases.items()}
        for i, case in enumerate(plan):
            base = bases[case["onset_policy"]]
            atomic_json(manifest, m)
            state = execute_case(root, i, case, base, atomic, request, m)
            m["completed_cases"].append(i)
            atomic_json(manifest, m)
            with np.load(root / f"case-{i:02d}.npz", allow_pickle=False) as z:
                counts, lines, pop = (
                    z[k]
                    for k in (
                        "expected_linear_counts",
                        "line_radiance_W_m2_sr",
                        "population_fraction",
                    )
                )
                spectra[case["onset_policy"], case["factor"]] = counts.copy()
                common = dict(onset_policy=case["onset_policy"], factor=case["factor"])
                metrics.append(
                    dict(
                        common,
                        **signal_response(base["expected_linear_counts"], counts, dark=dark),
                        saturated_pixels=state["spectrum_diagnostics"]["saturated_pixels"],
                    )
                )
                for j, t in enumerate(atomic.transitions):
                    ref = float(base["line_radiance_W_m2_sr"][j])
                    line_rows.append(
                        dict(
                            common,
                            transition_id=t.transition_id,
                            wavelength_nm=t.wavelength_nm,
                            baseline=ref,
                            value=float(lines[j]),
                            ratio=float(lines[j] / ref),
                        )
                    )
                for j, s in enumerate(base["state_ids"]):
                    pop_rows.append(
                        dict(
                            common,
                            state_id=s,
                            baseline=float(base["population_fraction"][j]),
                            value=float(pop[j]),
                            ratio=float(pop[j] / base["population_fraction"][j]),
                        )
                    )
        cross = [
            dict(
                factor=f,
                **signal_response(spectra["zero_onset", f], spectra["clipped_table", f], dark=dark),
            )
            for f in (0.8, 1.0, 1.25)
        ]
        _csv(root / "responses.csv", metrics)
        _csv(root / "lines.csv", line_rows)
        _csv(root / "populations.csv", pop_rows)
        _csv(root / "policy-contrast.csv", cross)
        parallel_check(sources)
        m.update(
            status="completed",
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p != manifest},
        )
        m["content_sha256"] = digest(m)
        atomic_json(manifest, m)
        return m
    except Exception as exc:
        m.update(status="failed", error=str(exc))
        atomic_json(manifest, m)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
