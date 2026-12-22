"""Run ATM-02 EEDF and time-resolved spectral calculations.

All EEDF shapes are explicit simulation assumptions integrated over the existing
public Ar I cross-section bindings. Results stay unreviewed E2/E3 theoretical
calculations; no true EEDF, experimental validation or production approval is
implied.
"""

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

from arspectwin.kinetics.eedf_reverse import EnergyGapConvention
from arspectwin.kinetics.transient_cr import TransientPlasmaDrive, solve_transient_cr
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_eedf_theory import (
    ATM02_EVIDENCE_LABEL,
    ATM02_MODEL_VERSION,
    PublicEEDFCaseResult,
    atomic_line_radiances,
    bimaxwellian_same_mean,
    build_atm02_distributions,
    build_eedf_phase_provider,
    build_eedf_rate_components,
    distribution_diagnostics,
    druyvesteyn_same_mean,
    eedf_integration_convergence,
    maxwellian_at_mean,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.m2_forward import (
    M2SourceInput,
    calculate_m2_source,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]
BASE_OUTPUT_ROOT = ROOT / "reports" / "atm02-eedf-time-resolved-20261222"
OUTPUT_ROOT = BASE_OUTPUT_ROOT
ATLAS_DIR = BASE_OUTPUT_ROOT / "atlas"
BASELINE_TE_EV = 2.0
ELECTRON_DENSITY_M3 = 1.0e16
NEUTRAL_DENSITY_M3 = 1.0e21
LINE_OF_SIGHT_M = 0.05
SOURCE_BOUNDS_M = (745.0e-9, 815.0e-9)
GAP_CONVENTIONS: tuple[EnergyGapConvention, ...] = ("atomic_gap", "nominal_threshold")


def _fmt(value: Any) -> Any:
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, int | np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        rendered = format(float(value), ".17g")
        if rendered.lower() in {"nan", "inf", "-inf"}:
            raise ValueError("non-finite value in output")
        return rendered
    if value is None:
        return ""
    return value


def write_csv(path: Path, header: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([_fmt(row.get(name)) for name in header])


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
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


def run_cases(
    loaded: Any,
    distributions: tuple[Any, ...],
) -> tuple[
    list[PublicEEDFCaseResult], list[dict[str, Any]], list[dict[str, Any]],
    list[dict[str, Any]],
]:
    cases: list[PublicEEDFCaseResult] = []
    summary_rows: list[dict[str, Any]] = []
    population_rows: list[dict[str, Any]] = []
    line_rows: list[dict[str, Any]] = []
    for spec in distributions:
        for gap in GAP_CONVENTIONS:
            case_id = f"{spec.name}__{gap}"
            case = run_public_15state_eedf_case(
                loaded,
                spec.distribution,
                distribution_name=spec.name,
                case_id=case_id,
                energy_gap_convention=gap,
                electron_density_m3=ELECTRON_DENSITY_M3,
                neutral_argon_density_m3=NEUTRAL_DENSITY_M3,
                line_of_sight_m=LINE_OF_SIGHT_M,
                beta_1s4=0.01,
                beta_1s2=0.1,
                wavelength_medium=WavelengthMedium.AIR,
                source_bounds_m=SOURCE_BOUNDS_M,
                sampling_fwhm_m=0.10e-9,
                intrinsic_gaussian_sigma_pm=20.0,
                source_grid_points=501,
                max_uncovered_probability=1.0e-6,
            )
            cases.append(case)
            total_line = float(sum(case.line_radiance_by_transition.values()))
            summary_rows.append({
                "case_id": case_id,
                "distribution": spec.name,
                "family": spec.family,
                "energy_gap_convention": gap,
                "mean_energy_eV": case.mean_energy_eV,
                "metastable_4s_fraction_of_total": case.metastable_and_resonance[
                    "metastable_4s_fraction_of_total"
                ],
                "resonance_4s_fraction_of_total": case.metastable_and_resonance[
                    "resonance_4s_fraction_of_total"
                ],
                "four_s_fraction_of_total": case.metastable_and_resonance[
                    "four_s_fraction_of_total"
                ],
                "four_p_fraction_of_total": case.metastable_and_resonance[
                    "four_p_fraction_of_total"
                ],
                "total_integrated_line_radiance_W_m2_sr": total_line,
                "steady_relative_residual": float(
                    case.result.solution.population.relative_residual
                ),
                "normalization_relative_error": float(
                    case.result.solution.normalization_rel_error
                ),
                "min_population_m3": float(case.result.solution.min_population_m3),
                "max_uncovered_probability": float(
                    case.coverage["max_uncovered_probability"]
                ),
                "min_represented_probability": float(
                    case.coverage["min_represented_probability"]
                ),
                "tail_rate_error_bounded": bool(case.coverage["tail_rate_error_bounded"]),
                "review_status": case.result.review_status,
                **case.rates_by_family,
            })
            atomic_levels = {
                level.level_id: level for level in loaded.atomic_loaded.snapshot.levels
            }
            atomic = loaded.atomic_loaded.snapshot
            total_population = float(sum(case.population_by_level_id.values()))
            for level_id, population in case.population_by_level_id.items():
                level = atomic_levels.get(level_id)
                population_rows.append({
                    "case_id": case_id,
                    "distribution": spec.name,
                    "energy_gap_convention": gap,
                    "level_id": level_id,
                    "energy_eV": float(level.energy_eV) if level is not None else 0.0,
                    "degeneracy": int(level.degeneracy) if level is not None else 1,
                    "configuration": level.configuration if level is not None else "ground",
                    "population_m3": population,
                    "fraction_of_total": population / total_population,
                })
            transition_lookup = {
                transition.transition_id: transition for transition in atomic.transitions
            }
            for transition_id, radiance in case.line_radiance_by_transition.items():
                transition = transition_lookup[transition_id]
                line_rows.append({
                    "case_id": case_id,
                    "distribution": spec.name,
                    "energy_gap_convention": gap,
                    "transition_id": transition_id,
                    "upper_level_id": transition.upper_level_id,
                    "lower_level_id": transition.lower_level_id,
                    "wavelength_nm": float(transition.wavelength_nm),
                    "einstein_a_s": float(transition.einstein_a_s),
                    "integrated_line_radiance_W_m2_sr": radiance,
                })
    write_csv(
        OUTPUT_ROOT / "atm02_cases_summary.csv",
        list(summary_rows[0].keys()), summary_rows,
    )
    write_csv(
        OUTPUT_ROOT / "atm02_populations.csv",
        list(population_rows[0].keys()), population_rows,
    )
    write_csv(
        OUTPUT_ROOT / "atm02_line_radiances.csv",
        list(line_rows[0].keys()), line_rows,
    )
    return cases, summary_rows, population_rows, line_rows


def maxwellian_limit_check(
    loaded: Any, cases: list[PublicEEDFCaseResult],
) -> dict[str, float]:
    baseline = next(
        case for case in cases
        if case.distribution_name == "maxwellian_reference"
        and case.energy_gap_convention == "atomic_gap"
    )
    maxwell = calculate_m2_source(M2SourceInput(
        atomic=loaded.atomic_loaded.snapshot,
        resonance=loaded.resonance,
        resonance_1s4_id=loaded.resonance_1s4_id,
        resonance_1s2_id=loaded.resonance_1s2_id,
        ground_mapped=loaded.ground_mapped,
        stepwise_mapped=loaded.stepwise_mapped,
        mixing_mapped=loaded.mixing_mapped,
        electron_temperature_eV=BASELINE_TE_EV,
        electron_density_m3=ELECTRON_DENSITY_M3,
        neutral_argon_density_m3=NEUTRAL_DENSITY_M3,
        line_of_sight_m=LINE_OF_SIGHT_M,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=SOURCE_BOUNDS_M,
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    ))
    maxwell_pop = dict(zip(
        maxwell.population.level_ids, maxwell.population.values, strict=True,
    ))
    relative_differences = []
    for level_id, value in baseline.population_by_level_id.items():
        reference = float(maxwell_pop[level_id])
        scale = max(abs(reference), 1.0e-12 * max(maxwell_pop.values()))
        relative_differences.append(abs(value - reference) / scale)
    baseline_line = float(sum(baseline.line_radiance_by_transition.values()))
    reference_line = float(np.sum(maxwell.intrinsic.integrated_line_radiance_W_m2_sr))
    return {
        "max_population_relative_difference": float(max(relative_differences)),
        "total_line_radiance_relative_difference": abs(baseline_line - reference_line)
        / max(abs(reference_line), 1.0e-300),
    }


def gap_convention_effects(cases: list[PublicEEDFCaseResult]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, PublicEEDFCaseResult]] = {}
    for case in cases:
        by_name.setdefault(case.distribution_name, {})[
            case.energy_gap_convention
        ] = case
    for distribution, mapping in by_name.items():
        atomic_case = mapping["atomic_gap"]
        nominal_case = mapping["nominal_threshold"]
        total_atomic = sum(atomic_case.line_radiance_by_transition.values())
        total_nominal = sum(nominal_case.line_radiance_by_transition.values())
        rows.append({
            "distribution": distribution,
            "atomic_gap_total_line_radiance": total_atomic,
            "nominal_threshold_total_line_radiance": total_nominal,
            "relative_line_radiance_difference": (total_nominal - total_atomic)
            / max(abs(total_atomic), 1.0e-300),
            "atomic_gap_metastable_fraction": atomic_case.metastable_and_resonance[
                "metastable_4s_fraction_of_total"
            ],
            "nominal_threshold_metastable_fraction": nominal_case.metastable_and_resonance[
                "metastable_4s_fraction_of_total"
            ],
            "relative_metastable_difference": (
                nominal_case.metastable_and_resonance["metastable_4s_fraction_of_total"]
                - atomic_case.metastable_and_resonance["metastable_4s_fraction_of_total"]
            ) / max(
                abs(atomic_case.metastable_and_resonance["metastable_4s_fraction_of_total"]),
                1.0e-300,
            ),
        })
    write_csv(
        OUTPUT_ROOT / "atm02_gap_convention_effects.csv",
        list(rows[0].keys()), rows,
    )
    return rows


def run_integration_checks(loaded: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, factory in (
        ("maxwellian_reference", maxwellian_at_mean),
        ("druyvesteyn_same_mean", druyvesteyn_same_mean),
        ("bimaxwellian_same_mean", bimaxwellian_same_mean),
    ):
        for row in eedf_integration_convergence(
            loaded, factory, mean_energy_eV=1.5 * BASELINE_TE_EV,
            sample_counts=(2001, 4001, 8001),
        ):
            rows.append({"distribution": name, **row})
    for start in range(0, len(rows), 3):
        group = rows[start:start + 3]
        first_forward = float(group[0]["forward_rate_m3_s"])
        last_forward = float(group[-1]["forward_rate_m3_s"])
        first_reverse = float(group[0]["reverse_rate_m3_s"])
        last_reverse = float(group[-1]["reverse_rate_m3_s"])
        for row in group:
            row["forward_rate_change_vs_finest"] = abs(
                float(row["forward_rate_m3_s"]) - last_forward
            ) / max(abs(last_forward), 1.0e-300)
            row["reverse_rate_change_vs_finest"] = abs(
                float(row["reverse_rate_m3_s"]) - last_reverse
            ) / max(abs(last_reverse), 1.0e-300)
        del first_forward, first_reverse
    write_csv(
        OUTPUT_ROOT / "atm02_integration_convergence.csv",
        list(rows[0].keys()), rows,
    )
    return rows


def run_transients(
    loaded: Any, distributions: tuple[Any, ...],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    specs = {spec.name: spec for spec in distributions}
    pulse_max = build_eedf_rate_components(loaded, specs["maxwellian_reference"].distribution)
    pulse_bimax = build_eedf_rate_components(loaded, specs["bimaxwellian_same_mean"].distribution)
    afterglow_max = build_eedf_rate_components(loaded, maxwellian_at_mean(1.5))
    afterglow_druy = build_eedf_rate_components(loaded, druyvesteyn_same_mean(1.5))
    cases = (
        ("MM", "pulse Maxwellian -> afterglow Maxwellian", pulse_max, afterglow_max),
        ("BM", "pulse bi-Maxwellian -> afterglow Maxwellian", pulse_bimax, afterglow_max),
        ("MD", "pulse Maxwellian -> afterglow Druyvesteyn", pulse_max, afterglow_druy),
    )
    pulse_duration = 1.0e-3
    afterglow_duration = 2.0e-2
    total_duration = pulse_duration + afterglow_duration
    sample_times = np.asarray([
        0.0, 1.0e-4, 2.5e-4, 5.0e-4, 7.5e-4, pulse_duration,
        pulse_duration + 1.0e-6, pulse_duration + 1.0e-5,
        1.5e-3, 2.0e-3, 3.0e-3, 5.0e-3, 8.0e-3, 1.2e-2, 1.6e-2, total_duration,
    ])
    drive = TransientPlasmaDrive(
        time_s=(0.0, pulse_duration, pulse_duration + 1.0e-9, total_duration),
        electron_temperature_eV=(BASELINE_TE_EV, BASELINE_TE_EV, 1.0, 1.0),
        electron_density_m3=(
            ELECTRON_DENSITY_M3, ELECTRON_DENSITY_M3, 1.0e15, 1.0e15,
        ),
        neutral_argon_density_m3=NEUTRAL_DENSITY_M3,
        line_of_sight_m=LINE_OF_SIGHT_M,
    )
    rows: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {"sample_times_s": sample_times}
    atomic = loaded.atomic_loaded.snapshot
    sorted_levels = sorted(atomic.levels, key=lambda level: level.energy_eV)
    four_s_ids = [level.level_id for level in sorted_levels[:4]]
    metastable_ids = [
        level.level_id for level in sorted_levels[:4]
        if abs(level.energy_eV - 11.54835442) < 1e-4
        or abs(level.energy_eV - 11.72316039) < 1e-4
    ]
    four_p_ids = [level.level_id for level in sorted_levels[4:14]]
    case_summaries: list[dict[str, Any]] = []
    for case_id, description, pulse_component, afterglow_component in cases:
        provider = build_eedf_phase_provider(
            pulse_component, afterglow_component,
            pulse_temperature_eV=BASELINE_TE_EV,
            afterglow_temperature_eV=1.0,
        )
        y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
        y0[provider.state_ids.index("ar-i-ground")] = NEUTRAL_DENSITY_M3
        solution = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=sample_times,
            method="Radau",
            rtol=1.0e-7,
            atol_rel=1.0e-16,
        )
        first_row_index = len(rows)
        for time_index, time_s in enumerate(solution.time_s.tolist()):
            phase = "pulse" if time_s <= pulse_duration + 1.0e-12 else "afterglow"
            population = {
                level_id: float(solution.populations_m3[time_index, state_index])
                for state_index, level_id in enumerate(solution.state_ids)
            }
            total_line = float(sum(
                atomic_line_radiances(
                    atomic, population, line_of_sight_m=LINE_OF_SIGHT_M,
                ).values()
            ))
            four_s = sum(population[level_id] for level_id in four_s_ids)
            metastable = sum(population[level_id] for level_id in metastable_ids)
            four_p = sum(population[level_id] for level_id in four_p_ids)
            rows.append({
                "case_id": case_id,
                "description": description,
                "time_s": time_s,
                "phase": phase,
                "ground_population_m3": population["ar-i-ground"],
                "four_s_population_m3": four_s,
                "metastable_4s_population_m3": metastable,
                "four_p_population_m3": four_p,
                "metastable_fraction_of_total": metastable / NEUTRAL_DENSITY_M3,
                "four_s_fraction_of_total": four_s / NEUTRAL_DENSITY_M3,
                "four_p_fraction_of_total": four_p / NEUTRAL_DENSITY_M3,
                "total_integrated_line_radiance_W_m2_sr": total_line,
                "total_population_m3": float(solution.populations_m3[time_index].sum()),
            })
        arrays[f"{case_id}_populations_m3"] = solution.populations_m3
        metastable_indices = [
            solution.state_ids.index(level_id) for level_id in metastable_ids
        ]
        case_summaries.append({
            "case_id": case_id,
            "description": description,
            "max_conservation_error": float(solution.max_conservation_error),
            "min_raw_population_m3": float(solution.min_raw_population_m3),
            "nfev": int(solution.nfev),
            "njev": int(solution.njev),
            "nlu": int(solution.nlu),
            "pulse_end_metastable_fraction": float(sum(
                solution.populations_m3[5, index] for index in metastable_indices
            ) / NEUTRAL_DENSITY_M3),
            "afterglow_end_metastable_fraction": float(sum(
                solution.populations_m3[-1, index] for index in metastable_indices
            ) / NEUTRAL_DENSITY_M3),
            "pulse_end_total_line_radiance": float(
                rows[first_row_index + 5]["total_integrated_line_radiance_W_m2_sr"]
            ),
            "afterglow_end_total_line_radiance": float(
                rows[-1]["total_integrated_line_radiance_W_m2_sr"]
            ),
        })
    write_csv(
        OUTPUT_ROOT / "atm02_transient_evolution.csv",
        list(rows[0].keys()), rows,
    )
    arrays["state_ids"] = np.asarray(pulse_max.state_ids)
    np.savez_compressed(OUTPUT_ROOT / "atm02_transient_states.npz", **arrays)
    summary = {
        "pulse_duration_s": pulse_duration,
        "afterglow_duration_s": afterglow_duration,
        "pulse_electron_density_m3": ELECTRON_DENSITY_M3,
        "afterglow_electron_density_m3": 1.0e15,
        "neutral_argon_density_m3": NEUTRAL_DENSITY_M3,
        "cases": case_summaries,
    }
    write_json(OUTPUT_ROOT / "atm02_transient_summary.json", summary)
    return rows, summary


def make_figures(
    loaded: Any,
    distributions: tuple[Any, ...],
    cases: list[PublicEEDFCaseResult],
    summary_rows: list[dict[str, Any]],
    transient_rows: list[dict[str, Any]],
    integration_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    figures: list[dict[str, Any]] = []
    # Distribution PDFs
    fig, ax = plt.subplots(figsize=(8.0, 4.2))
    for spec in distributions:
        energy = np.asarray(spec.distribution.energy_eV)
        pdf = np.asarray(spec.distribution.probability_per_eV)
        mask = energy <= 40.0
        ax.semilogy(energy[mask], np.maximum(pdf[mask], 1e-12), label=spec.name, lw=1.2)
    for threshold, label in ((11.54835442, "4s metastable threshold"),
                             (15.7596119, "ionization threshold")):
        ax.axvline(threshold, color="gray", ls="--", lw=0.8)
        ax.text(threshold + 0.3, 0.02, label, rotation=90, va="bottom", fontsize=7)
    ax.set_xlabel("Electron energy (eV)")
    ax.set_ylabel(r"Probability density ($\mathrm{eV^{-1}}$)")
    ax.set_title("ATM-02 EEDF shapes at equal mean energy 3.0 eV")
    ax.legend(fontsize=8)
    figures.append({"name": "atm02a_distributions", "caption": "ATM-02 equal-mean EEDF shapes"})
    save_figure(fig, "atm02a_distributions")

    # Rates and metastable fractions
    baseline_case = next(
        case for case in cases
        if case.distribution_name == "maxwellian_reference"
        and case.energy_gap_convention == "atomic_gap"
    )
    families = (
        "ground_forward_sum_m3_s",
        "stepwise_forward_sum_m3_s",
        "mixing_forward_sum_m3_s",
        "ground_to_4s_forward_sum_m3_s",
        "ground_to_4p_forward_sum_m3_s",
    )
    selected_names = ("maxwellian_reference", "druyvesteyn_same_mean", "bimaxwellian_same_mean")
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.2))
    x = np.arange(len(families))
    width = 0.25
    for index, name in enumerate(selected_names):
        case = next(
            c for c in cases
            if c.distribution_name == name and c.energy_gap_convention == "atomic_gap"
        )
        ratios = [case.rates_by_family[family] / baseline_case.rates_by_family[family]
                  for family in families]
        axes[0].bar(x + (index - 1) * width, ratios, width=width, label=name)
    axes[0].set_yscale("log")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(
        ["ground all", "stepwise", "mixing", "ground->4s", "ground->4p"],
        rotation=25, fontsize=8,
    )
    axes[0].set_ylabel("Rate ratio to Maxwellian")
    axes[0].set_title("Forward rate changes at equal mean energy")
    axes[0].legend(fontsize=7)
    x2 = np.arange(len(selected_names))
    for offset, key, label in (
        (-0.2, "metastable_4s_fraction_of_total", "metastable 4s"),
        (0.0, "resonance_4s_fraction_of_total", "resonance 4s"),
        (0.2, "four_p_fraction_of_total", "4p total"),
    ):
        values = [float(next(
            row for row in summary_rows
            if row["distribution"] == name
            and row["energy_gap_convention"] == "atomic_gap"
        )[key]) for name in selected_names]
        axes[1].bar(x2 + offset, values, width=0.2, label=label)
    axes[1].set_yscale("log")
    axes[1].set_xticks(x2)
    axes[1].set_xticklabels(["Maxwellian", "Druyvesteyn", "bi-Maxwellian"], fontsize=8)
    axes[1].set_ylabel("Fraction of total Ar density")
    axes[1].set_title("Metastable and 4p populations")
    axes[1].legend(fontsize=7)
    figures.append({"name": "atm02b_rates_populations", "caption": "ATM-02 rates and populations"})
    save_figure(fig, "atm02b_rates_populations")

    # Spectra
    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    for name in selected_names:
        case = next(
            c for c in cases
            if c.distribution_name == name and c.energy_gap_convention == "atomic_gap"
        )
        wavelength_nm = np.asarray(case.result.source_wavelength_m) * 1e9
        values = np.asarray(case.result.intrinsic.spectral_density_W_m2_sr_m)
        positive = np.maximum(values, 1e-12 * max(float(np.max(values)), 1e-300))
        ax.semilogy(wavelength_nm, positive, label=name, lw=0.9)
    ax.set_xlabel("Wavelength (nm, air tabulation)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$)")
    ax.set_title("ATM-02 Ar I 15-state intrinsic spectra at equal mean energy")
    ax.legend(fontsize=8)
    figures.append({"name": "atm02c_spectra", "caption": "ATM-02 EEDF spectral comparison"})
    save_figure(fig, "atm02c_spectra")

    # Gap convention and integration convergence
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0))
    for offset, gap in ((-0.15, "atomic_gap"), (0.15, "nominal_threshold")):
        values = []
        for name in selected_names:
            row = next(
                r for r in summary_rows
                if r["distribution"] == name and r["energy_gap_convention"] == gap
            )
            values.append(float(row["total_integrated_line_radiance_W_m2_sr"]))
        axes[0].bar(x2 + offset, values, width=0.3, label=gap)
    axes[0].set_yscale("log")
    axes[0].set_xticks(x2)
    axes[0].set_xticklabels(["Maxwellian", "Druyvesteyn", "bi-Maxwellian"], fontsize=8)
    axes[0].set_ylabel("Total integrated line radiance")
    axes[0].set_title("Energy-gap convention sensitivity")
    axes[0].legend(fontsize=7)
    for name in selected_names:
        subset = [row for row in integration_rows if row["distribution"] == name]
        axes[1].loglog(
            [row["sample_count"] for row in subset],
            [row["forward_rate_change_vs_finest"] for row in subset],
            "o-", label=name,
        )
    axes[1].set_xlabel("EEDF grid points")
    axes[1].set_ylabel("Forward-rate relative change vs finest")
    axes[1].set_title("EEDF grid convergence")
    axes[1].legend(fontsize=7)
    figures.append({
        "name": "atm02d_gap_convergence",
        "caption": "ATM-02 gap and integration convergence",
    })
    save_figure(fig, "atm02d_gap_convergence")

    # Transient evolution
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.1))
    for case_id, description in (
        ("MM", "pulse Max -> after Max"),
        ("BM", "pulse biMax -> after Max"),
        ("MD", "pulse Max -> after Druy"),
    ):
        subset = [row for row in transient_rows if row["case_id"] == case_id]
        time_ms = [float(row["time_s"]) * 1e3 for row in subset]
        axes[0].plot(
            time_ms,
            [float(row["metastable_fraction_of_total"]) for row in subset],
            "o-", ms=3, label=description,
        )
        axes[1].semilogy(
            time_ms,
            [float(row["total_integrated_line_radiance_W_m2_sr"]) for row in subset],
            "o-", ms=3, label=description,
        )
    for axis in axes:
        axis.axvspan(0.0, 1.0, color="#f2c1c1", alpha=0.35)
        axis.axvspan(1.0, 21.0, color="#c1d7f2", alpha=0.25)
        axis.set_xlabel("Time (ms)")
    axes[0].set_ylabel("Metastable 4s fraction of argon")
    axes[0].set_title("Metastable accumulation and afterglow release")
    axes[0].legend(fontsize=7)
    axes[1].set_ylabel(r"Total integrated line radiance ($\mathrm{W\,m^{-2}\,sr^{-1}}$)")
    axes[1].set_title("Time-resolved total line emission")
    axes[1].legend(fontsize=7)
    figures.append({"name": "atm02e_transient", "caption": "ATM-02 EEDF pulse/afterglow transient"})
    save_figure(fig, "atm02e_transient")
    return figures


