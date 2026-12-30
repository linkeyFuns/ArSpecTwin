"""Explicit conversion interfaces for parsed ADF tables and synthetic kinetic profiles.

The functions in this module only translate already verified tables into the
canonical ``KineticProcess`` schema. They preserve the physical quantity,
direction and shape of the source and never infer level mappings, split
term-resolved data, convert effective coefficients into elementary rates, or
apply collision-strength-to-rate formulas. Parsed conversions require explicit
source level endpoint mappings supplied by the caller.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise
from math import isfinite
from typing import Any, Literal

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import k as BOLTZMANN_J_K

from arspectwin.atomic.adf_parsers import (
    Adf04Dataset,
    Adf04FixedDataset,
    Adf07Dataset,
    Adf11UnresolvedDataset,
)
from arspectwin.atomic.kinetic_data import (
    KineticApplicability,
    KineticProcess,
    KineticUncertainty,
    ProcessKind,
)
from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess

KELVIN_TO_EV = float(BOLTZMANN_J_K / ELEMENTARY_CHARGE_C)
"""Exact SI Boltzmann constant expressed as electronvolts per kelvin (CODATA)."""

_LXCAT_KIND: dict[LXCatCollisionType, ProcessKind] = {
    LXCatCollisionType.EXCITATION: "excitation",
    LXCatCollisionType.IONIZATION: "ionization",
}


def _require_strictly_increasing(
    values: tuple[float, ...], label: str, *, allow_single: bool = False,
) -> None:
    minimum = 1 if allow_single else 2
    if len(values) < minimum:
        if allow_single:
            raise ValueError(f"{label} requires at least one grid point")
        raise ValueError(f"{label} requires at least two grid points")
    if any(not isfinite(value) for value in values):
        raise ValueError(f"{label} must be finite")
    if any(left >= right for left, right in pairwise(values)):
        raise ValueError(f"{label} must increase strictly")


def _positive_from_log10(
    values: tuple[float, ...], *, scale: float, label: str,
) -> tuple[float, ...]:
    result: list[float] = []
    for raw in values:
        value = float(raw)
        if not isfinite(value):
            raise ValueError(f"{label} log10 value must be finite")
        try:
            linear = 10.0 ** value
        except OverflowError as error:
            raise ValueError(f"{label} overflows after log10 conversion") from error
        converted = linear * scale
        if not isfinite(converted) or converted <= 0.0:
            raise ValueError(f"{label} is not representable after log10 conversion")
        result.append(converted)
    return tuple(result)


def adf04_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: Literal["excitation", "deexcitation"],
    quantity: Literal["effective_collision_strength", "maxwellian_rate"],
    unit: Literal["1", "m3/s", "cm3/s"],
    temperature_eV: tuple[float, ...],
    values: tuple[float, ...],
    source_id: str,
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> KineticProcess:
    """Convert a synthetic ADF04 profile without deriving new physical rates.

    This legacy helper requires at least two grid points; the parsed-dataset
    interface ``adf04_processes_from_parsed`` accepts valid single-point ADF04
    tables because the upstream format permits 1..14 temperatures.
    """

    if quantity == "effective_collision_strength" and unit != "1":
        raise ValueError("ADF04 effective collision strength requires unit '1'")
    if quantity == "maxwellian_rate" and unit not in ("m3/s", "cm3/s"):
        raise ValueError("ADF04 rate tables require m3/s or cm3/s")
    temperature = tuple(float(value) for value in temperature_eV)
    _require_strictly_increasing(temperature, "ADF04 temperature grid")
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism=None,
        quantity=quantity,
        unit=unit,
        axis="electron_temperature_eV",
        grid_eV=temperature,
        values=tuple(float(value) for value in values),
        source_id=source_id,
        applicability=applicability,
        uncertainty=uncertainty,
    )


def adf07_ionization_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    temperature_eV: tuple[float, ...],
    values: tuple[float, ...],
    unit: Literal["m3/s", "cm3/s"] = "cm3/s",
    source_id: str,
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> KineticProcess:
    """Convert an ADF07 thermal ionization profile, allowing a valid single-point table."""

    temperature = tuple(float(value) for value in temperature_eV)
    _require_strictly_increasing(
        temperature, "ADF07 temperature grid", allow_single=True,
    )
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind="ionization",
        recombination_mechanism=None,
        quantity="maxwellian_rate",
        unit=unit,
        axis="electron_temperature_eV",
        grid_eV=temperature,
        values=tuple(float(value) for value in values),
        source_id=source_id,
        applicability=applicability,
        uncertainty=uncertainty,
    )


def adf11_effective_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: Literal["ionization", "recombination"],
    log_density_cm3: tuple[float, ...],
    log_temperature_eV: tuple[float, ...],
    coefficients_cm3_s: tuple[tuple[float, ...], ...],
    source_id: str,
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> KineticProcess:
    """Convert a synthetic ADF11 log-grid block with linear coefficients in cm³/s.

    Rows are temperature-outer and columns density-inner; ``coefficients_cm3_s``
    contains linearized coefficients, not log10 values.
    """

    density_log = tuple(float(value) for value in log_density_cm3)
    temperature_log = tuple(float(value) for value in log_temperature_eV)
    _require_strictly_increasing(density_log, "ADF11 log10 density grid")
    _require_strictly_increasing(temperature_log, "ADF11 log10 temperature grid")
    if len(coefficients_cm3_s) != len(temperature_log):
        raise ValueError("ADF11 coefficient table must have one row per temperature")
    density_m3 = tuple((10.0 ** value) * 1.0e6 for value in density_log)
    temperature_eV = tuple(10.0 ** value for value in temperature_log)
    if any(not isfinite(value) or value <= 0.0 for value in density_m3):
        raise ValueError("ADF11 density axis overflow after log conversion")
    if any(not isfinite(value) or value <= 0.0 for value in temperature_eV):
        raise ValueError("ADF11 temperature axis overflow after log conversion")
    flat: list[float] = []
    for row in coefficients_cm3_s:
        if len(row) != len(density_log):
            raise ValueError("ADF11 coefficient row length must match density grid")
        flat.extend(float(value) for value in row)
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism="effective" if kind == "recombination" else None,
        quantity="effective_cr_rate",
        unit="cm3/s",
        axis="electron_temperature_eV",
        grid_eV=temperature_eV,
        density_grid_m3=density_m3,
        values=tuple(flat),
        source_id=source_id,
        applicability=applicability,
        uncertainty=uncertainty,
    )


def adf04_processes_from_parsed(
    dataset: Adf04Dataset,
    *,
    level_id_by_index: Mapping[int, str],
    source_id: str,
    process_id_prefix: str = "adf04",
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> tuple[KineticProcess, ...]:
    """Convert parsed ADF04 ITYP=3 temperatures and effective collision strengths.

    Temperatures are converted from K to eV with the exact SI Boltzmann constant.
    Every parsed transition becomes a lower-to-upper excitation process with the
    raw dimensionless effective collision strengths; no rate conversion is done.
    """

    level_indices = {level.index for level in dataset.levels}
    if set(level_id_by_index) != level_indices:
        raise ValueError("ADF04 level mapping must cover exactly all parsed level indices")
    level_ids = tuple(level_id_by_index[index] for index in sorted(level_indices))
    if any(not isinstance(level_id, str) or not level_id.strip() for level_id in level_ids):
        raise ValueError("ADF04 level mapping requires non-empty level IDs")
    if len(set(level_ids)) != len(level_ids):
        raise ValueError("ADF04 level mapping must be one-to-one")
    temperatures_eV = tuple(float(value) * KELVIN_TO_EV for value in dataset.temperatures_K)
    _require_strictly_increasing(
        temperatures_eV, "ADF04 electron temperature grid", allow_single=True,
    )
    levels = {level.index: level for level in dataset.levels}
    processes: list[KineticProcess] = []
    for position, transition in enumerate(dataset.transitions, start=1):
        if transition.upper_index not in levels or transition.lower_index not in levels:
            raise ValueError("ADF04 transition references an unknown level index")
        lower = levels[transition.lower_index]
        upper = levels[transition.upper_index]
        if upper.excitation_energy_cm1 <= lower.excitation_energy_cm1:
            raise ValueError("ADF04 excitation transition requires an upper level above lower")
        if len(transition.effective_collision_strengths) != len(temperatures_eV):
            raise ValueError(
                "ADF04 effective collision strengths must match temperature grid length"
            )
        processes.append(KineticProcess(
            process_id=(
                f"{process_id_prefix}:{position:03d}:"
                f"{transition.upper_index}-{transition.lower_index}"
            ),
            from_level_id=level_id_by_index[transition.lower_index],
            to_level_id=level_id_by_index[transition.upper_index],
            kind="excitation",
            recombination_mechanism=None,
            quantity="effective_collision_strength",
            unit="1",
            axis="electron_temperature_eV",
            grid_eV=temperatures_eV,
            values=tuple(float(value) for value in transition.effective_collision_strengths),
            source_id=source_id,
            applicability=applicability,
            uncertainty=uncertainty,
        ))
    return tuple(processes)


def adf07_processes_from_parsed(
    dataset: Adf07Dataset,
    *,
    endpoints_by_selection: Mapping[int, tuple[str, str]],
    source_id: str,
    process_id_prefix: str = "adf07",
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> tuple[KineticProcess, ...]:
    """Convert parsed ADF07 thermal ionization rate tables with explicit endpoints.

    Temperatures remain on the parsed eV grid (single-point tables are valid) and
    rates remain in cm³/s. The caller must provide explicit from/to level IDs for
    every selection; the converter never derives a charge-state or metastable map.
    """

    selections = {reaction.selection for reaction in dataset.reactions}
    if set(endpoints_by_selection) != selections:
        raise ValueError("ADF07 endpoint mapping must cover exactly all reaction selections")
    processes: list[KineticProcess] = []
    for reaction in dataset.reactions:
        from_level_id, to_level_id = endpoints_by_selection[reaction.selection]
        if (
            not isinstance(from_level_id, str) or not from_level_id.strip()
            or not isinstance(to_level_id, str) or not to_level_id.strip()
            or from_level_id == to_level_id
        ):
            raise ValueError("ADF07 endpoints must be distinct non-empty level IDs")
        if len(reaction.temperatures_eV) != len(reaction.rate_coefficients_cm3_s):
            raise ValueError("ADF07 temperatures and rate coefficients must have equal length")
        processes.append(adf07_ionization_process(
            process_id=f"{process_id_prefix}:{reaction.selection}",
            from_level_id=from_level_id,
            to_level_id=to_level_id,
            temperature_eV=tuple(float(value) for value in reaction.temperatures_eV),
            values=tuple(float(value) for value in reaction.rate_coefficients_cm3_s),
            unit="cm3/s",
            source_id=source_id,
            applicability=applicability,
            uncertainty=uncertainty,
        ))
    return tuple(processes)


def adf11_processes_from_parsed(
    dataset: Adf11UnresolvedDataset,
    *,
    kind: Literal["ionization", "recombination"],
    endpoints_by_stage: Mapping[int, tuple[str, str]],
    source_id: str,
    process_id_prefix: str = "adf11",
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> tuple[KineticProcess, ...]:
    """Convert parsed unresolved ADF11 log-grid blocks into effective CR tables.

    Log10 density (cm⁻³) and temperature (eV) axes are linearized explicitly to
    m⁻³ and eV. Coefficients are exponentiated from log10 to linear cm³/s with
    temperature-outer/density-inner flattening. Outputs retain
    ``quantity='effective_cr_rate'`` and are rejected by the state-resolved
    elementary-rate solver; they are never relabeled as elementary processes.
    """

    if kind not in ("ionization", "recombination"):
        raise ValueError("ADF11 effective conversion requires ionization or recombination")
    stages = {block.stage for block in dataset.blocks}
    if set(endpoints_by_stage) != stages:
        raise ValueError("ADF11 endpoint mapping must cover exactly all parsed stage blocks")
    log_density = tuple(float(value) for value in dataset.log10_density_cm3)
    log_temperature = tuple(float(value) for value in dataset.log10_temperature_eV)
    if (
        len(log_density) != dataset.density_count
        or len(log_temperature) != dataset.temperature_count
    ):
        raise ValueError("ADF11 parsed grid lengths do not match declared counts")
    density_m3 = _positive_from_log10(
        log_density, scale=1.0e6, label="ADF11 density grid",
    )
    temperature_eV = _positive_from_log10(
        log_temperature, scale=1.0, label="ADF11 temperature grid",
    )
    _require_strictly_increasing(density_m3, "ADF11 density grid")
    _require_strictly_increasing(temperature_eV, "ADF11 temperature grid")
    processes: list[KineticProcess] = []
    for block in dataset.blocks:
        from_level_id, to_level_id = endpoints_by_stage[block.stage]
        if (
            not isinstance(from_level_id, str) or not from_level_id.strip()
            or not isinstance(to_level_id, str) or not to_level_id.strip()
            or from_level_id == to_level_id
        ):
            raise ValueError("ADF11 endpoints must be distinct non-empty level IDs")
        if len(block.log10_coefficients) != len(log_temperature):
            raise ValueError("ADF11 coefficient rows must match temperature grid length")
        linear_rows: list[tuple[float, ...]] = []
        for row_index, row in enumerate(block.log10_coefficients):
            if len(row) != len(log_density):
                raise ValueError("ADF11 coefficient columns must match density grid length")
            linear_rows.append(_positive_from_log10(
                tuple(float(value) for value in row),
                scale=1.0,
                label=f"ADF11 stage {block.stage} row {row_index}",
            ))
        processes.append(adf11_effective_process(
            process_id=f"{process_id_prefix}:Z{block.stage}",
            from_level_id=from_level_id,
            to_level_id=to_level_id,
            kind=kind,
            log_density_cm3=log_density,
            log_temperature_eV=log_temperature,
            coefficients_cm3_s=tuple(linear_rows),
            source_id=source_id,
            applicability=applicability,
            uncertainty=uncertainty,
        ))
    return tuple(processes)


def lxcat_cross_section_process(
    process: LXCatCrossSectionProcess,
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    source_id: str,
) -> KineticProcess:
    """Bridge a parsed LXCat excitation/ionization cross section to kinetics schema."""

    kind = _LXCAT_KIND.get(process.collision_type)
    if kind is None:
        raise ValueError(
            f"unsupported LXCat collision type for kinetic intake: {process.collision_type}"
        )
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism=None,
        quantity="cross_section",
        unit="m2",
        axis="electron_energy_eV",
        grid_eV=tuple(float(value) for value in process.energy_eV),
        values=tuple(float(value) for value in process.cross_section_m2),
        source_id=source_id,
    )


_RATE_CONSTANT_CM3_S = 8.629e-6


def _maxwellian_rate_from_upsilon(
    upsilon_eV: np.ndarray,
    temperature_eV: np.ndarray,
    *,
    gap_eV: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Convert ADF04 ITYP=3 Upsilon to SI excitation/deexcitation rates (m3/s).

    Standard ADAS fixed-column convention:
      k_exc = 8.629e-6 * Upsilon / (g_lower * sqrt(T_K)) * exp(-gap_eV/Te) cm3/s
      k_deexc = 8.629e-6 * Upsilon / (g_upper * sqrt(T_K)) cm3/s
    with T_K = Te_eV / KELVIN_TO_EV. Values are converted from cm3/s to m3/s.
    """
    te = np.asarray(temperature_eV, dtype=np.float64)
    ups = np.asarray(upsilon_eV, dtype=np.float64)
    if te.shape != ups.shape:
        raise ValueError("Upsilon and temperature arrays must have equal shape")
    if np.any(~np.isfinite(ups)) or np.any(ups < 0.0):
        raise ValueError("Upsilon must be finite nonnegative")
    if np.any(~np.isfinite(te)) or np.any(te <= 0.0):
        raise ValueError("electron temperature must be finite positive")
    if lower_degeneracy <= 0 or upper_degeneracy <= 0:
        raise ValueError("degeneracies must be positive integers")
    if not isfinite(gap_eV) or gap_eV < 0.0:
        raise ValueError("energy gap must be finite nonnegative")
    te_k = te / KELVIN_TO_EV
    k_exc = (
        _RATE_CONSTANT_CM3_S * ups / (lower_degeneracy * np.sqrt(te_k))
        * np.exp(-gap_eV / te) * 1.0e-6
    )
    k_deexc = _RATE_CONSTANT_CM3_S * ups / (upper_degeneracy * np.sqrt(te_k)) * 1.0e-6
    if (
        np.any(~np.isfinite(k_exc)) or np.any(~np.isfinite(k_deexc))
        or np.any(k_exc < 0.0) or np.any(k_deexc < 0.0)
    ):
        raise ValueError("converted rate is not finite nonnegative m3/s")
    expected_deexc = (lower_degeneracy / upper_degeneracy) * np.exp(gap_eV / te) * k_exc
    if k_exc.size:
        rel = float(
            np.max(
                np.abs(k_deexc - expected_deexc)
                / np.maximum(np.abs(expected_deexc), 1e-300)
            )
        )
    else:
        rel = 0.0
    return k_exc, k_deexc, rel


