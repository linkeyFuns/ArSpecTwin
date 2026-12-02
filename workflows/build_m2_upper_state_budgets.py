"""Saved upper-state process budgets at 2.25/2.5/2.75 eV, without new solves."""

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
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
QUERY = ROOT / "reports/m2_te2p5_forward_20261025_v0.1.1"
LOCAL = ROOT / "reports/m2_local_temperature_nodes_20261026_v0.1.1"
RESIDUAL = ROOT / "reports/m2_residual_attribution_20261026_v0.1.0"
MANIFEST = "upper-state-budgets.manifest.json"
TEMPERATURES = (2.25, 2.5, 2.75)
POLICIES = ("zero_onset", "clipped_table")
WAVELENGTHS = (811.5311, 751.4652, 750.3869)


def figures(root: Path, data: dict[str, Any]) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(12, 6), layout="constrained", sharey=True)
    for p, policy in enumerate(POLICIES):
        for u, nm in enumerate(WAVELENGTHS):
            ground = 100 * data["ground_incoming_fraction"][p, :, u]
            stepwise = 100 * data["stepwise_incoming_fraction"][p, :, u]
            x = np.arange(3)
            axes[p, u].bar(x, ground, label="Ground excitation")
            axes[p, u].bar(x, stepwise, bottom=ground, label="4s stepwise excitation")
            axes[p, u].set_xticks(x, [f"{te:g}" for te in TEMPERATURES])
            axes[p, u].set(
                title=f"{policy}\n{nm:.4f} nm upper state", xlabel="Te / eV", ylim=(0, 105)
            )
            axes[p, u].grid(axis="y", alpha=0.2)
        axes[p, 0].set_ylabel("Fraction of incoming process flux / %")
    axes[0, 0].legend(fontsize=7, loc="lower left")
    for ext in ("png", "svg"):
        fig.savefig(root / f"feeding.{ext}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained", sharey=True)
    for p, policy in enumerate(POLICIES):
        for u, nm in enumerate(WAVELENGTHS):
            axes[p].plot(
                TEMPERATURES, data["profiled_population_ratio"][p, :, u], "o-", label=f"{nm:.4f} nm"
            )
        axes[p].axhline(1, color="black", ls="--", lw=0.8)
        axes[p].set(title=policy, xlabel="Te / eV")
        axes[p].legend(fontsize=8)
        axes[p].grid(alpha=0.2)
    axes[0].set_ylabel("Saved brightness * upper population / Te2.5 population")
    for ext in ("png", "svg"):
        fig.savefig(root / f"population-shape.{ext}", dpi=170)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [QUERY, LOCAL, RESIDUAL])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    _, rb = checked_parent(RESIDUAL, "residual-attribution.manifest.json")
    _, qb = checked_parent(QUERY, "te2p5.manifest.json")
    sources = merge_sources(
        [
            *rb,
            *qb,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/kinetics/population_flux_budget.py"),
            pin(ROOT / "tests/test_population_flux_budget.py"),
        ]
    )
    parallel_check(sources)
    qrequest = read_json(QUERY / "request.snapshot.json")
    lrequest = read_json(LOCAL / "request.snapshot.json")
    for key in ("atomic_path", "electron_density_m3", "escape_factors", "spectrum_request"):
        if qrequest[key] != lrequest[key]:
            raise ValueError("matching atomic/density/beta/instrument conditions required")
    atomic = load_atomic_snapshot(Path(qrequest["atomic_path"])).snapshot
    targets = []
    for nm in WAVELENGTHS:
        found = [t for t in atomic.transitions if t.wavelength_nm == nm]
        if len(found) != 1:
            raise ValueError("one exact transition per authorized wavelength required")
        targets.append(found[0])
    if len({t.upper_level_id for t in targets}) != 3:
        raise ValueError("three distinct saved upper states required")
    with np.load(QUERY / "spectra.npz", allow_pickle=False) as q:
        qdata = {
            k: q[k]
            for k in (
                "state_ids",
                "transition_ids",
                "onset_policies",
                "matrix_s",
                "population_fraction",
                "line_radiance_W_m2_sr",
            )
        }
    with np.load(LOCAL / "nodes.npz", allow_pickle=False) as local:
        ldata = {k: local[k] for k in (*qdata, "temperature_eV")}
    for key in ("state_ids", "transition_ids", "onset_policies"):
        np.testing.assert_array_equal(qdata[key], ldata[key])
    np.testing.assert_array_equal(qdata["onset_policies"], POLICIES)
    state_ids = tuple(str(s) for s in qdata["state_ids"])
    index = {s: i for i, s in enumerate(state_ids)}
    transition_ids = list(qdata["transition_ids"])
    qrows = [dict(r, temperature_eV="2.5") for r in _rows(QUERY / "processes.csv")]
    all_processes = [*qrows, *_rows(LOCAL / "processes.csv")]
    scores = _rows(LOCAL / "holdout-scores.csv")
    total_argon = qrequest["spectrum_request"]["total_argon_density_m3"]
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
        process_rows: list[dict[str, Any]] = []
        group_rows: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        matrix_checks: list[dict[str, Any]] = []
        matrices, populations = [], []
        topology = None
        for p, policy in enumerate(POLICIES):
            for te in TEMPERATURES:
                if te == 2.5:
                    pop = qdata["population_fraction"][p]
                    matrix = qdata["matrix_s"][p]
                    line_values = qdata["line_radiance_W_m2_sr"][p]
                    scale = 1.0
                else:
                    ti = list(ldata["temperature_eV"]).index(te)
                    pop = ldata["population_fraction"][ti, p]
                    matrix = ldata["matrix_s"][ti, p]
                    line_values = ldata["line_radiance_W_m2_sr"][ti, p]
                    selected = [
                        r
                        for r in scores
                        if (r["onset_policy"], float(r["temperature_eV"]), r["domain"], r["mode"])
                        == (policy, te, "line_radiance", "profiled")
                    ]
                    if len(selected) != 1:
                        raise ValueError("one saved line-domain brightness scale required")
                    scale = float(selected[0]["brightness_scale"])
                ps = tuple(
                    RateProcess(
                        r["process_id"],
                        r["from_state"],
                        r["to_state"] or None,
                        float(r["rate_s"]),
                        r["process_group"],
                        r["process_type"],
                    )
                    for r in all_processes
                    if (r["onset_policy"], float(r["temperature_eV"])) == (policy, te)
                )
                current = tuple(
                    (r.process_id, r.from_state, r.to_state, r.process_group, r.process_type)
                    for r in ps
                )
                if len(ps) != 139 or (topology is not None and current != topology):
                    raise ValueError("same ordered 139-process topology required across cases")
                topology = current
                rebuilt = assemble_rate_matrix(state_ids, ps)
                np.testing.assert_array_equal(rebuilt.matrix_s, matrix)
                check = population_diagnostics(rebuilt, pop)
                matrix_checks.append(dict(onset_policy=policy, temperature_eV=te, **check))
                matrices.append(matrix)
                populations.append(pop)
                for target in targets:
                    u = target.upper_level_id
                    budget = population_flux_budget(state_ids, pop, ps, u)
                    common = dict(
                        onset_policy=policy,
                        temperature_eV=te,
                        wavelength_nm=target.wavelength_nm,
                        upper_level_id=u,
                        transition_id=target.transition_id,
                    )
                    process_rows.extend(
                        dict(
                            common, **asdict(r), volume_flux_m3_s=r.normalized_flux_s * total_argon
                        )
                        for r in budget.contributions
                    )
                    grouped: dict[tuple[str, str], float] = {}
                    for row in budget.contributions:
                        group_key = (row.direction, row.process_group)
                        grouped[group_key] = grouped.get(group_key, 0.0) + row.normalized_flux_s
                    for (direction, group), flux in grouped.items():
                        total = budget.incoming_s if direction == "in" else budget.outgoing_s
                        group_rows.append(
                            dict(
                                common,
                                direction=direction,
                                process_group=group,
                                normalized_flux_s=flux,
                                direction_share=flux / total if total else 0.0,
                            )
                        )
                    qpop = float(qdata["population_fraction"][p, index[u]])
                    branch = transition_ids.index(target.transition_id)
                    line_ratio = (
                        scale
                        * float(line_values[branch])
                        / float(qdata["line_radiance_W_m2_sr"][p, branch])
                    )
                    population_ratio = scale * float(pop[index[u]]) / qpop
                    np.testing.assert_allclose(line_ratio, population_ratio, rtol=1e-12, atol=0)
                    summaries.append(
                        dict(
                            common,
                            population_fraction=float(pop[index[u]]),
                            incoming_s=budget.incoming_s,
                            outgoing_s=budget.outgoing_s,
                            net_s=budget.net_s,
                            relative_imbalance=budget.relative_imbalance,
                            outgoing_rate_sum_s=budget.outgoing_rate_sum_s,
                            population_from_budget=budget.incoming_s / budget.outgoing_rate_sum_s,
                            ground_incoming_fraction=grouped.get(("in", "electron_ground_to_4p"), 0)
                            / budget.incoming_s,
                            stepwise_incoming_fraction=grouped.get(
                                ("in", "electron_stepwise_4s_to_4p"), 0
                            )
                            / budget.incoming_s,
                            radiative_outgoing_fraction=grouped.get(
                                ("out", "radiative_4p_to_4s"), 0
                            )
                            / budget.outgoing_s,
                            saved_brightness_scale=scale,
                            profiled_population_ratio=population_ratio,
                            profiled_line_ratio=line_ratio,
                        )
                    )
        metadata = [
            dict(
                transition_id=t.transition_id,
                wavelength_nm=t.wavelength_nm,
                upper_level_id=t.upper_level_id,
                lower_level_id=t.lower_level_id,
                upper_level=next(
                    x for x in atomic.levels if x.level_id == t.upper_level_id
                ).model_dump(mode="json"),
            )
            for t in targets
        ]
        atomic_json(
            root / "targets.json",
            dict(
                targets=metadata,
                total_argon_density_m3=total_argon,
                flux_unit="s^-1 per total Ar; multiply by total Ar density for m^-3 s^-1",
                brightness_applied_to_fluxes=False,
            ),
        )
        for name, rows in (
            ("process-fluxes.csv", process_rows),
            ("group-fluxes.csv", group_rows),
            ("summary.csv", summaries),
            ("matrix-checks.csv", matrix_checks),
        ):
            _csv(root / name, rows)
        data: dict[str, Any] = dict(
            temperature_eV=np.array(TEMPERATURES),
            onset_policies=np.array(POLICIES),
            wavelength_nm=np.array(WAVELENGTHS),
            upper_state_ids=np.array([t.upper_level_id for t in targets]),
            state_ids=np.array(state_ids),
            matrix_s=np.stack(matrices).reshape(2, 3, 15, 15),
            population_fraction=np.stack(populations).reshape(2, 3, 15),
        )
        for key in (
            "ground_incoming_fraction",
            "stepwise_incoming_fraction",
            "radiative_outgoing_fraction",
            "incoming_s",
            "outgoing_s",
            "net_s",
            "profiled_population_ratio",
        ):
            data[key] = np.array([r[key] for r in summaries]).reshape(2, 3, 3)
        np.savez_compressed(root / "budgets.npz", **data)
        figures(root, data)
        for lang in ("zh", "en"):
            text = (
                "# 三上能级通量账本\n\n流量=k*f供体，未乘亮度系数；"
                "保存的亮度仅用于谱线比例对照。\n\n"
                if lang == "zh"
                else "# Three upper-state budgets\n\n"
                "Flux=rate*donor population, without brightness scaling. "
                "Saved brightness is used only for line-shape ratios.\n\n"
            )
            text += "![Feeding](feeding.png)\n\n![Shape ratios](population-shape.png)\n\n"
            text += (
                "|policy|Te/eV|line/nm|ground in|stepwise in|radiative out|profiled ratio|\n"
                "|---|---:|---:|---:|---:|---:|---:|\n"
            )
            for summary_row in summaries:
                text += (
                    f"|{summary_row['onset_policy']}|{summary_row['temperature_eV']:g}|"
                    f"{summary_row['wavelength_nm']:.4f}|{summary_row['ground_incoming_fraction']:.9g}|"
                    f"{summary_row['stepwise_incoming_fraction']:.9g}|"
                    f"{summary_row['radiative_outgoing_fraction']:.9g}|"
                    f"{summary_row['profiled_population_ratio']:.9g}|\n"
                )
            text += (
                "\n这是既定15态网络的稳态账本，不是因果扰动或完整物理闭合。无直接4s混合通道进入4p上能级，不能据此排除间接影响；原缺失逐级对不补零解释为真实不存在。\n"
                if lang == "zh"
                else "\nAccounts describe the fixed 15-state network, "
                "not perturbational causality or complete closure. "
                "No direct 4s mixing enters these 4p states; indirect effects remain possible. "
                "Missing stepwise pairs are not physical zero-rate evidence.\n"
            )
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(sources)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            budget_count=len(summaries),
            process_rows=len(process_rows),
            group_rows=len(group_rows),
            matrix_cases=len(matrix_checks),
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
                for k in ("status", "duration_s", "budget_count", "process_rows", "group_rows")
            }
        ).decode()
    )