def main() -> int:
    global OUTPUT_ROOT, ATLAS_DIR
    run_id = uuid4().hex[:12]
    OUTPUT_ROOT = BASE_OUTPUT_ROOT / "runs" / run_id
    if OUTPUT_ROOT.exists():
        raise FileExistsError(f"ATM-02 run directory already exists: {OUTPUT_ROOT}")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=False)
    ATLAS_DIR = OUTPUT_ROOT / "atlas"
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    loaded = repo.load_public_inputs()
    distributions = build_atm02_distributions(BASELINE_TE_EV)
    distribution_rows = [
        {
            "name": spec.name,
            "family": spec.family,
            "mean_energy_eV": spec.mean_energy_eV,
            "equivalent_temperature_eV": spec.equivalent_temperature_eV,
            "parameters_json": json.dumps(spec.parameters, sort_keys=True),
            **distribution_diagnostics(spec.distribution),
        }
        for spec in distributions
    ]
    write_csv(
        OUTPUT_ROOT / "atm02_distributions.csv",
        list(distribution_rows[0].keys()), distribution_rows,
    )
    write_json(OUTPUT_ROOT / "config.json", {
        "run_id": run_id,
        "model_version": ATM02_MODEL_VERSION,
        "evidence_label": ATM02_EVIDENCE_LABEL,
        "reference_temperature_eV": BASELINE_TE_EV,
        "mean_energy_eV": 1.5 * BASELINE_TE_EV,
        "electron_density_m3": ELECTRON_DENSITY_M3,
        "neutral_argon_density_m3": NEUTRAL_DENSITY_M3,
        "line_of_sight_m": LINE_OF_SIGHT_M,
        "wavelength_medium": WavelengthMedium.AIR.value,
        "source_bounds_nm": [745.0, 815.0],
        "gap_conventions": list(GAP_CONVENTIONS),
        "distributions": distribution_rows,
        "source_bindings": [
            {"role": binding.role, "path": binding.path, "sha256": binding.sha256}
            for binding in loaded.source_bindings
        ],
        "atomic_snapshot_id": loaded.atomic_loaded.snapshot.snapshot_id,
        "review_status": "unreviewed",
        "git": git_info(),
    })

    cases, summary_rows, population_rows, line_rows = run_cases(loaded, distributions)
    maxwellian_limit = maxwellian_limit_check(loaded, cases)
    gap_effects = gap_convention_effects(cases)
    integration_rows = run_integration_checks(loaded)
    transient_rows, transient_summary = run_transients(loaded, distributions)

    # Spectra archive for the three atomic-gap baseline distributions.
    selected_cases = [
        case for case in cases
        if case.energy_gap_convention == "atomic_gap"
    ]
    wavelength = np.asarray(selected_cases[0].result.source_wavelength_m, dtype=np.float64)
    for case in selected_cases[1:]:
        if not np.allclose(
            wavelength, np.asarray(case.result.source_wavelength_m, dtype=np.float64),
            rtol=0.0, atol=1e-18,
        ):
            raise ValueError("EEDF baseline source wavelength grids differ")
    np.savez_compressed(
        OUTPUT_ROOT / "atm02_spectra.npz",
        wavelength_m=wavelength,
        **{
            case.distribution_name: np.asarray(
                case.result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64,
            )
            for case in selected_cases
        },
        **{
            case.distribution_name + "_line_ids": np.asarray(
                case.result.intrinsic.transition_ids,
            )
            for case in selected_cases
        },
    )

    # Cross-check analytic line radiances against the canonical spectrum result.
    line_unit_error = 0.0
    for case in cases:
        atomic = loaded.atomic_loaded.snapshot
        populations = {
            level_id: float(value)
            for level_id, value in case.population_by_level_id.items()
        }
        analytic = atomic_line_radiances(
            atomic, populations, line_of_sight_m=LINE_OF_SIGHT_M,
        )
        for key, value in case.line_radiance_by_transition.items():
            line_unit_error = max(
                line_unit_error,
                abs(analytic[key] - value) / max(abs(value), 1.0e-300),
            )

    checks = {
        "maxwellian_limit": maxwellian_limit,
        "distribution_mean_energy_spread_eV": max(
            row["mean_energy_eV"] for row in distribution_rows
        ) - min(row["mean_energy_eV"] for row in distribution_rows),
        "all_coverage_within_limit": all(
            bool(case.coverage["all_channels_within_uncovered_limit"]) for case in cases
        ),
        "max_uncovered_probability": max(
            float(case.coverage["max_uncovered_probability"]) for case in cases
        ),
        "tail_rate_error_bounded_any_case": any(
            bool(case.coverage["tail_rate_error_bounded"]) for case in cases
        ),
        "integration_2001_forward_rate_change_vs_finest": max(
            float(row["forward_rate_change_vs_finest"]) for row in integration_rows
            if row["sample_count"] == 2001.0
        ),
        "integration_4001_forward_rate_change_vs_finest": max(
            float(row["forward_rate_change_vs_finest"]) for row in integration_rows
            if row["sample_count"] == 4001.0
        ),
        "transient_max_conservation_error": max(
            float(item["max_conservation_error"])
            for item in transient_summary["cases"]
        ),
        "transient_min_raw_population_m3": min(
            float(item["min_raw_population_m3"])
            for item in transient_summary["cases"]
        ),
        "line_radiance_unit_consistency_max_relative_error": line_unit_error,
        "case_count": len(cases),
        "transient_case_count": len(transient_summary["cases"]),
        "all_steady_residuals_below_tolerance": all(
            float(row["steady_relative_residual"]) < 1.0e-10 for row in summary_rows
        ),
    }
    verification = {
        "model_version": ATM02_MODEL_VERSION,
        "evidence_label": ATM02_EVIDENCE_LABEL,
        "review_status": "unreviewed",
        "experimental_validation": "not_performed",
        "production_model_approval": "not_granted",
        "checks": checks,
        "gap_convention_effects": gap_effects,
        "maxwellian_limit": maxwellian_limit,
        "integration_convergence": integration_rows,
        "transient_summary": transient_summary,
    }
    write_json(OUTPUT_ROOT / "verification.json", verification)
    write_json(OUTPUT_ROOT / "summary.json", {
        "run_id": run_id,
        "output_root": str(OUTPUT_ROOT.relative_to(ROOT)),
        "case_count": len(cases),
        "distribution_count": len(distributions),
        "baseline_metastable_fraction": next(
            float(row["metastable_4s_fraction_of_total"]) for row in summary_rows
            if row["distribution"] == "maxwellian_reference"
            and row["energy_gap_convention"] == "atomic_gap"
        ),
        "checks": checks,
    })
    figures = make_figures(
        loaded, distributions, cases, summary_rows, transient_rows, integration_rows,
    )
    print(json.dumps({
        "output_root": str(OUTPUT_ROOT.relative_to(ROOT)),
        "case_count": len(cases),
        "figures": len(figures),
        "maxwellian_limit": maxwellian_limit,
        "checks": checks,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