def adf04_fixed_rate_processes_from_parsed(
    dataset: Adf04FixedDataset,
    *,
    endpoints_by_index: Mapping[int, str],
    source_id: str,
    temperature_grid_eV: tuple[float, ...],
    process_id_prefix: str = "mcelroy",
    lower_energies_target_eV: Mapping[int, float] | None = None,
    target_degeneracies: Mapping[int, int] | None = None,
    applicability: KineticApplicability | None = None,
    include_zero_gap: bool = False,
) -> tuple[tuple[KineticProcess, ...], dict[str, Any]]:
    """Convert fixed-column ADF04 Upsilon tables into SI Maxwellian rate processes.

    Each source transition with positive energy gap and positive Upsilon at both
    endpoints yields one excitation and one de-excitation KineticProcess in m3/s
    with exact detailed-balance validation. Equal-energy/reversed source pairs are
    excluded with an explicit audit; Upsilon and the signed Born/Bethe limit are
    never emitted as cross sections or as rate values.
    """
    te_grid = tuple(float(v) for v in temperature_grid_eV)
    _require_strictly_increasing(te_grid, "ADF04 fixed rate temperature grid")
    te_array = np.asarray(te_grid, dtype=np.float64)
    native_te = np.asarray(dataset.temperatures_K, dtype=np.float64) * KELVIN_TO_EV
    if te_grid[0] < native_te.min() - 1e-12 or te_grid[-1] > native_te.max() + 1e-12:
        raise ValueError(
            "requested temperature grid outside native ADF04 grid; extrapolation forbidden"
        )
    levels = {level.index: level for level in dataset.levels}
    required = set(endpoints_by_index)
    if not required <= set(levels):
        raise ValueError("ADF04 fixed endpoint mapping references unknown source level")
    if len(set(endpoints_by_index.values())) != len(required):
        raise ValueError("ADF04 fixed endpoint mapping must be one-to-one")
    if target_degeneracies is not None:
        for index in endpoints_by_index:
            expected = int(levels[index].degeneracy)
            if index not in target_degeneracies:
                raise ValueError(f"target degeneracy mapping missing source level {index}")
            actual = int(target_degeneracies[index])
            if actual != expected:
                raise ValueError(
                    f"McElroy/model degeneracy mismatch for source level {index}: "
                    f"{actual} != {expected}"
                )
    processes: list[KineticProcess] = []
    skipped_unmapped = 0
    skipped_zero_gap = 0
    skipped_negative_gap = 0
    included_zero_gap = 0
    skipped_zero_upsilon = 0
    max_balance_error = 0.0
    converted_pairs = 0
    equal_pairs: list[dict[str, Any]] = []
    included_equal_pairs: list[dict[str, Any]] = []
    gap_offsets: list[float] = []
    for transition in dataset.transitions:
        lo_src, up_src = transition.lower_index, transition.upper_index
        if lo_src not in endpoints_by_index or up_src not in endpoints_by_index:
            skipped_unmapped += 1
            continue
        lo_level, up_level = levels[lo_src], levels[up_src]
        gap_source = float(up_level.excitation_energy_eV) - float(lo_level.excitation_energy_eV)
        if gap_source < 0.0 or (gap_source == 0.0 and not include_zero_gap):
            if gap_source < 0.0:
                skipped_negative_gap += 1
            else:
                skipped_zero_gap += 1
            equal_pairs.append({
                "source_upper_index": up_src,
                "source_lower_index": lo_src,
                "upper_state_id": endpoints_by_index[up_src],
                "lower_state_id": endpoints_by_index[lo_src],
                "source_gap_eV": gap_source,
                "reason": (
                    "negative_source_gap_skipped_no_fake_gap"
                    if gap_source < 0.0
                    else "zero_source_gap_skipped_by_default"
                ),
            })
            continue
        if gap_source == 0.0:
            included_zero_gap += 1
            included_equal_pairs.append({
                "source_upper_index": up_src,
                "source_lower_index": lo_src,
                "upper_state_id": endpoints_by_index[up_src],
                "lower_state_id": endpoints_by_index[lo_src],
                "source_gap_eV": 0.0,
                "upper_degeneracy": int(up_level.degeneracy),
                "lower_degeneracy": int(lo_level.degeneracy),
                "source_upper_configuration": up_level.configuration,
                "source_lower_configuration": lo_level.configuration,
                "source_upper_term": up_level.term,
                "source_lower_term": lo_level.term,
                "reason": "explicit_zero_gap_degenerate_mixing_included_with_detailed_balance",
            })
        ups = np.asarray(transition.effective_collision_strengths, dtype=np.float64)
        if np.any(~np.isfinite(ups)) or np.any(ups < 0.0):
            raise ValueError(f"invalid Upsilon in transition {up_src}-{lo_src}")
        if not np.any(ups > 0.0):
            skipped_zero_upsilon += 1
            continue
        ups_model = np.interp(te_array, native_te, ups)
        if np.any(ups_model < 0.0) or np.any(~np.isfinite(ups_model)):
            raise ValueError(f"interpolated Upsilon invalid for transition {up_src}-{lo_src}")
        k_exc, k_deexc, balance_error = _maxwellian_rate_from_upsilon(
            ups_model, te_array, gap_eV=gap_source,
            lower_degeneracy=int(lo_level.degeneracy), upper_degeneracy=int(up_level.degeneracy),
        )
        if balance_error >= 1.0e-12:
            raise ValueError(
                f"detailed-balance violation for transition {up_src}-{lo_src}: "
                f"{balance_error:.3e}"
            )
        max_balance_error = max(max_balance_error, balance_error)
        lower_id = endpoints_by_index[lo_src]
        upper_id = endpoints_by_index[up_src]
        if lower_energies_target_eV is not None:
            target_lo = lower_energies_target_eV.get(lo_src)
            target_up = lower_energies_target_eV.get(up_src)
            if target_lo is not None and target_up is not None:
                gap_offsets.append(abs(float(target_up) - float(target_lo) - gap_source))
        base_note = (
            "McElroy 2024 ADF04 ITYP=3 fixed-column Upsilon to Maxwellian rate; "
            "linear Te interpolation on native 20-point grid; gap/degeneracy from source levels; "
            "detailed balance checked; quantity is rate m3/s, not cross section"
        )
        is_zero_gap = gap_source == 0.0
        fwd_kind: Literal["collisional_mixing", "excitation"] = (
            "collisional_mixing" if is_zero_gap else "excitation"
        )
        rev_kind: Literal["collisional_mixing", "deexcitation"] = (
            "collisional_mixing" if is_zero_gap else "deexcitation"
        )
        fwd_prefix = "mix" if is_zero_gap else "exc"
        rev_prefix = "mix" if is_zero_gap else "deexc"
        processes.append(KineticProcess(
            process_id=f"{process_id_prefix}:{fwd_prefix}:{lower_id}->{upper_id}",
            from_level_id=lower_id,
            to_level_id=upper_id,
            kind=fwd_kind,
            recombination_mechanism=None,
            quantity="maxwellian_rate",
            unit="m3/s",
            axis="electron_temperature_eV",
            grid_eV=te_grid,
            values=tuple(float(v) for v in k_exc),
            source_id=source_id,
            applicability=(
                applicability.model_copy(update={"note": base_note})
                if applicability is not None
                else KineticApplicability(
                    temperature_min_eV=te_grid[0],
                    temperature_max_eV=te_grid[-1],
                    electron_distribution="Maxwellian",
                    note=base_note,
                )
            ),
        ))
        processes.append(KineticProcess(
            process_id=f"{process_id_prefix}:{rev_prefix}:{upper_id}->{lower_id}",
            from_level_id=upper_id,
            to_level_id=lower_id,
            kind=rev_kind,
            recombination_mechanism=None,
            quantity="maxwellian_rate",
            unit="m3/s",
            axis="electron_temperature_eV",
            grid_eV=te_grid,
            values=tuple(float(v) for v in k_deexc),
            source_id=source_id,
            applicability=(
                applicability.model_copy(update={"note": base_note})
                if applicability is not None
                else KineticApplicability(
                    temperature_min_eV=te_grid[0],
                    temperature_max_eV=te_grid[-1],
                    electron_distribution="Maxwellian",
                    note=base_note,
                )
            ),
        ))
        converted_pairs += 1
    audit = {
        "adapter": "adf04_fixed_ityp3_mcelroy_rate_conversion",
        "source_sha256": dataset.source_sha256,
        "source_temperature_count": len(dataset.temperatures_K),
        "native_temperature_eV_range": [float(native_te.min()), float(native_te.max())],
        "model_temperature_grid_eV": list(te_grid),
        "interpolation_method": (
            "linear Upsilon versus Te_eV via numpy.interp on native temperature grid; "
            "no extrapolation"
        ),
        "rate_formula": (
            "k_exc = 8.629e-6 * Upsilon/(g_lower*sqrt(T_K))*exp(-gap/Te)*1e-6 m3/s; "
            "k_deexc = 8.629e-6 * Upsilon/(g_upper*sqrt(T_K))*1e-6 m3/s; "
            "T_K=Te/KELVIN_TO_EV"
        ),
        "converted_pairs": converted_pairs,
        "process_count_expected": 2 * converted_pairs,
        "skipped_unmapped_transitions": skipped_unmapped,
        "skipped_zero_gap_pairs": skipped_zero_gap,
        "skipped_negative_gap_pairs": skipped_negative_gap,
        "included_zero_gap_pairs": included_zero_gap,
        "skipped_zero_upsilon_transitions": skipped_zero_upsilon,
        "equal_or_reversed_energy_pairs": equal_pairs[:20],
        "included_zero_gap_pair_details": included_equal_pairs[:20],
        "max_detailed_balance_relative_error": max_balance_error,
        "max_source_vs_target_gap_difference_eV": max(gap_offsets) if gap_offsets else None,
        "units": "m3/s",
        "upsilon_or_bethe_treated_as_cross_section": False,
    }
    return tuple(processes), audit
