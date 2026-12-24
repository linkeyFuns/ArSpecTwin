# ruff: noqa: E501
"""Unified Ar I / Ar II collisional-radiative research model (AKD-55).

Research-only; Ar III is retained as a closed boundary. Supports steady fixed-ne and
self-consistent quasi-neutral modes, segmented transient integration, scenario options
(explicit/ADF11-calibrated recombination and FAC 4D/4F ionization), line tables and
instrument-convolved synthetic spectra.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.linalg import expm

from arspectwin.schemas import AtomicLevel, Transition, WavelengthKind, WavelengthMedium
from arspectwin.spectra import compute_physical_broadening
from arspectwin.spectra.broadening import natural_lorentz_hwhm_m, thermal_doppler_sigma_m
from scripts.akd31_radiative_integration import (
    analytic_line_radiance,
    gaussian_fwhm_to_sigma,
    instrument_voigt_spectrum,
    integrate_spectrum,
)
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _component_matrices,
    _line_list,
    _rate_at,
    _solve,
    _solve_quasineutral,
)
from scripts.run_akd31_38_science_convergence import (
    _adf11_bilinear_stage,
    _load_model_context,
)
from scripts.run_akd40_recombination_closure import _load_acd
from scripts.run_akd43_ar2_4d4f_487p99 import _build_fac_4d4f_scenario


class ArIArIICRModel:
    """Research-only unified Ar I/Ar II CR model with explicit scenario separation."""

    def __init__(self) -> None:
        (
            self.old_summary, self.old_root, self.line_rows, self.states, self.target_by_id,
            self.state_ids, self.processes, self.construction_meta, self.ref_solution,
        ) = _load_model_context()
        self.acd = _load_acd()
        self._scenario_cache: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        self._fac_4d4f_cache: list[dict[str, Any]] | None = None

    def _fac_4d4f_processes(self) -> list[dict[str, Any]]:
        if self._fac_4d4f_cache is None:
            self._fac_4d4f_cache, _curves = _build_fac_4d4f_scenario(self.processes, self.target_by_id)
        return self._fac_4d4f_cache

    def _adf11_recomb_processes(self, te: float, ne: float) -> tuple[list[dict[str, Any]], dict[str, float]]:
        """Iteratively scale ATM-01 RR/DR to match ADF11 ACD stage1/2 minus TBR at this Te/ne."""
        key = ("adf11", round(te, 10), round(ne, 6))
        charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
        idx = {sid: i for i, sid in enumerate(self.state_ids)}
        f2, f3 = 1.0, 1.0
        acd1 = _adf11_bilinear_stage(self.acd, 1, te, ne) * 1e-6
        acd2 = _adf11_bilinear_stage(self.acd, 2, te, ne) * 1e-6
        last_variant = None
        for _ in range(12):
            variant = []
            for p in self.processes:
                copied = dict(p)
                if p["group"] in ("ArII_RR_C", "ArII_DR_C"):
                    copied["values"] = tuple(float(v) * f2 for v in p["values"])
                elif p["group"] in ("ArIII_RR_C", "ArIII_DR_C"):
                    copied["values"] = tuple(float(v) * f3 for v in p["values"])
                variant.append(copied)
            solved = _solve(self.state_ids, variant, te=te, ne=ne, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            n2 = float(sum(pops[i] for i, s in enumerate(self.states) if s["species"] == "ArII"))
            n3 = float(sum(pops[i] for i, s in enumerate(self.states) if s["species"] == "ArIII"))
            tbr2 = rrdr2 = tbr3 = rrdr3 = 0.0
            for p in variant:
                if p["kind"] != "recombination":
                    continue
                rate = _rate_at(te, ne, p, 1.0) * float(pops[idx[p["from_state"]]])
                cf = charge[self.target_by_id[p["from_state"]]["species"]]
                ct = charge[self.target_by_id[p["to_state"]]["species"]]
                if cf == 1 and ct == 0:
                    if p["rate_kind"] == "m6/s":
                        tbr2 += rate
                    else:
                        rrdr2 += rate
                elif cf == 2 and ct == 1:
                    if p["rate_kind"] == "m6/s":
                        tbr3 += rate
                    else:
                        rrdr3 += rate
            new_f2 = max(f2 * (acd1 * ne * n2 - tbr2) / max(rrdr2, 1e-300), 0.0) if rrdr2 > 0 else f2
            new_f3 = max(f3 * (acd2 * ne * n3 - tbr3) / max(rrdr3, 1e-300), 0.0) if rrdr3 > 0 else f3
            last_variant = variant
            if abs(new_f2 - f2) <= 1e-9 * max(abs(f2), 1e-12) and abs(new_f3 - f3) <= 1e-9 * max(abs(f3), 1e-12):
                break
            f2, f3 = new_f2, new_f3
        assert last_variant is not None
        self._scenario_cache[key] = last_variant
        return last_variant, {"f_ar2": f2, "f_ar3": f3, "acd1_m3_s": acd1, "acd2_m3_s": acd2}

    def processes_for(
        self, *,
        ionization_scenario: str = "baseline_fac_candidate",
        recombination_scenario: str = "explicit_atm01_candidate",
        te: float = REFERENCE_TE,
        ne: float = REFERENCE_NE,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Return scenario processes; candidate data remain explicitly labeled."""
        if recombination_scenario not in (
            "explicit_atm01_candidate", "adf11_te_calibrated_candidate",
        ):
            raise ValueError(f"unsupported recombination scenario: {recombination_scenario}")
        if ionization_scenario not in ("baseline_fac_candidate", "fac_4d4f_candidate"):
            raise ValueError(f"unsupported ionization scenario: {ionization_scenario}")
        if ionization_scenario == "baseline_fac_candidate":
            base = self.processes
        else:
            base = self._fac_4d4f_processes()
        meta = {
            "ionization_scenario": ionization_scenario,
            "recombination_scenario": recombination_scenario,
            "data_status": "research_candidate_not_production",
        }
        if recombination_scenario == "explicit_atm01_candidate":
            return base, meta
        # For FAC 4D/4F + ADF11 recomb, use the FAC processes as base with TBR rebuilt there.
        variant, recomb_meta = self._adf11_recomb_processes(te, ne)
        if ionization_scenario == "fac_4d4f_candidate":
            # rebuild FAC 4D/4F on top of recomb-calibrated processes
            variant, _ = _build_fac_4d4f_scenario(variant, self.target_by_id)
        meta.update(recomb_meta)
        return variant, meta

    def solve_steady(
        self,
        te_eV: float,
        *,
        ne_m3: float | None = None,
        total_ar_m3: float = REFERENCE_TOTAL_AR,
        mode: str = "fixed_ne",
        ionization_scenario: str = "baseline_fac_candidate",
        recombination_scenario: str = "explicit_atm01_candidate",
    ) -> dict[str, Any]:
        if mode not in ("fixed_ne", "quasineutral"):
            raise ValueError("mode must be fixed_ne or quasineutral")
        ne_eval = REFERENCE_NE if ne_m3 is None else float(ne_m3)
        variant, scenario_meta = self.processes_for(
            ionization_scenario=ionization_scenario,
            recombination_scenario=recombination_scenario, te=te_eV, ne=ne_eval,
        )
        if mode == "fixed_ne":
            if ne_m3 is None:
                raise ValueError("fixed_ne mode requires ne_m3")
            solved = _solve(self.state_ids, variant, te=te_eV, ne=ne_eval, total=total_ar_m3)
            pops = solved["population_m3"]
            electron_density = ne_eval
            is_qn = False
        else:
            components = _component_matrices(self.state_ids, variant, te_eV)
            result = _solve_quasineutral(
                self.states, self.state_ids, components, variant, te=te_eV, total=total_ar_m3,
            )
            if result["status"] != "converged":
                return {
                    "status": result["status"], "mode": mode, "te_eV": te_eV,
                    "total_ar_m3": total_ar_m3, "scenario": scenario_meta,
                }
            pops = result["population_m3"]
            solved = {"relative_residual": result["relative_residual"], "rank": result["constrained_solution_rank"], "matrix": result["matrix"]}
            electron_density = result["electron_density_m3"]
            is_qn = True
        fractions = {
            sp: float(sum(pops[i] for i, s in enumerate(self.states) if s["species"] == sp) / total_ar_m3)
            for sp in ("ArI", "ArII", "ArIII")
        }
        lines = _line_list(self.states, variant, pops)
        return {
            "status": "converged",
            "mode": mode,
            "te_eV": float(te_eV),
            "electron_density_m3": float(electron_density),
            "total_ar_m3": float(total_ar_m3),
            "quasineutral": is_qn,
            "population_m3": {self.state_ids[i]: float(pops[i]) for i in range(len(self.state_ids))},
            "fractions": fractions,
            "relative_residual": float(solved["relative_residual"]),
            "rank": int(solved["rank"]),
            "line_table": lines,
            "scenario": scenario_meta,
        }

    def solve_transient(
        self,
        te_eV: float,
        ne_m3: float,
        times_s: tuple[float, ...],
        *,
        total_ar_m3: float = REFERENCE_TOTAL_AR,
        initial_state_id: str = "ArI:T01",
        ionization_scenario: str = "baseline_fac_candidate",
        recombination_scenario: str = "explicit_atm01_candidate",
        steps_per_interval: int | None = None,
    ) -> dict[str, Any]:
        variant, scenario_meta = self.processes_for(
            ionization_scenario=ionization_scenario,
            recombination_scenario=recombination_scenario, te=te_eV, ne=ne_m3,
        )
        solved = _solve(self.state_ids, variant, te=te_eV, ne=ne_m3, total=total_ar_m3)
        matrix = solved["matrix"]
        y = np.zeros(len(self.state_ids))
        y[self.state_ids.index(initial_state_id)] = total_ar_m3
        rows = []
        for t in times_s:
            steps = steps_per_interval or (1 if t <= 1e-3 else min(200, max(2, int(math.ceil(t / 0.05)))))
            # Restart from initial each requested time for deterministic interval diagnostics.
            y_cur = y.copy()
            step_m = expm(matrix * (t / steps))
            max_pre = 0.0
            for _ in range(steps):
                y_cur = step_m @ y_cur
                mass = float(y_cur.sum())
                if mass <= 0 or not math.isfinite(mass):
                    raise ValueError("transient propagation lost positive mass")
                max_pre = max(max_pre, abs(mass - total_ar_m3) / total_ar_m3)
                y_cur *= total_ar_m3 / mass
            rows.append({
                "time_s": t,
                "steps": steps,
                "pre_projection_max_relative_error": max_pre,
                "mass_relative_error_post_projection": abs(float(y_cur.sum()) - total_ar_m3) / total_ar_m3,
                "fraction_ArI": float(sum(y_cur[i] for i, s in enumerate(self.states) if s["species"] == "ArI") / total_ar_m3),
                "fraction_ArII": float(sum(y_cur[i] for i, s in enumerate(self.states) if s["species"] == "ArII") / total_ar_m3),
                "fraction_ArIII": float(sum(y_cur[i] for i, s in enumerate(self.states) if s["species"] == "ArIII") / total_ar_m3),
                "state_population_m3": {self.state_ids[i]: float(y_cur[i]) for i in range(len(self.state_ids))},
            })
        return {
            "te_eV": te_eV, "ne_m3": ne_m3, "total_ar_m3": total_ar_m3,
            "rows": rows, "scenario": scenario_meta,
        }

    def spectrum_on_grid(
        self,
        steady_result: dict[str, Any],
        wavelength_nm: np.ndarray,
        *,
        instrument_fwhm_nm: float = 0.1,
        los_m: float = 0.05,
        gas_temperature_K: float = 500.0,
    ) -> dict[str, Any]:
        lines = steady_result["line_table"]
        visible = [row for row in lines if 300.0 <= float(row["wavelength_vacuum_nm"]) <= 900.0]
        # Build broadening for visible transitions using existing physical broadening and fallback for ArIII.
        levels_by_id = {}
        for sid, row in self.target_by_id.items():
            levels_by_id[sid] = AtomicLevel(
                level_id=sid, species=str(row["species"]),
                display_name=f"{row['species']} {row['nist_conf']} {row['nist_term']} J={row['nist_j']}",
                energy_eV=float(row["energy_eV"]), degeneracy=int(row["degeneracy"]),
                source_id="akd17-target-states", configuration=str(row["nist_conf"]),
                term=str(row["nist_term"]), j_value=str(row["nist_j"]),
            )
        by_species = defaultdict(list)
        for row in visible:
            by_species[row["species"]].append(row)
        sigma_by_id = {}
        gamma_by_id = {}
        for species, rows in by_species.items():
            transitions = []
            for row in sorted(rows, key=lambda r: str(r["transition_id"])):
                transitions.append(Transition(
                    transition_id=str(row["transition_id"]),
                    upper_level_id=str(row["upper_state_id"]),
                    lower_level_id=str(row["lower_state_id"]),
                    wavelength_nm=float(row["wavelength_vacuum_nm"]),
                    wavelength_medium=WavelengthMedium.VACUUM,
                    wavelength_kind=WavelengthKind.RITZ,
                    einstein_a_s=float(row["einstein_a_s"]),
                    source_id="nist-radiative",
                ))
            trans_tuple = tuple(transitions)
            label = {"ArI": "Ar I", "ArII": "Ar II"}.get(species)
            if label is not None:
                breakdown = compute_physical_broadening(
                    trans_tuple, levels_by_id, wavelength_medium=WavelengthMedium.VACUUM,
                    species=label, gas_temperature_K=gas_temperature_K,
                    neutral_argon_density_m3=float(steady_result["fractions"]["ArI"] * steady_result["total_ar_m3"]),
                    electron_density_m3=float(steady_result["electron_density_m3"]),
                    electron_temperature_eV=float(steady_result["te_eV"]),
                )
                sigmas, gammas = breakdown.gaussian_sigma_m, breakdown.total_lorentz_hwhm_m
            else:
                wl_m = np.array([tr.wavelength_nm * 1e-9 for tr in trans_tuple])
                sigmas = thermal_doppler_sigma_m(wl_m, gas_temperature_K)
                gammas = natural_lorentz_hwhm_m(wl_m, np.array([tr.einstein_a_s for tr in trans_tuple]))
            for tr, sig, gam in zip(trans_tuple, sigmas, gammas, strict=True):
                sigma_by_id[tr.transition_id] = float(sig)
                gamma_by_id[tr.transition_id] = float(gam)
        centers = np.array([float(row["wavelength_vacuum_nm"]) * 1e-9 for row in visible])
        radiances = np.array([analytic_line_radiance(
            float(row["upper_population_m3"]), float(row["einstein_a_s"]),
            float(row["wavelength_vacuum_nm"]) * 1e-9, los_m,
        ) for row in visible])
        sig_phys = np.array([sigma_by_id[str(row["transition_id"])] for row in visible])
        gam_phys = np.array([gamma_by_id[str(row["transition_id"])] for row in visible])
        wavelength_m = np.asarray(wavelength_nm, dtype=np.float64) * 1e-9
        energy_density = instrument_voigt_spectrum(
            wavelength_m, centers, radiances, sig_phys, gam_phys,
            instrument_sigma_m=gaussian_fwhm_to_sigma(instrument_fwhm_nm * 1e-9),
        )
        photon_density = energy_density * wavelength_m / (PLANCK * SPEED_OF_LIGHT)
        return {
            "wavelength_nm": np.asarray(wavelength_nm, dtype=np.float64),
            "energy_radiance_W_m2_sr_m": energy_density,
            "photon_radiance_photons_m2_sr_s_m": photon_density,
            "integrated_energy_radiance_W_m2_sr": integrate_spectrum(wavelength_m, energy_density),
            "analytic_line_sum_W_m2_sr": float(sum(radiances)),
            "instrument_fwhm_nm": instrument_fwhm_nm,
            "visible_line_count": len(visible),
        }

    def line_products(self, steady_result: dict[str, Any], los_m: float = 0.05) -> list[dict[str, Any]]:
        rows = []
        for row in steady_result["line_table"]:
            wl_m = float(row["wavelength_vacuum_nm"]) * 1e-9
            energy = float(row["line_radiance_W_m2_sr"])
            photon = energy * wl_m / (PLANCK * SPEED_OF_LIGHT)
            rows.append({
                "species": row["species"],
                "transition_id": row["transition_id"],
                "wavelength_vacuum_nm": float(row["wavelength_vacuum_nm"]),
                "upper_population_m3": float(row["upper_population_m3"]),
                "einstein_a_s": float(row["einstein_a_s"]),
                "energy_radiance_W_m2_sr": energy,
                "photon_radiance_photons_m2_sr_s": photon,
                "line_of_sight_m": los_m,
            })
        return rows
