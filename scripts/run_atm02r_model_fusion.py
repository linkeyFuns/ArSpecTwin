"""Run ATM-02R model fusion and numerical credibility calculations.

Combines the aligned 23-state Ar I/Ar II theoretical model, the public 15-state
Ar I EEDF comparison, ionization/TBR strict-vs-independent pairing checks,
Ar III flux-closure audit, neutral-degeneration convergence and low-population
and afterglow numerical credibility evidence. All results remain E2/E3
theoretical/simulation-assumption outputs (unreviewed; no E4-E6 claim).
"""

from __future__ import annotations

import csv
import dataclasses
import json
import math
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

from arspectwin.kinetics.coupled_cr import build_coupled_cr_system, solve_coupled_cr_steady
from arspectwin.kinetics.transient_cr import TransientPlasmaDrive
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01_ASSUMPTION_NOTE,
    ATM01_EVIDENCE_LABEL,
    ATM01Assumptions,
    atm01_line_table,
    build_aligned_atm01_dataset,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    build_atm01_source_grid,
    build_neutral_15state_subset,
    compute_atm01_spectra,
    solve_atm01_steady,
    solve_atm01_truncation_loss,
)
from arspectwin.simulate.ar_eedf_theory import (
    ATM02_EVIDENCE_LABEL,
    build_atm02_distributions,
    build_eedf_phase_provider,
    build_eedf_rate_components,
    druyvesteyn_same_mean,
    maxwellian_at_mean,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.ar_numerical_audit import (
    SteadyAuditThresholds,
    TransientAuditThresholds,
    audit_steady_convergence,
    audit_transient_convergence,
)
from arspectwin.simulate.coupled_cr_experiment import evaluate_coupled_cr_experiment
from arspectwin.simulate.m2_forward import M2SourceInput, calculate_m2_source
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]
BASE_OUTPUT_ROOT = ROOT / "reports" / "atm02r-ar-model-fusion-20261222"
OUTPUT_ROOT = BASE_OUTPUT_ROOT
ATLAS_DIR = BASE_OUTPUT_ROOT / "atlas"
BASELINE_TE_EV = 2.0
BASELINE_NE_M3 = 1.0e17
TOTAL_AR_M3 = 1.0e18
KEY_LINES = (
    "ArI:4p2->4s1",
    "ArI:4p1->4s1",
    "ArI:4p5->4s1",
    "ArI:4p10->4s4",
    "ArI:4p3->4s1",
    "ArII:4p1->4s1",
    "ArII:4p2->4s2",
    "ArII:4p3->4s3",
)
LEGACY_BASELINE = {
    "ar_i_fraction": 0.8771846147618164,
    "ar_ii_fraction": 0.1228153852381832,
    "process_count": 64,
    "transition_count": 27,
    "line_ArI_4p2_to_4s1": 4.2332874245161922e-4,
    "line_ArI_4p1_to_4s1": 5.1213792214841456e-4,
    "line_ArI_4p5_to_4s1": 4.2884978433873543e-4,
    "line_ArI_4p10_to_4s4": 1.7377878437551994e-8,
    "line_ArII_4p1_to_4s1": 6.0753265115451797e-11,
    "line_ArII_4p2_to_4s2": 1.2539184327494206e-11,
    "line_ArII_4p3_to_4s3": 1.2473802071368378e-11,
}


