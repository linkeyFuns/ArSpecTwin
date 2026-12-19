"""V0.10-B controlled argon/charge ledger consistency (model layer C).

Purely algebraic bookkeeping for a homogeneous composition containing only Ar I,
Ar II and electrons.  It is NOT ionization kinetics, does not impose LTE/Saha
equilibrium, and does not close the energy budget.  The default ``independent``
mode preserves the existing independent-population behaviour and merely reports
the ledger residuals; ``require_quasineutral_argon_only`` additionally requires
an explicit electron density equal to the declared Ar+ density.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    ChargeBalanceMode,
)

AbundanceParameterization = Literal["density_ratio", "single_ionization_fraction", "none"]
PopulationModelLabel = Literal["independent_species_boltzmann"]

RELATIVE_TOLERANCE = 1.0e-9
_VALID_CHARGE_BALANCE_MODES = frozenset({"independent", "require_quasineutral_argon_only"})


@dataclass(frozen=True)
class ArgonChargeInventory:
    """Algebraic argon/charge ledger for one homogeneous composition declaration."""

    population_model: PopulationModelLabel
    ar_ii_abundance_parameterization: AbundanceParameterization
    ar_ii_excitation_temperature_eV: float | None
    charge_balance_mode: ChargeBalanceMode
    quasineutral_enforced: bool
    argon_density_m3: float
    ion_density_m3: float
    total_argon_density_m3: float
    declared_total_argon_density_m3: float | None
    required_electron_density_m3: float
    input_electron_density_m3: float | None
    argon_nuclei_residual_m3: float
    charge_number_residual_m3: float | None
    nuclei_consistent: bool
    quasineutral_consistent: bool | None
    consistent: bool


def _within_tolerance(left: float, right: float) -> bool:
    return abs(left - right) <= RELATIVE_TOLERANCE * max(abs(left), abs(right))


def evaluate_argon_charge_inventory(
    *,
    neutral_argon_density_m3: float,
    resolved_ar_ii_density_ratio: float | None,
    ar_ii_abundance_parameterization: AbundanceParameterization,
    ar_ii_excitation_temperature_eV: float | None,
    input_electron_density_m3: float | None,
    charge_balance_mode: ChargeBalanceMode,
    declared_total_argon_density_m3: float | None,
) -> tuple[ArgonChargeInventory, tuple[str, ...]]:
    """Evaluate the argon-nuclei and charge ledger and return explicit violations.

    A declared ``total_argon_density_m3`` is validated in both modes; the charge
    (quasi-neutrality) ledger is enforced only in ``require_quasineutral_argon_only``.
    """
    if charge_balance_mode not in _VALID_CHARGE_BALANCE_MODES:
        raise ValueError(f"unsupported charge_balance_mode: {charge_balance_mode!r}")
    if not math.isfinite(neutral_argon_density_m3) or neutral_argon_density_m3 <= 0.0:
        raise ValueError("neutral_argon_density_m3 必须为有限正数")
    ratio = 0.0 if resolved_ar_ii_density_ratio is None else resolved_ar_ii_density_ratio
    if not math.isfinite(ratio) or ratio < 0.0:
        raise ValueError("Ar II 密度比必须为有限非负数")
    if input_electron_density_m3 is not None and (
        not math.isfinite(input_electron_density_m3) or input_electron_density_m3 < 0.0
    ):
        raise ValueError("electron_density_m3 必须为有限非负数")
    if declared_total_argon_density_m3 is not None and (
        not math.isfinite(declared_total_argon_density_m3)
        or declared_total_argon_density_m3 <= 0.0
    ):
        raise ValueError("total_argon_density_m3 必须为有限正数")

    n_ar = float(neutral_argon_density_m3)
    n_ion = n_ar * float(ratio)
    total = n_ar + n_ion
    nuclei_residual = (
        total - declared_total_argon_density_m3
        if declared_total_argon_density_m3 is not None
        else 0.0
    )
    nuclei_consistent = (
        declared_total_argon_density_m3 is None
        or _within_tolerance(total, declared_total_argon_density_m3)
    )
    charge_residual = (
        n_ion - input_electron_density_m3
        if input_electron_density_m3 is not None
        else None
    )
    quasineutral_consistent = (
        None
        if input_electron_density_m3 is None
        else _within_tolerance(n_ion, input_electron_density_m3)
    )
    enforced = charge_balance_mode == "require_quasineutral_argon_only"

    violations: list[str] = []
    if not nuclei_consistent:
        violations.append(
            "总氩账本不一致：n_Ar + n_Ar+ = "
            f"{total:.9g} m^-3 与声明 total_argon_density_m3 = "
            f"{declared_total_argon_density_m3:.9g} m^-3 残差 "
            f"{nuclei_residual:.6g} m^-3"
        )
    if enforced:
        if ar_ii_abundance_parameterization == "none":
            violations.append(
                "charge_balance_mode='require_quasineutral_argon_only' 需要显式 Ar II "
                "组成（ar_ii_to_ar_i_density_ratio 或 single_ionization_fraction）"
            )
        if input_electron_density_m3 is None:
            violations.append(
                "charge_balance_mode='require_quasineutral_argon_only' 需要显式 "
                "radiation_structure.electron_density_m3"
            )
        elif not quasineutral_consistent:
            violations.append(
                "准中性账本不一致：Ar+ 密度 n_Ar+ = "
                f"{n_ion:.9g} m^-3 与输入 n_e = {input_electron_density_m3:.9g} m^-3 "
                f"残差 {charge_residual:.6g} m^-3"
            )

    consistent = not violations
    inventory = ArgonChargeInventory(
        population_model="independent_species_boltzmann",
        ar_ii_abundance_parameterization=ar_ii_abundance_parameterization,
        ar_ii_excitation_temperature_eV=ar_ii_excitation_temperature_eV,
        charge_balance_mode=charge_balance_mode,
        quasineutral_enforced=enforced,
        argon_density_m3=n_ar,
        ion_density_m3=n_ion,
        total_argon_density_m3=total,
        declared_total_argon_density_m3=declared_total_argon_density_m3,
        required_electron_density_m3=n_ion,
        input_electron_density_m3=input_electron_density_m3,
        argon_nuclei_residual_m3=nuclei_residual,
        charge_number_residual_m3=charge_residual,
        nuclei_consistent=nuclei_consistent,
        quasineutral_consistent=quasineutral_consistent,
        consistent=consistent,
    )
    return inventory, tuple(violations)


def inventory_for_population(
    population: BoltzmannNeutralGasPopulationSpec,
    electron_density_m3: float | None,
) -> tuple[ArgonChargeInventory, tuple[str, ...]]:
    """Build the layer-C ledger for a boltzmann_neutral_gas population declaration."""
    if population.ar_ii_to_ar_i_density_ratio is not None:
        parameterization: AbundanceParameterization = "density_ratio"
    elif population.single_ionization_fraction is not None:
        parameterization = "single_ionization_fraction"
    else:
        parameterization = "none"
    return evaluate_argon_charge_inventory(
        neutral_argon_density_m3=float(population.neutral_argon_density_m3),
        resolved_ar_ii_density_ratio=population.resolved_ar_ii_density_ratio(),
        ar_ii_abundance_parameterization=parameterization,
        ar_ii_excitation_temperature_eV=(
            None
            if population.ar_ii_excitation_temperature_eV is None
            else float(population.ar_ii_excitation_temperature_eV)
        ),
        input_electron_density_m3=electron_density_m3,
        charge_balance_mode=population.charge_balance_mode,
        declared_total_argon_density_m3=(
            None
            if population.total_argon_density_m3 is None
            else float(population.total_argon_density_m3)
        ),
    )
