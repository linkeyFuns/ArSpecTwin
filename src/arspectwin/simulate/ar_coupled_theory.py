"""ATM-01 Ar I/Ar II 23-state coupled theoretical model and calculation preset.

All rates in this module are explicitly declared parameterized theoretical
hypotheses, not measured argon collision data. Representative atomic level
energies and wavelengths are stored in an origin='synthetic' snapshot with
separate per-process source records. Reuses the canonical coupled-CR solver,
forward/timeline services and atomic CR spectrum without adding a solver.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from math import exp, pi, sqrt
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_constant
from scipy.constants import m_e as electron_mass

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
    KineticSpecies,
    ProcessKind,
)
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
)
from arspectwin.kinetics.coupled_cr import (
    Boundary,
    CoupledCRSystem,
    build_coupled_cr_system,
    evolve_coupled_cr,
    quasineutral_electron_density,
    solve_coupled_cr_steady,
)
from arspectwin.kinetics.electron_average import (
    average_excitation_rate,
    maxwellian_reference,
)
from arspectwin.kinetics.maxwellian_network import maxwellian_deexcitation_coefficient
from arspectwin.kinetics.ngfsrdw_stepwise import average_ngfsrdw_maxwellian
from arspectwin.kinetics.system import steady_state_residual
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.ar_aligned_atomic import (
    ALIGNED_MIXING_PAIRS,
    ALIGNED_NEUTRAL_LEVELS,
    ALIGNED_NEUTRAL_TRANSITIONS,
    ALIGNED_RESONANCE_DECAYS,
    ALIGNED_STEPWISE_PAIRS,
    aligned_nist_source_record,
)
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.simulate.coupled_cr_experiment import CoupledCRExperimentSpec
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum

FloatArray = NDArray[np.float64]

ATM01_PRESET_ID = "atm01_ar_coupled_23state"
ATM01_MODEL_VERSION = "atm01-aligned-assumptions/2.0.0"
ATM01_SOURCE_ID = "atm01-hypothesis-atomic-structure"
ATM01_EVIDENCE_LABEL = (
    "parameterized_theoretical_hypothesis; synthetic E2/E3; "
    "not measured argon kinetics; not production approved"
)
ATM01_ASSUMPTION_NOTE = (
    "parameterized theoretical hypothesis; not measured argon collision data"
)
ATM01_P1_PRESET_ID = "atm01_ar_coupled_23state_lxcat_p1"
ATM01_P1_MODEL_VERSION = "atm01-aligned-assumptions/3.0.0"
ATM01_P1_EVIDENCE_LABEL = (
    "owner-approved P1 hybrid E3 preset: Ar I excitation/de-excitation from local "
    "LXCat Puech/NGFSRDW (zero_onset, keep_first); ionization/TBR/RR/DR and Ar II "
    "remain synthetic hypotheses; independent scientific review pending; "
    "restricted local source data not admitted/released"
)
AR_I_RATE_SOURCE = Literal["synthetic", "lxcat_puech_ngfsrdw"]
_LXCAT_PUECH_SOURCE_ID = "lxcat-puech-ar-20260911"
_LXCAT_NGFSRDW_STEPWISE_SOURCE_ID = "lxcat-ngfsrdw-ar-stepwise-20261203"
_LXCAT_NGFSRDW_MIXING_SOURCE_ID = "lxcat-ngfsrdw-ar-mixing-20261203"


class P1LxcatSourceUnavailableError(RuntimeError):
    """Raised when local Puech/NGFSRDW v0.2.0 source files are unavailable."""


HC_NM_EV = 1239.841984
_TE_GRID = tuple(round(0.5 + 0.25 * index, 6) for index in range(23))
_TE_MIN_EV = 1.0
_TE_MAX_EV = 4.5
_NE_MIN_M3 = 1.0e15
_NE_MAX_M3 = 1.0e22
_IONIZATION_ENERGY_EV = 15.7596119
_AR_II_G2_EXCITATION_EV = 0.177493
_AR_III_LOSS_BRANCH_G1 = 0.65


@dataclass(frozen=True)
class ATM01Assumptions:
    """Controllable multipliers and reference functions for the 23-state model."""

    excitation_scale: float = 1.0
    stepwise_excitation_scale: float = 1.0
    ionization_scale: float = 1.0
    stepwise_ionization_scale: float = 1.0
    rr_scale: float = 1.0
    dr_scale: float = 1.0
    tbr_scale: float = 1.0
    tbr_mode: Literal["detailed_balance", "independent_scale"] = "detailed_balance"
    charge_coupling_scale: float = 1.0
    mixing_scale: float = 1.0
    ar2_collision_scale: float = 1.0
    excitation_k0: float = 2.5e-15
    stepwise_excitation_k0: float = 4.0e-15
    mixing_k0: float = 1.5e-15
    ionization_k0: float = 3.0e-16
    stepwise_ionization_k0: float = 4.0e-16
    rr_k0: float = 2.5e-18
    dr_k0: float = 3.0e-19
    ar2_collision_k0: float = 3.0e-15
    dr_peak_eV: float = 1.8
    dr_width_eV: float = 0.9
    rr_temperature_exponent: float = -0.5
    beta_1s4: float = 0.01
    beta_1s2: float = 0.1
    ar_ii_4s_decay_a_s: float = 1.0e8
    ion_branch_g2: float = 0.35
    electron_temperature_reference_eV: float = 2.0

    def validated(self) -> ATM01Assumptions:
        scales = (
            self.excitation_scale,
            self.stepwise_excitation_scale,
            self.mixing_scale,
            self.ionization_scale,
            self.stepwise_ionization_scale,
            self.rr_scale,
            self.dr_scale,
            self.tbr_scale,
            self.ar2_collision_scale,
            self.charge_coupling_scale,
        )
        positive = scales + (
            self.excitation_k0,
            self.stepwise_excitation_k0,
            self.mixing_k0,
            self.ionization_k0,
            self.stepwise_ionization_k0,
            self.rr_k0,
            self.dr_k0,
            self.ar2_collision_k0,
            self.dr_peak_eV,
            self.dr_width_eV,
            self.ar_ii_4s_decay_a_s,
            self.electron_temperature_reference_eV,
        )
        if any(not np.isfinite(value) or value <= 0.0 for value in positive):
            raise ValueError("ATM-01 scales, k0 values and widths must be positive and finite")
        if not np.isfinite(self.rr_temperature_exponent):
            raise ValueError("rr_temperature_exponent must be finite")
        if not 0.0 < self.ion_branch_g2 < 1.0:
            raise ValueError("ion_branch_g2 must lie strictly between zero and one")
        if not 0.0 < self.beta_1s4 <= 1.0 or not 0.0 < self.beta_1s2 <= 1.0:
            raise ValueError("resonance escape factors beta_1s4/beta_1s2 must lie in (0, 1]")
        if self.tbr_mode not in ("detailed_balance", "independent_scale"):
            raise ValueError("tbr_mode must be detailed_balance or independent_scale")
        if self.tbr_mode == "detailed_balance" and self.tbr_scale != 1.0:
            raise ValueError(
                "detailed_balance TBR mode forbids independent tbr_scale != 1; "
                "set tbr_mode='independent_scale' explicitly for sensitivity multiplier scans"
            )
        return self

    def payload(self) -> dict[str, Any]:
        data = dataclasses.asdict(self)
        data.update({
            "model_version": ATM01_MODEL_VERSION,
            "evidence_label": ATM01_EVIDENCE_LABEL,
            "rate_formulas": {
                "excitation": (
                    "k_exc(T)=alpha_exc*k0_exc*sqrt(T/Tref)*exp(-dE/T); "
                    "k_dexc(T)=(g_l/g_u)*k_exc(T)*exp(dE/T); 14 ground channels"
                ),
                "stepwise_excitation": (
                    "all 34 allowed 4s->4p pairs: k_step(T)=alpha_step*k0_step*"
                    "sqrt(T/Tref)*exp(-dE/T); reverse by detailed balance"
                ),
                "mixing_excitation": (
                    "all 6 4s pair channels: k_mix(T)=alpha_mix*k0_mix*sqrt(T/Tref)*"
                    "exp(-dE/T); reverse by detailed balance"
                ),
                "ionization": (
                    "10 branch channels: k_ion(T)=charge_scale*alpha_ion*k0_ion*"
                    "branch*sqrt(T/Tref)*exp(-chi_channel/T)"
                ),
                "radiative_recombination": (
                    "k_rr(T)=alpha_rr*k0_rr*(T/Tref)^exponent; "
                    "explicit independent recombination hypothesis"
                ),
                "dielectronic_recombination": (
                    "k_dr(T)=alpha_dr*k0_dr*"
                    "exp(-0.5*((sqrt(T)-sqrt(Tpeak))/width)^2); independent DR hypothesis"
                ),
                "three_body_recombination_detailed_balance": (
                    "mode=detailed_balance: k_tbr(T)=charge_scale*alpha_ion*k0_ion*"
                    "branch*sqrt(T/Tref)*g_ArI/(2*g_ArII)*"
                    "(2*pi*m_e*e*T/h^2)^(-3/2); exp(chi/T) cancels forward exp(-chi/T); "
                    "paired one-to-one with all 10 ionization channels; tbr_scale must be 1"
                ),
                "three_body_recombination_independent_scale": (
                    "mode=independent_scale: k_tbr(T)=charge_scale*tbr_scale*branch*"
                    "k0_ion_nominal*sqrt(T/Tref)*g_ArI/(2*g_ArII)*"
                    "(2*pi*m_e*e*T/h^2)^(-3/2); independent non-strict sensitivity mode "
                    "decoupled from ionization_scale"
                ),
                "ar_ii_collisions": (
                    "k_exc(T)=alpha_ArII*k0_ArII*sqrt(T/Tref)*exp(-dE/T); "
                    "reverse by detailed balance; no Ar II cross section (hypothesis)"
                ),
            },
            "temperature_grid_eV": list(_TE_GRID),
            "temperature_applicability_eV": [_TE_MIN_EV, _TE_MAX_EV],
            "density_applicability_m3": [_NE_MIN_M3, _NE_MAX_M3],
            "total_argon_inventory_m3_default": 1.0e18,
            "radiative_assumptions": {
                "ar_i_4p_4s": (
                    "29 branches aligned with the public M2 15-state snapshot: "
                    "NIST ASD 5.12 Ar I energies and Einstein A reference values"
                ),
                "ar_i_resonance_4s_to_g": (
                    "effective escape factors beta_1s4/beta_1s2 times NIST resonance A "
                    "for 4s2/4s4; metastables 4s1/4s3 do not decay"
                ),
                "ar_ii_4p_4s": "representative visible Ar II line probabilities, synthetic",
                "ar_ii_4s_to_g": "representative UV decay probabilities, synthetic",
            },
            "neutral_topology_alignment": {
                "states": "Ar I ground + 4x4s + 10x4p = 15, aligned with M2 15-state",
                "ground_channels": 14,
                "stepwise_pairs": 34,
                "mixing_pairs": 6,
                "radiative_branches": 29,
                "resonance_decay_branches": 2,
                "nist_source_id": "nist-asd-5.12-Ar-I-2026-09-11",
            },
            "atomic_structure_note": (
                "Ar I 15-state energies and 29 radiative A values are aligned with the "
                "existing public NIST ASD 5.12/M2 snapshot reference data. Ar II 8-state "
                "energies/A and all electron collision/recombination rates are explicit "
                "parameterized theoretical assumptions. The dataset carries origin='synthetic' "
                "and no admission receipt."
            ),
        })
        return data


def _source_hash(key: str, formula: str) -> str:
    return "sha256:" + hashlib.sha256(f"{key}|{formula}".encode()).hexdigest()


def _applicability(formula: str) -> KineticApplicability:
    return KineticApplicability(
        temperature_min_eV=_TE_MIN_EV,
        temperature_max_eV=_TE_MAX_EV,
        density_min_m3=_NE_MIN_M3,
        density_max_m3=_NE_MAX_M3,
        electron_distribution="maxwellian",
        note=f"{ATM01_ASSUMPTION_NOTE}; {formula}",
    )


def _process(
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: ProcessKind,
    values: Sequence[float],
    *,
    formula: str,
    mechanism: str | None = None,
    quantity: str = "maxwellian_rate",
    unit: str = "m3/s",
) -> tuple[KineticProcess, SourceRecord]:
    source_id = "atm01-hyp-" + hashlib.sha256(process_id.encode("utf-8")).hexdigest()[:16]
    record = SourceRecord(
        source_id=source_id,
        source_version=ATM01_MODEL_VERSION,
        access_date=date(2026, 12, 22),
        source_hash=_source_hash(process_id, formula),
        license_status=LicenseStatus.REVIEWED,
    )
    process = KineticProcess.model_validate({
        "process_id": process_id,
        "from_level_id": from_level_id,
        "to_level_id": to_level_id,
        "kind": kind,
        "recombination_mechanism": mechanism,
        "quantity": quantity,
        "unit": unit,
        "axis": "electron_temperature_eV",
        "grid_eV": _TE_GRID,
        "density_grid_m3": (),
        "values": tuple(float(value) for value in values),
        "source_id": source_id,
        "applicability": _applicability(formula),
    })
    return process, record


def _level_definitions() -> list[tuple[str, str, float, int, str, str]]:
    """Return (level_id, species_id, energy_eV, degeneracy, configuration, display)."""
    levels: list[tuple[str, str, float, int, str, str]] = [
        ("ArI:g", "ArI", 0.0, 1, "3p6", "Ar I 3p6 1S0 ground"),
        ("ArI:4s1", "ArI", 11.54835442, 5, "3p5.4s", "Ar I 4s1 (1s5 metastable)"),
        ("ArI:4s2", "ArI", 11.62359272, 3, "3p5.4s", "Ar I 4s2 (1s4 resonance)"),
        ("ArI:4s3", "ArI", 11.72316039, 1, "3p5.4s", "Ar I 4s3 (1s3 metastable)"),
        ("ArI:4s4", "ArI", 11.82807116, 3, "3p5.4s", "Ar I 4s4 (1s2 resonance)"),
    ]
    # Representative Ar I 4p anchor energies, ordered 2p10..2p1.
    ar_i_4p = (
        (12.90701530, 3, "2p10"),
        (13.07571571, 7, "2p9"),
        (13.09487256, 5, "2p8"),
        (13.15314387, 3, "2p7"),
        (13.17177770, 5, "2p6"),
        (13.27303810, 1, "2p5"),
        (13.28263902, 3, "2p4"),
        (13.30222747, 5, "2p3"),
        (13.32785705, 3, "2p2"),
        (13.47988682, 1, "2p1"),
    )
    levels.extend(
        (f"ArI:4p{index + 1}", "ArI", energy, degeneracy, "3p5.4p", f"Ar I 4p{index + 1} ({name})")
        for index, (energy, degeneracy, name) in enumerate(ar_i_4p)
    )
    levels.extend([
        ("ArII:g1", "ArII", 0.0, 4, "3p5", "Ar II 3p5 2P3/2 ground"),
        ("ArII:g2", "ArII", 0.177493, 2, "3p5", "Ar II 3p5 2P1/2"),
        ("ArII:4s1", "ArII", 13.480, 4, "3p5.4s", "Ar II 4s1 representative"),
        ("ArII:4s2", "ArII", 16.640, 6, "3p5.4s", "Ar II 4s2 representative"),
        ("ArII:4s3", "ArII", 16.660, 4, "3p5.4s", "Ar II 4s3 representative"),
    ])
    ar_ii_4p = (
        (13.480 + HC_NM_EV / 476.487, 6, "visible 476.487 nm family"),
        (16.640 + HC_NM_EV / 480.602, 6, "visible 480.602 nm family"),
        (16.660 + HC_NM_EV / 487.986, 4, "visible 487.986 nm family"),
    )
    for index, (energy, degeneracy, note) in enumerate(ar_ii_4p):
        levels.append((
            f"ArII:4p{index + 1}", "ArII", energy, degeneracy, "3p5.4p",
            f"Ar II 4p{index + 1} ({note})",
        ))
    return levels


def _transition(
    transition_id: str,
    upper_id: str,
    lower_id: str,
    levels: Mapping[str, tuple[float, int]],
    einstein_a_s: float,
    atomic_source: SourceRecord,
    *,
    label: str,
) -> Transition:
    upper_energy, _ = levels[upper_id]
    lower_energy, _ = levels[lower_id]
    delta = upper_energy - lower_energy
    if delta <= 0.0:
        raise ValueError(f"transition {transition_id} requires upper energy above lower")
    return Transition(
        transition_id=transition_id,
        upper_level_id=upper_id,
        lower_level_id=lower_id,
        wavelength_nm=HC_NM_EV / delta,
        wavelength_medium=WavelengthMedium.VACUUM,
        einstein_a_s=float(einstein_a_s),
        source_id=atomic_source.source_id,
        line_reference=label,
    )


def _excitation_values(
    delta_e: float,
    k0: float,
    scale: float,
    reference_temperature: float,
) -> tuple[float, ...]:
    return tuple(
        scale * k0 * sqrt(te / reference_temperature) * exp(-delta_e / te)
        for te in _TE_GRID
    )


def _deexcitation_values(
    delta_e: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
    k0: float,
    scale: float,
    reference_temperature: float,
) -> tuple[float, ...]:
    ratio = lower_degeneracy / upper_degeneracy
    return tuple(
        ratio * scale * k0 * sqrt(te / reference_temperature)
        for te in _TE_GRID
    )


def _rr_values(k0: float, scale: float, exponent: float, t_ref: float) -> tuple[float, ...]:
    return tuple(scale * k0 * (te / t_ref) ** exponent for te in _TE_GRID)


def _dr_values(k0: float, scale: float, peak: float, width: float) -> tuple[float, ...]:
    return tuple(
        scale * k0 * exp(-0.5 * ((sqrt(te) - sqrt(peak)) / width) ** 2)
        for te in _TE_GRID
    )


def _saha_inverse_factor(
    threshold_eV: float, degeneracy_lower: int, degeneracy_upper: int,
) -> tuple[float, ...]:
    values: list[float] = []
    for te in _TE_GRID:
        thermal_inverse_m3 = (
            2.0 * pi * electron_mass * elementary_charge * te / (planck_constant ** 2)
        ) ** 1.5
        factor = (
            degeneracy_lower
            / (2.0 * degeneracy_upper)
            * exp(threshold_eV / te)
            / thermal_inverse_m3
        )
        values.append(float(factor))
    return tuple(values)


def _tbr_from_ionization(
    threshold_eV: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
    k0: float,
    scale: float,
    t_ref: float,
) -> tuple[float, ...]:
    forward_shape = tuple(
        scale * k0 * sqrt(te / t_ref) * exp(-threshold_eV / te) for te in _TE_GRID
    )
    factors = _saha_inverse_factor(threshold_eV, lower_degeneracy, upper_degeneracy)
    # The exp(-chi/T) in the forward shape cancels exp(+chi/T) in the Saha factor.
    return tuple(rate_si * factor for rate_si, factor in zip(forward_shape, factors, strict=True))


def build_atm01_dataset(
    assumptions: ATM01Assumptions | None = None,
    *,
    ar_i_rate_source: AR_I_RATE_SOURCE = "synthetic",
    onset_policy: Literal["zero_onset", "clipped_table"] = "zero_onset",
    project_root: Path | None = None,
) -> AtomicKineticDataset:
    """Build the aligned 23-state dataset (baseline synthetic or P1 LXCat hybrid)."""

    if ar_i_rate_source == "synthetic":
        return build_aligned_atm01_dataset(assumptions)
    if ar_i_rate_source == "lxcat_puech_ngfsrdw":
        return build_aligned_atm01_dataset_p1(
            assumptions, onset_policy=onset_policy, project_root=project_root,
        )
    raise ValueError(f"unsupported ar_i_rate_source: {ar_i_rate_source!r}")


def atm01_process_ids(dataset: AtomicKineticDataset) -> tuple[str, ...]:
    return tuple(process.process_id for process in dataset.processes)


def atm01_radiative_ids(
    dataset: AtomicKineticDataset, *, include_resonance: bool = True,
) -> tuple[str, ...]:
    return tuple(
        transition.transition_id for transition in dataset.snapshot.transitions
        if include_resonance or ":resonance_escape" not in transition.transition_id
    )


def select_atm01_channels(
    dataset: AtomicKineticDataset,
    *,
    include_stepwise_excitation: bool = True,
    include_mixing: bool = True,
    include_stepwise_ionization: bool = True,
    include_rr: bool = True,
    include_dr: bool = True,
    include_tbr: bool = True,
    include_ar2_collisions: bool = True,
    include_resonance_escape: bool = True,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    process_ids: list[str] = []
    for process in dataset.processes:
        pid = process.process_id
        if not include_stepwise_excitation and (
            (pid.startswith("exc:I:ArI:4s") and "->ArI:4p" in pid)
            or pid.startswith("deexc:I:ArI:4p")
        ):
            continue
        if not include_mixing and (
            (pid.startswith("exc:I:ArI:4s") and "->ArI:4s" in pid)
            or (pid.startswith("deexc:I:ArI:4s") and "->ArI:4s" in pid)
        ):
            continue
        if not include_stepwise_ionization and pid.startswith("ion:I:ArI:4s"):
            continue
        if not include_rr and pid.startswith("rr:"):
            continue
        if not include_dr and pid.startswith("dr:"):
            continue
        if not include_tbr and pid.startswith("tbr:"):
            continue
        if not include_ar2_collisions and pid.startswith(("exc:II:", "deexc:II:")):
            continue
        process_ids.append(pid)
    radiative_ids = atm01_radiative_ids(
        dataset, include_resonance=include_resonance_escape,
    )
    return tuple(process_ids), radiative_ids


def build_atm01_network(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    process_ids: tuple[str, ...] | None = None,
    radiative_ids: tuple[str, ...] | None = None,
    boundary: Boundary = "closed",
    source_m3_s: Mapping[str, float] | None = None,
    loss_s: Mapping[str, float] | None = None,
) -> CoupledCRSystem:
    return build_coupled_cr_system(
        dataset,
        process_ids=atm01_process_ids(dataset) if process_ids is None else process_ids,
        radiative_ids=atm01_radiative_ids(dataset) if radiative_ids is None else radiative_ids,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        boundary=boundary,
        source_m3_s=source_m3_s,
        loss_s=loss_s,
    )


def _relative_steady_residual(network: CoupledCRSystem, population: FloatArray) -> float:
    system = network.system
    residual = steady_state_residual(system, population)
    scale = max(
        float(np.linalg.norm(system.source_m3_s)),
        float(np.linalg.norm(system.matrix_s, ord=2) * np.linalg.norm(population)),
        np.finfo(np.float64).tiny,
    )
    value = float(np.linalg.norm(residual) / scale)
    if not np.isfinite(value):
        raise ValueError("non-finite steady residual")
    return value


@dataclass(frozen=True)
class ATM01SteadyResult:
    state_ids: tuple[str, ...]
    charge_by_state: tuple[int, ...]
    population_m3: FloatArray
    residual_relative: float
    conservation_relative_error: float
    ar_i_fraction: float
    ar_ii_fraction: float
    mean_charge: float
    quasineutral_electron_density_m3: float
    network: CoupledCRSystem


def solve_atm01_steady(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    total_argon_m3: float = 1.0e18,
    process_ids: tuple[str, ...] | None = None,
    radiative_ids: tuple[str, ...] | None = None,
) -> ATM01SteadyResult:
    if not np.isfinite(total_argon_m3) or total_argon_m3 <= 0.0:
        raise ValueError("total_argon_m3 must be positive and finite")
    network = build_atm01_network(
        dataset,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
    )
    population = solve_coupled_cr_steady(network, totals_m3={"Ar": total_argon_m3})
    residual = _relative_steady_residual(network, population)
    conservation = abs(float(population.sum()) - total_argon_m3) / total_argon_m3
    charge_by_state = network.charge_by_state
    ar_i_fraction = float(
        sum(value for value, q in zip(population, charge_by_state, strict=True) if q == 0)
    ) / total_argon_m3
    ar_ii_fraction = float(
        sum(value for value, q in zip(population, charge_by_state, strict=True) if q == 1)
    ) / total_argon_m3
    mean_charge = float(sum(
        value * q for value, q in zip(population, charge_by_state, strict=True)
    )) / total_argon_m3
    return ATM01SteadyResult(
        state_ids=network.system.state_ids,
        charge_by_state=charge_by_state,
        population_m3=population,
        residual_relative=residual,
        conservation_relative_error=conservation,
        ar_i_fraction=ar_i_fraction,
        ar_ii_fraction=ar_ii_fraction,
        mean_charge=mean_charge,
        quasineutral_electron_density_m3=quasineutral_electron_density(network, population),
        network=network,
    )


def independent_dense_steady_solution(
    network: CoupledCRSystem,
    *,
    total_argon_m3: float,
) -> tuple[FloatArray, float]:
    """Independent dense least-squares solve of M n=0 with sum(n)=N_Ar."""

    system = network.system
    matrix = np.asarray(system.matrix_s, dtype=np.float64)
    constraint = np.ones((1, matrix.shape[1]), dtype=np.float64)
    rhs_residual = np.zeros(matrix.shape[0], dtype=np.float64)
    augmented = np.vstack((matrix, constraint))
    rhs = np.concatenate((rhs_residual, np.asarray([total_argon_m3], dtype=np.float64)))
    solution, _, _, _ = np.linalg.lstsq(augmented, rhs, rcond=None)
    residual = float(
        np.linalg.norm(matrix @ solution) / max(
            np.linalg.norm(matrix, ord=2) * np.linalg.norm(solution), 1e-300,
        )
    )
    return solution, residual


def atm01_line_table(
    dataset: AtomicKineticDataset,
    state_ids: Sequence[str],
    population_m3: ArrayLike,
    *,
    line_of_sight_m: float,
    wavelength_medium: WavelengthMedium = WavelengthMedium.VACUUM,
) -> list[dict[str, Any]]:
    """Compute optically thin integrated line radiances for every model transition."""

    levels = {level.level_id: level for level in dataset.snapshot.levels}
    species_by_id = {
        item.species_id: ("ArI" if item.charge == 0 else "ArII")
        for item in dataset.species
    }
    population_values = [float(value) for value in np.asarray(population_m3, dtype=np.float64)]
    population_by_id = dict(zip(state_ids, population_values, strict=True))
    rows: list[dict[str, Any]] = []
    for transition in dataset.snapshot.transitions:
        upper = levels[transition.upper_level_id]
        upper_species = species_by_id[upper.species]
        population = float(population_by_id[transition.upper_level_id])
        wavelength_m = transition.wavelength_nm * 1e-9
        photon_energy = planck_constant * 299792458.0 / wavelength_m
        radiance = (
            population * line_of_sight_m * transition.einstein_a_s
            * photon_energy / (4.0 * pi)
        )
        rows.append({
            "transition_id": transition.transition_id,
            "species": upper_species,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "wavelength_nm": float(transition.wavelength_nm),
            "wavelength_m": wavelength_m,
            "wavelength_medium": wavelength_medium.value,
            "einstein_a_s": float(transition.einstein_a_s),
            "upper_population_m3": population,
            "integrated_line_radiance_W_m2_sr": radiance,
            "data_identity": "parameterized_theoretical_hypothesis",
            "evidence_level": "E2/E3",
        })
    return rows


@dataclass(frozen=True)
class ATM01SpectrumSet:
    wavelength_m: FloatArray
    ar_i: AtomicCRSpectrum
    ar_ii: AtomicCRSpectrum
    mixed: AtomicCRSpectrum
    transition_ids_ar_i: tuple[str, ...]
    transition_ids_ar_ii: tuple[str, ...]


def compute_atm01_spectra(
    dataset: AtomicKineticDataset,
    state_ids: Sequence[str],
    population_m3: ArrayLike,
    wavelength_m: Sequence[float] | FloatArray,
    *,
    line_of_sight_m: float = 0.05,
    gaussian_sigma_m: float = 0.04e-9,
    lorentz_hwhm_m: float = 0.01e-9,
    wavelength_medium: WavelengthMedium = WavelengthMedium.VACUUM,
) -> ATM01SpectrumSet:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    species_by_id = {
        item.species_id: ("ArI" if item.charge == 0 else "ArII")
        for item in dataset.species
    }
    ar_i_transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if species_by_id[levels[transition.upper_level_id].species] == "ArI"
    )
    ar_ii_transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if species_by_id[levels[transition.upper_level_id].species] == "ArII"
    )
    all_transitions = ar_i_transitions + ar_ii_transitions
    population_values = [float(value) for value in np.asarray(population_m3, dtype=np.float64)]
    population_by_level = dict(zip(state_ids, population_values, strict=True))
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    mixed = atomic_cr_spectrum(
        dataset.snapshot, all_transitions, wavelength,
        population_by_level_m3=population_by_level,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        wavelength_medium=wavelength_medium,
    )
    ar_i = atomic_cr_spectrum(
        dataset.snapshot, ar_i_transitions, wavelength,
        population_by_level_m3=population_by_level,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        wavelength_medium=wavelength_medium,
    )
    ar_ii = atomic_cr_spectrum(
        dataset.snapshot, ar_ii_transitions, wavelength,
        population_by_level_m3=population_by_level,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        wavelength_medium=wavelength_medium,
    )
    return ATM01SpectrumSet(
        wavelength_m=wavelength,
        ar_i=ar_i,
        ar_ii=ar_ii,
        mixed=mixed,
        transition_ids_ar_i=tuple(t.transition_id for t in ar_i_transitions),
        transition_ids_ar_ii=tuple(t.transition_id for t in ar_ii_transitions),
    )


def solve_atm01_truncation_loss(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    total_argon_reference_m3: float = 1.0e18,
    ar_iii_rate_coefficient_m3_s: float = 0.0,
) -> dict[str, float]:
    """Synthetic Ar III boundary check via an open 23-state reactor loss channel."""

    if ar_iii_rate_coefficient_m3_s < 0.0:
        raise ValueError("Ar III loss coefficient must be nonnegative")
    loss_frequency = ar_iii_rate_coefficient_m3_s * electron_density_m3
    source_rate = total_argon_reference_m3 / 10.0
    if loss_frequency == 0.0:
        closed = solve_atm01_steady(
            dataset,
            electron_temperature_eV=electron_temperature_eV,
            electron_density_m3=electron_density_m3,
            total_argon_m3=total_argon_reference_m3,
        )
        ar_i = closed.population_m3[0] + float(np.sum(closed.population_m3[1:15]))
        ar_ii = float(np.sum(closed.population_m3[15:]))
        return {
            "total_retained_m3": total_argon_reference_m3,
            "ar_i_fraction_of_retained": closed.ar_i_fraction,
            "ar_ii_fraction_of_retained": closed.ar_ii_fraction,
            "normalized_ar_i_density_m3": ar_i,
            "normalized_ar_ii_density_m3": ar_ii,
            "source_rate_m3_s": 0.0,
            "ar_iii_loss_flux_m3_s": 0.0,
            "ar_iii_loss_flux_closure_relative_error": 0.0,
            "loss_frequency_s": 0.0,
        }
    network = build_atm01_network(
        dataset,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        boundary="open",
        source_m3_s={"ArI:g": source_rate},
        loss_s={
            "ArII:g1": _AR_III_LOSS_BRANCH_G1 * loss_frequency,
            "ArII:g2": (1.0 - _AR_III_LOSS_BRANCH_G1) * loss_frequency,
        },
    )
    population = solve_coupled_cr_steady(network)
    total = float(population.sum())
    charge = network.charge_by_state
    ar_i = float(sum(v for v, q in zip(population, charge, strict=True) if q == 0))
    ar_ii = float(sum(v for v, q in zip(population, charge, strict=True) if q == 1))
    state_index = {
        state_id: index for index, state_id in enumerate(network.system.state_ids)
    }
    loss_flux = (
        _AR_III_LOSS_BRANCH_G1 * loss_frequency
        * float(population[state_index["ArII:g1"]])
        + (1.0 - _AR_III_LOSS_BRANCH_G1) * loss_frequency
        * float(population[state_index["ArII:g2"]])
    )
    closure_error = abs(loss_flux - source_rate) / source_rate
    return {
        "total_retained_m3": total,
        "ar_i_fraction_of_retained": ar_i / total if total > 0.0 else 0.0,
        "ar_ii_fraction_of_retained": ar_ii / total if total > 0.0 else 0.0,
        "normalized_ar_i_density_m3": (
            ar_i / total * total_argon_reference_m3 if total > 0 else 0.0
        ),
        "normalized_ar_ii_density_m3": (
            ar_ii / total * total_argon_reference_m3 if total > 0 else 0.0
        ),
        "source_rate_m3_s": source_rate,
        "ar_iii_loss_flux_m3_s": loss_flux,
        "ar_iii_loss_flux_closure_relative_error": closure_error,
        "loss_frequency_s": loss_frequency,
    }


def long_time_limit_check(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    total_argon_m3: float = 1.0e18,
    duration_s: float = 60.0,
    max_segment_s: float = 0.01,
    process_ids: tuple[str, ...] | None = None,
    radiative_ids: tuple[str, ...] | None = None,
) -> dict[str, float]:
    """Approach the steady state with the canonical matrix exponential.

    The stiff radiative rates (~1e8 s-1) make one monolithic expm step to tens of
    seconds lose column-sum conservation at the engine's 1e-10 guard. The
    propagation is therefore split into short canonical ``evolve_coupled_cr``
    segments; the tiny roundoff drift is projected back onto the conserved total
    between segments. No rate or physical closure is changed.
    """

    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        total_argon_m3=total_argon_m3,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
    )
    if not np.isfinite(max_segment_s) or max_segment_s <= 0.0:
        raise ValueError("max_segment_s must be positive and finite")
    segments = max(1, int(round(duration_s / max_segment_s)))
    dt = duration_s / segments
    population = np.zeros(steady.population_m3.shape[0], dtype=np.float64)
    population[0] = total_argon_m3
    worst_conservation_error = 0.0
    for _ in range(segments):
        population = evolve_coupled_cr(population, ((steady.network, dt),))[-1]
        worst_conservation_error = max(
            worst_conservation_error,
            abs(float(population.sum()) - total_argon_m3) / total_argon_m3,
        )
        population = population * (total_argon_m3 / float(population.sum()))
    relative_difference = float(
        np.linalg.norm(population - steady.population_m3)
        / max(float(np.linalg.norm(steady.population_m3)), 1e-300)
    )
    return {
        "duration_s": duration_s,
        "max_segment_s": max_segment_s,
        "segments": float(segments),
        "endpoint_nonnegative": float(np.min(population) >= 0.0),
        "endpoint_total_m3": float(population.sum()),
        "worst_segment_conservation_error": worst_conservation_error,
        "endpoint_conservation_error": (
            abs(float(population.sum()) - total_argon_m3) / total_argon_m3
        ),
        "endpoint_vs_steady_relative_l2": relative_difference,
    }


def spectrum_integration_check(
    dataset: AtomicKineticDataset,
    state_ids: Sequence[str],
    population_m3: Sequence[float],
    *,
    wavelength_min_nm: float = 300.0,
    wavelength_max_nm: float = 1000.0,
    sample_counts: tuple[int, ...] = (10001, 20001, 40001),
    line_of_sight_m: float = 0.05,
    gaussian_sigma_m: float = 0.05e-9,
    lorentz_hwhm_m: float = 0.0,
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for count in sample_counts:
        wavelength = np.linspace(
            wavelength_min_nm * 1e-9, wavelength_max_nm * 1e-9, count,
        )
        spectra = compute_atm01_spectra(
            dataset, state_ids, population_m3, wavelength,
            line_of_sight_m=line_of_sight_m,
            gaussian_sigma_m=gaussian_sigma_m,
            lorentz_hwhm_m=lorentz_hwhm_m,
        )
        in_band_radiance = sum(
            float(radiance)
            for tid, radiance in zip(
                spectra.mixed.transition_ids,
                spectra.mixed.integrated_line_radiance_W_m2_sr,
                strict=True,
            )
            for transition in dataset.snapshot.transitions
            if transition.transition_id == tid
            and wavelength_min_nm <= transition.wavelength_nm <= wavelength_max_nm
        )
        numerical = float(np.trapezoid(spectra.mixed.spectral_density_W_m2_sr_m, wavelength))
        relative_error = (
            abs(numerical - in_band_radiance) / in_band_radiance
            if in_band_radiance > 0.0 else abs(numerical)
        )
        rows.append({
            "sample_count": float(count),
            "spacing_nm": (wavelength_max_nm - wavelength_min_nm) / (count - 1),
            "numerical_integral_W_m2_sr": numerical,
            "analytic_in_band_radiance_W_m2_sr": in_band_radiance,
            "relative_error": relative_error,
        })
    return rows


def build_atm01_source_grid(
    dataset: AtomicKineticDataset,
    *,
    lower_m: float = 300.0e-9,
    upper_m: float = 950.0e-9,
    gaussian_sigma_m: float = 0.04e-9,
    lorentz_hwhm_m: float = 0.01e-9,
    sampling_fwhm_m: float = 0.15e-9,
    gaussian_core_samples: int = 129,
    background_ilsf_divisions: int = 24,
) -> FloatArray:
    """Build the adaptive source grid resolving intrinsic widths and instrument ILSF."""

    if not np.isfinite(lower_m) or not np.isfinite(upper_m) or lower_m <= 0.0 or upper_m <= lower_m:
        raise ValueError("source grid bounds must be positive and strictly increasing")
    if (
        not np.isfinite(gaussian_sigma_m) or gaussian_sigma_m < 0.0
        or not np.isfinite(lorentz_hwhm_m) or lorentz_hwhm_m < 0.0
        or (gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0)
        or not np.isfinite(sampling_fwhm_m) or sampling_fwhm_m <= 0.0
    ):
        raise ValueError("source grid widths must be finite, nonnegative, and not both zero")
    centers = np.asarray([
        transition.wavelength_nm * 1e-9
        for transition in dataset.snapshot.transitions
        if transition.wavelength_medium is WavelengthMedium.VACUUM
    ], dtype=np.float64)
    if centers.size != len(dataset.snapshot.transitions):
        raise ValueError("ATM-01 source grid requires vacuum transition coordinates")
    grid = build_broadband_source_grid(
        lower_m,
        upper_m,
        centers,
        np.full(centers.shape, float(gaussian_sigma_m), dtype=np.float64),
        np.full(centers.shape, float(lorentz_hwhm_m), dtype=np.float64),
        min_ilsf_fwhm_m=float(sampling_fwhm_m),
        gaussian_core_samples=gaussian_core_samples,
        minimum_spacing_m=0.0,
        background_ilsf_divisions=background_ilsf_divisions,
    )
    return np.asarray(grid, dtype=np.float64)


def build_atm01_instrument() -> GeneralSpectrometerModel:
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e6,
        ilsf_fwhm_m=0.15e-9,
        dark_rate_counts_s=0.2,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=950.0e-9,
        pixel_count=128,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def build_atm01_experiment_spec(
    *,
    experiment_id: str,
    mode: Literal["steady", "transient"] = "steady",
    electron_temperature_eV: float = 2.0,
    electron_density_m3: float = 1.0e17,
    pulse_duration_s: float = 0.2,
    afterglow_duration_s: float = 1.0,
    initial_population_scale: float = 1.0,
    exposure_window_s: tuple[float, float] = (0.0, 0.2),
    total_argon_m3: float = 1.0e18,
    instrument_model: GeneralSpectrometerModel | None = None,
    assumptions: ATM01Assumptions | None = None,
    transient_step_s: float = 0.01,
    ar_i_rate_source: AR_I_RATE_SOURCE = "synthetic",
    onset_policy: Literal["zero_onset", "clipped_table"] = "zero_onset",
    project_root: Path | None = None,
) -> CoupledCRExperimentSpec:
    """Build an existing-contract experiment spec for the ATM-01 preset."""

    dataset = build_atm01_dataset(
        assumptions,
        ar_i_rate_source=ar_i_rate_source,
        onset_policy=onset_policy,
        project_root=project_root,
    )
    instrument = build_atm01_instrument() if instrument_model is None else instrument_model
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    sampling_fwhm_m = float(np.max(np.asarray(instrument.ilsf_fwhm_m, dtype=np.float64)))
    wavelength = tuple(float(value) for value in build_atm01_source_grid(
        dataset,
        lower_m=float(edges[0]),
        upper_m=float(edges[-1]),
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=sampling_fwhm_m,
    ))
    common = dict(
        experiment_id=experiment_id,
        dataset=dataset,
        process_ids=atm01_process_ids(dataset),
        radiative_ids=atm01_radiative_ids(dataset),
        boundary="closed",
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=instrument,
    )
    if mode == "steady":
        return CoupledCRExperimentSpec(
            **common,  # type: ignore[arg-type]
            mode="steady",
            periods=(CoupledCRPeriod(
                float(electron_temperature_eV), float(electron_density_m3), duration_s=0.0,
            ),),
            totals_m3=(("Ar", float(total_argon_m3)),),
        )
    if (
        not np.isfinite(pulse_duration_s) or pulse_duration_s <= 0.0
        or not np.isfinite(afterglow_duration_s) or afterglow_duration_s <= 0.0
        or not np.isfinite(transient_step_s) or transient_step_s <= 0.0
    ):
        raise ValueError("transient durations and step must be positive and finite")
    pulse_chunks = max(1, int(np.ceil(pulse_duration_s / transient_step_s)))
    afterglow_chunks = max(1, int(np.ceil(afterglow_duration_s / transient_step_s)))
    periods = tuple(
        CoupledCRPeriod(
            float(electron_temperature_eV), float(electron_density_m3),
            duration_s=float(pulse_duration_s) / pulse_chunks,
        )
        for _ in range(pulse_chunks)
    ) + tuple(
        CoupledCRPeriod(
            float(electron_temperature_eV),
            max(_NE_MIN_M3, 0.1 * float(electron_density_m3)),
            duration_s=float(afterglow_duration_s) / afterglow_chunks,
        )
        for _ in range(afterglow_chunks)
    )
    total_s = float(pulse_duration_s) + float(afterglow_duration_s)
    window = CoupledCRExposureWindow(
        float(exposure_window_s[0]), float(exposure_window_s[1]),
    )
    initial = [0.0] * len(dataset.snapshot.levels)
    initial[0] = float(total_argon_m3) * float(initial_population_scale)
    sample_times = tuple(sorted({
        0.0, float(pulse_duration_s), total_s,
        float(window.start_s), float(window.end_s),
    }))
    return CoupledCRExperimentSpec(
        **common,  # type: ignore[arg-type]
        mode="transient",
        periods=periods,
        initial_population_m3=tuple(initial),
        exposures=(window,),
        sample_times_s=sample_times,
    )


def atm01_model_identity(dataset: AtomicKineticDataset) -> str:
    payload = json.dumps(
        dataset.model_dump(mode="json"), ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()



TBRMode = Literal["detailed_balance", "independent_scale"]
ALIGNED_MODEL_VERSION = "atm01-aligned-assumptions/2.0.0"


def _aligned_ar2_source() -> SourceRecord:
    formula = (
        "representative Ar II 8-state energies/wavelengths/A; explicit synthetic assumption"
    )
    return SourceRecord(
        source_id="atm01-hyp-ar2-structure-v2",
        source_version=ALIGNED_MODEL_VERSION,
        access_date=aligned_nist_source_record().access_date,
        source_hash="sha256:" + hashlib.sha256(formula.encode()).hexdigest(),
        license_status=LicenseStatus.REVIEWED,
    )


def _transition_from_energies(
    transition_id: str,
    upper_id: str,
    lower_id: str,
    levels_energy: dict[str, float],
    einstein_a_s: float,
    source_id: str,
    *,
    reference: str,
) -> Transition:
    delta = levels_energy[upper_id] - levels_energy[lower_id]
    if delta <= 0.0:
        raise ValueError(f"transition {transition_id} requires upper energy above lower")
    return Transition(
        transition_id=transition_id,
        upper_level_id=upper_id,
        lower_level_id=lower_id,
        wavelength_nm=HC_NM_EV / delta,
        wavelength_medium=WavelengthMedium.VACUUM,
        einstein_a_s=float(einstein_a_s),
        source_id=source_id,
        line_reference=reference,
    )


def _tbr_values_for_channel(
    threshold_eV: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
    *,
    k0: float,
    family_scale: float,
    branch: float,
    charge_coupling_scale: float,
    t_ref: float,
    mode: TBRMode,
    tbr_scale: float,
) -> tuple[float, ...]:
    factor = _saha_inverse_factor(threshold_eV, lower_degeneracy, upper_degeneracy)
    if mode == "detailed_balance":
        effective_scale = family_scale * charge_coupling_scale
    else:
        effective_scale = charge_coupling_scale * tbr_scale
    values = []
    for te, saha in zip(_TE_GRID, factor, strict=True):
        forward_shape = (
            effective_scale * branch * k0 * np.sqrt(te / t_ref)
            * np.exp(-threshold_eV / te)
        )
        values.append(float(forward_shape * saha))
    return tuple(values)


def build_aligned_atm01_dataset(
    assumptions: ATM01Assumptions | None = None,
) -> AtomicKineticDataset:
    """Build the aligned 23-state Ar I/Ar II parameterized theoretical dataset."""

    params = (assumptions or ATM01Assumptions()).validated()
    mixing_k0 = float(getattr(params, "mixing_k0", 1.5e-15))
    mixing_scale = float(getattr(params, "mixing_scale", 1.0))
    beta_1s4 = float(getattr(params, "beta_1s4", 0.01))
    beta_1s2 = float(getattr(params, "beta_1s2", 0.1))
    charge_scale = float(getattr(params, "charge_coupling_scale", 1.0))
    tbr_mode: TBRMode = getattr(params, "tbr_mode", "detailed_balance")
    tbr_scale = float(params.tbr_scale)
    if tbr_mode not in ("detailed_balance", "independent_scale"):
        raise ValueError("tbr_mode must be detailed_balance or independent_scale")
    if tbr_mode == "detailed_balance" and tbr_scale != 1.0:
        raise ValueError(
            "strict detailed_balance TBR mode forbids independent tbr_scale != 1; "
            "use tbr_mode='independent_scale' for sensitivity multiplier scans"
        )
    for name, value in (
        ("mixing_k0", mixing_k0), ("mixing_scale", mixing_scale),
        ("beta_1s4", beta_1s4), ("beta_1s2", beta_1s2),
        ("charge_coupling_scale", charge_scale), ("tbr_scale", tbr_scale),
    ):
        if not np.isfinite(value) or value <= 0.0:
            raise ValueError(f"{name} must be positive and finite")
    if beta_1s4 > 1.0 or beta_1s2 > 1.0:
        raise ValueError("resonance escape factors must lie in (0, 1]")
    t_ref = params.electron_temperature_reference_eV

    nist_source = aligned_nist_source_record()
    ar2_source = _aligned_ar2_source()
    sources: list[SourceRecord] = [nist_source, ar2_source]
    processes: list[KineticProcess] = []
    transitions: list[Transition] = []

    # 15 neutral levels aligned with the public M2 15-state snapshot.
    level_rows: list[tuple[str, str, float, int, str, str]] = [
        ("ArI:g", "ArI", 0.0, 1, "3p6", "Ar I 3p6 1S0 ground"),
    ]
    level_rows.extend(
        (
            level_id,
            "ArI",
            energy_eV,
            degeneracy,
            "3p5.4s" if "4s" in level_id else "3p5.4p",
            display_name,
        )
        for level_id, energy_eV, degeneracy, display_name, _ in ALIGNED_NEUTRAL_LEVELS
    )
    level_rows.extend([
        ("ArII:g1", "ArII", 0.0, 4, "3p5", "Ar II 3p5 2P3/2 ground"),
        ("ArII:g2", "ArII", 0.177493, 2, "3p5", "Ar II 3p5 2P1/2"),
        ("ArII:4s1", "ArII", 13.480, 4, "3p5.4s", "Ar II 4s1 representative"),
        ("ArII:4s2", "ArII", 16.640, 6, "3p5.4s", "Ar II 4s2 representative"),
        ("ArII:4s3", "ArII", 16.660, 4, "3p5.4s", "Ar II 4s3 representative"),
        ("ArII:4p1", "ArII", 13.480 + HC_NM_EV / 476.487, 6, "3p5.4p",
         "Ar II 4p1 (visible 476.487 nm family)"),
        ("ArII:4p2", "ArII", 16.640 + HC_NM_EV / 480.602, 6, "3p5.4p",
         "Ar II 4p2 (visible 480.602 nm family)"),
        ("ArII:4p3", "ArII", 16.660 + HC_NM_EV / 487.986, 4, "3p5.4p",
         "Ar II 4p3 (visible 487.986 nm family)"),
    ])
    if len(level_rows) != 23:
        raise ValueError("aligned ATM-01 model requires exactly 23 states")
    level_energy = {row[0]: row[2] for row in level_rows}
    level_degeneracy = {row[0]: row[3] for row in level_rows}
    species_meta = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    atomic_levels = tuple(
        AtomicLevel(
            level_id=level_id,
            species=species_id,
            energy_eV=energy,
            degeneracy=degeneracy,
            display_name=display,
            configuration=configuration,
            source_id=nist_source.source_id if species_id == "ArI" else ar2_source.source_id,
        )
        for level_id, species_id, energy, degeneracy, configuration, display in level_rows
    )

    # 29 NIST radiative branches + 2 escape-reduced resonance branches.
    energies = {level.level_id: level.energy_eV for level in atomic_levels}
    for transition_id, upper_id, lower_id, air_nm, einstein_a, m2_id in (
        ALIGNED_NEUTRAL_TRANSITIONS
    ):
        transitions.append(_transition_from_energies(
            transition_id, upper_id, lower_id, energies, einstein_a,
            nist_source.source_id,
            reference=(
                f"NIST ASD 5.12 Ar I public branch; air_lambda_nm={air_nm}; "
                f"m2_snapshot_id={m2_id}; A is reference atomic parameter"
            ),
        ))
    for upper_id, nist_a, m2_id in ALIGNED_RESONANCE_DECAYS:
        beta = beta_1s4 if upper_id == "ArI:4s2" else beta_1s2
        transitions.append(_transition_from_energies(
            f"{upper_id}->g:resonance_escape",
            upper_id, "ArI:g", energies, nist_a * beta, nist_source.source_id,
            reference=(
                f"effective escape-reduced resonance decay beta={beta} * NIST A={nist_a}; "
                f"m2_snapshot_id={m2_id}; beta is explicit trapping assumption"
            ),
        ))
    transitions.extend([
        _transition_from_energies(
            "ArII:4p1->4s1", "ArII:4p1", "ArII:4s1", energies, 1.0e8,
            ar2_source.source_id, reference="representative Ar II visible; synthetic A",
        ),
        _transition_from_energies(
            "ArII:4p2->4s2", "ArII:4p2", "ArII:4s2", energies, 9.0e7,
            ar2_source.source_id, reference="representative Ar II visible; synthetic A",
        ),
        _transition_from_energies(
            "ArII:4p3->4s3", "ArII:4p3", "ArII:4s3", energies, 8.5e7,
            ar2_source.source_id, reference="representative Ar II visible; synthetic A",
        ),
        _transition_from_energies(
            "ArII:4s1->g1", "ArII:4s1", "ArII:g1", energies,
            params.ar_ii_4s_decay_a_s, ar2_source.source_id,
            reference="representative Ar II UV decay; synthetic A",
        ),
        _transition_from_energies(
            "ArII:4s2->g1", "ArII:4s2", "ArII:g1", energies,
            params.ar_ii_4s_decay_a_s, ar2_source.source_id,
            reference="representative Ar II UV decay; synthetic A",
        ),
        _transition_from_energies(
            "ArII:4s3->g1", "ArII:4s3", "ArII:g1", energies,
            params.ar_ii_4s_decay_a_s, ar2_source.source_id,
            reference="representative Ar II UV decay; synthetic A",
        ),
    ])

    def add_process(
        process_id: str,
        from_id: str,
        to_id: str,
        kind: ProcessKind,
        values: tuple[float, ...],
        formula: str,
        *,
        mechanism: str | None = None,
        quantity: str = "maxwellian_rate",
        unit: str = "m3/s",
    ) -> None:
        process, record = _process(
            process_id, from_id, to_id, kind, values, formula=formula,
            mechanism=mechanism, quantity=quantity, unit=unit,
        )
        processes.append(process)
        sources.append(record)

    def add_pair(
        lower_id: str, upper_id: str, k0: float, scale: float,
        *, prefix: str,
    ) -> None:
        delta = level_energy[upper_id] - level_energy[lower_id]
        formula = (
            f"{prefix} {lower_id}->{upper_id}: k0={k0} alpha={scale}; "
            "reverse by detailed balance"
        )
        add_process(
            f"exc:I:{lower_id}->{upper_id}", lower_id, upper_id, "excitation",
            _excitation_values(delta, k0, scale, t_ref), formula,
        )
        add_process(
            f"deexc:I:{upper_id}->{lower_id}", upper_id, lower_id, "deexcitation",
            _deexcitation_values(
                delta, level_degeneracy[lower_id], level_degeneracy[upper_id],
                k0, scale, t_ref,
            ),
            "reverse by detailed balance: " + formula,
        )

    # 14 ground channels: ground -> each 4s and 4p excited state.
    for level_id, _, _, _, _ in ALIGNED_NEUTRAL_LEVELS:
        add_pair(
            "ArI:g", level_id, params.excitation_k0, params.excitation_scale,
            prefix="ground excitation",
        )
    # 34 stepwise 4s -> 4p pairs and 6 4s mixing pairs, matching M2 channel topology.
    for lower_id, upper_id in ALIGNED_STEPWISE_PAIRS:
        add_pair(
            lower_id, upper_id, params.stepwise_excitation_k0,
            params.stepwise_excitation_scale, prefix="stepwise excitation",
        )
    for lower_id, upper_id in ALIGNED_MIXING_PAIRS:
        ordered = sorted(
            (lower_id, upper_id), key=lambda item: level_energy[item],
        )
        add_pair(
            ordered[0], ordered[1], mixing_k0, mixing_scale,
            prefix="4s mixing excitation",
        )

    # Complete ionization/TBR channel inventory (5 Ar I sources x 2 Ar II final states).
    ionization_channels: list[dict[str, object]] = []
    for lower_id in ("ArI:g", "ArI:4s1", "ArI:4s2", "ArI:4s3", "ArI:4s4"):
        for final_id, branch in (
            ("ArII:g1", 1.0 - params.ion_branch_g2),
            ("ArII:g2", params.ion_branch_g2),
        ):
            threshold = _IONIZATION_ENERGY_EV - level_energy[lower_id]
            if final_id == "ArII:g2":
                threshold += _AR_II_G2_EXCITATION_EV
            if lower_id == "ArI:g":
                k0 = params.ionization_k0
                family_scale = params.ionization_scale
                family = "direct ionization"
            else:
                k0 = params.stepwise_ionization_k0
                family_scale = params.stepwise_ionization_scale
                family = "stepwise ionization"
            effective_scale = family_scale * charge_scale
            values = tuple(
                effective_scale * branch * k0 * np.sqrt(te / t_ref)
                * np.exp(-threshold / te)
                for te in _TE_GRID
            )
            formula = (
                f"{family} {lower_id}->{final_id}: threshold={threshold:.6f} eV "
                f"k0={k0} alpha={family_scale} charge_scale={charge_scale} branch={branch}"
            )
            process_id = (
                f"ion:I:g->{final_id}" if lower_id == "ArI:g"
                else f"ion:I:{lower_id}->{final_id}"
            )
            add_process(
                process_id, lower_id, final_id, "ionization", values, formula,
            )
            ionization_channels.append({
                "process_id": process_id,
                "lower_id": lower_id,
                "final_id": final_id,
                "threshold_eV": threshold,
                "branch": branch,
                "k0": k0,
                "family_scale": family_scale,
                "family": family,
            })

    # RR/DR remain explicit independent recombination hypotheses (not paired to photoionization).
    for final_ground in ("ArII:g1", "ArII:g2"):
        suffix = final_ground.split(":")[1]
        rr_values = tuple(
            _rr_values(
                params.rr_k0, params.rr_scale,
                params.rr_temperature_exponent, t_ref,
            )
        )
        formula_rr = (
            f"rr {final_ground}->ArI:g: k0={params.rr_k0} alpha={params.rr_scale} "
            f"exponent={params.rr_temperature_exponent}; independent recombination hypothesis"
        )
        add_process(
            f"rr:II:{suffix}->I:g", final_ground, "ArI:g", "recombination",
            rr_values, formula_rr, mechanism="radiative",
        )
        dr_target = "ArI:4s1" if final_ground == "ArII:g1" else "ArI:4s3"
        dr_values = tuple(
            _dr_values(
                params.dr_k0, params.dr_scale,
                params.dr_peak_eV, params.dr_width_eV,
            )
        )
        formula_dr = (
            f"dr {final_ground}->{dr_target}: k0={params.dr_k0} alpha={params.dr_scale} "
            f"peak={params.dr_peak_eV} width={params.dr_width_eV}; independent DR hypothesis"
        )
        add_process(
            f"dr:II:{suffix}->I:{dr_target.split(':')[1]}", final_ground, dr_target,
            "recombination", dr_values, formula_dr, mechanism="dielectronic",
        )

    # TBR branch-matched inverse for every ionization channel.
    for channel in ionization_channels:
        lower_id = str(channel["lower_id"])
        final_id = str(channel["final_id"])
        threshold = float(str(channel["threshold_eV"]))
        branch = float(str(channel["branch"]))
        k0 = float(str(channel["k0"]))
        family_scale = float(str(channel["family_scale"]))
        tbr_values = _tbr_values_for_channel(
            threshold,
            level_degeneracy[lower_id],
            level_degeneracy[final_id],
            k0=k0,
            family_scale=family_scale,
            branch=branch,
            charge_coupling_scale=charge_scale,
            t_ref=t_ref,
            mode=tbr_mode,
            tbr_scale=tbr_scale,
        )
        lower_short = lower_id.split(":")[1]
        final_short = final_id.split(":")[1]
        process_id = f"tbr:II:{final_short}->I:{lower_short}"
        formula = (
            f"{process_id}: mode={tbr_mode} inverse of {channel['process_id']}; "
            f"threshold={threshold:.6f} eV branch={branch} k0={k0} "
            f"alpha_ion={family_scale} charge_scale={charge_scale} tbr_scale={tbr_scale}; "
            "Saha/Klein-Rosseland degenerate factor g_ArI/(2*g_ArII)"
        )
        add_process(
            process_id, final_id, lower_id, "recombination", tbr_values, formula,
            mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s",
        )

    # Ar II intra-species collisional processes (missing Ar II cross sections: explicit hypothesis).
    delta_g = level_energy["ArII:g2"] - level_energy["ArII:g1"]
    add_process(
        "exc:II:g1->g2", "ArII:g1", "ArII:g2", "excitation",
        _excitation_values(
            delta_g, params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
        ),
        f"exc II g1->g2: k0={params.ar2_collision_k0} alpha={params.ar2_collision_scale}",
    )
    add_process(
        "deexc:II:g2->g1", "ArII:g2", "ArII:g1", "deexcitation",
        _deexcitation_values(
            delta_g, level_degeneracy["ArII:g1"], level_degeneracy["ArII:g2"],
            params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
        ),
        "reverse by detailed balance: exc II g1->g2",
    )
    ar2_exc_pairs: list[tuple[str, str]] = []
    for g_id in ("ArII:g1", "ArII:g2"):
        for s_index in range(3):
            ar2_exc_pairs.append((g_id, f"ArII:4s{s_index + 1}"))
    for s_index in range(3):
        ar2_exc_pairs.append((f"ArII:4s{s_index + 1}", f"ArII:4p{s_index + 1}"))
    for lower_id, upper_id in ar2_exc_pairs:
        delta = level_energy[upper_id] - level_energy[lower_id]
        formula = (
            f"exc {lower_id}->{upper_id}: k0={params.ar2_collision_k0} "
            f"alpha={params.ar2_collision_scale}; reverse by detailed balance"
        )
        add_process(
            f"exc:II:{lower_id.split(':')[1]}->{upper_id.split(':')[1]}",
            lower_id, upper_id, "excitation",
            _excitation_values(
                delta, params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
            ),
            formula,
        )
        add_process(
            f"deexc:II:{upper_id.split(':')[1]}->{lower_id.split(':')[1]}",
            upper_id, lower_id, "deexcitation",
            _deexcitation_values(
                delta, level_degeneracy[lower_id], level_degeneracy[upper_id],
                params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
            ),
            "reverse by detailed balance: " + formula,
        )

    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=species_meta,
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="atm01-ar-coupled-23state-aligned-v2",
            sources=tuple(sources),
            levels=atomic_levels,
            transitions=tuple(transitions),
        ),
        processes=tuple(processes),
    )



@lru_cache(maxsize=8)
def _p1_lxcat_rate_payload(
    project_root_str: str,
    onset_policy: Literal["zero_onset", "clipped_table"],
) -> dict[str, Any]:
    """Cache local-source P1 Ar I rates on the aligned temperature grid."""

    if onset_policy not in ("zero_onset", "clipped_table"):
        raise ValueError("onset_policy must be zero_onset or clipped_table")
    from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

    root = Path(project_root_str)
    repo = M2PublicSourceRepository.for_project_root(root)
    missing = repo.missing_paths()
    if missing:
        raise P1LxcatSourceUnavailableError(
            "missing local LXCat/M2 source files: " + ", ".join(missing)
        )
    loaded = repo.load_public_inputs()
    atomic = loaded.atomic_loaded.snapshot
    baseline = build_aligned_atm01_dataset(ATM01Assumptions())
    aligned_excited = [
        level for level in baseline.snapshot.levels
        if level.species == "ArI"
        and (
            ".4s" in (level.configuration or "")
            or ".4p" in (level.configuration or "")
        )
    ]
    aligned_ids: dict[str, str] = {}
    for level in atomic.levels:
        matches = [
            candidate for candidate in aligned_excited
            if abs(candidate.energy_eV - level.energy_eV) < 1e-8
            and candidate.degeneracy == level.degeneracy
        ]
        if len(matches) != 1:
            raise ValueError(f"ambiguous aligned Ar I match for LXCat level {level.level_id}")
        aligned_ids[level.level_id] = matches[0].level_id
    if len(aligned_ids) != 14:
        raise ValueError(f"expected 14 aligned Ar I 4s/4p levels; found {len(aligned_ids)}")
    aligned_levels = {level.level_id: level for level in baseline.snapshot.levels}
    temperatures = tuple(float(te) for te in _TE_GRID)
    entries: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_entry(
        group: str,
        lower: str,
        upper: str,
        source_id: str,
        source_process_id: str,
        threshold_eV: float | None,
        values: tuple[float, ...],
    ) -> None:
        key = (group, lower, upper)
        if key in entries:
            raise ValueError(f"duplicate P1 LXCat pair: {key}")
        entries[key] = {
            "source_id": source_id,
            "source_process_id": source_process_id,
            "threshold_eV": threshold_eV,
            "gap_eV": aligned_levels[upper].energy_eV - aligned_levels[lower].energy_eV,
            "values": values,
        }

    for ground_mapped in loaded.ground_mapped:
        upper = aligned_ids[ground_mapped.atomic_level_id]
        group = "ground_to_4s" if upper.startswith("ArI:4s") else "ground_to_4p"
        ground_values: list[float] = []
        for temperature in temperatures:
            pdf = maxwellian_reference(
                temperature, max_energy_eV=40.0 * temperature, points=4001,
            )
            ground_values.append(
                average_excitation_rate(ground_mapped, pdf).rate_coefficient_m3_s
            )
        add_entry(
            group, "ArI:g", upper, _LXCAT_PUECH_SOURCE_ID, ground_mapped.process_id,
            ground_mapped.threshold_eV, tuple(ground_values),
        )
    for step_mapped in loaded.stepwise_mapped:
        lower = aligned_ids[step_mapped.lower_level_id]
        upper = aligned_ids[step_mapped.upper_level_id]
        step_values = tuple(
            average_ngfsrdw_maxwellian(
                step_mapped.process, temperature, onset_policy=onset_policy,
            ).rate_coefficient_m3_s
            for temperature in temperatures
        )
        add_entry(
            "stepwise_4s_to_4p", lower, upper, _LXCAT_NGFSRDW_STEPWISE_SOURCE_ID,
            step_mapped.process.process_id, step_mapped.process.threshold_eV, step_values,
        )
    for mix_mapped in loaded.mixing_mapped:
        lower = aligned_ids[mix_mapped.lower_level_id]
        upper = aligned_ids[mix_mapped.upper_level_id]
        mix_values = tuple(
            average_ngfsrdw_maxwellian(
                mix_mapped.process, temperature, onset_policy=onset_policy,
            ).rate_coefficient_m3_s
            for temperature in temperatures
        )
        add_entry(
            "mixing_4s", lower, upper, _LXCAT_NGFSRDW_MIXING_SOURCE_ID,
            mix_mapped.process.process_id, mix_mapped.process.threshold_eV, mix_values,
        )
    if len(entries) != 54:
        raise ValueError(f"expected 54 P1 LXCat Ar I pairs; found {len(entries)}")
    step_pairs = {
        (lower, upper) for group, lower, upper in entries
        if group == "stepwise_4s_to_4p"
    }
    mix_pairs = {
        (lower, upper) for group, lower, upper in entries if group == "mixing_4s"
    }
    if step_pairs != set(ALIGNED_STEPWISE_PAIRS) or mix_pairs != set(ALIGNED_MIXING_PAIRS):
        raise ValueError("P1 LXCat topology differs from aligned model topology")
    source_records = (
        SourceRecord(
            source_id=_LXCAT_PUECH_SOURCE_ID,
            source_version="lxcat-puech-2026-09-11",
            access_date=date(2026, 9, 11),
            source_hash=file_sha256(repo.paths.puech_raw),
            license_status=LicenseStatus.RESTRICTED,
        ),
        SourceRecord(
            source_id=_LXCAT_NGFSRDW_STEPWISE_SOURCE_ID,
            source_version="lxcat-ngfsrdw-stepwise-v0.2.0",
            access_date=date(2026, 12, 3),
            source_hash=file_sha256(repo.paths.stepwise_manifest),
            license_status=LicenseStatus.RESTRICTED,
        ),
        SourceRecord(
            source_id=_LXCAT_NGFSRDW_MIXING_SOURCE_ID,
            source_version="lxcat-ngfsrdw-mixing-v0.2.0",
            access_date=date(2026, 12, 3),
            source_hash=file_sha256(repo.paths.mixing_manifest),
            license_status=LicenseStatus.RESTRICTED,
        ),
    )
    return {
        "entries": entries,
        "source_records": source_records,
        "onset_policy": onset_policy,
    }


def build_aligned_atm01_dataset_p1(
    assumptions: ATM01Assumptions | None = None,
    *,
    onset_policy: Literal["zero_onset", "clipped_table"] = "zero_onset",
    project_root: Path | None = None,
) -> AtomicKineticDataset:
    """Build the owner-approved P1 hybrid preset using local Puech/NGFSRDW rates."""

    params = (assumptions or ATM01Assumptions()).validated()
    baseline = build_aligned_atm01_dataset(params)
    root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[3]
    payload = _p1_lxcat_rate_payload(str(root.resolve()), onset_policy)
    entries: dict[tuple[str, str, str], dict[str, Any]] = payload["entries"]
    levels = {level.level_id: level for level in baseline.snapshot.levels}
    processes = {process.process_id: process for process in baseline.processes}
    scales = {
        "ground_to_4s": params.excitation_scale,
        "ground_to_4p": params.excitation_scale,
        "stepwise_4s_to_4p": params.stepwise_excitation_scale,
        "mixing_4s": params.mixing_scale,
    }
    updates: dict[str, KineticProcess] = {}
    for (group, lower, upper), record in entries.items():
        exc_id = f"exc:I:{lower}->{upper}"
        deexc_id = f"deexc:I:{upper}->{lower}"
        if exc_id not in processes or deexc_id not in processes:
            raise ValueError(f"P1 LXCat pair missing from aligned baseline: {exc_id}")
        scale = float(scales[group])
        forward = tuple(float(record["values"][index]) * scale for index in range(len(_TE_GRID)))
        lower_level = levels[lower]
        upper_level = levels[upper]
        backward = tuple(
            maxwellian_deexcitation_coefficient(
                forward[index],
                gap_eV=upper_level.energy_eV - lower_level.energy_eV,
                temperature_eV=float(_TE_GRID[index]),
                lower_degeneracy=lower_level.degeneracy,
                upper_degeneracy=upper_level.degeneracy,
            )
            for index in range(len(_TE_GRID))
        )
        note = (
            f"P1 local-source Ar I rate from {record['source_id']}; "
            f"source_process_id={record['source_process_id']}; "
            f"Maxwellian average; onset_policy={onset_policy}; duplicate_policy=keep_first; "
            "restricted LXCat source, not for redistribution; owner-approved hybrid candidate"
        )
        for process_id, values in ((exc_id, forward), (deexc_id, backward)):
            base_process = processes[process_id]
            applicability = base_process.applicability
            if applicability is None:
                raise ValueError(f"P1 baseline process lacks applicability: {process_id}")
            new_applicability = applicability.model_copy(update={"note": note})
            updates[process_id] = base_process.model_copy(update={
                "values": values,
                "source_id": record["source_id"],
                "applicability": new_applicability,
            })
    if len(updates) != 108:
        raise ValueError(f"expected 108 P1 Ar I process updates; found {len(updates)}")
    new_processes = tuple(
        updates.get(process.process_id, process) for process in baseline.processes
    )
    baseline_sources = list(baseline.snapshot.sources)
    new_sources = list(payload["source_records"])
    source_map = {source.source_id: source for source in (*baseline_sources, *new_sources)}
    used = {level.source_id for level in baseline.snapshot.levels}
    used |= {transition.source_id for transition in baseline.snapshot.transitions}
    used |= {process.source_id for process in new_processes}
    ordered_sources: list[SourceRecord] = []
    seen: set[str] = set()
    for source in (*baseline_sources, *new_sources):
        if source.source_id in used and source.source_id not in seen:
            ordered_sources.append(source_map[source.source_id])
            seen.add(source.source_id)
    if used != seen:
        raise ValueError("P1 dataset references a source missing from baseline/LXCat records")
    new_snapshot = baseline.snapshot.model_copy(update={
        "snapshot_id": "atm01-ar-coupled-23state-aligned-v3-lxcat-p1",
        "sources": tuple(ordered_sources),
    })
    payload_dataset = baseline.model_dump() | {
        "snapshot": new_snapshot.model_dump(),
        "processes": [process.model_dump() for process in new_processes],
    }
    dataset = AtomicKineticDataset.model_validate(payload_dataset)
    return dataset



def build_neutral_15state_subset(
    dataset: AtomicKineticDataset,
) -> AtomicKineticDataset:
    """Project an aligned 23-state dataset onto its neutral Ar I 15-state subspace."""

    neutral_levels = tuple(
        level for level in dataset.snapshot.levels if level.species == "ArI"
    )
    neutral_ids = {level.level_id for level in neutral_levels}
    if len(neutral_levels) != 15:
        raise ValueError("neutral subset requires exactly 15 Ar I states")
    neutral_transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if transition.upper_level_id in neutral_ids
        and transition.lower_level_id in neutral_ids
    )
    neutral_processes = tuple(
        process for process in dataset.processes
        if process.from_level_id in neutral_ids and process.to_level_id in neutral_ids
    )
    if len(neutral_transitions) != 31:
        raise ValueError("aligned neutral subset requires 29 branches + 2 resonance branches")
    if len(neutral_processes) != 108:
        raise ValueError("aligned neutral subset requires 108 kinetic processes")
    species = tuple(item for item in dataset.species if item.species_id == "ArI")
    used_source_ids = {level.source_id for level in neutral_levels}
    used_source_ids |= {transition.source_id for transition in neutral_transitions}
    used_source_ids |= {process.source_id for process in neutral_processes}
    sources = tuple(
        source for source in dataset.snapshot.sources if source.source_id in used_source_ids
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=species,
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=dataset.snapshot.snapshot_id + "-neutral-15",
            sources=sources,
            levels=neutral_levels,
            transitions=neutral_transitions,
        ),
        processes=neutral_processes,
    )


def build_aligned_subset(
    dataset: AtomicKineticDataset,
    *,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
) -> AtomicKineticDataset:
    """Return a reduced dataset preserving only explicitly selected channel IDs."""

    selected_process = set(process_ids)
    processes = tuple(
        process for process in dataset.processes if process.process_id in selected_process
    )
    if len(processes) != len(selected_process):
        raise ValueError("unknown process IDs in aligned subset selection")
    selected_transitions = set(radiative_ids)
    transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if transition.transition_id in selected_transitions
    )
    if len(transitions) != len(selected_transitions):
        raise ValueError("unknown radiative IDs in aligned subset selection")
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=dataset.species,
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=dataset.snapshot.snapshot_id + "-subset",
            sources=dataset.snapshot.sources,
            levels=dataset.snapshot.levels,
            transitions=transitions,
        ),
        processes=processes,
    )


def build_aligned_network(
    dataset: AtomicKineticDataset,
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    process_ids: tuple[str, ...] | None = None,
    radiative_ids: tuple[str, ...] | None = None,
) -> CoupledCRSystem:
    return build_coupled_cr_system(
        dataset,
        process_ids=(
            tuple(process.process_id for process in dataset.processes)
            if process_ids is None else process_ids
        ),
        radiative_ids=(
            tuple(transition.transition_id for transition in dataset.snapshot.transitions)
            if radiative_ids is None else radiative_ids
        ),
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
    )


__all__ = [
    "ATM01_PRESET_ID",
    "ATM01_MODEL_VERSION",
    "ATM01_EVIDENCE_LABEL",
    "ATM01_ASSUMPTION_NOTE",
    "ATM01_P1_PRESET_ID",
    "ATM01_P1_MODEL_VERSION",
    "ATM01_P1_EVIDENCE_LABEL",
    "P1LxcatSourceUnavailableError",
    "ATM01Assumptions",
    "ATM01SteadyResult",
    "ATM01SpectrumSet",
    "atm01_line_table",
    "atm01_model_identity",
    "atm01_process_ids",
    "atm01_radiative_ids",
    "build_atm01_dataset",
    "build_atm01_experiment_spec",
    "build_aligned_atm01_dataset",
    "build_aligned_atm01_dataset_p1",
    "build_aligned_network",
    "build_aligned_subset",
    "build_atm01_instrument",
    "build_atm01_network",
    "build_atm01_source_grid",
    "build_neutral_15state_subset",
    "compute_atm01_spectra",
    "independent_dense_steady_solution",
    "long_time_limit_check",
    "select_atm01_channels",
    "solve_atm01_steady",
    "solve_atm01_truncation_loss",
    "spectrum_integration_check",
]
