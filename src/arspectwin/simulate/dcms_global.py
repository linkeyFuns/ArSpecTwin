"""Research-only DCMS balances and positive-density solutions at frozen CR temperatures."""

from __future__ import annotations

import hashlib
from math import copysign, exp, fsum, log
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from pydantic import Field, FiniteFloat, model_validator
from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_h
from scipy.optimize import brentq

from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.dcms_boundary import (
    DCMSBoundarySpec,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.kinetics.dcms_ledger import dcms_ledger
from arspectwin.schemas import StrictModel
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRResearchResult,
    LoadedCRResearchModel,
    _build_escape_evaluator,
    _group_transitions_with_vacuum_centers,
    _resolve_total_ar_density,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV, AR_II_IONIZATION_EV

MODEL_ID: Final = "crv13_mcelroy45_r494_integrated_research_candidate"
SCHEMA_VERSION: Final = "dcms-global/1"
TEMPERATURE_NODES = tuple(1 + 0.25 * index for index in range(15))
CHARGE_SIGN_FLOOR = 1e-8
Positive = Annotated[FiniteFloat, Field(gt=0, strict=True)]
Nonnegative = Annotated[FiniteFloat, Field(ge=0, strict=True)]
Reference = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]


class DCMSElectronPower(StrictModel):
    """Explicit local electron losses and inputs. Zero is a declared modeling choice."""

    volume_m3: Positive
    absorbed_power_W: Nonnegative
    power_tolerance_W: Positive
    elastic_loss_coefficient_W_m3: Nonnegative
    free_free_loss_coefficient_W_m3: Nonnegative
    electron_wall_energy_eV: Nonnegative
    secondary_yield_per_lost_charge: Nonnegative
    secondary_energy_eV: Nonnegative
    rr_captured_energy_eV: Nonnegative
    dr_captured_energy_eV: Nonnegative
    reference: Reference


class DCMSGlobalNode(StrictModel):
    te_eV: Positive
    ne_m3: Positive | None = None
    density_bracket_m3: tuple[Positive, Positive] | None = None

    @model_validator(mode="after")
    def valid_node(self) -> DCMSGlobalNode:
        if self.te_eV not in TEMPERATURE_NODES:
            raise ValueError("DCMS global Te must be a frozen R4.9.4 node (1–4.5 eV, step 0.25 eV)")
        if (self.ne_m3 is None) == (self.density_bracket_m3 is None):
            raise ValueError("supply either a fixed ne_m3 or a positive density bracket")
        if (
            self.density_bracket_m3 is not None
            and self.density_bracket_m3[0] >= self.density_bracket_m3[1]
        ):
            raise ValueError("density bracket endpoints must increase")
        return self


class DCMSGlobalRequest(StrictModel):
    """Versioned volume-averaged pure-argon bridge for CLI, API and external consumers."""

    schema_version: Literal["dcms-global/1"]
    model_id: Literal["crv13_mcelroy45_r494_integrated_research_candidate"] = MODEL_ID
    pressure_Pa: Positive
    gas_temperature_K: Positive
    pressure_eos: Literal["heavy_ideal_gas", "two_temperature_ideal_gas"]
    boundary: DCMSBoundarySpec
    transport_reference: Reference
    electron_power: DCMSElectronPower | None = None
    nodes: Annotated[tuple[DCMSGlobalNode, ...], Field(min_length=1, max_length=15)]
    min_nm: Annotated[FiniteFloat, Field(ge=200, le=1100)] = 200
    max_nm: Annotated[FiniteFloat, Field(ge=200, le=1100)] = 1100
    los_m: Positive
    spectrum: Literal["none", "optically_thin", "uniform_slab_isolated_v1"] = "none"

    @model_validator(mode="after")
    def valid_conditions(self) -> DCMSGlobalRequest:
        if self.max_nm <= self.min_nm:
            raise ValueError("max_nm must exceed min_nm")
        if self.boundary.ion_loss_mode == "none":
            raise ValueError("a DCMS global balance requires explicit ion wall transport")
        hot = self.boundary.hot_electron_temperature_eV
        if hot is not None and hot not in TEMPERATURE_NODES:
            raise ValueError("hot electron temperature must be a frozen R4.9.4 node")
        if (
            self.pressure_eos == "two_temperature_ideal_gas"
            and self.boundary.hot_electron_fraction > 0
        ):
            raise ValueError(
                "two_temperature_ideal_gas requires a single electron component in DCMS global"
            )
        return self


