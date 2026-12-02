"""Exact coordinate-based merging; synthetic new arrays are not physical results."""

import importlib.util
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.system import PopulationConstraint, RateSystem, solve_population
from arspectwin.kinetics.temperature_rate_bundle import PairedRate, select_rate_records

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "reports/m2_escape_scan_20261022_v0.1.0/scan.npz"
FIELDS = ("population_fraction", "matrix_s", "line_radiance_W_m2_sr")


def api():
    assert importlib.util.find_spec("arspectwin.kinetics.temperature_population_grid") is not None
    from arspectwin.kinetics import temperature_population_grid

    return temperature_population_grid


def grids():
    with np.load(OLD, allow_pickle=False) as z:
        old = {k: z[k].copy() for k in z.files}
    new = {k: v.copy() for k, v in old.items() if k != "reused_baseline"}
    new["temperature_eV"] = np.array([2.0, 4.0])
    new["case_index"] = np.arange(6)
    new["case_temperature_eV"] = np.repeat([2.0, 4.0], 3)
    new["case_electron_density_m3"] = np.tile([1e15, 1e16, 1e17], 2)
    for key in FIELDS:
        new[key] = old[key][:, :6].copy()
    # Deliberately reorder old cases; metadata, not ordinal Te guesses, must drive copying.
    order = np.array([8, 0, 4, 1, 7, 2, 6, 3, 5])
    for key in (*FIELDS, "reused_baseline"):
        old[key] = old[key][:, order].copy()
    for key in ("case_temperature_eV", "case_electron_density_m3"):
        old[key] = old[key][order].copy()
    return old, new


@pytest.mark.local_reports
def test_merge_copies648_old_and432_new_by_coordinates_without_modifying_inputs():
    old, new = grids()
    before = old["population_fraction"].copy()
    out = api().merge_temperature_grids(old, new)
    assert out["population_fraction"].shape == (2, 15, 6, 6, 15)
    assert out["matrix_s"].shape == (2, 15, 6, 6, 15, 15)
    assert out["line_radiance_W_m2_sr"].shape == (2, 15, 6, 6, 29)
    assert np.count_nonzero(out["reused_old_scan"]) == 648
    assert np.count_nonzero(out["origin"] == "computed") == 432
    for j, (te, ne) in enumerate(
        zip(out["case_temperature_eV"], out["case_electron_density_m3"], strict=True)
    ):
        source = old if te in (1.0, 3.0, 5.0) else new
        i = np.flatnonzero(
            (source["case_temperature_eV"] == te) & (source["case_electron_density_m3"] == ne)
        ).item()
        assert out["origin_case_index"][j] == i
        for key in FIELDS:
            assert np.array_equal(out[key][:, j], source[key][:, i])
    assert np.array_equal(old["population_fraction"], before)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_coordinate",
        "wrong_te",
        "beta",
        "states",
        "branches",
        "shape",
        "nonfinite",
        "negative",
        "dtype",
    ],
)
@pytest.mark.local_reports
def test_merge_rejects_incompatible_or_incomplete_inputs(change):
    old, new = grids()
    if change == "duplicate_coordinate":
        new["case_electron_density_m3"][1] = new["case_electron_density_m3"][0]
    elif change == "wrong_te":
        new["case_temperature_eV"][0] = 3.0
    elif change in ("beta", "states", "branches"):
        key = {"beta": "beta_1s2", "states": "state_ids", "branches": "transition_ids"}[change]
        new[key] = new[key][::-1].copy()
    elif change == "shape":
        new["matrix_s"] = new["matrix_s"][:, :5]
    elif change == "nonfinite":
        new["matrix_s"][0, 0, 0, 0, 0, 0] = np.nan
    elif change == "negative":
        new["line_radiance_W_m2_sr"][0, 0, 0, 0, 0] = -1.0
    else:
        new["population_fraction"] = new["population_fraction"].astype(np.float32)
    with pytest.raises(ValueError):
        api().merge_temperature_grids(old, new)


