# ruff: noqa: E501
"""Versioned continuous-temperature rate evaluation preserving detailed balance.

Keeps ``rate_evaluation.evaluate_kinetic_process`` and the frozen McElroy node policy
unchanged under ``policy="frozen_default"``. Under the explicit continuous policies
(``continuous_upsilon_logte_v1`` / ``continuous_upsilon_te_v1``):

1. Exact tabulated grid nodes always return the exact tabulated SI rate.
2. Paired excitation/deexcitation processes are inverted to dimensionless effective
   collision strength Upsilon(T_k) directly from the dataset's own deexcitation rates,
   interpolated in ln(T_e) or T_e, and reconstructed symmetrically so detailed balance
   k_exc / k_deexc = (g_u / g_l) * exp(-Delta E / T_e) holds to machine precision.
3. Paired zero-gap collisional mixing processes satisfy k_{j->i} / k_{i->j} = g_i / g_j.
4. Paired ionization / three-body recombination (TBR) processes infer the channel's
   exact effective threshold chi_eff from the dataset's own Saha-Boltzmann node ratio,
   interpolate the threshold-factored rate R(T) = k_ion(T) * exp(chi_eff / T), and
   derive beta_tbr(T_e) via ``three_body_from_ionization``.
5. Unpaired processes (e.g., RR, DR) interpolate monotonically in ln(k) vs ln(T_e)
   when strictly positive on the bracketing nodes, else linearly in ln(T_e) or T_e.

No silent extrapolation is ever performed.
"""

from __future__ import annotations

import math
import weakref
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from scipy.constants import elementary_charge, h, m_e

from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.kinetics.rate_evaluation import (
    RateEvaluation,
    canonical_unit_for_process,
    evaluate_kinetic_process,
)
from arspectwin.kinetics.three_body_balance import three_body_from_ionization

TemperatureEvaluationPolicy = Literal[
    "frozen_default",
    "continuous_upsilon_logte_v1",
    "continuous_upsilon_te_v1",
]
CONTINUOUS_TEMPERATURE_POLICIES: tuple[str, ...] = (
    "continuous_upsilon_logte_v1",
    "continuous_upsilon_te_v1",
)
# Conversion prefactor in k_deexc [m^3/s] = PREFACTOR * Upsilon / (g_u * sqrt(T_K)).
# Derived from 8.629e-6 cm^3 s^-1 K^(1/2) * 1e-6 m^3/cm^3 = 8.629e-12 m^3 s^-1 K^(1/2).
_COLLISION_STRENGTH_PREFACTOR_M3_S = 8.629e-12
_SAHA_LOG_CONST = 1.5 * (2.0 * math.log(h) - math.log(2.0 * math.pi * m_e * elementary_charge))
_CACHE_MAX_SIZE = 4


@dataclass(frozen=True)
class _ExcPair:
    ie: int
    id_: int
    grid: np.ndarray
    log_grid: np.ndarray
    upsilon: np.ndarray
    ve: np.ndarray
    vd: np.ndarray
    g_lo: float
    g_up: float
    gap_eV: float
    dlo_e: float
    dhi_e: float
    dlo_d: float
    dhi_d: float


@dataclass(frozen=True)
class _MixPair:
    iab: int
    iba: int
    grid: np.ndarray
    log_grid: np.ndarray
    upsilon: np.ndarray
    vab: np.ndarray
    vba: np.ndarray
    ga: float
    gb: float
    dlo_ab: float
    dhi_ab: float
    dlo_ba: float
    dhi_ba: float


@dataclass(frozen=True)
class _IonPair:
    ii: int
    it: int
    grid: np.ndarray
    log_grid: np.ndarray
    vi: np.ndarray
    vt: np.ndarray
    reduced: np.ndarray
    chi_eff: float
    g_n: int
    g_ion: int
    dlo_i: float
    dhi_i: float
    dlo_t: float
    dhi_t: float


@dataclass(frozen=True)
class _UnpairedEntry:
    idx: int
    grid: np.ndarray
    log_grid: np.ndarray
    vals: np.ndarray
    dlo: float
    dhi: float


