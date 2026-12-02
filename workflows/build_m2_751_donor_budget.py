"""Saved-only 751 nm donor accounting; missing supply remains physically unknown."""

import argparse
import math
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import ArrayLike

from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.system import RateProcess
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_upper_state_budgets import LOCAL, POLICIES, QUERY, TEMPERATURES

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "reports/m2_upper_state_budgets_20261026_v0.1.0"
REF = ROOT / "reports/m2_donor_budget_20261026_v0.1.0"
GAPS = ROOT / "reports/m2_physical_scope_20261027_v0.1.0"
GAP_CHECK = ROOT / "reports/m2_physical_scope_verification_20261027_v0.1.0/verification.json"
UPPER = "ar-i-level-cb6d4c21a2b3"
DONORS = {
    "1s5": "ar-i-level-6d4b0125ffa8",
    "1s4": "ar-i-level-f4ac4537279e",
    "1s3": "ar-i-level-a52e1ac2be18",
    "1s2": "ar-i-level-47becb4d3762",
}
MANIFEST = "751-donors.manifest.json"


def donor_accounts(
    state_ids: tuple[str, ...],
    population: ArrayLike,
    processes: tuple[RateProcess, ...],
    *,
    upper_state: str,
    donors: dict[str, str],
    missing_donors: tuple[str, ...],
    electron_density_m3: float,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Separate modeled shares and fixed-population comparators from unknown physics."""
    if not math.isfinite(electron_density_m3) or electron_density_m3 <= 0:
        raise ValueError("positive finite electron density required")
    if (
        len(donors) != 4
        or len(set(donors.values())) != 4
        or not set(donors.values()) <= set(state_ids)
        or len(missing_donors) != 1
        or not set(missing_donors) <= set(donors.values())
    ):
        raise ValueError("four unique donor states and one declared missing donor required")
    budget = population_flux_budget(state_ids, population, processes, upper_state)
    incoming = [r for r in budget.contributions if r.direction == "in"]
    steps = [r for r in incoming if r.process_group == "electron_stepwise_4s_to_4p"]
    if not {r.from_state for r in steps} <= set(donors.values()):
        raise ValueError("stepwise donor coverage mismatch")
    step_flux = math.fsum(r.normalized_flux_s for r in steps)
    ground = math.fsum(
        r.normalized_flux_s for r in incoming if r.process_group == "electron_ground_to_4p"
    )
    pop = np.asarray(population, dtype=float)
    records = []
    for label, identity in donors.items():
        found = [r for r in steps if r.from_state == identity]
        missing = identity in missing_donors
        if len(found) != (0 if missing else 1):
            raise ValueError("declared donor coverage must match exactly one included link")
        row = None if missing else found[0]
        records.append(
            dict(
                donor_paschen=label,
                donor_state_id=identity,
                donor_population_fraction=float(pop[state_ids.index(identity)]),
                included_in_model=not missing,
                process_id=None if row is None else row.process_id,
                rate_s=None if row is None else row.rate_s,
                rate_coefficient_m3_s=None if row is None else row.rate_s / electron_density_m3,
                modeled_flux_s=0.0 if row is None else row.normalized_flux_s,
                physical_flux_s=None,
                included_stepwise_share=None
                if row is None or step_flux == 0
                else row.normalized_flux_s / step_flux,
                all_modeled_incoming_share=None
                if row is None or budget.incoming_s == 0
                else row.normalized_flux_s / budget.incoming_s,
            )
        )
    denominator = electron_density_m3 * float(pop[state_ids.index(missing_donors[0])])
    summary = dict(
        modeled_incoming_s=budget.incoming_s,
        modeled_outgoing_s=budget.outgoing_s,
        modeled_ground_incoming_s=ground,
        modeled_stepwise_incoming_s=step_flux,
        other_modeled_incoming_s=math.fsum(
            r.normalized_flux_s
            for r in incoming
            if r.process_group not in ("electron_ground_to_4p", "electron_stepwise_4s_to_4p")
        ),
        stepwise_share_of_modeled_incoming=step_flux / budget.incoming_s
        if budget.incoming_s
        else None,
        missing_donor_state_id=missing_donors[0],
        missing_donor_density_factor_m3=denominator,
        k_equal_modeled_stepwise_m3_s=step_flux / denominator if denominator else None,
        k_equal_all_modeled_incoming_m3_s=budget.incoming_s / denominator if denominator else None,
        comparator_assumption="fixed saved populations; no feedback or physical rate estimate",
    )
    return records, summary


def figures(root: Path, records: list[dict[str, Any]], summaries: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained", sharey=True)
    colors = {"Ground": "#365972", "1s5": "#548C8C", "1s3": "#C8903E", "1s2": "#8D7CA8"}
    for pi, policy in enumerate(POLICIES):
        subset = [r for r in summaries if r["onset_policy"] == policy]
        for row in (0, 1):
            bottom = np.zeros(3)
            if row == 0:
                ground = np.array(
                    [100 * r["modeled_ground_incoming_s"] / r["modeled_incoming_s"] for r in subset]
                )
                axes[row, pi].bar(
                    TEMPERATURES, ground, width=0.13, label="Ground", color=colors["Ground"]
                )
                bottom += ground
            for label in ("1s5", "1s3", "1s2"):
                selected = [
                    r
                    for r in records
                    if r["onset_policy"] == policy and r["donor_paschen"] == label
                ]
                field = "all_modeled_incoming_share" if row == 0 else "included_stepwise_share"
                shares = np.array([100 * r[field] for r in selected])
                axes[row, pi].bar(
                    TEMPERATURES,
                    shares,
                    bottom=bottom,
                    width=0.13,
                    label=label,
                    color=colors[label],
                )
                bottom += shares
            axes[row, pi].set(title=policy, xlabel="Te / eV", xticks=TEMPERATURES, ylim=(0, 105))
            axes[row, pi].legend(fontsize=8, loc="center right")
            axes[row, pi].grid(axis="y", alpha=0.2)
    axes[0, 0].set_ylabel("All modeled incoming supply / %")
    axes[1, 0].set_ylabel("Included stepwise supply only / %")
    fig.suptitle("751.4652 nm upper-state supply; 1s4 -> 2p5 missing (unknown flux)")
    for extension in ("png", "svg"):
        fig.savefig(root / f"751-donors.{extension}", dpi=180)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT, REF, GAPS, LOCAL, QUERY])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    _, sources = checked_parent(PARENT, "upper-state-budgets.manifest.json")
    ref = read_json(REF / "donor-budget.manifest.json")
    if (
        ref["status"] != "completed"
        or ref["content_sha256"] != digest({k: v for k, v in ref.items() if k != "content_sha256"})
        or pin(REF / "dominant-link.csv")["sha256"] != ref["output_hashes"]["dominant-link.csv"]
    ):
        raise ValueError("intact saved 811 reference required")
    audit = read_json(GAPS / "audit.json")
    if (
        read_json(GAP_CHECK)["artifact"]["sha256"] != pin(GAPS / "audit.json")["sha256"]
        or pin(GAPS / "data-gaps.json")["sha256"] != audit["output_hashes"]["data-gaps.json"]
    ):
        raise ValueError("verified gap identity required")
    gap = next(
        g
        for g in read_json(GAPS / "data-gaps.json")["stepwise"]
        if (g["lower_level_id"], g["upper_level_id"]) == (DONORS["1s4"], UPPER)
    )
    if gap["status"] != "missing_threshold_interval":
        raise ValueError("same declared threshold gap required")
    sources = merge_sources(
        [
            *sources,
            *(
                pin(p)
                for p in (
                    REF / "donor-budget.manifest.json",
                    REF / "dominant-link.csv",
                    GAPS / "audit.json",
                    GAPS / "data-gaps.json",
                    GAP_CHECK,
                    Path(__file__),
                    ROOT / "tests/test_751_donor_budget.py",
                )
            ),
        ]
    )
    parallel_check(sources)
    request = read_json(QUERY / "request.snapshot.json")
    process_rows = [dict(r, temperature_eV="2.5") for r in _rows(QUERY / "processes.csv")]
    process_rows.extend(_rows(LOCAL / "processes.csv"))
    saved_fluxes = _rows(PARENT / "process-fluxes.csv")
    references = _rows(REF / "dominant-link.csv")
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        started_at=now(),
        source_bindings=sources,
        population_solves=0,
        full_spectrum_forwards=0,
        new_rate_averages=0,
        fits=0,
        quality_gates_changed=False,
        default_promoted=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        records: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        with np.load(PARENT / "budgets.npz", allow_pickle=False) as z:
            states = tuple(str(s) for s in z["state_ids"])
            np.testing.assert_array_equal(z["temperature_eV"], TEMPERATURES)
            np.testing.assert_array_equal(z["onset_policies"], POLICIES)
            for pi, policy in enumerate(POLICIES):
                for ti, te in enumerate(TEMPERATURES):
                    ps = tuple(
                        RateProcess(
                            r["process_id"],
                            r["from_state"],
                            r["to_state"] or None,
                            float(r["rate_s"]),
                            r["process_group"],
                            r["process_type"],
                        )
                        for r in process_rows
                        if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
                    )
                    if len(ps) != 139:
                        raise ValueError("complete saved 139-process case required")
                    donors, summary = donor_accounts(
                        states,
                        z["population_fraction"][pi, ti],
                        ps,
                        upper_state=UPPER,
                        donors=DONORS,
                        missing_donors=(DONORS["1s4"],),
                        electron_density_m3=request["electron_density_m3"],
                    )
                    common = dict(onset_policy=policy, temperature_eV=te, upper_level_id=UPPER)
                    for donor in donors:
                        if donor["included_in_model"]:
                            matched = [
                                r
                                for r in saved_fluxes
                                if (
                                    r["onset_policy"],
                                    float(r["temperature_eV"]),
                                    r["upper_level_id"],
                                    r["process_id"],
                                )
                                == (policy, te, UPPER, donor["process_id"])
                            ]
                            if (
                                len(matched) != 1
                                or float(matched[0]["normalized_flux_s"]) != donor["modeled_flux_s"]
                            ):
                                raise ValueError("same saved 751 inflow required")
                    records.extend(dict(common, **r) for r in donors)
                    summaries.append(dict(common, **summary))
                    ref_row = next(
                        r
                        for r in references
                        if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
                    )
                    edge = next(
                        r
                        for r in saved_fluxes
                        if (
                            r["onset_policy"],
                            float(r["temperature_eV"]),
                            r["process_id"],
                            float(r["wavelength_nm"]),
                        )
                        == (policy, te, ref_row["process_id"], 811.5311)
                    )
                    if float(edge["normalized_flux_s"]) != float(ref_row["normalized_flux_s"]):
                        raise ValueError(
                            "811 reference must agree with original upper-state ledger"
                        )
        atomic_json(root / "donors.json", dict(records=records))
        atomic_json(root / "summary.json", dict(cases=summaries))
        atomic_json(
            root / "gap.json",
            dict(
                existing_gap=gap,
                physical_rate_m3_s=None,
                physical_flux_s=None,
                fixed_conditions={
                    k: request[k] for k in ("electron_density_m3", "escape_factors", "atomic_path")
                },
                missing_comparator_is_not_estimate=True,
            ),
        )
        _csv(root / "donors.csv", records)
        _csv(root / "summary.csv", summaries)
        _csv(root / "reference-811.csv", references)
        figures(root, records, summaries)
        parallel_check(sources)
        m.update(
            status="completed",
            completed_at=now(),
            saved_cases=6,
            donor_rows=24,
            included_donor_links=18,
            missing_donor_links=6,
            reused_811_rows=6,
        )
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
    result = build(parser.parse_args().output)
    print({k: result[k] for k in ("status", "saved_cases", "donor_rows", "elapsed_s")})
