"""Conditional kinetics-only weak branch; six source-bound saved baselines."""

import argparse
import json
import math
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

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
from arspectwin.simulate.m2_population_spectrum_checked import simulate_population_spectrum
from workflows.build_m2_mixing_perturbation import FIELDS, load_inputs
from workflows.build_m2_ngfsrdw_comparison import _csv

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reports/m2_source_candidates_20261027_v0.1.0"
UPPER = "ar-i-level-cb6d4c21a2b3"
LOWER = "ar-i-level-47becb4d3762"
BRANCH_ID = "research-candidate:2p5-1s2:stankov2022-row377"
MANIFEST = "weak-branch.manifest.json"


def with_candidate_branch(
    processes: tuple[RateProcess, ...], *, state_ids: tuple[str, ...], candidate_A_s: float
) -> tuple[RateProcess, ...]:
    """Append one explicit transfer, never mutate a snapshot or synthesize its unknown line."""
    if not math.isfinite(candidate_A_s) or candidate_A_s < 0:
        raise ValueError("finite non-negative candidate A required")
    if UPPER not in state_ids or LOWER not in state_ids:
        raise ValueError("both candidate state identities required")
    if any(
        p.process_id == BRANCH_ID
        or (
            p.from_state == UPPER
            and p.to_state == LOWER
            and p.process_type == "spontaneous_emission"
        )
        for p in processes
    ):
        raise ValueError("existing candidate or spontaneous branch would be duplicated")
    if candidate_A_s == 0:
        return processes
    return (
        *processes,
        RateProcess(
            BRANCH_ID,
            UPPER,
            LOWER,
            candidate_A_s,
            "radiative_candidate_4p_to_4s",
            "spontaneous_emission",
        ),
    )


def candidate_input() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    packet = read_json(SRC / "packet.json")
    verified = read_json(SRC / "verification.json")
    if (
        verified["status"] != "passed"
        or pin(SRC / "packet.json")["sha256"] != verified["packet_sha256"]
    ):
        raise ValueError("verified candidate packet required")
    paths = [SRC / "packet.json", SRC / "verification.json"]
    for record in packet["sources"]:
        path = ROOT / record["path"]
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("candidate source drift")
        paths.append(path)
    for name, expected in packet["outputs"].items():
        if pin(SRC / name)["sha256"] != expected:
            raise ValueError("candidate output drift")
        paths.append(SRC / name)
    records: list[dict[str, Any]] = json.loads(
        (SRC / "candidates.json").read_text(encoding="utf-8")
    )
    candidate = next(c for c in records if c["candidate_id"] == "radiative-2p5-1s2")
    if (
        candidate["upper_state"]["level_id"],
        candidate["lower_state"]["level_id"],
        candidate["candidate_A_s"],
        candidate["current_model_A_s"],
        candidate["human_review_granted"],
        candidate["primary_numeric_entry_verified"],
    ) != (UPPER, LOWER, 1000.0, None, False, False):
        raise ValueError("exact unreviewed secondary-table candidate required")
    return candidate, [pin(p) for p in paths]