def _fmt(value: Any) -> Any:
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError("non-finite value in output")
        return format(numeric, ".17g")
    return "" if value is None else value


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("cannot write empty table")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(list(rows[0].keys()))
        for row in rows:
            writer.writerow([_fmt(row.get(name)) for name in rows[0]])


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def git_info() -> dict[str, str]:
    def run(args: list[str]) -> str:
        try:
            return subprocess.check_output(
                args, cwd=ROOT, text=True, stderr=subprocess.DEVNULL,
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    return {
        "branch": run(["git", "branch", "--show-current"]),
        "commit": run(["git", "rev-parse", "HEAD"]),
        "status_short": run(["git", "status", "--short"]),
    }


def save_figure(fig: Figure, name: str) -> None:
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    for extension in ("png", "pdf", "svg"):
        fig.savefig(ATLAS_DIR / f"{name}.{extension}", dpi=160, bbox_inches="tight")
    plt.close(fig)


def line_lookup(rows: list[dict[str, Any]]) -> dict[str, float]:
    return {
        str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
        for row in rows
    }


def _population_rows(
    dataset: Any, state_ids: tuple[str, ...], populations: np.ndarray,
) -> list[dict[str, Any]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    species = {item.species_id: item.charge for item in dataset.species}
    total = float(np.sum(populations))
    rows: list[dict[str, Any]] = []
    for index, state_id in enumerate(state_ids):
        level = levels[state_id]
        rows.append({
            "state_id": state_id,
            "species": "ArI" if species[level.species] == 0 else "ArII",
            "charge": int(species[level.species]),
            "energy_eV": float(level.energy_eV),
            "degeneracy": int(level.degeneracy),
            "population_m3": float(populations[index]),
            "fraction_of_total": float(populations[index]) / total,
        })
    return rows


def run_baseline_and_before_after(
    aligned_dataset: Any,
) -> tuple[Any, dict[str, float], list[dict[str, Any]]]:
    steady = solve_atm01_steady(
        aligned_dataset,
        electron_temperature_eV=BASELINE_TE_EV,
        electron_density_m3=BASELINE_NE_M3,
        total_argon_m3=TOTAL_AR_M3,
    )
    write_csv(
        OUTPUT_ROOT / "fusion_baseline_populations.csv",
        _population_rows(aligned_dataset, steady.state_ids, steady.population_m3),
    )
    line_rows = atm01_line_table(
        aligned_dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
    )
    write_csv(OUTPUT_ROOT / "fusion_baseline_line_radiances.csv", line_rows)
    lookup = line_lookup(line_rows)
    current = {
        "ar_i_fraction": steady.ar_i_fraction,
        "ar_ii_fraction": steady.ar_ii_fraction,
        "process_count": float(len(aligned_dataset.processes)),
        "transition_count": float(len(aligned_dataset.snapshot.transitions)),
        "line_ArI_4p2_to_4s1": lookup["ArI:4p2->4s1"],
        "line_ArI_4p1_to_4s1": lookup["ArI:4p1->4s1"],
        "line_ArI_4p5_to_4s1": lookup["ArI:4p5->4s1"],
        "line_ArI_4p10_to_4s4": lookup["ArI:4p10->4s4"],
        "line_ArII_4p1_to_4s1": lookup["ArII:4p1->4s1"],
        "line_ArII_4p2_to_4s2": lookup["ArII:4p2->4s2"],
        "line_ArII_4p3_to_4s3": lookup["ArII:4p3->4s3"],
    }
    comparison_rows: list[dict[str, Any]] = []
    for key, legacy_value in LEGACY_BASELINE.items():
        current_value = current[key]
        comparison_rows.append({
            "metric": key,
            "legacy_value": float(legacy_value),
            "corrected_value": float(current_value),
            "relative_change": (
                (float(current_value) - float(legacy_value)) / max(abs(float(legacy_value)), 1e-300)
            ),
        })
    write_csv(OUTPUT_ROOT / "fusion_before_after_baseline.csv", comparison_rows)
    wavelength = np.linspace(300.0e-9, 1000.0e-9, 7001)
    spectra = compute_atm01_spectra(
        aligned_dataset, steady.state_ids, steady.population_m3, wavelength,
        line_of_sight_m=0.05, gaussian_sigma_m=0.04e-9, lorentz_hwhm_m=0.01e-9,
    )
    np.savez_compressed(
        OUTPUT_ROOT / "fusion_baseline_spectrum.npz",
        wavelength_m=wavelength,
        ar_i_spectral_density_W_m2_sr_m=spectra.ar_i.spectral_density_W_m2_sr_m,
        ar_ii_spectral_density_W_m2_sr_m=spectra.ar_ii.spectral_density_W_m2_sr_m,
        mixed_spectral_density_W_m2_sr_m=spectra.mixed.spectral_density_W_m2_sr_m,
    )
    return steady, current, line_rows


def run_ionization_tbr_audit(
    aligned_dataset: Any,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    levels = {level.level_id: level for level in aligned_dataset.snapshot.levels}
    processes = {process.process_id: process for process in aligned_dataset.processes}
    pairing_rows: list[dict[str, Any]] = []
    te = BASELINE_TE_EV
    for process_id, process in processes.items():
        if not process_id.startswith("ion:I:"):
            continue
        lower_id = process.from_level_id
        final_id = process.to_level_id
        lower_short = lower_id.split(":")[1]
        final_short = final_id.split(":")[1]
        tbr_id = f"tbr:II:{final_short}->I:{lower_short}"
        tbr_process = processes[tbr_id]
        ion_rate = float(np.interp(te, process.grid_eV, process.values_si()))
        tbr_rate = float(np.interp(te, tbr_process.grid_eV, tbr_process.values_si()))
        threshold = 15.7596119 - float(levels[lower_id].energy_eV)
        if final_id == "ArII:g2":
            threshold += 0.177493
        g_lower = float(levels[lower_id].degeneracy)
        g_upper = float(levels[final_id].degeneracy)
        thermal_inverse = (
            2.0 * math.pi * 9.1093837139e-31 * 1.602176634e-19 * te
            / (6.62607015e-34 ** 2)
        ) ** 1.5
        detailed_balance_reconstructed = (
            tbr_rate * (2.0 * g_upper / g_lower) * thermal_inverse
            * math.exp(-threshold / te)
        )
        relative_residual = abs(detailed_balance_reconstructed - ion_rate) / max(ion_rate, 1e-300)
        # Infer branch from paired channel rates at this temperature.
        partial_channels = [
            p for p in aligned_dataset.processes
            if p.process_id.startswith("ion:I:")
            and p.from_level_id == lower_id
        ]
        total_rate = sum(
            float(np.interp(te, p.grid_eV, p.values_si())) for p in partial_channels
        )
        branch_inferred = ion_rate / total_rate if total_rate > 0.0 else 0.0
        mode = "independent_scale" if "mode=independent_scale" in (
            tbr_process.applicability.note or ""
        ) else "detailed_balance"
        pairing_rows.append({
            "ionization_process_id": process_id,
            "tbr_process_id": tbr_id,
            "lower_state": lower_id,
            "upper_state": final_id,
            "threshold_eV": threshold,
            "degeneracy_lower": g_lower,
            "degeneracy_upper": g_upper,
            "branch_inferred_at_2eV": branch_inferred,
            "ionization_k_m3_s_at_2eV": ion_rate,
            "tbr_k_m6_s_at_2eV": tbr_rate,
            "tbr_unit": tbr_process.unit,
            "tbr_mode": mode,
            "detailed_balance_back_reconstructed_k_m3_s": detailed_balance_reconstructed,
            "detailed_balance_relative_residual": relative_residual,
        })
    write_csv(OUTPUT_ROOT / "fusion_ionization_tbr_pairing.csv", pairing_rows)

    mode_rows: list[dict[str, Any]] = []
    base = ATM01Assumptions().validated()
    mode_cases: tuple[tuple[Any, tuple[float, ...], tuple[float, ...]], ...] = (
        ("detailed_balance", (0.1, 1.0, 10.0), (1.0,)),
        ("independent_scale", (0.1, 1.0, 10.0), (1.0, 10.0)),
    )
    for mode, ion_scales, tbr_scales in mode_cases:
        for ion_scale in ion_scales:
            for tbr_scale in tbr_scales:
                updated = dataclasses.replace(
                    base,
                    ionization_scale=ion_scale,
                    stepwise_ionization_scale=ion_scale,
                    tbr_mode=mode,
                    tbr_scale=tbr_scale,
                )
                dataset = build_atm01_dataset(updated)
                proc = {p.process_id: p for p in dataset.processes}
                representative_ion = proc["ion:I:g->ArII:g1"]
                representative_tbr = proc["tbr:II:g1->I:g"]
                ion_rate = float(np.interp(
                    te, representative_ion.grid_eV, representative_ion.values_si(),
                ))
                tbr_rate = float(np.interp(
                    te, representative_tbr.grid_eV, representative_tbr.values_si(),
                ))
                steady = solve_atm01_steady(
                    dataset,
                    electron_temperature_eV=BASELINE_TE_EV,
                    electron_density_m3=BASELINE_NE_M3,
                    total_argon_m3=TOTAL_AR_M3,
                )
                mode_rows.append({
                    "tbr_mode": mode,
                    "ionization_scale": ion_scale,
                    "tbr_scale": tbr_scale,
                    "ionization_g_to_g1_m3_s": ion_rate,
                    "tbr_g1_to_g_m6_s": tbr_rate,
                    "tbr_to_ionization_ratio": tbr_rate / max(ion_rate, 1e-300),
                    "ar_ii_fraction": steady.ar_ii_fraction,
                    "steady_relative_residual": steady.residual_relative,
                })
    write_csv(OUTPUT_ROOT / "fusion_tbr_modes.csv", mode_rows)
    return pairing_rows, mode_rows


def run_neutral_degeneration_and_alignment(
    aligned_dataset: Any,
    full_steady: Any,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    neutral_dataset = build_neutral_15state_subset(aligned_dataset)
    neutral_network = build_coupled_cr_system(
        neutral_dataset,
        process_ids=tuple(p.process_id for p in neutral_dataset.processes),
        radiative_ids=tuple(t.transition_id for t in neutral_dataset.snapshot.transitions),
        electron_temperature_eV=BASELINE_TE_EV,
        electron_density_m3=BASELINE_NE_M3,
    )
    neutral_population = solve_coupled_cr_steady(
        neutral_network, totals_m3={"Ar": TOTAL_AR_M3},
    )
    neutral_lines = line_lookup(atm01_line_table(
        neutral_dataset, neutral_network.system.state_ids, neutral_population,
        line_of_sight_m=0.05,
    ))
    neutral_by_state = dict(zip(
        neutral_network.system.state_ids, neutral_population, strict=True,
    ))
    # Neutral degeneration sequence: drive charge-changing channels to zero.
    degeneration_rows: list[dict[str, Any]] = []
    base = ATM01Assumptions().validated()
    for charge_scale in (1.0, 0.1, 0.01, 0.001, 1.0e-4):
        updated = dataclasses.replace(base, charge_coupling_scale=charge_scale)
        dataset = build_atm01_dataset(updated)
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=BASELINE_TE_EV,
            electron_density_m3=BASELINE_NE_M3,
            total_argon_m3=TOTAL_AR_M3,
        )
        full_by_state = dict(zip(steady.state_ids, steady.population_m3, strict=True))
        relative_differences = [
            abs(full_by_state[state_id] - neutral_by_state[state_id])
            / max(neutral_by_state[state_id], 1.0e-300)
            for state_id in neutral_by_state
        ]
        lines = line_lookup(atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        ))
        key_line_differences = {
            line_id: abs(lines.get(line_id, 0.0) - neutral_lines.get(line_id, 0.0))
            / max(neutral_lines.get(line_id, 0.0), 1.0e-300)
            for line_id in KEY_LINES
            if line_id in neutral_lines
        }
        degeneration_rows.append({
            "charge_coupling_scale": charge_scale,
            "ar_i_fraction": steady.ar_i_fraction,
            "ar_ii_fraction": steady.ar_ii_fraction,
            "max_ar_i_state_relative_difference": max(relative_differences),
            "median_ar_i_state_relative_difference": float(np.median(relative_differences)),
            "max_ar_i_key_line_relative_difference": max(key_line_differences.values()),
            "steady_relative_residual": steady.residual_relative,
        })
    write_csv(OUTPUT_ROOT / "fusion_neutral_degeneration.csv", degeneration_rows)

    # Charge coupling enabled vs neutral-only comparison.
    charge_rows: list[dict[str, Any]] = []
    for index, state_id in enumerate(full_steady.state_ids):
        if state_id not in neutral_by_state:
            continue
        neutral_value = float(neutral_by_state[state_id])
        full_value = float(full_steady.population_m3[index])
        charge_rows.append({
            "state_id": state_id,
            "neutral_population_m3": neutral_value,
            "coupled_population_m3": full_value,
            "relative_change": (full_value - neutral_value) / max(neutral_value, 1e-300),
        })
    write_csv(OUTPUT_ROOT / "fusion_charge_coupling_comparison.csv", charge_rows)

    # Controlled comparison with the public 15-state M2 neutral CT model when available.
    m2_rows: list[dict[str, Any]] = []
    m2_summary: dict[str, Any] = {"available": False}
    try:
        loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
        atomic = loaded.atomic_loaded.snapshot
        m2_result = calculate_m2_source(M2SourceInput(
            atomic=atomic,
            resonance=loaded.resonance,
            resonance_1s4_id=loaded.resonance_1s4_id,
            resonance_1s2_id=loaded.resonance_1s2_id,
            ground_mapped=loaded.ground_mapped,
            stepwise_mapped=loaded.stepwise_mapped,
            mixing_mapped=loaded.mixing_mapped,
            electron_temperature_eV=BASELINE_TE_EV,
            electron_density_m3=BASELINE_NE_M3,
            neutral_argon_density_m3=TOTAL_AR_M3,
            line_of_sight_m=0.05,
            beta_1s4=0.01,
            beta_1s2=0.1,
            onset_policy="zero_onset",
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(745.0e-9, 815.0e-9),
            sampling_fwhm_m=0.10e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=301,
        ))
        m2_levels = sorted(atomic.levels, key=lambda level: level.energy_eV)
        m2_pop = dict(zip(
            m2_result.population.level_ids, m2_result.population.values, strict=True,
        ))
        m2_total = float(sum(m2_pop.values()))
        aligned_fraction = {
            state_id: float(value) / total
            for state_id, value in (
                (sid, float(val)) for sid, val in neutral_by_state.items()
            )
            for total in [sum(neutral_by_state.values())]
        }
        m2_fraction_by_energy = {
            0.0: float(m2_pop.get("ar-i-ground", 0.0)) / m2_total,
            **{
                round(float(level.energy_eV), 6): float(m2_pop.get(level.level_id, 0.0))
                / m2_total
                for level in m2_levels
            },
        }
        paired_fractions: list[tuple[float, float]] = []
        for state_id in neutral_network.system.state_ids:
            level = next(
                item for item in neutral_dataset.snapshot.levels
                if item.level_id == state_id
            )
            aligned_frac = aligned_fraction[state_id]
            m2_frac = m2_fraction_by_energy.get(
                round(float(level.energy_eV), 6), 0.0,
            )
            paired_fractions.append((aligned_frac, m2_frac))
            m2_rows.append({
                "state_id": state_id,
                "energy_eV": float(level.energy_eV),
                "aligned_neutral_fraction": aligned_frac,
                "public_m2_fraction": m2_frac,
            })
        correlation = float(np.corrcoef(
            [pair[0] for pair in paired_fractions],
            [pair[1] for pair in paired_fractions],
        )[0, 1])
        m2_summary = {
            "available": True,
            "state_fraction_correlation": correlation,
            "max_absolute_fraction_difference": max(
                abs(a - b) for a, b in paired_fractions
            ),
            "note": (
                "state/branch topology aligned; kinetics differ (public cross sections vs "
                "explicit parameterized hypotheses), so rates are not expected identical"
            ),
        }
        write_csv(OUTPUT_ROOT / "fusion_m2_alignment.csv", m2_rows)
    except Exception as error:  # noqa: BLE001
        m2_summary = {"available": False, "error": f"{type(error).__name__}: {error}"}
    write_json(OUTPUT_ROOT / "fusion_m2_alignment_summary.json", m2_summary)
    return degeneration_rows, charge_rows, m2_summary


def run_arr3_truncation_and_grid_validation(
    aligned_dataset: Any,
    full_steady: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    truncation_rows: list[dict[str, Any]] = []
    for coefficient in (0.0, 1.0e-18, 1.0e-17, 1.0e-16):
        result = solve_atm01_truncation_loss(
            aligned_dataset,
            electron_temperature_eV=BASELINE_TE_EV,
            electron_density_m3=BASELINE_NE_M3,
            total_argon_reference_m3=TOTAL_AR_M3,
            ar_iii_rate_coefficient_m3_s=coefficient,
        )
        truncation_rows.append({
            "ar_iii_loss_coefficient_m3_s": coefficient,
            **result,
        })
    write_csv(OUTPUT_ROOT / "fusion_ar_iii_truncation.csv", truncation_rows)

    spec = build_atm01_experiment_spec(
        experiment_id="atm02r-grid-audit", mode="steady",
        electron_temperature_eV=BASELINE_TE_EV,
        electron_density_m3=BASELINE_NE_M3,
        total_argon_m3=TOTAL_AR_M3,
    )
    edges = np.asarray(spec.instrument_model.pixel_edges_m, dtype=np.float64)  # type: ignore[union-attr]
    ilsf_fwhm = float(np.max(np.asarray(
        spec.instrument_model.ilsf_fwhm_m, dtype=np.float64,  # type: ignore[union-attr]
    )))
    refinements = (
        ("adaptive_baseline", 129, 24),
        ("adaptive_refined_x2", 257, 48),
        ("adaptive_refined_x4", 385, 64),
    )
    grid_rows: list[dict[str, Any]] = []
    count_rows: list[dict[str, Any]] = []
    for name, core_samples, divisions in refinements:
        grid = build_atm01_source_grid(
            aligned_dataset,
            lower_m=float(edges[0]), upper_m=float(edges[-1]),
            gaussian_sigma_m=0.04e-9, lorentz_hwhm_m=0.01e-9,
            sampling_fwhm_m=ilsf_fwhm,
            gaussian_core_samples=core_samples,
            background_ilsf_divisions=divisions,
        )
        local_spec = dataclasses.replace(
            spec, wavelength_m=tuple(float(v) for v in grid),
        )
        prediction = evaluate_coupled_cr_experiment(local_spec, None)
        spectra = compute_atm01_spectra(
            aligned_dataset, full_steady.state_ids, full_steady.population_m3, grid,
            line_of_sight_m=spec.line_of_sight_m,
            gaussian_sigma_m=float(spec.gaussian_sigma_m),
            lorentz_hwhm_m=float(spec.lorentz_hwhm_m),
        )
        integral = float(np.trapezoid(
            spectra.mixed.spectral_density_W_m2_sr_m, grid,
        ))
        transition_by_id = {
            transition.transition_id: transition
            for transition in aligned_dataset.snapshot.transitions
        }
        analytic = sum(
            float(radiance)
            for transition_id, radiance in zip(
                spectra.mixed.transition_ids,
                spectra.mixed.integrated_line_radiance_W_m2_sr,
                strict=True,
            )
            if 300.0 <= transition_by_id[transition_id].wavelength_nm <= 950.0
        )
        grid_rows.append({
            "refinement": name,
            "grid_points": int(grid.size),
            "minimum_step_nm": float(np.min(np.diff(grid)) * 1e9),
            "maximum_step_nm": float(np.max(np.diff(grid)) * 1e9),
            "source_integral_relative_error": abs(integral - analytic) / max(analytic, 1e-300),
        })
        count_rows.append({
            "refinement": name,
            "counts": np.asarray(prediction.expected_counts, dtype=np.float64),
        })
    finest_counts = count_rows[-1]["counts"]
    workbench_rows: list[dict[str, Any]] = []
    for row, count_row in zip(grid_rows, count_rows, strict=True):
        counts = count_row["counts"]
        relative_l1 = float(
            np.sum(np.abs(finest_counts - counts)) / max(float(np.sum(finest_counts)), 1e-300)
        )
        max_peak = float(
            np.max(np.abs(finest_counts - counts))
            / max(float(np.max(finest_counts)), 1e-300)
        )
        workbench_rows.append({
            **row,
            "instrument_counts_relative_l1_vs_finest": relative_l1,
            "instrument_counts_max_over_peak_vs_finest": max_peak,
        })
    write_csv(OUTPUT_ROOT / "fusion_workbench_grid_validation.csv", workbench_rows)
    return truncation_rows, {
        "rows": workbench_rows,
        "ar_iii_max_flux_closure_error": max(
            float(row["ar_iii_loss_flux_closure_relative_error"]) for row in truncation_rows
        ),
    }


def run_steady_numerical_audit(
    aligned_dataset: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    state_rows, line_rows = audit_steady_convergence(
        aligned_dataset,
        electron_temperature_values_eV=(1.0, 2.0, 3.0, 4.0),
        electron_density_values_m3=(1.0e17, 1.0e18, 1.0e19, 1.0e20),
        total_argon_m3=TOTAL_AR_M3,
        line_of_sight_m=0.05,
        thresholds=SteadyAuditThresholds(),
    )
    write_csv(OUTPUT_ROOT / "fusion_numerical_steady_states.csv", state_rows)
    write_csv(OUTPUT_ROOT / "fusion_numerical_steady_lines.csv", line_rows)
    state_undecidable = sum(row["credibility"] == "undecidable" for row in state_rows)
    line_undecidable = sum(row["credibility"] == "undecidable" for row in line_rows)
    return {
        "state_row_count": len(state_rows),
        "line_row_count": len(line_rows),
        "undecidable_state_rows": state_undecidable,
        "undecidable_line_rows": line_undecidable,
        "max_reference_relative_residual": max(
            float(row["reference_relative_residual"]) for row in state_rows
        ),
        "credible_population_fraction": 1.0e-10,
        "canonical_clip_tolerance_fraction": 1.0e-12,
        "line_radiance_floor_fraction": 1.0e-12,
    }, state_rows, line_rows


def run_transient_numerical_audit() -> tuple[
    dict[str, Any], list[dict[str, Any]], list[dict[str, Any]],
]:
    try:
        loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    except Exception as error:  # noqa: BLE001
        return {"available": False, "error": f"{type(error).__name__}: {error}"}, [], []
    pulse_max = build_eedf_rate_components(loaded, maxwellian_at_mean(3.0))
    afterglow_max = build_eedf_rate_components(loaded, maxwellian_at_mean(1.5))
    afterglow_druy = build_eedf_rate_components(loaded, druyvesteyn_same_mean(1.5))
    provider_mm = build_eedf_phase_provider(
        pulse_max, afterglow_max, pulse_temperature_eV=2.0, afterglow_temperature_eV=1.0,
    )
    provider_md = build_eedf_phase_provider(
        pulse_max, afterglow_druy, pulse_temperature_eV=2.0, afterglow_temperature_eV=1.0,
    )
    pulse_duration = 1.0e-3
    total_duration = 2.1e-2
    drive = TransientPlasmaDrive(
        time_s=(0.0, pulse_duration, pulse_duration + 1.0e-9, total_duration),
        electron_temperature_eV=(2.0, 2.0, 1.0, 1.0),
        electron_density_m3=(1.0e16, 1.0e16, 1.0e15, 1.0e15),
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
    )
    sample_times = np.asarray([
        0.0, 1.0e-4, 2.5e-4, 5.0e-4, 7.5e-4, pulse_duration,
        pulse_duration + 1.0e-6, pulse_duration + 1.0e-5,
        1.5e-3, 2.0e-3, 3.0e-3, 5.0e-3, 8.0e-3, 1.2e-2, 1.6e-2, total_duration,
    ])
    y0 = np.zeros(15, dtype=np.float64)
    y0[0] = 1.0e21
    atomic = loaded.atomic_loaded.snapshot
    all_state_rows: list[dict[str, Any]] = []
    all_line_rows: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    for case_id, provider, comparison_index in (
        ("MM", provider_mm, -1),
        ("MM_pulse_end", provider_mm, 5),
        ("MD", provider_md, -1),
    ):
        state_rows, line_rows, summary = audit_transient_convergence(
            provider,
            drive,
            y0,
            sample_times,
            atomic,
            line_of_sight_m=0.05,
            thresholds=TransientAuditThresholds(),
            comparison_index=comparison_index,
        )
        for row in state_rows:
            all_state_rows.append({"case_id": case_id, **row})
        for row in line_rows:
            all_line_rows.append({"case_id": case_id, **row})
        summaries.append({"case_id": case_id, **summary})
    write_csv(OUTPUT_ROOT / "fusion_numerical_transient_states.csv", all_state_rows)
    write_csv(OUTPUT_ROOT / "fusion_numerical_transient_lines.csv", all_line_rows)
    summary_payload = {
        "available": True,
        "cases": summaries,
        "undecidable_state_rows": sum(
            row["credibility"] == "undecidable" for row in all_state_rows
        ),
        "undecidable_line_rows": sum(
            row["credibility"] == "undecidable" for row in all_line_rows
        ),
    }
    write_json(OUTPUT_ROOT / "fusion_numerical_transient_summary.json", summary_payload)
    return summary_payload, all_state_rows, all_line_rows


def run_eedf_shape_comparison() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    except Exception as error:  # noqa: BLE001
        return [{
            "distribution": "unavailable",
            "error": f"{type(error).__name__}: {error}",
        }]
    reference = None
    for spec in build_atm02_distributions(BASELINE_TE_EV):
        case = run_public_15state_eedf_case(
            loaded,
            spec.distribution,
            distribution_name=spec.name,
            case_id=f"fusion-{spec.name}",
            energy_gap_convention="atomic_gap",
            source_grid_points=301,
        )
        total_line = float(sum(case.line_radiance_by_transition.values()))
        if reference is None:
            reference = total_line
        rows.append({
            "distribution": spec.name,
            "family": spec.family,
            "mean_energy_eV": spec.mean_energy_eV,
            "metastable_4s_fraction_of_total": case.metastable_and_resonance[
                "metastable_4s_fraction_of_total"
            ],
            "four_p_fraction_of_total": case.metastable_and_resonance[
                "four_p_fraction_of_total"
            ],
            "total_line_radiance_W_m2_sr": total_line,
            "line_radiance_ratio_to_maxwellian": total_line / max(reference, 1e-300),
            "max_uncovered_probability": float(case.coverage["max_uncovered_probability"]),
            "tail_rate_error_bounded": bool(case.coverage["tail_rate_error_bounded"]),
            "note": (
                "public Ar I 15-state cross sections; Ar II EEDF cross sections absent, "
                "Maxwellian Ar II kinetics not reinterpreted as arbitrary EEDF rates"
            ),
        })
    write_csv(OUTPUT_ROOT / "fusion_eedf_shape_comparison.csv", rows)
    return rows


def make_figures(
    baseline_rows: list[dict[str, Any]],
    degeneration_rows: list[dict[str, Any]],
    steady_state_rows: list[dict[str, Any]],
    transient_state_rows: list[dict[str, Any]],
    transient_line_rows: list[dict[str, Any]],
    aligned_spectra: dict[str, np.ndarray],
) -> list[dict[str, Any]]:
    figures: list[dict[str, Any]] = []
    # Before/after key metrics
    metrics = [row for row in baseline_rows if row["metric"].startswith("line_")]
    fig, ax = plt.subplots(figsize=(9.0, 4.0))
    positions = np.arange(len(metrics))
    legacy = [float(row["legacy_value"]) for row in metrics]
    corrected = [float(row["corrected_value"]) for row in metrics]
    ax.bar(positions - 0.2, legacy, width=0.4, label="legacy ATM-01")
    ax.bar(positions + 0.2, corrected, width=0.4, label="aligned ATM-02R")
    ax.set_yscale("log")
    ax.set_xticks(positions)
    ax.set_xticklabels([row["metric"].replace("line_", "") for row in metrics],
                       rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("Integrated line radiance")
    ax.set_title("Before/after alignment: key integrated line radiances")
    ax.legend(fontsize=8)
    figures.append({"name": "fusion_before_after", "caption": "Aligned model vs legacy baseline"})
    save_figure(fig, "fusion_before_after")

    # Neutral degeneration
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    scales = [float(row["charge_coupling_scale"]) for row in degeneration_rows]
    ax.loglog(scales, [
        float(row["max_ar_i_state_relative_difference"]) for row in degeneration_rows
    ], "o-", label="max Ar I state relative difference")
    ax.loglog(scales, [
        float(row["max_ar_i_key_line_relative_difference"]) for row in degeneration_rows
    ], "s-", label="max Ar I key-line relative difference")
    ax.invert_xaxis()
    ax.set_xlabel("Charge-coupling scale")
    ax.set_ylabel("Difference vs neutral-only 15-state limit")
    ax.set_title("Neutral degeneration limit")
    ax.legend(fontsize=8)
    figures.append({
        "name": "fusion_neutral_degeneration",
        "caption": "Neutral degeneration convergence",
    })
    save_figure(fig, "fusion_neutral_degeneration")

    # Credibility map
    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    credible_x: list[float] = []
    credible_y: list[float] = []
    undecidable_x: list[float] = []
    undecidable_y: list[float] = []
    for row in steady_state_rows:
        x = float(row["reference_population_m3"])
        y = float(row["relative_error_scaled"])
        if row["credibility"] == "credible":
            credible_x.append(max(x, 1e-30))
            credible_y.append(max(y, 1e-30))
        else:
            undecidable_x.append(max(x, 1e-30))
            undecidable_y.append(max(y, 1e-30))
    ax.loglog(credible_x, credible_y, "o", ms=3, alpha=0.5, label="credible")
    ax.loglog(undecidable_x, undecidable_y, "x", ms=4, alpha=0.6, label="undecidable")
    ax.axhline(1e-2, color="red", ls="--", lw=0.8, label="relative-error tolerance")
    ax.set_xlabel("Reference population (m^-3)")
    ax.set_ylabel("Scaled relative error")
    ax.set_title("Numerical credibility map (steady states)")
    ax.legend(fontsize=8)
    figures.append({
        "name": "fusion_numerical_credibility",
        "caption": "Steady-state credibility map",
    })
    save_figure(fig, "fusion_numerical_credibility")

    # Transient convergence: final-time key states/lines relative error by variant
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.0))
    md_states = [
        row for row in transient_state_rows
        if row["case_id"] == "MD" and row["state_id"] in (
            "ar-i-ground", "ar-i-level-6d4b0125ffa8", "ar-i-level-3f8779a39e95",
        )
    ]
    md_lines = [
        row for row in transient_line_rows
        if row["case_id"] == "MD"
    ]
    variants = []
    for row in md_states:
        key = f"{row['method']} rtol={row['rtol']}"
        if key not in variants:
            variants.append(key)
    positions = np.arange(len(variants))
    for offset, state_id in ((-0.2, "ar-i-ground"), (0.0, "ar-i-level-6d4b0125ffa8"),
                             (0.2, "ar-i-level-3f8779a39e95")):
        values = []
        for variant in variants:
            match = next(
                (row for row in md_states
                 if row["state_id"] == state_id
                 and f"{row['method']} rtol={row['rtol']}" == variant),
                None,
            )
            values.append(float(match["relative_error_scaled"]) if match else 0.0)
        axes[0].bar(positions + offset, np.maximum(values, 1e-16), width=0.2,
                    label=state_id.split(":")[-1] if ":" in state_id else state_id)
    axes[0].set_yscale("log")
    axes[0].set_xticks(positions)
    axes[0].set_xticklabels(variants, rotation=20, fontsize=7)
    axes[0].set_ylabel("Scaled relative error")
    axes[0].set_title("MD afterglow state convergence")
    axes[0].legend(fontsize=7)
    line_errors = []
    for variant in variants:
        subset = [
            float(row["relative_error_scaled"]) for row in md_lines
            if f"{row['method']} rtol={row['rtol']}" == variant
        ]
        line_errors.append(max(subset) if subset else 0.0)
    axes[1].bar(positions, np.maximum(line_errors, 1e-16), color="#d62728")
    axes[1].set_yscale("log")
    axes[1].set_xticks(positions)
    axes[1].set_xticklabels(variants, rotation=20, fontsize=7)
    axes[1].set_ylabel("Max scaled relative error")
    axes[1].set_title("MD afterglow line convergence")
    figures.append({
        "name": "fusion_transient_convergence",
        "caption": "Transient tolerance/method convergence",
    })
    save_figure(fig, "fusion_transient_convergence")

    # Aligned neutral vs coupled spectra
    wavelength_nm = aligned_spectra["wavelength_m"] * 1e9
    mask = (wavelength_nm >= 650.0) & (wavelength_nm <= 950.0)
    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    mixed = aligned_spectra["mixed_spectral_density_W_m2_sr_m"]
    positive = np.maximum(mixed[mask], 1e-12 * max(float(np.max(mixed)), 1e-300))
    ax.semilogy(wavelength_nm[mask], positive, lw=0.8, color="black")
    ax.set_xlabel("Wavelength (nm, vacuum)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$)")
    ax.set_title("Aligned 23-state baseline spectrum")
    figures.append({"name": "fusion_aligned_spectrum", "caption": "Aligned 23-state spectrum"})
    save_figure(fig, "fusion_aligned_spectrum")
    return figures


def main() -> int:
    global OUTPUT_ROOT, ATLAS_DIR
    run_id = uuid4().hex[:12]
    OUTPUT_ROOT = BASE_OUTPUT_ROOT / "runs" / run_id
    if OUTPUT_ROOT.exists():
        raise FileExistsError(f"fusion run directory already exists: {OUTPUT_ROOT}")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=False)
    ATLAS_DIR = OUTPUT_ROOT / "atlas"
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    assumptions = ATM01Assumptions().validated()
    aligned_dataset = build_aligned_atm01_dataset(assumptions)
    write_json(OUTPUT_ROOT / "config.json", {
        "run_id": run_id,
        "model_version": "atm02r-model-fusion/1.0.0",
        "evidence_label": ATM01_EVIDENCE_LABEL,
        "assumption_note": ATM01_ASSUMPTION_NOTE,
        "baseline": {
            "electron_temperature_eV": BASELINE_TE_EV,
            "electron_density_m3": BASELINE_NE_M3,
            "total_argon_m3": TOTAL_AR_M3,
        },
        "assumptions": assumptions.payload(),
        "state_count": len(aligned_dataset.snapshot.levels),
        "process_count": len(aligned_dataset.processes),
        "transition_count": len(aligned_dataset.snapshot.transitions),
        "review_status": "unreviewed_theoretical_hypotheses",
        "git": git_info(),
    })
    (OUTPUT_ROOT / "dataset").mkdir(parents=True, exist_ok=True)
    (OUTPUT_ROOT / "dataset" / "aligned_atm01_ar_23state_dataset.json").write_text(
        aligned_dataset.model_dump_json(indent=2) + "\n", encoding="utf-8",
    )
    baseline_steady, current_baseline, baseline_lines = run_baseline_and_before_after(
        aligned_dataset,
    )
    pairing_rows, mode_rows = run_ionization_tbr_audit(aligned_dataset)
    degeneration_rows, charge_rows, m2_summary = run_neutral_degeneration_and_alignment(
        aligned_dataset, baseline_steady,
    )
    truncation_rows, grid_summary = run_arr3_truncation_and_grid_validation(
        aligned_dataset, baseline_steady,
    )
    steady_audit, steady_state_rows, steady_line_rows = run_steady_numerical_audit(
        aligned_dataset,
    )
    transient_audit, transient_state_rows, transient_line_rows = (
        run_transient_numerical_audit()
    )
    eedf_rows = run_eedf_shape_comparison()

    wavelength = np.linspace(300.0e-9, 1000.0e-9, 7001)
    aligned_spectra_raw = compute_atm01_spectra(
        aligned_dataset, baseline_steady.state_ids, baseline_steady.population_m3,
        wavelength, line_of_sight_m=0.05, gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
    )
    aligned_spectra = {
        "wavelength_m": wavelength,
        "mixed_spectral_density_W_m2_sr_m": (
            aligned_spectra_raw.mixed.spectral_density_W_m2_sr_m
        ),
    }
    figures = make_figures(
        [
            {
                "metric": key,
                "legacy_value": float(value),
                "corrected_value": float(current_baseline[key]),
            }
            for key, value in LEGACY_BASELINE.items()
        ],
        degeneration_rows,
        steady_state_rows,
        transient_state_rows,
        transient_line_rows,
        aligned_spectra,
    )

    verification = {
        "run_id": run_id,
        "model_version": "atm02r-model-fusion/1.0.0",
        "evidence_label": ATM01_EVIDENCE_LABEL,
        "eedf_evidence_label": ATM02_EVIDENCE_LABEL,
        "review_status": "unreviewed_theoretical_hypotheses",
        "experimental_validation": "not_performed",
        "production_model_approval": "not_granted",
        "baseline": current_baseline,
        "pairing_channel_count": len(pairing_rows),
        "pairing_max_detailed_balance_residual": max(
            float(row["detailed_balance_relative_residual"])
            for row in pairing_rows
            if row["tbr_mode"] == "detailed_balance"
        ),
        "tbr_mode_row_count": len(mode_rows),
        "ar_iii_truncation_rows": len(truncation_rows),
        "ar_iii_max_flux_closure_error": max(
            float(row["ar_iii_loss_flux_closure_relative_error"]) for row in truncation_rows
        ),
        "neutral_degeneration_final_max_state_difference": min(
            float(row["max_ar_i_state_relative_difference"]) for row in degeneration_rows
        ),
        "neutral_degeneration_final_max_line_difference": min(
            float(row["max_ar_i_key_line_relative_difference"]) for row in degeneration_rows
        ),
        "charge_coupling_state_row_count": len(charge_rows),
        "m2_alignment": m2_summary,
        "eedf_shape_rows": eedf_rows,
        "steady_numerical_audit": steady_audit,
        "transient_numerical_audit": transient_audit,
        "workbench_grid_validation": grid_summary,
        "steady_audit_line_rows_written": len(steady_line_rows),
        "figures": figures,
    }
    write_json(OUTPUT_ROOT / "verification.json", verification)
    write_json(OUTPUT_ROOT / "summary.json", {
        "run_id": run_id,
        "output_root": str(OUTPUT_ROOT.relative_to(ROOT)),
        "baseline": current_baseline,
        "degeneration": degeneration_rows,
        "m2_alignment": m2_summary,
        "eedf_shape": eedf_rows,
    })
    print(json.dumps({
        "output_root": str(OUTPUT_ROOT.relative_to(ROOT)),
        "state_count": len(aligned_dataset.snapshot.levels),
        "process_count": len(aligned_dataset.processes),
        "transition_count": len(aligned_dataset.snapshot.transitions),
        "baseline": current_baseline,
        "pairing_count": len(pairing_rows),
        "pairing_max_residual": verification["pairing_max_detailed_balance_residual"],
        "neutral_degeneration": degeneration_rows,
        "m2_alignment": m2_summary,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