@dataclass(frozen=True)
class _CompiledDataset:
    process_count: int
    units: tuple[str, ...]
    powers: tuple[int, ...]
    dlos: tuple[float, ...]
    dhis: tuple[float, ...]
    grids: tuple[np.ndarray, ...]
    vals: tuple[np.ndarray, ...]
    global_dlo: float
    global_dhi: float
    exc_pairs: tuple[_ExcPair, ...]
    mix_pairs: tuple[_MixPair, ...]
    ion_pairs: tuple[_IonPair, ...]
    unpaired: tuple[_UnpairedEntry, ...]
    paired_indices: frozenset[int]


_COMPILED_CACHE: OrderedDict[
    tuple[int, int, str], tuple[weakref.ref[AtomicKineticDataset], _CompiledDataset]
] = OrderedDict()


def _bracket_interp_positive(
    grid: np.ndarray,
    log_grid: np.ndarray,
    values: np.ndarray,
    te: float,
    log_te: float,
    *,
    log_x: bool,
    log_y_when_positive: bool,
) -> float:
    idx = int(np.searchsorted(grid, te, side="right"))
    right = min(max(idx, 1), len(grid) - 1)
    left = right - 1
    if log_x:
        w = (log_te - float(log_grid[left])) / (float(log_grid[right]) - float(log_grid[left]))
    else:
        w = (te - float(grid[left])) / (float(grid[right]) - float(grid[left]))
    y0, y1 = float(values[left]), float(values[right])
    if log_y_when_positive and y0 > 0.0 and y1 > 0.0:
        return math.exp(math.log(y0) * (1.0 - w) + math.log(y1) * w)
    val = y0 * (1.0 - w) + y1 * w
    return 0.0 if val < 0.0 and val > -1e-300 else val


def _process_domain(process: KineticProcess) -> tuple[float, float, np.ndarray, np.ndarray]:
    grid = np.asarray(process.grid_eV, dtype=np.float64)
    values = np.asarray(process.values_si(), dtype=np.float64)
    if values.shape != grid.shape or len(grid) == 0:
        raise ValueError(f"rate table shape mismatch for {process.process_id}")
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError(f"rate table contains non-finite or negative values: {process.process_id}")
    lo, hi = float(grid[0]), float(grid[-1])
    app = process.applicability
    app_lo = float(app.temperature_min_eV) if app and app.temperature_min_eV is not None else lo
    app_hi = float(app.temperature_max_eV) if app and app.temperature_max_eV is not None else hi
    domain_lo, domain_hi = max(lo, app_lo), min(hi, app_hi)
    if domain_hi < domain_lo:
        raise ValueError(f"empty rate applicability domain for {process.process_id}")
    return domain_lo, domain_hi, grid, values


def _exact_grid_index(grid: np.ndarray, te: float) -> int | None:
    if len(grid) == 0:
        return None
    diffs = np.abs(grid - te)
    best = int(np.argmin(diffs))
    tol = 1e-12 * max(abs(float(grid[best])), 1.0)
    if float(diffs[best]) <= tol:
        return best
    return None


def _saha_chi_from_pair(
    k_ion: np.ndarray,
    beta_tbr: np.ndarray,
    grid: np.ndarray,
    g_n: int,
    g_ion: int,
) -> float | None:
    pos = (k_ion > 0.0) & (beta_tbr > 0.0)
    if not np.any(pos):
        return None
    chis: list[float] = []
    for t_val, k_val, b_val in zip(grid[pos], k_ion[pos], beta_tbr[pos], strict=True):
        t_f = float(t_val)
        chi = t_f * (
            math.log(float(b_val))
            - math.log(float(k_val))
            - math.log(g_n)
            + math.log(2.0)
            + math.log(g_ion)
            - _SAHA_LOG_CONST
            + 1.5 * math.log(t_f)
        )
        if math.isfinite(chi) and chi > 0.0:
            chis.append(chi)
    if not chis:
        return None
    return float(np.median(chis))