@pytest.fixture(scope="module")
def physical_inputs():
    atomic = load_atomic_snapshot(
        ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
    ).snapshot
    resonance = extract_resonance_snapshot(
        ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt", atomic
    )
    data = json.loads(
        (ROOT / "reports/m2_temperature_rates_20261022_v0.1.0/rates.json").read_text(
            encoding="utf-8"
        )
    )
    return atomic, resonance, [PairedRate.model_validate(r) for r in data["rate_records"]]


@pytest.mark.parametrize(
    "te,onset",
    [(2.0, "zero_onset"), (2.0, "clipped_table"), (4.0, "zero_onset"), (4.0, "clipped_table")],
)
@pytest.mark.local_reports
def test139_processes_use_ne_once_and_new_temperature_reverse_rates(physical_inputs, te, onset):
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(rows, atomic, te, onset_policy=onset)
    betas = {t.upper_level_id: 0.0 for t in resonance.transitions}
    networks = [
        api().assemble_temperature_network(
            atomic, resonance, selected, electron_density_m3=ne, escape_factors=betas
        )
        for ne in (1e15, 1e17)
    ]
    levels = {x.level_id: x for x in atomic.levels}
    for net, ne in zip(networks, (1e15, 1e17), strict=True):
        assert len(net.active_processes) == 139 and not net.disabled_processes
        lookup = {p.process_id: p for p in net.active_processes}
        for r in rows:
            if r.electron_temperature_eV != te or r.onset_policy not in ("shared_ground", onset):
                continue
            prefix = {
                "ground": ("electron-excitation:", "electron-deexcitation:"),
                "stepwise": ("stepwise-4s_to_4p:", "stepwise-4p_to_4s:"),
                "mixing": ("4s-mixing-up:", "4s-mixing-down:"),
            }[r.family]
            assert lookup[prefix[0] + r.process_id].rate_s == ne * r.excitation_m3_s
            lo = levels.get(r.lower_level_id)
            hi = levels[r.upper_level_id]
            expected = r.excitation_m3_s * (lo.degeneracy if lo else 1) / hi.degeneracy
            expected *= math.exp((hi.energy_eV - (lo.energy_eV if lo else 0)) / te)
            assert lookup[prefix[1] + r.process_id].rate_s == pytest.approx(
                ne * expected, rel=2e-14
            )
        pop = solve_population(net.system, PopulationConstraint(1.0)).population_m3
        diag = api().population_diagnostics(net.system, pop)
        assert diag["population_relative_residual"] <= 1e-10
        assert diag["relative_column_conservation"] <= 1e-14
    for p, q in zip(networks[0].active_processes, networks[1].active_processes, strict=True):
        factor = (
            1.0
            if p.process_group in ("radiative_4p_to_4s", "4s_resonance_ground_radiation")
            else 100.0
        )
        assert q.rate_s == pytest.approx(p.rate_s * factor, rel=2e-14)


@pytest.mark.parametrize("ne", [True, 0.0, float("nan")])
@pytest.mark.local_reports
def test_invalid_density_rejected(physical_inputs, ne):
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(rows, atomic, 2.0, onset_policy="zero_onset")
    with pytest.raises(ValueError):
        api().assemble_temperature_network(
            atomic,
            resonance,
            selected,
            electron_density_m3=ne,
            escape_factors={t.upper_level_id: 1.0 for t in resonance.transitions},
        )


@pytest.mark.local_reports
def test_incomplete_coefficients_rejected(physical_inputs):
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(rows, atomic, 2.0, onset_policy="zero_onset")
    with pytest.raises(ValueError):
        api().assemble_temperature_network(
            atomic,
            resonance,
            replace(selected, stepwise=selected.stepwise[:-1]),
            electron_density_m3=1e16,
            escape_factors={t.upper_level_id: 1.0 for t in resonance.transitions},
        )


@pytest.mark.parametrize("pop", [[1.0, 0.0], [-1.0, 2.0], [0.2, 0.4], [float("nan"), 0.0]])
def test_population_diagnostics_reject_bad_solution(pop):
    system = RateSystem(("g", "e"), np.array([[-2.0, 4.0], [2.0, -4.0]]), np.zeros(2))
    with pytest.raises(ValueError):
        api().population_diagnostics(system, np.array(pop))