class DCMSNodeResult(StrictModel):
    te_eV: FiniteFloat
    status: Literal[
        "fixed_density", "no_charge_bracket", "charge_closed", "power_mismatch", "closed", "failed"
    ]
    reason: str | None = None
    ne_m3: FiniteFloat | None = None
    total_argon_m3: FiniteFloat | None = None
    species_density_m3: dict[str, FiniteFloat] | None = None
    bracket_charge_relative_residuals: tuple[FiniteFloat, FiniteFloat] | None = None
    charge_density_residual_m3: FiniteFloat | None = None
    charge_relative_residual: FiniteFloat | None = None
    species_residual_m3_s: dict[str, FiniteFloat] | None = None
    nucleus_residual_m3_s: FiniteFloat | None = None
    electron_particle_residual_m3_s: FiniteFloat | None = None
    electron_particle_relative_residual: FiniteFloat | None = None
    ion_charge_flux_m3_s: dict[str, FiniteFloat] | None = None
    atomic_energy_W_m3: dict[str, FiniteFloat] | None = None
    atomic_energy_residual_W_m3: FiniteFloat | None = None
    atomic_energy_relative_residual: FiniteFloat | None = None
    escaping_bound_bound_photon_power_W_m3: FiniteFloat | None = None
    electron_energy_W_m3: dict[str, FiniteFloat] | None = None
    required_absorbed_power_W: FiniteFloat | None = None
    power_residual_W: FiniteFloat | None = None
    power_relative_residual: FiniteFloat | None = None
    spectrum: CRResearchResult | None = None


class DCMSGlobalResult(StrictModel):
    schema_version: Literal["dcms-global/1"] = SCHEMA_VERSION
    input: DCMSGlobalRequest
    dataset_sha256: str
    condition_identity: str
    simulation_assumption_only: Literal[True] = True
    points: list[DCMSNodeResult]