def _compile_dataset(dataset: AtomicKineticDataset) -> _CompiledDataset:
    key = (id(dataset), len(dataset.processes), dataset.snapshot.snapshot_id)
    cached = _COMPILED_CACHE.get(key)
    if cached is not None:
        cached_ref, cached_compiled = cached
        if cached_ref() is dataset:
            _COMPILED_CACHE.move_to_end(key)
            return cached_compiled
        del _COMPILED_CACHE[key]

    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    processes = list(dataset.processes)
    units: list[str] = []
    powers: list[int] = []
    dlos: list[float] = []
    dhis: list[float] = []
    grids: list[np.ndarray] = []
    log_grids: list[np.ndarray] = []
    vals: list[np.ndarray] = []
    grid_cache: dict[tuple[float, ...], tuple[np.ndarray, np.ndarray]] = {}

    for p in processes:
        unit, power = canonical_unit_for_process(p)
        dlo, dhi, grid, v = _process_domain(p)
        gk = p.grid_eV
        pair_g = grid_cache.get(gk)
        if pair_g is None:
            pair_g = (grid, np.log(grid))
            grid_cache[gk] = pair_g
        units.append(unit)
        powers.append(power)
        dlos.append(dlo)
        dhis.append(dhi)
        grids.append(pair_g[0])
        log_grids.append(pair_g[1])
        vals.append(v)

    global_dlo = max(dlos) if dlos else 0.0
    global_dhi = min(dhis) if dhis else float("inf")
    if global_dhi < global_dlo:
        raise ValueError("empty intersecting temperature applicability domain across dataset")

    exc_by_pair: dict[tuple[str, str], list[int]] = {}
    deexc_by_pair: dict[tuple[str, str], list[int]] = {}
    mix_by_pair: dict[tuple[str, str], list[int]] = {}
    ion_by_pair: dict[tuple[str, str], list[int]] = {}
    tbr_by_pair: dict[tuple[str, str], list[int]] = {}
    for i, p in enumerate(processes):
        if p.kind == "excitation":
            exc_by_pair.setdefault((p.from_level_id, p.to_level_id), []).append(i)
        elif p.kind == "deexcitation":
            deexc_by_pair.setdefault((p.from_level_id, p.to_level_id), []).append(i)
        elif p.kind == "ionization":
            ion_by_pair.setdefault((p.from_level_id, p.to_level_id), []).append(i)
        elif p.kind == "recombination" and p.recombination_mechanism == "three_body":
            tbr_by_pair.setdefault((p.from_level_id, p.to_level_id), []).append(i)
        elif p.kind == "collisional_mixing":
            mix_by_pair.setdefault((p.from_level_id, p.to_level_id), []).append(i)

    paired: set[int] = set()
    exc_pairs: list[_ExcPair] = []
    for (lo_id, up_id), e_idxs in exc_by_pair.items():
        d_idxs = deexc_by_pair.get((up_id, lo_id), [])
        if len(e_idxs) != 1 or len(d_idxs) != 1:
            continue
        ie, id_ = e_idxs[0], d_idxs[0]
        if len(grids[id_]) < 2 or grids[ie] is not grids[id_] and not np.array_equal(grids[ie], grids[id_]):
            continue
        gap_eV = float(levels[up_id].energy_eV - levels[lo_id].energy_eV)
        if gap_eV <= 0.0:
            continue
        g_lo = float(levels[lo_id].degeneracy)
        g_up = float(levels[up_id].degeneracy)
        gd = grids[id_]
        upsilon = vals[id_] * (g_up * np.sqrt(gd / KELVIN_TO_EV) / _COLLISION_STRENGTH_PREFACTOR_M3_S)
        exc_pairs.append(_ExcPair(
            ie=ie, id_=id_, grid=gd, log_grid=log_grids[id_], upsilon=upsilon,
            ve=vals[ie], vd=vals[id_], g_lo=g_lo, g_up=g_up, gap_eV=gap_eV,
            dlo_e=dlos[ie], dhi_e=dhis[ie], dlo_d=dlos[id_], dhi_d=dhis[id_],
        ))
        paired.add(ie)
        paired.add(id_)

    mix_pairs: list[_MixPair] = []
    visited_mix: set[tuple[str, str]] = set()
    for (a_id, b_id), ab_idxs in mix_by_pair.items():
        canon = (min(a_id, b_id), max(a_id, b_id))
        if canon in visited_mix:
            continue
        ba_idxs = mix_by_pair.get((b_id, a_id), [])
        if len(ab_idxs) != 1 or len(ba_idxs) != 1:
            continue
        visited_mix.add(canon)
        iab, iba = ab_idxs[0], ba_idxs[0]
        if len(grids[iab]) < 2 or grids[iab] is not grids[iba] and not np.array_equal(grids[iab], grids[iba]):
            continue
        ga = float(levels[a_id].degeneracy)
        gb = float(levels[b_id].degeneracy)
        gab = grids[iab]
        upsilon = vals[iab] * (ga * np.sqrt(gab / KELVIN_TO_EV) / _COLLISION_STRENGTH_PREFACTOR_M3_S)
        mix_pairs.append(_MixPair(
            iab=iab, iba=iba, grid=gab, log_grid=log_grids[iab], upsilon=upsilon,
            vab=vals[iab], vba=vals[iba], ga=ga, gb=gb,
            dlo_ab=dlos[iab], dhi_ab=dhis[iab], dlo_ba=dlos[iba], dhi_ba=dhis[iba],
        ))
        paired.add(iab)
        paired.add(iba)

    ion_pairs: list[_IonPair] = []
    for (n_id, ion_id), i_idxs in ion_by_pair.items():
        t_idxs = tbr_by_pair.get((ion_id, n_id), [])
        if len(i_idxs) != 1 or len(t_idxs) != 1:
            continue
        ii, it = i_idxs[0], t_idxs[0]
        if len(grids[ii]) < 2 or grids[ii] is not grids[it] and not np.array_equal(grids[ii], grids[it]):
            continue
        g_n = int(levels[n_id].degeneracy)
        g_ion = int(levels[ion_id].degeneracy)
        chi_eff = _saha_chi_from_pair(vals[ii], vals[it], grids[ii], g_n, g_ion)
        if chi_eff is None:
            continue
        gi = grids[ii]
        reduced = np.where(vals[ii] > 0.0, vals[ii] * np.exp(np.minimum(chi_eff / gi, 700.0)), 0.0)
        ion_pairs.append(_IonPair(
            ii=ii, it=it, grid=gi, log_grid=log_grids[ii], vi=vals[ii], vt=vals[it],
            reduced=reduced, chi_eff=chi_eff, g_n=g_n, g_ion=g_ion,
            dlo_i=dlos[ii], dhi_i=dhis[ii], dlo_t=dlos[it], dhi_t=dhis[it],
        ))
        paired.add(ii)
        paired.add(it)

    unpaired = tuple(
        _UnpairedEntry(idx=i, grid=grids[i], log_grid=log_grids[i], vals=vals[i], dlo=dlos[i], dhi=dhis[i])
        for i in range(len(processes))
        if i not in paired
    )
    compiled = _CompiledDataset(
        process_count=len(processes),
        units=tuple(units),
        powers=tuple(powers),
        dlos=tuple(dlos),
        dhis=tuple(dhis),
        grids=tuple(grids),
        vals=tuple(vals),
        global_dlo=global_dlo,
        global_dhi=global_dhi,
        exc_pairs=tuple(exc_pairs),
        mix_pairs=tuple(mix_pairs),
        ion_pairs=tuple(ion_pairs),
        unpaired=unpaired,
        paired_indices=frozenset(paired),
    )
    _COMPILED_CACHE[key] = (weakref.ref(dataset), compiled)
    while len(_COMPILED_CACHE) > _CACHE_MAX_SIZE:
        _COMPILED_CACHE.popitem(last=False)
    return compiled


