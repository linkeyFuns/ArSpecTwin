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
from math import exp, pi, sqrt
from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_constant
from scipy.constants import m_e as electron_mass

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
from arspectwin.kinetics.system import steady_state_residual
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.simulate.coupled_cr_experiment import CoupledCRExperimentSpec
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum

FloatArray = NDArray[np.float64]

ATM01_PRESET_ID = "atm01_ar_coupled_23state"
ATM01_MODEL_VERSION = "atm01-assumptions/1.0.0"
ATM01_SOURCE_ID = "atm01-hypothesis-atomic-structure"
ATM01_EVIDENCE_LABEL = (
    "parameterized_theoretical_hypothesis; synthetic E2/E3; "
    "not measured argon kinetics; not production approved"
)
ATM01_ASSUMPTION_NOTE = (
    "parameterized theoretical hypothesis; not measured argon collision data"
)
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
    ar2_collision_scale: float = 1.0
    excitation_k0: float = 2.5e-15
    stepwise_excitation_k0: float = 4.0e-15
    ionization_k0: float = 3.0e-16
    stepwise_ionization_k0: float = 4.0e-16
    rr_k0: float = 2.5e-18
    dr_k0: float = 3.0e-19
    tbr_k0: float = 3.0e-16
    ar2_collision_k0: float = 3.0e-15
    dr_peak_eV: float = 1.8
    dr_width_eV: float = 0.9
    rr_temperature_exponent: float = -0.5
    ar_i_resonance_escape_a_s: float = 5.0e6
    ar_ii_4s_decay_a_s: float = 1.0e8
    ion_branch_g2: float = 0.35
    electron_temperature_reference_eV: float = 2.0

    def validated(self) -> ATM01Assumptions:
        scales = (
            self.excitation_scale,
            self.stepwise_excitation_scale,
            self.ionization_scale,
            self.stepwise_ionization_scale,
            self.rr_scale,
            self.dr_scale,
            self.tbr_scale,
            self.ar2_collision_scale,
        )
        positive = scales + (
            self.excitation_k0,
            self.stepwise_excitation_k0,
            self.ionization_k0,
            self.stepwise_ionization_k0,
            self.rr_k0,
            self.dr_k0,
            self.tbr_k0,
            self.ar2_collision_k0,
            self.dr_peak_eV,
            self.dr_width_eV,
            self.ar_i_resonance_escape_a_s,
            self.ar_ii_4s_decay_a_s,
            self.electron_temperature_reference_eV,
        )
        if any(not np.isfinite(value) or value <= 0.0 for value in positive):
            raise ValueError("ATM-01 scales, k0 values and widths must be positive and finite")
        if not np.isfinite(self.rr_temperature_exponent):
            raise ValueError("rr_temperature_exponent must be finite")
        if not 0.0 < self.ion_branch_g2 < 1.0:
            raise ValueError("ion_branch_g2 must lie strictly between zero and one")
        return self

    def payload(self) -> dict[str, Any]:
        data = dataclasses.asdict(self)
        data.update({
            "model_version": ATM01_MODEL_VERSION,
            "evidence_label": ATM01_EVIDENCE_LABEL,
            "rate_formulas": {
                "excitation": (
                    "k_exc(T)=alpha_exc*k0_exc*sqrt(T/Tref)*exp(-dE/T); "
                    "k_deexc(T)=(g_lower/g_upper)*k_exc(T)*exp(dE/T)"
                ),
                "stepwise_excitation": (
                    "k_step(T)=alpha_step*k0_step*sqrt(T/Tref)*exp(-dE/T); "
                    "reverse by detailed balance"
                ),
                "ionization": (
                    "k_ion(T)=alpha_ion*k0_ion*sqrt(T/Tref)*exp(-chi_channel/T); "
                    "final-state branching f(g1)=1-f(g2)"
                ),
                "radiative_recombination": (
                    "k_rr(T)=alpha_rr*k0_rr*(T/Tref)^exponent"
                ),
                "dielectronic_recombination": (
                    "k_dr(T)=alpha_dr*k0_dr*exp(-0.5*((sqrt(T)-sqrt(Tpeak))/width)^2)"
                ),
                "three_body_recombination": (
                    "k_tbr(T)=alpha_tbr*k0_tbr*sqrt(T/Tref)*g_ArI/(2*g_ArII)"
                    "*((2*pi*m_e*e*T/h^2)^(-3/2))*exp(chi_channel/T)"
                ),
                "ar_ii_collisions": (
                    "k_exc(T)=alpha_ArII*k0_ArII*sqrt(T/Tref)*exp(-dE/T); "
                    "reverse by detailed balance"
                ),
            },
            "temperature_grid_eV": list(_TE_GRID),
            "temperature_applicability_eV": [_TE_MIN_EV, _TE_MAX_EV],
            "density_applicability_m3": [_NE_MIN_M3, _NE_MAX_M3],
            "total_argon_inventory_m3_default": 1.0e18,
            "radiative_assumptions": {
                "ar_i_4p_4s": "representative 4p->4s transition probabilities, synthetic",
                "ar_i_resonance_4s_to_g": (
                    "effective escape-reduced A for 4s2/4s4; metastables 4s1/4s3 do not decay"
                ),
                "ar_ii_4p_4s": "representative visible Ar II line probabilities, synthetic",
                "ar_ii_4s_to_g": "representative UV decay probabilities, synthetic",
            },
            "atomic_structure_note": (
                "Representative Ar I 4s/4p energies follow common NIST ASD anchor values; "
                "Ar II 4s/4p energies and all A values are explicit synthetic assumptions. "
                "The dataset carries origin='synthetic' and no admission receipt."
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
) -> AtomicKineticDataset:
    """Build the 23-state Ar I/Ar II parameterized theoretical dataset."""

    params = (assumptions or ATM01Assumptions()).validated()
    level_rows = _level_definitions()
    if len(level_rows) != 23:
        raise ValueError("ATM-01 model requires exactly 23 states")
    level_energy = {row[0]: row[2] for row in level_rows}
    level_degeneracy = {row[0]: row[3] for row in level_rows}
    levels_index = {row[0]: (row[2], row[3]) for row in level_rows}
    t_ref = params.electron_temperature_reference_eV
    atomic_formula = (
        "representative atomic energies and synthetic A values; "
        + ATM01_ASSUMPTION_NOTE
    )
    atomic_source = SourceRecord(
        source_id=ATM01_SOURCE_ID,
        source_version=ATM01_MODEL_VERSION,
        access_date=date(2026, 12, 22),
        source_hash=_source_hash("atomic-structure", atomic_formula),
        license_status=LicenseStatus.REVIEWED,
    )
    sources: list[SourceRecord] = [atomic_source]
    processes: list[KineticProcess] = []
    transitions: list[Transition] = []

    def add_process(
        process_id: str,
        from_id: str,
        to_id: str,
        kind: ProcessKind,
        values: Sequence[float],
        formula: str,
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

    species_meta = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    base_levels = tuple(
        AtomicLevel(
            level_id=level_id,
            species=species_id,
            energy_eV=energy,
            degeneracy=degeneracy,
            display_name=display,
            configuration=configuration,
            source_id=atomic_source.source_id,
        )
        for level_id, species_id, energy, degeneracy, configuration, display in level_rows
    )

    # Ar I excitation/deexcitation: ground -> 4s.
    for s_index in range(4):
        upper = f"ArI:4s{s_index + 1}"
        delta = level_energy[upper] - level_energy["ArI:g"]
        formula = f"exc g->{upper}: k0={params.excitation_k0} alpha={params.excitation_scale}"
        add_process(
            f"exc:I:g->{upper}", "ArI:g", upper, "excitation",
            _excitation_values(delta, params.excitation_k0, params.excitation_scale, t_ref),
            formula,
        )
        add_process(
            f"deexc:I:{upper}->g", upper, "ArI:g", "deexcitation",
            _deexcitation_values(
                delta, level_degeneracy["ArI:g"], level_degeneracy[upper],
                params.excitation_k0, params.excitation_scale, t_ref,
            ),
            "reverse by detailed balance: " + formula,
        )

    # Ar I 4s -> 4p stepwise excitation and reverse.
    primary_lower = (0, 0, 0, 0, 0, 1, 2, 1, 0, 3)
    primary_a = (5.0e7, 3.5e7, 3.0e7, 1.3e7, 2.4e7, 4.5e7, 1.9e7, 6.0e7, 6.4e7, 4.5e7)
    secondary: dict[int, tuple[int, float]] = {
        1: (1, 0.25), 2: (1, 0.25), 3: (1, 0.25), 4: (1, 0.25),
        5: (2, 0.25), 6: (1, 0.25), 7: (0, 0.25), 8: (1, 0.25), 9: (1, 0.25),
    }
    for p_index in range(10):
        upper = f"ArI:4p{p_index + 1}"
        lower = f"ArI:4s{primary_lower[p_index] + 1}"
        delta = level_energy[upper] - level_energy[lower]
        formula = (
            f"exc {lower}->{upper}: k0={params.stepwise_excitation_k0} "
            f"alpha={params.stepwise_excitation_scale}"
        )
        add_process(
            f"exc:I:{lower}->{upper}", lower, upper, "excitation",
            _excitation_values(
                delta, params.stepwise_excitation_k0,
                params.stepwise_excitation_scale, t_ref,
            ),
            formula,
        )
        add_process(
            f"deexc:I:{upper}->{lower}", upper, lower, "deexcitation",
            _deexcitation_values(
                delta, level_degeneracy[lower], level_degeneracy[upper],
                params.stepwise_excitation_k0, params.stepwise_excitation_scale, t_ref,
            ),
            "reverse by detailed balance: " + formula,
        )
        transitions.append(_transition(
            f"ArI:4p{p_index + 1}->4s{primary_lower[p_index] + 1}",
            upper, lower, levels_index, primary_a[p_index], atomic_source,
            label="representative Ar I 4p->4s primary line; synthetic A assumption",
        ))
        if p_index in secondary:
            sec_lower_index, branch_ratio = secondary[p_index]
            sec_lower = f"ArI:4s{sec_lower_index + 1}"
            transitions.append(_transition(
                f"ArI:4p{p_index + 1}->4s{sec_lower_index + 1}:branch",
                upper, sec_lower, levels_index,
                primary_a[p_index] * branch_ratio, atomic_source,
                label="representative Ar I 4p->4s secondary branch; synthetic A assumption",
            ))

    # Ar I resonance escape-reduced UV decay (metastable states omitted).
    for s_index, a_value in ((1, params.ar_i_resonance_escape_a_s),
                             (3, params.ar_i_resonance_escape_a_s)):
        upper = f"ArI:4s{s_index + 1}"
        transitions.append(_transition(
            f"{upper}->g:resonance_escape",
            upper, "ArI:g", levels_index, a_value, atomic_source,
            label="effective escape-reduced resonance decay; synthetic assumption",
        ))

    # Ionization channels with explicit final-state branching.
    branch_g2 = params.ion_branch_g2
    direct_ionization_specs: list[tuple[str, float, float, float]] = [
        ("ArI:g", _IONIZATION_ENERGY_EV, params.ionization_k0, params.ionization_scale),
    ]
    direct_ionization_specs.extend(
        (
            f"ArI:4s{index + 1}",
            _IONIZATION_ENERGY_EV - level_energy[f"ArI:4s{index + 1}"],
            params.stepwise_ionization_k0,
            params.stepwise_ionization_scale,
        )
        for index in range(4)
    )
    for source_level, threshold_base, k0, scale in direct_ionization_specs:
        family = "ion:I:g" if source_level == "ArI:g" else "ion:I:ArI:4s"
        for final_id, branch, threshold in (
            ("ArII:g1", 1.0 - branch_g2, threshold_base),
            ("ArII:g2", branch_g2, threshold_base + _AR_II_G2_EXCITATION_EV),
        ):
            formula = (
                f"{family} {source_level}->{final_id}: threshold={threshold:.6f} eV "
                f"k0={k0} alpha={scale} branch={branch}"
            )
            values = tuple(
                scale * branch * k0 * sqrt(te / t_ref) * exp(-threshold / te)
                for te in _TE_GRID
            )
            process_id = (
                f"{family}:{source_level}->{final_id}"
                if source_level != "ArI:g"
                else f"ion:I:g->{final_id}"
            )
            add_process(process_id, source_level, final_id, "ionization", values, formula)

    # Radiative, dielectronic and three-body recombination.
    for final_ground in ("ArII:g1", "ArII:g2"):
        suffix = final_ground.split(":")[1]
        formula = (
            f"rr {final_ground}->ArI:g: k0={params.rr_k0} "
            f"alpha={params.rr_scale} exponent={params.rr_temperature_exponent}"
        )
        add_process(
            f"rr:II:{suffix}->I:g", final_ground, "ArI:g", "recombination",
            _rr_values(params.rr_k0, params.rr_scale, params.rr_temperature_exponent, t_ref),
            formula, mechanism="radiative",
        )
        dr_target = "ArI:4s1" if final_ground == "ArII:g1" else "ArI:4s3"
        formula_dr = (
            f"dr {final_ground}->{dr_target}: k0={params.dr_k0} alpha={params.dr_scale} "
            f"peak={params.dr_peak_eV} width={params.dr_width_eV}"
        )
        add_process(
            f"dr:II:{suffix}->I:{dr_target.split(':')[1]}", final_ground, dr_target,
            "recombination",
            _dr_values(params.dr_k0, params.dr_scale, params.dr_peak_eV, params.dr_width_eV),
            formula_dr, mechanism="dielectronic",
        )

    # TBR reverse channels paired by detailed balance with two ionization channels.
    tbr_specs = (
        ("ArI:g", "ArII:g1", _IONIZATION_ENERGY_EV, 1.0 - branch_g2, "tbr:II:g1->I:g"),
        ("ArI:4s1", "ArII:g2",
         _IONIZATION_ENERGY_EV - level_energy["ArI:4s1"] + _AR_II_G2_EXCITATION_EV,
         branch_g2, "tbr:II:g2->I:4s1"),
    )
    for lower_id, upper_id, threshold, branch, process_id in tbr_specs:
        effective_k0 = params.tbr_k0 * params.tbr_scale * branch
        values = _tbr_from_ionization(
            threshold, level_degeneracy[lower_id], level_degeneracy[upper_id],
            effective_k0, 1.0, t_ref,
        )
        formula = (
            f"{process_id}: detailed-balance TBR inverse of {lower_id}->{upper_id}; "
            f"k0={params.tbr_k0} alpha_tbr={params.tbr_scale} branch={branch} "
            f"threshold={threshold:.6f} eV"
        )
        add_process(
            process_id, upper_id, lower_id, "recombination", values, formula,
            mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s",
        )

    # Ar II intra-species collisions.
    delta_g = level_energy["ArII:g2"] - level_energy["ArII:g1"]
    g1_id = "ArII:g1"
    g2_id = "ArII:g2"
    add_process(
        "exc:II:g1->g2", g1_id, g2_id, "excitation",
        _excitation_values(
            delta_g, params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
        ),
        f"exc II g1->g2: k0={params.ar2_collision_k0} alpha={params.ar2_collision_scale}",
    )
    add_process(
        "deexc:II:g2->g1", g2_id, g1_id, "deexcitation",
        _deexcitation_values(
            delta_g, level_degeneracy[g1_id], level_degeneracy[g2_id],
            params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
        ),
        "reverse by detailed balance: exc II g1->g2",
    )
    ar2_exc_specs: list[tuple[str, str]] = []
    for g_id in (g1_id, g2_id):
        for s_index in range(3):
            s_id = f"ArII:4s{s_index + 1}"
            ar2_exc_specs.append((g_id, s_id))
    for s_index in range(3):
        ar2_exc_specs.append((f"ArII:4s{s_index + 1}", f"ArII:4p{s_index + 1}"))
    for lower_id, upper_id in ar2_exc_specs:
        delta = level_energy[upper_id] - level_energy[lower_id]
        formula = (
            f"exc {lower_id}->{upper_id}: k0={params.ar2_collision_k0} "
            f"alpha={params.ar2_collision_scale}"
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

    # Ar II visible 4p->4s transitions and UV 4s->ground decays.
    ar2_pairs = (
        ("ArII:4p1", "ArII:4s1", 1.0e8),
        ("ArII:4p2", "ArII:4s2", 9.0e7),
        ("ArII:4p3", "ArII:4s3", 8.5e7),
    )
    for upper_id, lower_id, a_value in ar2_pairs:
        transitions.append(_transition(
            f"{upper_id}->{lower_id.split(':')[1]}", upper_id, lower_id,
            levels_index, a_value, atomic_source,
            label="representative Ar II visible 4p->4s line; synthetic A assumption",
        ))
    for s_index in range(3):
        upper_id = f"ArII:4s{s_index + 1}"
        transitions.append(_transition(
            f"ArII:4s{s_index + 1}->g1",
            upper_id, "ArII:g1", levels_index, params.ar_ii_4s_decay_a_s, atomic_source,
            label="representative Ar II UV 4s->ground decay; synthetic A assumption",
        ))

    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="atm01-ar-coupled-23state-synthetic-v1",
        sources=tuple(sources),
        levels=base_levels,
        transitions=tuple(transitions),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=species_meta,
        snapshot=snapshot,
        processes=tuple(processes),
    )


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
        if not include_stepwise_excitation and pid.startswith(("exc:I:ArI:4s", "deexc:I:ArI:4p")):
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
    max_segment_s: float = 0.03,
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
) -> CoupledCRExperimentSpec:
    """Build an existing-contract experiment spec for the ATM-01 preset."""

    dataset = build_atm01_dataset(assumptions)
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


__all__ = [
    "ATM01_PRESET_ID",
    "ATM01_MODEL_VERSION",
    "ATM01_EVIDENCE_LABEL",
    "ATM01_ASSUMPTION_NOTE",
    "ATM01Assumptions",
    "ATM01SteadyResult",
    "ATM01SpectrumSet",
    "atm01_line_table",
    "atm01_model_identity",
    "atm01_process_ids",
    "atm01_radiative_ids",
    "build_atm01_dataset",
    "build_atm01_experiment_spec",
    "build_atm01_instrument",
    "build_atm01_network",
    "build_atm01_source_grid",
    "compute_atm01_spectra",
    "independent_dense_steady_solution",
    "long_time_limit_check",
    "select_atm01_channels",
    "solve_atm01_steady",
    "solve_atm01_truncation_loss",
    "spectrum_integration_check",
]
