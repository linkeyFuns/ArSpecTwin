"""Run the24 source-bound paired4s perturbations; retain each completed case."""

import argparse
from dataclasses import asdict
from itertools import product
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.mixing_perturbation import scale_4s_mixing_pairs
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_upper_state_budgets import LOCAL, POLICIES, QUERY, TEMPERATURES

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "reports/m2_mixing_perturbation_preparation_20261026_v0.1.0"
MANIFEST = "mixing-perturbation.manifest.json"
SCOPES = ("all_six_pairs", "donor_incident_three_pairs")
FACTORS = (0.8, 1.25)
DONOR = "ar-i-level-6d4b0125ffa8"
FIELDS = (
    "matrix_s",
    "population_fraction",
    "line_radiance_W_m2_sr",
    "source_spectral_density_W_m2_sr_m",
    "expected_linear_counts",
)


def validate_cases(cases: list[dict[str, Any]]) -> None:
    coordinates = [(c["onset_policy"], c["temperature_eV"], c["scope"], c["factor"]) for c in cases]
    if len(cases) != 24 or set(coordinates) != set(
        product(POLICIES, TEMPERATURES, SCOPES, FACTORS)
    ):
        raise ValueError("exact24 unique authorized perturbation coordinates required")


def execute_case(
    root: Path,
    case_index: int,
    case: dict[str, Any],
    base: dict[str, Any],
    atomic: Any,
    request: Any,
    counters: dict[str, Any],
) -> dict[str, Any]:
    stem = f"case-{case_index:02d}"
    if any(root.glob(stem + ".*")):
        raise ValueError("case already exists; preserve its checkpoint")
    state = dict(
        case,
        case_index=case_index,
        status="running",
        error=None,
        started_at=now(),
        population_solved=False,
        spectrum_generated=False,
    )
    atomic_json(root / f"{stem}.state.json", state)
    try:
        ps = scale_4s_mixing_pairs(
            base["processes"],
            four_s_state_ids=base["four_s"],
            selected_up_process_ids=tuple(case["selected_up_process_ids"]),
            factor=case["factor"],
        )
        system = assemble_rate_matrix(base["state_ids"], ps)
        counters["population_solve_attempts"] += 1
        solution = solve_population(system, PopulationConstraint(1.0))
        counters["population_solves"] += 1
        state["population_solved"] = True
        diag = population_diagnostics(system, solution.population_m3)
        counters["full_spectrum_forward_attempts"] += 1
        result = simulate_population_spectrum(
            snapshot=atomic,
            state_ids=base["state_ids"],
            population_fraction=solution.population_m3,
            request=request,
        )
        counters["full_spectrum_forwards"] += 1
        state["spectrum_generated"] = True
        if result.diagnostics["random_noise_draws"] != 0:
            raise ValueError("deterministic forward required")
        np.savez_compressed(
            root / f"{stem}.npz",
            state_ids=np.array(base["state_ids"]),
            matrix_s=system.matrix_s,
            population_fraction=solution.population_m3,
            line_radiance_W_m2_sr=result.integrated_line_radiance_W_m2_sr,
            source_wavelength_m=result.source_wavelength_m,
            source_spectral_density_W_m2_sr_m=result.source_spectral_density_W_m2_sr_m,
            pixel_centers_m=result.observation.pixel_centers_m,
            expected_linear_counts=result.observation.expected_linear_counts,
        )
        _csv(root / f"{stem}.processes.csv", [asdict(p) for p in ps])
        state.update(
            status="completed",
            completed_at=now(),
            processes=len(ps),
            condition_number=solution.condition_number,
            diagnostics=diag,
            spectrum_diagnostics=result.diagnostics,
            output_hashes={
                p.name: pin(p)["sha256"]
                for p in (
                    root / f"{stem}.npz",
                    root / f"{stem}.processes.csv",
                )
            },
        )
        atomic_json(root / f"{stem}.state.json", state)
        return state
    except Exception as error:
        state.update(
            status="failed",
            failed_at=now(),
            error=dict(type=type(error).__name__, message=str(error)),
        )
        atomic_json(root / f"{stem}.state.json", state)
        raise