def _node(
    request: DCMSGlobalRequest, node: DCMSGlobalNode, loaded: LoadedCRResearchModel
) -> DCMSNodeResult:
    data, boundary = loaded.dataset, request.boundary
    forward = CRForwardOptions(
        observe=False, transfer=None if request.spectrum == "none" else request.spectrum
    )

    def condition(ne: float) -> CRResearchRequest:
        return CRResearchRequest(
            model_id=request.model_id,
            te_eV=node.te_eV,
            ne_m3=ne,
            pressure_Pa=request.pressure_Pa,
            gas_temperature_K=request.gas_temperature_K,
            pressure_eos=request.pressure_eos,
            los_m=request.los_m,
            min_nm=request.min_nm,
            max_nm=request.max_nm,
            boundary=boundary,
            include_lines=False,
            forward=forward,
        )

    def solve(ne: float) -> tuple[dict[str, Any], float]:
        cr_input = condition(ne)
        total, _ = _resolve_total_ar_density(cr_input, data, "frozen_default")
        escape = None
        if boundary.escape_factor_mode in (
            "voigt_slab_self_consistent_v1",
            "mewe_self_consistent_v1",
        ):
            escape = _build_escape_evaluator(data, cr_input, ne_m3=ne)
        state = solve_atomic_kinetic_dataset_open_boundary(
            data,
            te_eV=node.te_eV,
            ne_m3=ne,
            total_ar_m3=total,
            boundary=boundary,
            escape_evaluator=escape,
        )
        require_solution_acceptance(state["solution_acceptance"], mode="fixed_ne")
        return state, total

    bracket_residuals = None
    ne = node.ne_m3
    if node.density_bracket_m3 is not None:
        lo_ne, hi_ne = node.density_bracket_m3
        lo, hi = log(lo_ne), log(hi_ne)

        def charge_residual_at_density(density: float) -> float:
            trial, _ = solve(density)
            return float(trial["boundary_diagnostics"]["charge_balance_ratio_ni_over_ne"]) - 1.0

        left, right = bracket_residuals = (
            charge_residual_at_density(lo_ne),
            charge_residual_at_density(hi_ne),
        )
        values = {lo: left, hi: right}

        def charge_at(log_ne: float) -> float:
            if log_ne not in values:
                values[log_ne] = charge_residual_at_density(exp(log_ne))
            return values[log_ne]

        if min(abs(left), abs(right)) <= CHARGE_SIGN_FLOOR:
            return DCMSNodeResult(
                te_eV=node.te_eV,
                status="no_charge_bracket",
                reason=f"endpoint charge sign unresolved (floor {CHARGE_SIGN_FLOOR:g})",
                bracket_charge_relative_residuals=bracket_residuals,
            )
        if copysign(1.0, left) == copysign(1.0, right):
            return DCMSNodeResult(
                te_eV=node.te_eV,
                status="no_charge_bracket",
                bracket_charge_relative_residuals=bracket_residuals,
            )
        ne = exp(brentq(charge_at, lo, hi, xtol=1e-8, maxiter=48))
    assert ne is not None
    state, total = solve(ne)
    offsets = {0: 0.0, 1: AR_I_IONIZATION_EV, 2: AR_I_IONIZATION_EV + AR_II_IONIZATION_EV}
    ledger = dcms_ledger(
        data,
        populations_m3=state["population_m3"],
        ne_m3=ne,
        energy_offsets_eV=offsets,
        evaluations=state["rate_evaluations"],
        escape_factors=state["radiative_escape_factors"],
        wall_processes=state["wall_processes"],
    )
    charge_residual = ledger.charge_density_m3 - ne
    relative_charge = abs(charge_residual) / ne
    if node.density_bracket_m3 is not None and relative_charge > 1e-6:
        raise ValueError(
            f"charge root did not pass the relative residual gate: {relative_charge:.3g}"
        )
    species_density = {
        name: float(fraction) * total for name, fraction in state["fractions"].items()
    }
    energy = ledger.atomic_energy_W_m3
    beta = state["radiative_escape_factors"]
    pop = state["population_m3"]
    escaped_photon_power = fsum(
        pop[line.upper_level_id]
        * line.einstein_a_s
        * beta.get(line.transition_id, 1.0)
        * planck_h
        * speed_of_light
        / float(center)
        for lines, centers in _group_transitions_with_vacuum_centers(data)
        for line, center in zip(lines, centers, strict=True)
    )
    wall_charge = -ledger.charge_flux_m3_s.get("dcms_wall_ion_recycling", 0.0)
    gas_charge = fsum(
        value for key, value in ledger.charge_flux_m3_s.items() if key != "dcms_wall_ion_recycling"
    )
    particle_residual = fsum(ledger.charge_flux_m3_s.values())
    particle_relative = abs(particle_residual) / (
        fsum(map(abs, ledger.charge_flux_m3_s.values())) or 1.0
    )
    electron_terms = None
    required = residual = relative_power = None
    status: Literal["fixed_density", "charge_closed", "power_mismatch", "closed"] = (
        "fixed_density" if node.density_bracket_m3 is None else "charge_closed"
    )
    power = request.electron_power
    if power is not None:
        secondary = power.secondary_yield_per_lost_charge * wall_charge
        wall_electrons = wall_charge + secondary  # Closed whole-volume net wall current.
        particle_residual = fsum((gas_charge, secondary, -wall_electrons))
        particle_relative = abs(particle_residual) / (
            abs(gas_charge) + secondary + wall_electrons or 1.0
        )
        electron_terms = {
            "excitation_net": fsum(
                (energy.get("excitation", 0.0), energy.get("deexcitation", 0.0))
            ),
            "ionization": energy.get("ionization", 0.0),
            "three_body_heating": energy.get("three_body", 0.0),
            "rr_electron_capture": ledger.recombination_flux_m3_s.get("radiative", 0.0)
            * power.rr_captured_energy_eV
            * elementary_charge,
            "dr_electron_capture": ledger.recombination_flux_m3_s.get("dielectronic", 0.0)
            * power.dr_captured_energy_eV
            * elementary_charge,
            "elastic": ne * species_density["ArI"] * power.elastic_loss_coefficient_W_m3,
            "free_free": ne
            * (species_density["ArII"] + 4 * species_density["ArIII"])
            * power.free_free_loss_coefficient_W_m3,
            "electron_wall": wall_electrons * power.electron_wall_energy_eV * elementary_charge,
            "secondary_heating": -secondary * power.secondary_energy_eV * elementary_charge,
        }
        required = fsum(electron_terms.values()) * power.volume_m3
        residual = power.absorbed_power_W - required
        relative_power = abs(residual) / (abs(required) + power.absorbed_power_W or 1.0)
        if node.density_bracket_m3 is not None:
            status = (
                "closed"
                if required >= 0 and abs(residual) <= power.power_tolerance_W
                else "power_mismatch"
            )
    spectrum = (
        None
        if request.spectrum == "none"
        else run_cr_research_spectrum(condition(ne), loaded=loaded)
    )
    return DCMSNodeResult(
        te_eV=node.te_eV,
        status=status,
        ne_m3=ne,
        total_argon_m3=total,
        species_density_m3=species_density,
        bracket_charge_relative_residuals=bracket_residuals,
        charge_density_residual_m3=charge_residual,
        charge_relative_residual=relative_charge,
        species_residual_m3_s=ledger.species_residual_m3_s,
        nucleus_residual_m3_s=ledger.nucleus_residual_m3_s,
        electron_particle_residual_m3_s=particle_residual,
        electron_particle_relative_residual=particle_relative,
        ion_charge_flux_m3_s=ledger.charge_flux_m3_s,
        atomic_energy_W_m3=energy,
        atomic_energy_residual_W_m3=ledger.atomic_energy_residual_W_m3,
        atomic_energy_relative_residual=ledger.atomic_energy_relative_residual,
        escaping_bound_bound_photon_power_W_m3=escaped_photon_power,
        electron_energy_W_m3=electron_terms,
        required_absorbed_power_W=required,
        power_residual_W=residual,
        power_relative_residual=relative_power,
        spectrum=spectrum,
    )


def run_dcms_global(
    request: DCMSGlobalRequest,
    *,
    asset_root: Path | None = None,
    loaded: LoadedCRResearchModel | None = None,
) -> DCMSGlobalResult:
    """Evaluate the fixed-density ledger or one bracket per requested frozen temperature node."""
    model = loaded or load_cr_research_model(request.model_id, asset_root=asset_root)
    if (
        model.entry.get("model_id") != request.model_id
        or model.dataset.snapshot.snapshot_id != request.model_id
    ):
        raise ValueError(
            "global energy offsets are bound to the registered R4.9.4 argon level convention"
        )
    dataset_digest = str(model.entry["dataset_sha256"])
    identity = hashlib.sha256(f"{dataset_digest}\n{request.model_dump_json()}".encode()).hexdigest()
    points = []
    for node in request.nodes:
        try:
            points.append(_node(request, node, model))
        except (ValueError, RuntimeError, ArithmeticError) as error:
            points.append(DCMSNodeResult(te_eV=node.te_eV, status="failed", reason=str(error)))
    return DCMSGlobalResult(
        input=request, dataset_sha256=dataset_digest, condition_identity=identity, points=points
    )
