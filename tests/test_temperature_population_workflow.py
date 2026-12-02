"""Frozen input binding and new-Te population-grid artifact integration."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import elementary_charge

ROOT = Path(__file__).resolve().parents[1]
SCAN = ROOT / "reports/m2_escape_scan_20261022_v0.1.0"
CONFUSION = ROOT / "reports/m2_multiline_confusion_20261022_v0.1.0"
RATES = ROOT / "reports/m2_temperature_rates_20261022_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
RAW = ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt"


def api():
    assert importlib.util.find_spec("workflows.build_m2_temperature_populations") is not None
    from workflows import build_m2_temperature_populations

    return build_m2_temperature_populations


@pytest.mark.local_reports
def test_frozen_scan_rates_and_analysis_sources_are_consistent_before_any_cr():
    x = api().prepare_inputs(SCAN, CONFUSION, RATES, ATOMIC, RAW)
    assert x["old"]["population_fraction"].shape == (2, 9, 6, 6, 15)
    assert len(x["selections"]) == 4 and len(x["bases"]) == 18
    assert len(x["resonance_ids"]) == 2
    assert all(len(n.active_processes) == 139 for n in x["bases"].values())


@pytest.mark.parametrize("source", ["atomic", "nist"])
@pytest.mark.local_reports
def test_unbound_input_path_rejected_before_any_output(tmp_path, source):
    other = tmp_path / "unbound.txt"
    other.write_text("not the frozen source", encoding="utf-8")
    with pytest.raises(ValueError, match="bound|source"):
        api().prepare_inputs(
            SCAN,
            CONFUSION,
            RATES,
            other if source == "atomic" else ATOMIC,
            other if source == "nist" else RAW,
        )


@pytest.mark.local_reports
def test_complete_grid_has432_actual_solves648_exact_reuses_and_saved_processes(
    tmp_path, monkeypatch
):
    a = api()
    calls = []
    original = a.solve_population

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(a, "solve_population", counted)
    out = tmp_path / "grid"
    m = a.build(SCAN, CONFUSION, RATES, ATOMIC, RAW, out)
    assert m["status"] == "completed", m.get("error")
    assert len(calls) == m["population_solves"] == 432
    assert m["reused_populations"] == 648
    assert m["new_rate_averages"] == m["source_forwards"] == m["instrument_forwards"] == 0
    z = a.load_grid(out, ATOMIC)
    assert z["population_fraction"].shape == (2, 15, 6, 6, 15)
    assert z["process_rate_s"].shape == (2, 15, 6, 6, 139)
    assert z["origin"].shape == (2, 15, 6, 6)
    with np.load(SCAN / "scan.npz", allow_pickle=False) as old:
        for i, (te, ne) in enumerate(
            zip(old["case_temperature_eV"], old["case_electron_density_m3"], strict=True)
        ):
            j = np.flatnonzero(
                (z["case_temperature_eV"] == te) & (z["case_electron_density_m3"] == ne)
            ).item()
            for key in ("matrix_s", "population_fraction", "line_radiance_W_m2_sr"):
                assert np.array_equal(z[key][:, j], old[key][:, i])
            assert z["origin_case_index"][j] == i
    # Independent vectorized reconstruction from saved process definitions/rates.
    rebuilt = np.zeros_like(z["matrix_s"])
    states = list(z["state_ids"])
    for j, (lo, hi) in enumerate(
        zip(z["process_from_state_ids"], z["process_to_state_ids"], strict=True)
    ):
        source, target = states.index(lo), states.index(hi)
        rebuilt[..., source, source] -= z["process_rate_s"][..., j]
        rebuilt[..., target, source] += z["process_rate_s"][..., j]
    assert np.array_equal(rebuilt, z["matrix_s"])
    assert np.max(abs(z["population_fraction"].sum(axis=-1) - 1)) <= 1e-10
    assert np.all(z["population_fraction"] >= 0)
    residual = np.einsum("...ij,...j->...i", rebuilt, z["population_fraction"])
    scale = np.linalg.norm(rebuilt, ord=2, axis=(-2, -1))
    scale *= np.linalg.norm(z["population_fraction"], axis=-1)
    assert np.max(np.linalg.norm(residual, axis=-1) / scale) <= 1e-10
    from arspectwin.atomic import load_atomic_snapshot

    atomic = load_atomic_snapshot(ATOMIC).snapshot
    levels = {level.level_id: level for level in atomic.levels}
    requested = json.loads((out / "request.snapshot.json").read_text(encoding="utf-8"))
    request = requested["spectrum_request"]
    for j, t in enumerate(atomic.transitions):
        upper = states.index(t.upper_level_id)
        expected = z["population_fraction"][..., upper] * t.einstein_a_s
        expected *= levels[t.upper_level_id].energy_eV - levels[t.lower_level_id].energy_eV
        expected *= elementary_charge * request["total_argon_density_m3"]
        expected *= request["line_of_sight_m"] / (4 * np.pi)
        np.testing.assert_allclose(z["line_radiance_W_m2_sr"][..., j], expected, rtol=2e-14)
    with (out / "case-origins.csv").open("a", encoding="utf-8") as stream:
        stream.write("tamper\n")
    with pytest.raises(ValueError, match="inventory"):
        a.inspect(out)


def test_output_guards_preserve_existing_and_frozen_inputs(tmp_path):
    existing = tmp_path / "existing"
    existing.mkdir()
    for out in (existing, SCAN / "child", RATES / "child"):
        with pytest.raises((FileExistsError, ValueError)):
            api().build(SCAN, CONFUSION, RATES, ATOMIC, RAW, out)


@pytest.mark.local_reports
def test_solver_failure_records_failed_manifest_without_touching_old_grid(tmp_path, monkeypatch):
    a = api()

    def failed(*args, **kwargs):
        raise ValueError("injected singular matrix")

    monkeypatch.setattr(a, "solve_population", failed)
    out = tmp_path / "failed"
    m = a.build(SCAN, CONFUSION, RATES, ATOMIC, RAW, out)
    assert m["status"] == "failed" and m["population_solves"] == 1
    assert m["error"]["message"] == "injected singular matrix"
    assert a.inspect(out)["status"] == "failed"
    with pytest.raises(ValueError, match="completed"):
        a.load_grid(out, ATOMIC)