def evaluate_dataset_processes(
    dataset: AtomicKineticDataset,
    te_eV: float,
    *,
    policy: TemperatureEvaluationPolicy = "frozen_default",
) -> tuple[list[RateEvaluation], dict[str, Any]]:
    """Evaluate every kinetic process in ``dataset`` at ``te_eV`` under ``policy``."""
    te = float(te_eV)
    if not math.isfinite(te) or te <= 0.0:
        raise ValueError(f"electron temperature must be finite positive: {te_eV}")

    if policy == "frozen_default":
        evals = [evaluate_kinetic_process(p, te) for p in dataset.processes]
        return evals, {
            "policy": "frozen_default",
            "on_all_nodes": None,
            "paired_excitation_count": 0,
            "paired_zero_gap_count": 0,
            "paired_ionization_tbr_count": 0,
            "unpaired_count": len(evals),
            "max_exc_detailed_balance_residual": None,
            "max_ion_tbr_detailed_balance_residual": None,
        }

    if policy not in CONTINUOUS_TEMPERATURE_POLICIES:
        raise ValueError(f"unsupported temperature evaluation policy: {policy!r}")

    compiled = _compile_dataset(dataset)
    processes = dataset.processes
    tol_global = 1e-12 * max(abs(compiled.global_dhi), 1.0)
    if not (compiled.global_dlo - tol_global <= te <= compiled.global_dhi + tol_global):
        raise ValueError(
            f"temperature {te:g} eV outside continuous domain "
            f"[{compiled.global_dlo:g}, {compiled.global_dhi:g}] eV ({policy})"
        )

    log_x = policy == "continuous_upsilon_logte_v1"
    log_te = math.log(te)
    sqrt_tk = math.sqrt(te / KELVIN_TO_EV)
    units = compiled.units
    powers = compiled.powers
    n = compiled.process_count
    results: list[RateEvaluation | None] = [None] * n

    def _mk(i: int, coeff: float, label: str, dlo: float, dhi: float) -> RateEvaluation:
        if not math.isfinite(coeff) or coeff < 0.0:
            raise ValueError(f"evaluated rate is not finite nonnegative: {processes[i].process_id}")
        g = compiled.grids[i]
        return RateEvaluation(
            process_id=processes[i].process_id,
            coefficient_si=coeff,
            canonical_unit=units[i],
            density_power=powers[i],
            temperature_eV=te,
            grid_min_eV=float(g[0]),
            grid_max_eV=float(g[-1]),
            temperature_in_table=True,
            temperature_in_applicability=True,
            interpolation=label,
            extrapolation_used=False,
        )

    # Fast check if all unique grids contain te exactly.
    seen_grids: dict[int, int | None] = {}
    on_all_nodes = True
    for g in compiled.grids:
        gid = id(g)
        if gid not in seen_grids:
            seen_grids[gid] = _exact_grid_index(g, te)
        if seen_grids[gid] is None:
            on_all_nodes = False
            break

    if on_all_nodes:
        exact_label = f"{policy}:exact_node"
        for i in range(n):
            g = compiled.grids[i]
            idx = seen_grids[id(g)]
            if idx is None:
                idx = _exact_grid_index(g, te)
            assert idx is not None
            results[i] = _mk(i, float(compiled.vals[i][idx]), exact_label, compiled.dlos[i], compiled.dhis[i])
        return [r for r in results if r is not None], {
            "policy": policy,
            "on_all_nodes": True,
            "paired_excitation_count": 0,
            "paired_zero_gap_count": 0,
            "paired_ionization_tbr_count": 0,
            "unpaired_count": n,
            "max_exc_detailed_balance_residual": 0.0,
            "max_ion_tbr_detailed_balance_residual": 0.0,
        }

    paired_label = f"{policy}:paired_upsilon"
    mix_label = f"{policy}:paired_zero_gap_upsilon"
    ion_label = f"{policy}:paired_saha_tbr"
    exact_label = f"{policy}:exact_node"
    unp_label = f"{policy}:unpaired_log_interp" if log_x else f"{policy}:unpaired_linear_interp"
    max_exc_res = 0.0
    max_ion_res = 0.0

    for ep in compiled.exc_pairs:
        ex_idx = _exact_grid_index(ep.grid, te)
        if ex_idx is not None:
            k_down = float(ep.vd[ex_idx])
            k_up = float(ep.ve[ex_idx])
            lbl = exact_label
        else:
            ups = _bracket_interp_positive(
                ep.grid, ep.log_grid, ep.upsilon, te, log_te,
                log_x=log_x, log_y_when_positive=False,
            )
            k_down = _COLLISION_STRENGTH_PREFACTOR_M3_S * ups / (ep.g_up * sqrt_tk)
            ratio = (ep.g_up / ep.g_lo) * math.exp(-ep.gap_eV / te)
            k_up = k_down * ratio
            lbl = paired_label
            if k_down > 0.0 and ratio > 0.0:
                res = abs((k_up / k_down) / ratio - 1.0)
                if res > max_exc_res:
                    max_exc_res = res
        results[ep.ie] = _mk(ep.ie, k_up, lbl, ep.dlo_e, ep.dhi_e)
        results[ep.id_] = _mk(ep.id_, k_down, lbl, ep.dlo_d, ep.dhi_d)

    for mp in compiled.mix_pairs:
        ex_idx = _exact_grid_index(mp.grid, te)
        if ex_idx is not None:
            k_ab = float(mp.vab[ex_idx])
            k_ba = float(mp.vba[ex_idx])
            lbl = exact_label
        else:
            ups = _bracket_interp_positive(
                mp.grid, mp.log_grid, mp.upsilon, te, log_te,
                log_x=log_x, log_y_when_positive=False,
            )
            k_ab = _COLLISION_STRENGTH_PREFACTOR_M3_S * ups / (mp.ga * sqrt_tk)
            ratio = mp.ga / mp.gb
            k_ba = k_ab * ratio
            lbl = mix_label
            if k_ab > 0.0:
                res = abs((k_ba / k_ab) / ratio - 1.0)
                if res > max_exc_res:
                    max_exc_res = res
        results[mp.iab] = _mk(mp.iab, k_ab, lbl, mp.dlo_ab, mp.dhi_ab)
        results[mp.iba] = _mk(mp.iba, k_ba, lbl, mp.dlo_ba, mp.dhi_ba)

    for ip in compiled.ion_pairs:
        ex_idx = _exact_grid_index(ip.grid, te)
        if ex_idx is not None:
            k_ion = float(ip.vi[ex_idx])
            b_tbr = float(ip.vt[ex_idx])
            lbl = exact_label
        else:
            r_val = _bracket_interp_positive(
                ip.grid, ip.log_grid, ip.reduced, te, log_te,
                log_x=log_x, log_y_when_positive=True,
            )
            k_ion = r_val * math.exp(-min(ip.chi_eff / te, 700.0))
            if k_ion <= 0.0:
                b_tbr = 0.0
            else:
                b_tbr = three_body_from_ionization(
                    k_ion, te,
                    ionization_energy_eV=ip.chi_eff,
                    neutral_statistical_weight=ip.g_n,
                    ion_statistical_weight=ip.g_ion,
                )
                log_expected = (
                    math.log(k_ion) + math.log(ip.g_n) - math.log(2.0) - math.log(ip.g_ion)
                    + _SAHA_LOG_CONST - 1.5 * math.log(te) + ip.chi_eff / te
                )
                if b_tbr > 0.0 and math.isfinite(log_expected):
                    res = abs(math.log(b_tbr) - log_expected)
                    if res > max_ion_res:
                        max_ion_res = res
            lbl = ion_label
        results[ip.ii] = _mk(ip.ii, k_ion, lbl, ip.dlo_i, ip.dhi_i)
        results[ip.it] = _mk(ip.it, b_tbr, lbl, ip.dlo_t, ip.dhi_t)

    for ue in compiled.unpaired:
        ex_idx = _exact_grid_index(ue.grid, te)
        if ex_idx is not None:
            coeff = float(ue.vals[ex_idx])
            lbl = exact_label
        elif len(ue.grid) == 1:
            coeff = float(ue.vals[0])
            lbl = f"{policy}:constant_single_point"
        else:
            coeff = _bracket_interp_positive(
                ue.grid, ue.log_grid, ue.vals, te, log_te,
                log_x=log_x, log_y_when_positive=True,
            )
            lbl = unp_label
        results[ue.idx] = _mk(ue.idx, coeff, lbl, ue.dlo, ue.dhi)

    final_evals = [r for r in results if r is not None]
    if len(final_evals) != n:
        raise RuntimeError("incomplete process evaluation")
    return final_evals, {
        "policy": policy,
        "on_all_nodes": False,
        "paired_excitation_count": len(compiled.exc_pairs),
        "paired_zero_gap_count": len(compiled.mix_pairs),
        "paired_ionization_tbr_count": len(compiled.ion_pairs),
        "unpaired_count": len(compiled.unpaired),
        "max_exc_detailed_balance_residual": max_exc_res,
        "max_ion_tbr_detailed_balance_residual": max_ion_res,
    }
