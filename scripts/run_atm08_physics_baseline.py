# ruff: noqa: E501
"""ATM-08: physical baseline reconstruction, atomic kinetics audit and quasineutral scan.

Research-only orchestration of the existing aligned 23-state solver; no production
formula, default, rate or gate is changed.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter
from typing import Any

import numpy as np

from arspectwin.simulate.ar_coupled_theory import (
    ALIGNED_MIXING_PAIRS,
    ALIGNED_NEUTRAL_TRANSITIONS,
    ALIGNED_STEPWISE_PAIRS,
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    solve_atm01_steady,
)
from scripts.atm08_13_common import (
    REFERENCE_TOTAL_AR,
    ROOT,
    new_run_dir,
    write_csv,
    write_json,
)

K_B = 1.380649e-23
MODEL_TE_MIN = 1.0
MODEL_TE_MAX = 4.5
MODEL_NE_MIN = 1.0e15
MODEL_NE_MAX = 1.0e22
TE_GRID = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.75, 4.5)
PRESSURE_GRID_PA = (1.0, 10.0, 50.0, 100.0, 300.0, 1000.0)
TG_GRID_K = (300.0, 600.0, 1000.0)
PASCHEN_4S = {"ArI:4s1": "1s5", "ArI:4s2": "1s4", "ArI:4s3": "1s3", "ArI:4s4": "1s2"}
PASCHEN_4P = {f"ArI:4p{index}": f"2p{11 - index}" for index in range(1, 11)}


def gas_total_argon_density(pressure_pa: float, gas_temperature_k: float) -> float:
    if pressure_pa <= 0.0 or gas_temperature_k <= 0.0:
        raise ValueError("pressure and gas temperature must be positive")
    return float(pressure_pa / (K_B * gas_temperature_k))


def pressure_from_inventory(total_argon_m3: float, gas_temperature_k: float) -> float:
    if total_argon_m3 <= 0.0 or gas_temperature_k <= 0.0:
        raise ValueError("inventory and gas temperature must be positive")
    return float(total_argon_m3 * K_B * gas_temperature_k)


def find_quasineutral_root(
    dataset: Any,
    te_eV: float,
    total_argon_m3: float,
    *,
    ne_low: float = MODEL_NE_MIN,
    ne_high: float | None = None,
    tolerance: float = 1.0e-6,
    max_iterations: int = 45,
) -> dict[str, Any]:
    """Bracket and bisect q_ArII(ne) - ne using only the existing steady solver."""

    if ne_high is None:
        ne_high = min(MODEL_NE_MAX, total_argon_m3 * 0.999)
    ne_low = max(ne_low, total_argon_m3 * 1.0e-12)
    if ne_low >= ne_high:
        return {"status": "no_bracket", "reason": "empty_ne_search_interval"}

    def residual(ne: float) -> tuple[float, Any]:
        steady = solve_atm01_steady(
            dataset, electron_temperature_eV=float(te_eV),
            electron_density_m3=float(ne), total_argon_m3=float(total_argon_m3),
        )
        q = float(steady.quasineutral_electron_density_m3)
        return q - float(ne), steady

    # Coarse log grid to locate a sign change (non-monotonic TBR regimes possible).
    probe = np.geomspace(ne_low, ne_high, 25)
    values = []
    for ne in probe:
        val, _ = residual(float(ne))
        values.append(val)
    bracket = None
    for i in range(len(probe) - 1):
        if values[i] == 0.0:
            bracket = (float(probe[i]), float(probe[i]))
            break
        if values[i] * values[i + 1] < 0.0:
            bracket = (float(probe[i]), float(probe[i + 1]))
            break
    if bracket is None:
        if values[0] < 0.0:
            reason = "root_below_ne_search_min"
        elif values[-1] > 0.0:
            reason = "root_above_ne_search_max"
        else:
            reason = "no_quasineutral_root_in_interval"
        return {
            "status": "no_bracket",
            "reason": reason,
            "residual_min": float(min(values)),
            "residual_max": float(max(values)),

        }
    low, high = bracket
    if low == high:
        ne_root = low
    else:
        f_low, _ = residual(low)
        for _ in range(max_iterations):
            mid = math.sqrt(low * high)
            f_mid, _ = residual(mid)
            if abs(f_mid) <= tolerance * mid or (high - low) / mid < tolerance:
                low = high = mid
                break
            if f_low * f_mid <= 0.0:
                high = mid
            else:
                low = mid
                f_low = f_mid
        ne_root = math.sqrt(low * high)
    f_root, steady = residual(ne_root)
    relative_mismatch = abs(float(steady.quasineutral_electron_density_m3) - ne_root) / ne_root
    interval_ok = MODEL_NE_MIN <= ne_root <= MODEL_NE_MAX
    return {
        "status": "bracketed" if interval_ok else "outside_model_ne_domain",
        "ne_root_m3": float(ne_root),
        "relative_mismatch": float(relative_mismatch),
        "quasineutral_electron_density_m3": float(steady.quasineutral_electron_density_m3),
        "ar_ii_fraction": float(steady.ar_ii_fraction),
        "ionization_fraction": float(steady.ar_ii_fraction),
        "steady": steady,
        "bracket_low": float(bracket[0]),
        "bracket_high": float(bracket[1]),
    }


def _state_judgement(
    te_eV: float, pressure_pa: float, gas_temperature_k: float, total_argon_m3: float,
    root: dict[str, Any],
) -> tuple[str, list[str]]:
    reasons = []
    if not (MODEL_TE_MIN <= te_eV <= MODEL_TE_MAX):
        reasons.append("electron_temperature_outside_model_domain")
    if total_argon_m3 <= 0.0:
        reasons.append("nonpositive_total_argon_inventory")
    if root["status"] != "bracketed":
        reasons.append(str(root.get("reason", root["status"])))
        return "no_quasineutral_candidate", reasons
    ne = float(root["ne_root_m3"])
    if ne > total_argon_m3:
        reasons.append("root_electron_density_above_argon_inventory")
    if not (MODEL_NE_MIN <= ne <= MODEL_NE_MAX):
        reasons.append("root_electron_density_outside_model_domain")
    if float(root["relative_mismatch"]) > 1.0e-4:
        reasons.append("quasineutral_mismatch_above_1e-4")
    if reasons:
        return "quasineutral_candidate_with_other_constraint_failures", reasons
    return "quasineutral_candidate", reasons


def atomic_provenance_audit() -> dict[str, Any]:
    dataset = build_atm01_dataset(ATM01Assumptions())
    levels = dataset.snapshot.levels
    transitions = dataset.snapshot.transitions
    processes = dataset.processes
    level_by_id = {level.level_id: level for level in levels}
    h_levels = Counter(level.species for level in levels)
    h_transitions = Counter(
        level_by_id[transition.upper_level_id].species for transition in transitions
    )
    h_process_kinds = Counter(str(process.kind) for process in processes)
    h_process_groups = Counter(process.process_id.split(":")[0] for process in processes)
    paschen_rows = []
    for level in levels:
        if level.species != "ArI" or level.level_id == "ArI:g":
            continue
        paschen = PASCHEN_4S.get(level.level_id) or PASCHEN_4P.get(level.level_id)
        paschen_rows.append({
            "level_id": level.level_id,
            "paschen_notation": paschen,
            "configuration": level.configuration,
            "energy_eV": level.energy_eV,
            "degeneracy": level.degeneracy,
            "source_id": level.source_id,
        })
    sources = [source.model_dump(mode="json") for source in dataset.snapshot.sources]
    assumption_payload = ATM01Assumptions().payload()
    return {
        "model_version": "atm01-aligned-assumptions/2.0.0",
        "dataset_origin": dataset.origin,
        "dataset_identity_sha256": atm01_model_identity(dataset),
        "snapshot_id": dataset.snapshot.snapshot_id,
        "level_counts_by_species": dict(h_levels),
        "transition_counts_by_upper_species": dict(h_transitions),
        "process_counts_by_kind": dict(h_process_kinds),
        "process_counts_by_group": dict(h_process_groups),
        "nist_aligned_ar_i_levels": 15,
        "nist_aligned_ar_i_4p4s_transitions": len(ALIGNED_NEUTRAL_TRANSITIONS),
        "aligned_stepwise_pairs": len(ALIGNED_STEPWISE_PAIRS),
        "aligned_mixing_pairs": len(ALIGNED_MIXING_PAIRS),
        "paschen_mapping": paschen_rows,
        "source_records": sources,
        "assumption_parameters": assumption_payload,
        "provenance_classes": {
            "public_reference_parameters": [
                "Ar I 15 level energies and 29 4p->4s vacuum transitions/Einstein A "
                "(NIST ASD 5.12 aligned snapshot)",
                "Ar I 4s/4p electron collision topology (14 ground + 34 stepwise + 6 mixing pairs)",
            ],
            "artificial_theoretical_hypotheses": [
                "all 152 kinetic rates use parameterized k0/formula assumptions",
                "Ar II 8-state energies, wavelengths, Einstein A and collisional rates are "
                "synthetic",
                "2 effective resonance escape branches use assumed beta_1s4=0.01, beta_1s2=0.1",
                "10 ionization branch weights g1/g2=0.65/0.35 and 10 Saha-inverse TBR channels",
            ],
            "numerical_or_model_fixtures": [
                "1e18 m^-3 total argon reference inventory",
                "0.05 m line-of-sight",
                "synthetic 128-pixel instrument and E3 observations",
            ],
            "missing_or_unadmitted_data": [
                "Ar II fine-structure electron-impact excitation/ionization cross sections",
                "Ar II->Ar I radiative/dielectronic/three-body recombination",
                "Ar I 4s/4p state-resolved ionization and low-charge recombination",
                "4s/4p->ground electron quenching and 4p state mixing",
                "Ar II->Ar III boundary channels",
            ],
        },
        "electron_density_relationship": (
            "n_e is an external electron-bath input to fixed-density steady solver; "
            "quasineutral electron density q_e = sum(q_i n_i) is diagnostic only; "
            "self-consistent candidates require q_e(n_e)=n_e with n_e<=n_Ar."
        ),
        "argon_inventory_relationship": (
            "Ideal-gas inventory N_Ar = p/(k_B T_g); electron density is not fixed to "
            "N_Ar automatically and must satisfy charge/ionization constraints separately."
        ),
        "pressure_gas_temperature_relation": (
            "p = N_Ar k_B T_g; gas temperature controls neutral inventory only and is "
            "not equated to electron or excitation temperature."
        ),
    }


def _scan_specs() -> list[dict[str, Any]]:
    specs = []
    for te in TE_GRID:
        for pressure in PRESSURE_GRID_PA:
            for tg in TG_GRID_K:
                specs.append({"te": te, "pressure_pa": pressure, "tg_k": tg})
    return specs


def _adaptive_specs(initial_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    feasible = [row for row in initial_rows if row["judgement"] == "quasineutral_candidate"]
    if not feasible:
        return []
    feasible_te = sorted({row["electron_temperature_eV"] for row in feasible})
    feasible_p = sorted({row["pressure_pa"] for row in feasible})
    feasible_tg = sorted({row["gas_temperature_k"] for row in feasible})
    extra = []
    te_candidates = [
        round(0.5 * (a + b), 4) for a, b in zip(feasible_te[:-1], feasible_te[1:], strict=True)
    ]
    p_candidates = [
        round(math.sqrt(a * b), 4)
        for a, b in zip(feasible_p[:-1], feasible_p[1:], strict=True)
    ]
    for te in te_candidates[:4]:
        for pressure in p_candidates[:3]:
            for tg in feasible_tg[:3]:
                extra.append({"te": te, "pressure_pa": pressure, "tg_k": tg})
    return extra[:36]


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    run_id, output_dir = new_run_dir("atm08", run_id)
    started = time.perf_counter()
    dataset = build_atm01_dataset(ATM01Assumptions())
    audit = atomic_provenance_audit()
    initial_specs = _scan_specs()

    def evaluate_spec(spec: dict[str, Any], stage: str) -> dict[str, Any]:
        te = float(spec["te"])
        pressure = float(spec["pressure_pa"])
        tg = float(spec["tg_k"])
        total_ar = gas_total_argon_density(pressure, tg)
        root = find_quasineutral_root(dataset, te, total_ar)
        judgement, reasons = _state_judgement(te, pressure, tg, total_ar, root)
        row: dict[str, Any] = {
            "stage": stage,
            "electron_temperature_eV": te,
            "pressure_pa": pressure,
            "gas_temperature_k": tg,
            "total_argon_m3": total_ar,
            "model_data_applicable": False,
            "root_status": root["status"],
            "electron_density_m3": root.get("ne_root_m3"),
            "quasineutral_mismatch": root.get("relative_mismatch"),
            "ar_ii_fraction": root.get("ar_ii_fraction"),
            "ionization_fraction": root.get("ionization_fraction"),
            "judgement": judgement,
            "failure_reasons": reasons,
        }
        effective_ne = root.get("ne_root_m3", total_ar)
        row["model_data_applicable"] = bool(
            MODEL_TE_MIN <= te <= MODEL_TE_MAX
            and MODEL_NE_MIN <= float(effective_ne) <= MODEL_NE_MAX
        )
        if root["status"] == "bracketed" and "steady" in root:
            steady = root["steady"]
            row["model_quasineutral_electron_density_m3"] = float(
                steady.quasineutral_electron_density_m3
            )
            row["mean_charge"] = float(steady.mean_charge)
            row["steady_relative_residual"] = float(steady.residual_relative)
            row["conservation_relative_error"] = float(steady.conservation_relative_error)
            populations = dict(zip(steady.state_ids, steady.population_m3, strict=True))
            row["ar_i_fraction"] = float(steady.ar_i_fraction)
            row["ar_ii_total_m3"] = float(
                sum(value for state, value in populations.items() if state.startswith("ArII:"))
            )
        return row

    initial_rows = [evaluate_spec(spec, "initial_grid") for spec in initial_specs]
    adaptive_specs = _adaptive_specs(initial_rows)
    adaptive_rows = [evaluate_spec(spec, "adaptive_refinement") for spec in adaptive_specs]
    all_rows = initial_rows + adaptive_rows
    write_csv(output_dir / "quasineutral_scan.csv", all_rows)

    population_rows = []
    line_rows = []
    for index, row in enumerate(all_rows):
        if row["root_status"] != "bracketed" or "model_quasineutral_electron_density_m3" not in row:
            continue
        steady = solve_atm01_steady(
            dataset, electron_temperature_eV=float(row["electron_temperature_eV"]),
            electron_density_m3=float(row["electron_density_m3"]),
            total_argon_m3=float(row["total_argon_m3"]),
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        state_prefix = f"state_{index:03d}"
        for state_id, value in zip(steady.state_ids, steady.population_m3, strict=True):
            population_rows.append({
                "case_index": state_prefix,
                "state_id": state_id,
                "population_m3": float(value),
                "fraction_of_total_argon": float(value) / float(row["total_argon_m3"]),
            })
        for line in table:
            line_rows.append({
                "case_index": state_prefix,
                "transition_id": line["transition_id"],
                "species": line["species"],
                "wavelength_nm": float(line["wavelength_nm"]),
                "integrated_line_radiance_W_m2_sr": float(
                    line["integrated_line_radiance_W_m2_sr"]
                ),
                "upper_level_id": line["upper_level_id"],
                "lower_level_id": line["lower_level_id"],
            })
    if population_rows:
        write_csv(output_dir / "populations_all_cases.csv", population_rows)
    if line_rows:
        write_csv(output_dir / "line_radiances_all_cases.csv", line_rows)

    # Representative states for downstream paper figures.
    feasible_rows = [row for row in all_rows if row["judgement"] == "quasineutral_candidate"]
    representative = []
    if feasible_rows:
        feasible_rows_sorted = sorted(
            feasible_rows,
            key=lambda row: (row["electron_temperature_eV"], row["pressure_pa"]),
        )
        picks = sorted({
            0, len(feasible_rows_sorted) // 3, 2 * len(feasible_rows_sorted) // 3,
            len(feasible_rows_sorted) - 1,
        })
        for pick in picks:
            row = feasible_rows_sorted[pick]
            representative.append(row)
    if representative:
        write_csv(output_dir / "representative_cases.csv", representative)

    summary = {
        "milestone": "ATM-08",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "model_identity_sha256": atm01_model_identity(dataset),
        "evidence_level": "E3",
        "production_modified": False,
        "elapsed_s": time.perf_counter() - started,
        "external_electron_bath_domain": {
            "temperature_eV": [MODEL_TE_MIN, MODEL_TE_MAX],
            "electron_density_m3": [MODEL_NE_MIN, MODEL_NE_MAX],
            "fixed_total_argon_m3_reference": REFERENCE_TOTAL_AR,
        },
        "model_data_applicability_domain": {
            "temperature_eV": [MODEL_TE_MIN, MODEL_TE_MAX],
            "density_m3": [MODEL_NE_MIN, MODEL_NE_MAX],
            "electron_distribution": "maxwellian (solver convention)",
            "species": ["ArI", "ArII"],
        },
        "quasineutral_candidate_domain": {
            "count": len(feasible_rows),
            "temperature_eV_range": (
                [min(row["electron_temperature_eV"] for row in feasible_rows),
                 max(row["electron_temperature_eV"] for row in feasible_rows)]
                if feasible_rows else None
            ),
            "pressure_pa_range": (
                [min(row["pressure_pa"] for row in feasible_rows),
                 max(row["pressure_pa"] for row in feasible_rows)]
                if feasible_rows else None
            ),
            "gas_temperature_k_range": (
                [min(row["gas_temperature_k"] for row in feasible_rows),
                 max(row["gas_temperature_k"] for row in feasible_rows)]
                if feasible_rows else None
            ),
            "electron_density_m3_range": (
                [min(row["electron_density_m3"] for row in feasible_rows),
                 max(row["electron_density_m3"] for row in feasible_rows)]
                if feasible_rows else None
            ),
            "total_argon_m3_range": (
                [min(row["total_argon_m3"] for row in feasible_rows),
                 max(row["total_argon_m3"] for row in feasible_rows)]
                if feasible_rows else None
            ),
        },
        "judgement_counts": dict(Counter(row["judgement"] for row in all_rows)),
        "failure_reason_counts": dict(Counter(
            reason for row in all_rows for reason in row["failure_reasons"]
        )),
        "scan_counts": {
            "total_cases": len(all_rows),
            "initial_cases": len(initial_rows),
            "adaptive_cases": len(adaptive_rows),
            "initial_grid_te": list(TE_GRID),
            "initial_grid_pressure_pa": list(PRESSURE_GRID_PA),
            "initial_grid_gas_temperature_k": list(TG_GRID_K),
        },
        "representative_case_count": len(representative),
        "population_row_count": len(population_rows),
        "line_radiance_row_count": len(line_rows),
        "physics_assumptions": audit["provenance_classes"],
        "atomic_audit_file": "atomic_provenance_audit.json",
        "note": (
            "Self-consistent candidates found by root solving with the existing external-bath "
            "solver; gas pressure/gas temperature define neutral inventory only; production "
            "solver and gates remain unchanged."
        ),
    }
    write_json(output_dir / "atomic_provenance_audit.json", audit)
    figure_manifest = _build_figures(output_dir, all_rows, population_rows, line_rows)
    summary["figures"] = figure_manifest
    write_json(output_dir / "summary.json", summary)
    return summary


def _build_figures(
    output_dir: Any,
    all_rows: list[dict[str, Any]],
    population_rows: list[dict[str, Any]],
    line_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    import matplotlib.pyplot as plt

    from scripts.atm08_13_common import configure_figure_style, save_figure

    configure_figure_style()
    figures: list[dict[str, Any]] = []
    tg = 600.0
    subset = [
        row for row in all_rows
        if abs(row["gas_temperature_k"] - tg) < 1e-9
        and row["stage"] == "initial_grid"
    ]
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.95, bottom=0.38)
    for pressure in PRESSURE_GRID_PA:
        rows = [row for row in subset if abs(row["pressure_pa"] - pressure) < 1e-9]
        rows.sort(key=lambda row: row["electron_temperature_eV"])
        ok = [row for row in rows if row["judgement"] == "quasineutral_candidate"]
        fail = [row for row in rows if row["judgement"] != "quasineutral_candidate"]
        if ok:
            ax.plot(
                [row["electron_temperature_eV"] for row in ok],
                [row["electron_density_m3"] for row in ok],
                marker="o", markersize=3.0, label=f"{pressure:g} Pa",
            )
        if fail:
            ax.scatter(
                [row["electron_temperature_eV"] for row in fail],
                [MODEL_NE_MAX for _ in fail],
                marker="x", s=16, color="#A75425",
            )
    ax.set_yscale("log")
    ax.set_xlabel(r"$T_{\mathrm{e}}$ (eV)")
    ax.set_ylabel(r"self-consistent $n_{\mathrm{e}}$ (m$^{-3}$)")
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.24))
    figures.append(save_figure(
        fig, output_dir, "fig08_quasineutral_domain",
        "Figure 8.1. Self-consistent quasineutral electron density versus electron temperature for the ideal-gas Ar inventory scan at gas temperature 600 K; cross markers at the upper model bound denote states without a bracketed root.",
    ))
    bracketed = [row for row in all_rows if row["root_status"] == "bracketed"]
    scan_by_index = {f"state_{index:03d}": row for index, row in enumerate(bracketed)}
    population_by_case: dict[str, dict[str, float]] = {}
    for row in population_rows:
        population_by_case.setdefault(row["case_index"], {})[row["state_id"]] = float(
            row["population_m3"]
        )
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.95, bottom=0.38)
    for pressure in PRESSURE_GRID_PA:
        cases = [
            (key, row) for key, row in scan_by_index.items()
            if abs(row["pressure_pa"] - pressure) < 1e-9
            and abs(row["gas_temperature_k"] - 600.0) < 1e-9
            and row["judgement"] == "quasineutral_candidate"
        ]
        cases.sort(key=lambda item: item[1]["electron_temperature_eV"])
        if not cases:
            continue
        te_values = [item[1]["electron_temperature_eV"] for item in cases]
        frac = [
            max(
                population_by_case.get(item[0], {}).get("ArI:4p2", 0.0)
                / item[1]["total_argon_m3"],
                1e-20,
            )
            for item in cases
        ]
        ax.plot(te_values, frac, marker="o", markersize=3.0, label=f"{pressure:g} Pa")
    ax.set_yscale("log")
    ax.set_xlabel(r"$T_{\mathrm{e}}$ (eV)")
    ax.set_ylabel(r"Ar I $4p_2$ fraction of total Ar")
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.24))
    figures.append(save_figure(
        fig, output_dir, "fig08_population_fraction",
        "Figure 8.2. Ar I 4p2 state fraction of total argon versus electron temperature from self-consistent quasineutral states at 600 K gas temperature.",
    ))
    line_by_case: dict[str, list[dict[str, Any]]] = {}
    for row in line_rows:
        line_by_case.setdefault(row["case_index"], []).append(row)
    ordered = sorted(
        [key for key in line_by_case if key in scan_by_index],
        key=lambda key: scan_by_index[key]["electron_temperature_eV"],
    )
    chosen = [ordered[0], ordered[len(ordered) // 2], ordered[-1]] if ordered else []
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.95, bottom=0.38)
    for key in chosen:
        rows = sorted(line_by_case[key], key=lambda row: row["wavelength_nm"])
        ax.semilogy(
            [row["wavelength_nm"] for row in rows],
            [max(row["integrated_line_radiance_W_m2_sr"], 1e-30) for row in rows],
            marker=".", markersize=2.5, linewidth=0.0,
            label=(
                f"Te={scan_by_index[key]['electron_temperature_eV']:g} eV, "
                f"{scan_by_index[key]['pressure_pa']:g} Pa"
            ),
        )
    ax.set_xlabel(r"vacuum wavelength (nm)")
    ax.set_ylabel(r"line radiance (W m$^{-2}$ sr$^{-1}$)")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.24), ncol=2)
    figures.append(save_figure(
        fig, output_dir, "fig08_representative_spectra",
        "Figure 8.3. Optically thin theoretical Ar I/Ar II line radiances for representative self-consistent quasineutral states across the scanned domain.",
    ))
    return figures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(json.dumps({
        "milestone": summary["milestone"],
        "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "judgement_counts": summary["judgement_counts"],
        "quasineutral_candidate_count": summary["quasineutral_candidate_domain"]["count"],
        "scan_counts": summary["scan_counts"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