def figure(root: Path, rows: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained", sharey=True)
    for ax, policy in zip(axes, ("zero_onset", "clipped_table"), strict=True):
        for wavelength in (751.4652, 750.3869, 811.5311):
            selected = [
                r for r in rows if r["onset_policy"] == policy and r["wavelength_nm"] == wavelength
            ]
            ax.plot(
                [r["temperature_eV"] for r in selected],
                [r["relative_change_percent"] for r in selected],
                "o-",
                label=f"{wavelength:.4f} nm",
            )
        ax.axhline(0, color="black", lw=0.7)
        ax.set(title=policy, xlabel="Te / eV", xticks=[2.25, 2.5, 2.75])
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    axes[0].set_ylabel("Existing line radiance change / %")
    fig.suptitle("Conditional 2p5 -> 1s2, A = 1000 s^-1; weak line not synthesized")
    for extension in ("png", "svg"):
        fig.savefig(root / f"line-response.{extension}", dpi=180)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [SRC])
    if root.exists() or any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    candidate, bindings = candidate_input()
    x = load_inputs()  # Reuses the existing six-case loader, not its 24 interventions.
    bases = x["bases"]
    if len(bases) != 6 or {(b["onset_policy"], b["temperature_eV"]) for b in bases} != {
        (p, t) for p in ("zero_onset", "clipped_table") for t in (2.25, 2.5, 2.75)
    }:
        raise ValueError("six exact saved baseline coordinates required")
    sources = merge_sources(
        [
            *x["sources"],
            *bindings,
            pin(Path(__file__)),
            pin(ROOT / "tests/test_weak_radiative_branch.py"),
        ]
    )
    parallel_check(sources)
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        started_at=now(),
        source_bindings=sources,
        reused_baseline_cases=6,
        population_solve_attempts=0,
        population_solves=0,
        full_spectrum_forward_attempts=0,
        full_spectrum_forwards=0,
        completed_cases=[],
        new_rate_averages=0,
        random_noise_frames=0,
        fits=0,
        human_review_granted=False,
        default_promoted=False,
        candidate_line_synthesized=False,
        quality_gates_changed=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                candidate=candidate,
                fixed_conditions=x["plan"]["fixed_conditions"],
                kinetic_branch_only=True,
                existing_optical_branches=29,
            ),
        )
        baseline_arrays: dict[str, Any] = {
            **x["axes"],
            **{key: np.stack([b[key] for b in bases]) for key in FIELDS},
        }
        np.savez_compressed(root / "baselines.npz", **baseline_arrays)
        lines, summaries, fluxes = [], [], []
        for i, base in enumerate(bases):
            m["current_case"] = i
            atomic_json(root / MANIFEST, m)
            ps = with_candidate_branch(
                base["processes"],
                state_ids=base["state_ids"],
                candidate_A_s=candidate["candidate_A_s"],
            )
            system = assemble_rate_matrix(base["state_ids"], ps)
            m["population_solve_attempts"] += 1
            solution = solve_population(system, PopulationConstraint(1.0))
            m["population_solves"] += 1
            diagnostic = population_diagnostics(system, solution.population_m3)
            m["full_spectrum_forward_attempts"] += 1
            spectrum = simulate_population_spectrum(
                snapshot=x["atomic"],
                state_ids=base["state_ids"],
                population_fraction=solution.population_m3,
                request=x["request"],
            )
            m["full_spectrum_forwards"] += 1
            if spectrum.diagnostics["random_noise_draws"] != 0:
                raise ValueError("deterministic forward required")
            np.savez_compressed(
                root / f"case-{i:02d}.npz",
                matrix_s=system.matrix_s,
                population_fraction=solution.population_m3,
                line_radiance_W_m2_sr=spectrum.integrated_line_radiance_W_m2_sr,
                source_spectral_density_W_m2_sr_m=spectrum.source_spectral_density_W_m2_sr_m,
                expected_linear_counts=spectrum.observation.expected_linear_counts,
            )
            _csv(root / f"case-{i:02d}.processes.csv", [asdict(p) for p in ps])
            coordinate = dict(
                case_index=i,
                onset_policy=base["onset_policy"],
                temperature_eV=base["temperature_eV"],
            )
            index = {s: j for j, s in enumerate(base["state_ids"])}
            u, lo = index[UPPER], index[LOWER]
            for j, transition in enumerate(x["atomic"].transitions):
                old = float(base["line_radiance_W_m2_sr"][j])
                new = float(spectrum.integrated_line_radiance_W_m2_sr[j])
                if old <= 0:
                    raise ValueError("positive saved line required for relative response")
                lines.append(
                    dict(
                        coordinate,
                        transition_id=transition.transition_id,
                        wavelength_nm=transition.wavelength_nm,
                        baseline_W_m2_sr=old,
                        candidate_W_m2_sr=new,
                        relative_change_percent=100 * (new / old - 1),
                    )
                )
            for p in ps:
                fluxes.append(
                    dict(
                        coordinate,
                        **asdict(p),
                        baseline_flux_fraction_s=0.0
                        if p.process_id == BRANCH_ID
                        else p.rate_s * float(base["population_fraction"][index[p.from_state]]),
                        candidate_flux_fraction_s=p.rate_s
                        * float(solution.population_m3[index[p.from_state]]),
                    )
                )
            old_loss = float(-base["matrix_s"][u, u])
            summaries.append(
                dict(
                    coordinate,
                    processes=len(ps),
                    baseline_upper_loss_s=old_loss,
                    candidate_upper_loss_s=-system.matrix_s[u, u],
                    added_branch_loss_fraction=1000 / (old_loss + 1000),
                    upper_population_relative_change=solution.population_m3[u]
                    / base["population_fraction"][u]
                    - 1,
                    lower_population_relative_change=solution.population_m3[lo]
                    / base["population_fraction"][lo]
                    - 1,
                    **diagnostic,
                    spectrum_diagnostics=spectrum.diagnostics,
                )
            )
            m["completed_cases"].append(i)
            atomic_json(root / MANIFEST, m)
            print(f"completed {i + 1}/6: {coordinate}", flush=True)
        _csv(root / "line-responses.csv", lines)
        _csv(root / "process-fluxes.csv", fluxes)
        atomic_json(root / "summary.json", summaries)
        figure(root, lines)
        parallel_check(sources)
        m.update(status="completed", completed_at=now())
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        m["elapsed_s"] = perf_counter() - start
        m["output_hashes"] = {
            p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST
        }
        m["content_sha256"] = digest({k: v for k, v in m.items() if k != "content_sha256"})
        atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    manifest = build(parser.parse_args().output)
    print(
        {
            k: manifest[k]
            for k in ("status", "population_solves", "full_spectrum_forwards", "elapsed_s")
        }
    )