def load_inputs() -> dict[str, Any]:
    checkpoint = read_json(PREP / "checkpoint.json")
    if checkpoint["status"] != "H1_complete_H2_H3_pending":
        raise ValueError("completed H1 checkpoint required")
    parallel_check([*checkpoint["code"], *checkpoint["evidence"]])
    plan = read_json(PREP / "preparation.json")
    if plan["status"] != "H1_prepared_H2_H3_unrun":
        raise ValueError("verified H1 preparation required")
    cases = plan["proposed_new_cases"]
    validate_cases(cases)
    sources = [
        *plan["source_bindings"],
        pin(PREP / "preparation.json"),
        pin(PREP / "checkpoint.json"),
        pin(Path(__file__)),
        pin(ROOT / "tests/test_mixing_perturbation_workflow.py"),
    ]
    for directory, name in ((QUERY, "te2p5.manifest.json"), (LOCAL, "local-nodes.manifest.json")):
        _, bindings = checked_parent(directory, name)
        sources.extend(bindings)
    spec = read_json(QUERY / "request.snapshot.json")
    local_spec = read_json(LOCAL / "request.snapshot.json")
    for key, value in plan["fixed_conditions"].items():
        if spec[key] != value or local_spec[key] != value:
            raise ValueError("matching H1 fixed conditions required")
    atomic = load_atomic_snapshot(Path(spec["atomic_path"])).snapshot
    four_s = tuple(
        level.level_id for level in atomic.levels if ".4s" in (level.configuration or "")
    )
    if tuple(plan["four_s_state_ids"]) != four_s:
        raise ValueError("saved atomic4s identities required")
    with np.load(QUERY / "spectra.npz", allow_pickle=False) as z:
        query = {key: z[key] for key in z.files}
    with np.load(LOCAL / "nodes.npz", allow_pickle=False) as z:
        local = {key: z[key] for key in z.files}
    for key in ("state_ids", "transition_ids", "source_wavelength_m", "pixel_centers_m"):
        np.testing.assert_array_equal(query[key], local[key])
    if len(query["transition_ids"]) != 29 or len(query["pixel_centers_m"]) != 8192:
        raise ValueError("saved29-line/8192-pixel model required")
    np.testing.assert_array_equal(
        query["transition_ids"], [t.transition_id for t in atomic.transitions]
    )
    records = [dict(r, temperature_eV="2.5") for r in _rows(QUERY / "processes.csv")]
    records.extend(_rows(LOCAL / "processes.csv"))
    bases = []
    for pi, policy in enumerate(POLICIES):
        for te in TEMPERATURES:
            data = query if te == 2.5 else local
            index = (pi,) if te == 2.5 else (list(local["temperature_eV"]).index(te), pi)
            ps = tuple(
                RateProcess(
                    r["process_id"],
                    r["from_state"],
                    r["to_state"] or None,
                    float(r["rate_s"]),
                    r["process_group"],
                    r["process_type"],
                )
                for r in records
                if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
            )
            states = tuple(str(s) for s in query["state_ids"])
            base = dict(
                onset_policy=policy,
                temperature_eV=te,
                processes=ps,
                state_ids=states,
                four_s=four_s,
                **{key: data[key][index] for key in FIELDS},
            )
            rebuilt = assemble_rate_matrix(states, ps)
            np.testing.assert_array_equal(rebuilt.matrix_s, base["matrix_s"])
            population_diagnostics(rebuilt, base["population_fraction"])
            if len(ps) != 139:
                raise ValueError("same139-process model required")
            bases.append(base)
    for case in cases:
        base = next(
            b
            for b in bases
            if (b["onset_policy"], b["temperature_eV"])
            == (case["onset_policy"], case["temperature_eV"])
        )
        ups = [p for p in base["processes"] if p.process_group == "electron_4s_mixing_up"]
        selected = [
            p.process_id
            for p in ups
            if case["scope"] == SCOPES[0] or DONOR in (p.from_state, p.to_state)
        ]
        if case["selected_up_process_ids"] != selected:
            raise ValueError("exact H1 pair selection required")
    sources = merge_sources(sources)
    parallel_check(sources)
    return dict(
        plan=plan,
        cases=cases,
        bases=bases,
        atomic=atomic,
        spec=spec,
        request=PopulationSpectrumRequest.model_validate(spec["spectrum_request"]),
        axes={
            key: query[key]
            for key in ("state_ids", "transition_ids", "source_wavelength_m", "pixel_centers_m")
        },
        sources=sources,
    )


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PREP, QUERY, LOCAL])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("new independent output outside frozen artifacts required")
    x = load_inputs()
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_at=now(),
        directory=str(root),
        source_bindings=x["sources"],
        preparation=pin(PREP / "preparation.json"),
        source_review_status="unreviewed",
        new_rate_averages=0,
        population_solve_attempts=0,
        population_solves=0,
        full_spectrum_forward_attempts=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        physical_parameter_fits=0,
        brightness_fits=0,
        reused_baseline_cases=len(x["bases"]),
        proposed_cases=len(x["cases"]),
        completed_cases=[],
        quality_gates_changed=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                fixed_conditions=x["plan"]["fixed_conditions"],
                cases=x["cases"],
                factor_interpretation="controlled finite intervention,not source uncertainty",
                same_alpha_query_required=True,
                automatic_scientific_resume=False,
            ),
        )
        bases = x["bases"]
        baseline_arrays: dict[str, Any] = {
            **x["axes"],
            **{key: np.stack([b[key] for b in bases]) for key in FIELDS},
        }
        np.savez_compressed(
            root / "baselines.npz",
            **baseline_arrays,
        )
        atomic_json(
            root / "baselines.json",
            [
                dict(
                    baseline_index=i,
                    onset_policy=b["onset_policy"],
                    temperature_eV=b["temperature_eV"],
                    alpha=1.0,
                    reused=True,
                )
                for i, b in enumerate(bases)
            ],
        )
        summary = []
        for i, case in enumerate(x["cases"]):
            base = next(
                b
                for b in bases
                if (b["onset_policy"], b["temperature_eV"])
                == (case["onset_policy"], case["temperature_eV"])
            )
            m["current_case_index"] = i
            atomic_json(root / MANIFEST, m)
            row = execute_case(root, i, case, base, x["atomic"], x["request"], m)
            m["completed_cases"].append(i)
            summary.append(
                dict(
                    case_index=i,
                    onset_policy=case["onset_policy"],
                    temperature_eV=case["temperature_eV"],
                    scope=case["scope"],
                    factor=case["factor"],
                    status=row["status"],
                    processes=row["processes"],
                    condition_number=row["condition_number"],
                    **row["diagnostics"],
                    max_relative_branch_integral_error=row["spectrum_diagnostics"][
                        "max_relative_branch_integral_error"
                    ],
                )
            )
            atomic_json(root / MANIFEST, m)
            print(
                f"completed {i + 1}/{len(x['cases'])}: {case['onset_policy']} "
                f"Te={case['temperature_eV']:g} {case['scope']} alpha={case['factor']:g}",
                flush=True,
            )
        _csv(root / "summary.csv", summary)
        for lang in ("zh", "en"):
            text = (
                "# 4s混合受控扰动：H2计算结果\n\n复用六组基线，完成24组CR及正演。"
                "H3敏感性与温度排序分析尚未完成。倍率不是置信范围。\n\n"
                if lang == "zh"
                else "# Controlled4s perturbation: H2 calculations\n\n"
                "Six baselines reused;24 CR/forward cases completed. "
                "H3 sensitivity/temperature-ordering analysis is pending. "
                "Multipliers are not confidence ranges.\n\n"
            )
            text += "[Cases](summary.csv) · [Reused baselines](baselines.json)\n"
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(x["sources"])
        m.update(status="completed", completed_at=now(), elapsed_s=perf_counter() - start)
    except Exception as error:
        m.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            failed_at=now(),
            elapsed_s=perf_counter() - start,
        )
        raise
    finally:
        m["output_hashes"] = {
            p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST
        }
        m["content_sha256"] = digest(
            {key: value for key, value in m.items() if key != "content_sha256"}
        )
        atomic_json(root / MANIFEST, m)
    return m


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    m = build(args.output)
    print(
        {
            key: m[key]
            for key in (
                "status",
                "reused_baseline_cases",
                "population_solves",
                "full_spectrum_forwards",
                "new_rate_averages",
                "elapsed_s",
            )
        }
    )


if __name__ == "__main__":
    main()
