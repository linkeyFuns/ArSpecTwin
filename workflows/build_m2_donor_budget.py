"""Dominant4s donor accounts and symmetric saved rate/population changes."""

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.rate_population_change import split_rate_population_change
from arspectwin.kinetics.system import RateProcess
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_upper_state_budgets import LOCAL, POLICIES, QUERY, TEMPERATURES

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "reports/m2_upper_state_budgets_20261026_v0.1.0"
DONOR = "ar-i-level-6d4b0125ffa8"
MANIFEST = "donor-budget.manifest.json"
LABELS = {
    "electron_ground_to_4s": "Ground excitation",
    "radiative_4p_to_4s": "Optical cascade",
    "electron_stepwise_4p_to_4s": "4p deexcitation",
    "electron_4s_mixing_down": "4s mixing down",
    "electron_4s_to_ground": "Ground deexcitation",
    "electron_stepwise_4s_to_4p": "4s -> 4p excitation",
    "electron_4s_mixing_up": "4s mixing up",
}


def figures(root: Path, groups: list[dict[str, Any]], changes: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained", sharey=True)
    for p, policy in enumerate(POLICIES):
        for d, direction in enumerate(("in", "out")):
            names = sorted({r["process_group"] for r in groups if r["direction"] == direction})
            base = np.zeros(3)
            for name in names:
                shares = (
                    np.array(
                        [
                            next(
                                r["direction_share"]
                                for r in groups
                                if (
                                    r["onset_policy"],
                                    r["temperature_eV"],
                                    r["direction"],
                                    r["process_group"],
                                )
                                == (policy, te, direction, name)
                            )
                            for te in TEMPERATURES
                        ]
                    )
                    * 100
                )
                axes[p, d].bar(np.arange(3), shares, bottom=base, label=LABELS[name])
                base += shares
            axes[p, d].set_xticks(np.arange(3), [f"{te:g}" for te in TEMPERATURES])
            axes[p, d].set(
                title=f"{policy}: donor {direction}flow", xlabel="Te / eV", ylim=(0, 105)
            )
            axes[p, d].legend(fontsize=7, loc="lower left", framealpha=0.8)
            axes[p, d].grid(axis="y", alpha=0.2)
        axes[p, 0].set_ylabel("Directional process flux share / %")
    for ext in ("png", "svg"):
        fig.savefig(root / f"donor-flows.{ext}", dpi=170)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 6), layout="constrained")
    y = np.arange(len(changes))
    ax.barh(
        y - 0.18,
        [r["population_component"] for r in changes],
        height=0.34,
        label="Donor population component",
    )
    ax.barh(
        y + 0.18,
        [r["rate_component"] for r in changes],
        height=0.34,
        label="Stepwise rate component",
    )
    ax.plot([r["delta_flux"] for r in changes], y, "kD", label="Net flux change", ms=4)
    ax.set_yticks(y, [r["label"] for r in changes])
    ax.axvline(0, color="black", lw=0.6)
    ax.set(
        xlabel="Link flux change / s^-1 per total Ar",
        title="Saved dominant4s -> 811.5311 nm upper-state link",
    )
    ax.legend(fontsize=8)
    ax.grid(axis="x", alpha=0.2)
    for ext in ("png", "svg"):
        fig.savefig(root / f"link-changes.{ext}", dpi=170)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT, LOCAL, QUERY])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    _, sources = checked_parent(PARENT, "upper-state-budgets.manifest.json")
    sources = merge_sources(
        [
            *sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/kinetics/rate_population_change.py"),
            pin(ROOT / "tests/test_rate_population_change.py"),
        ]
    )
    parallel_check(sources)
    request = read_json(QUERY / "request.snapshot.json")
    atomic = load_atomic_snapshot(Path(request["atomic_path"])).snapshot
    donor = next(x for x in atomic.levels if x.level_id == DONOR)
    ref = [
        r
        for r in _rows(PARENT / "process-fluxes.csv")
        if (
            r["onset_policy"],
            float(r["temperature_eV"]),
            float(r["wavelength_nm"]),
            r["from_state"],
            r["direction"],
        )
        == ("zero_onset", 2.5, 811.5311, DONOR, "in")
    ]
    if len(ref) != 1:
        raise ValueError("one preserved donor-to-upper process required")
    link_id = ref[0]["process_id"]
    saved_links = _rows(PARENT / "process-fluxes.csv")
    ps = [dict(r, temperature_eV="2.5") for r in _rows(QUERY / "processes.csv")]
    ps.extend(_rows(LOCAL / "processes.csv"))
    with np.load(PARENT / "budgets.npz", allow_pickle=False) as saved:
        states = tuple(str(s) for s in saved["state_ids"])
        pops = saved["population_fraction"]
        matrices = saved["matrix_s"]
        np.testing.assert_array_equal(saved["temperature_eV"], TEMPERATURES)
        np.testing.assert_array_equal(saved["onset_policies"], POLICIES)
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        physical_parameter_optimizations=0,
        new_brightness_fits=0,
        source_review_status="unreviewed",
        default_promoted=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        edges: list[dict[str, Any]] = []
        groups: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []
        for p, policy in enumerate(POLICIES):
            for ti, te in enumerate(TEMPERATURES):
                processes = tuple(
                    RateProcess(
                        r["process_id"],
                        r["from_state"],
                        r["to_state"] or None,
                        float(r["rate_s"]),
                        r["process_group"],
                        r["process_type"],
                    )
                    for r in ps
                    if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
                )
                if len(processes) != 139:
                    raise ValueError("complete saved139-process case required")
                budget = population_flux_budget(states, pops[p, ti], processes, DONOR)
                common = dict(onset_policy=policy, temperature_eV=te)
                for row in budget.contributions:
                    edges.append(dict(common, **asdict(row)))
                grouped: dict[tuple[str, str], float] = {}
                for row in budget.contributions:
                    key = (row.direction, row.process_group)
                    grouped[key] = grouped.get(key, 0) + row.normalized_flux_s
                for (direction, name), flux in grouped.items():
                    denominator = budget.incoming_s if direction == "in" else budget.outgoing_s
                    groups.append(
                        dict(
                            common,
                            direction=direction,
                            process_group=name,
                            normalized_flux_s=flux,
                            direction_share=flux / denominator if denominator else 0,
                        )
                    )
                link = next(r for r in processes if r.process_id == link_id)
                f = float(pops[p, ti, states.index(DONOR)])
                flux = link.rate_s * f
                original = next(
                    r
                    for r in saved_links
                    if (
                        r["onset_policy"],
                        float(r["temperature_eV"]),
                        r["process_id"],
                        float(r["wavelength_nm"]),
                    )
                    == (policy, te, link_id, 811.5311)
                )
                if link.from_state != DONOR or float(original["normalized_flux_s"]) != flux:
                    raise ValueError("same saved donor link and physical flux required")
                resonance = sum(
                    r.process_group == "4s_resonance_ground_radiation" and r.direction == "out"
                    for r in budget.contributions
                )
                summaries.append(
                    dict(
                        common,
                        population_fraction=f,
                        incoming_s=budget.incoming_s,
                        outgoing_s=budget.outgoing_s,
                        net_s=budget.net_s,
                        relative_imbalance=budget.relative_imbalance,
                        matrix_population_component=float(
                            (matrices[p, ti] @ pops[p, ti])[states.index(DONOR)]
                        ),
                        direct_resonance_outgoing_processes=resonance,
                    )
                )
                links.append(
                    dict(
                        common,
                        process_id=link_id,
                        from_state=link.from_state,
                        to_state=link.to_state,
                        rate_s=link.rate_s,
                        donor_population_fraction=f,
                        normalized_flux_s=flux,
                    )
                )
        pairs = []
        for policy in POLICIES:
            for before, after in zip(TEMPERATURES[:-1], TEMPERATURES[1:], strict=True):
                pairs.append(
                    ((policy, before), (policy, after), f"{policy}: {before:g} -> {after:g}")
                )
        for te in TEMPERATURES:
            pairs.append(((POLICIES[0], te), (POLICIES[1], te), f"Te={te:g}: zero -> clipped"))
        by_case = {(r["onset_policy"], r["temperature_eV"]): r for r in links}
        changes: list[dict[str, Any]] = []
        for case_before, case_after, label in pairs:
            b, a = by_case[case_before], by_case[case_after]
            change = split_rate_population_change(
                b["rate_s"],
                b["donor_population_fraction"],
                a["rate_s"],
                a["donor_population_fraction"],
            )
            changes.append(
                dict(
                    label=label,
                    before_policy=case_before[0],
                    before_temperature_eV=case_before[1],
                    after_policy=case_after[0],
                    after_temperature_eV=case_after[1],
                    **asdict(change),
                )
            )
        atomic_json(
            root / "donor.json",
            dict(
                donor=donor.model_dump(mode="json"),
                link_process_id=link_id,
                flux_unit="s^-1 per total Ar",
                brightness_applied=False,
                decomposition="mean(rate)*delta(population)+mean(population)*delta(rate)",
            ),
        )
        for name, rows in (
            ("process-fluxes.csv", edges),
            ("group-fluxes.csv", groups),
            ("summary.csv", summaries),
            ("dominant-link.csv", links),
            ("link-changes.csv", changes),
        ):
            _csv(root / name, rows)
        figures(root, groups, changes)
        for lang in ("zh", "en"):
            text = (
                "# 主要4s供体账本\n\n物理流量不乘亮度；乘积分解是对称代数恒等式，不是因果效应。\n\n"
                if lang == "zh"
                else "# Dominant4s donor budget\n\n"
                "Physical fluxes are not brightness-scaled. "
                "Symmetric product accounting is not causal.\n\n"
            )
            text += "![Donor flows](donor-flows.png)\n\n![Link changes](link-changes.png)\n\n"
            text += "|comparison|population term|rate term|net change|\n|---|---:|---:|---:|\n"
            for change_row in changes:
                text += (
                    f"|{change_row['label']}|{change_row['population_component']:.9g}|"
                    f"{change_row['rate_component']:.9g}|{change_row['delta_flux']:.9g}|\n"
                )
            text += (
                "\n该供体无直接共振辐射流出；β影响可经其他4s态间接传递，不能由本账本排除。"
                "缺失过程、unreviewed和原物理闭合限制保留。\n"
                if lang == "zh"
                else "\nNo direct resonance decay leaves this donor. "
                "Indirect beta effects via other 4s states remain possible. "
                "Missing processes, unreviewed sources and closure gaps remain.\n"
            )
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(sources)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            budget_count=len(summaries),
            process_rows=len(edges),
            group_rows=len(groups),
            link_rows=len(links),
            change_rows=len(changes),
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST},
        )
        m["content_sha256"] = digest(m)
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(
        canonical(
            {
                k: result[k]
                for k in ("status", "duration_s", "budget_count", "process_rows", "change_rows")
            }
        ).decode()
    )
