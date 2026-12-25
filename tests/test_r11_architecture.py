# ruff: noqa: E501
"""R1.1 tests: portable manifest/restore, canonical SI rate evaluation, full-matrix solver checks and explicit missing metrics."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.rate_evaluation import (
    evaluate_kinetic_process,
    evaluate_radiative_rate,
    interpolate_rate_curve_loglog,
)
from arspectwin.simulate.cr_metrics import compute_cr_metrics
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_data_manifest,
    load_registry,
    resolve_model_asset,
    resolve_model_path,
    restore_model_asset,
    verify_model_dataset,
    verify_restored_asset,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def _process(unit: str, values: tuple[float, float], *, mechanism: str | None = None) -> KineticProcess:
    return KineticProcess.model_validate({
        "process_id": "p",
        "from_level_id": "A",
        "to_level_id": "B",
        "kind": "ionization" if mechanism is None else "recombination",
        "recombination_mechanism": mechanism,
        "quantity": "maxwellian_rate" if mechanism != "three_body" else "maxwellian_three_body_rate",
        "unit": unit,
        "axis": "electron_temperature_eV",
        "grid_eV": (1.0, 2.0),
        "density_grid_m3": (),
        "values": values,
        "source_id": "synthetic-r11",
        "applicability": None,
        "uncertainty": None,
    })


def test_rate_evaluation_normalizes_cgs_and_si_equivalently() -> None:
    m3 = evaluate_kinetic_process(_process("m3/s", (1.0e-15, 2.0e-15)), 1.5)
    cm3 = evaluate_kinetic_process(_process("cm3/s", (1.0e-9, 2.0e-9)), 1.5)
    assert m3.canonical_unit == cm3.canonical_unit == "m3/s"
    assert m3.density_power == cm3.density_power == 1
    assert m3.coefficient_si == pytest.approx(cm3.coefficient_si, rel=1e-15)
    assert m3.per_second(1e17) == pytest.approx(cm3.per_second(1e17), rel=1e-15)
    m6 = evaluate_kinetic_process(_process("m6/s", (1.0e-30, 2.0e-30), mechanism="three_body"), 1.5)
    cm6 = evaluate_kinetic_process(_process("cm6/s", (1.0e-18, 2.0e-18), mechanism="three_body"), 1.5)
    assert m6.canonical_unit == cm6.canonical_unit == "m6/s"
    assert m6.density_power == cm6.density_power == 2
    assert m6.per_second(1e17) == pytest.approx(cm6.per_second(1e17), rel=1e-15)
    assert m6.per_second(1e17) == pytest.approx(m6.coefficient_si * 1e34, rel=1e-15)


def test_rate_evaluation_rejects_out_of_domain_by_default_and_allows_explicit_extrapolation() -> None:
    p = _process("m3/s", (1.0e-15, 2.0e-15))
    assert evaluate_kinetic_process(p, 2.0).temperature_in_table is True
    with pytest.raises(ValueError, match="outside rate domain"):
        evaluate_kinetic_process(p, 3.0)
    with pytest.raises(ValueError, match="outside rate domain"):
        evaluate_kinetic_process(p, 0.5)
    extrap = evaluate_kinetic_process(p, 3.0, allow_extrapolation=True)
    assert extrap.extrapolation_used is True
    assert extrap.coefficient_si == pytest.approx(3.0e-15, rel=1e-15)


def test_radiative_rate_density_power_zero_and_loglog_intake() -> None:
    class _T:
        transition_id = "t"
        einstein_a_s = 1.0e8

    ev = evaluate_radiative_rate(_T())
    assert ev.canonical_unit == "s-1" and ev.density_power == 0 and ev.per_second(1e18) == 1.0e8
    interp = interpolate_rate_curve_loglog((1.0, 2.0), (1.0, 4.0), (1.5,))
    assert float(interp[0]) == pytest.approx(2.25, rel=1e-12)
    with pytest.raises(ValueError, match="outside source rate table"):
        interpolate_rate_curve_loglog((1.0, 2.0), (1.0, 4.0), (3.0,))


def test_registry_manifest_resolution_and_restore_if_local_assets_present(tmp_path: Path) -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    assert "dataset_path" not in entry and entry["asset_id"] == "crv12_306state"
    manifest = load_data_manifest()
    asset = next(a for a in manifest["assets"] if a["asset_id"] == "crv12_306state")
    source = ROOT / asset["dataset"]["local_source_path"]
    if not source.is_file():
        pytest.skip("local CR model assets not present in fresh clone")
    restored = restore_model_asset("crv12_306state", tmp_path, registry=registry, manifest=manifest)
    assert restored["dataset_sha256"] == entry["dataset_sha256"]
    verified = verify_restored_asset("crv12_306state", tmp_path)
    assert verified["sha256"] == entry["dataset_sha256"]
    assert verified["explicit_asset_root"] is True
    resolved = resolve_model_asset(entry, asset_root=tmp_path)
    assert resolved["resolution_mode"] == "explicit_asset_root" and resolved["path"].is_file()
    missing_root = tmp_path / "does_not_exist"
    with pytest.raises(ValueError, match="dataset missing"):
        verify_model_dataset(entry, asset_root=missing_root)


def test_isolated_asset_root_cli_logic_if_local_assets_present(tmp_path: Path) -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv1_53state_baseline")
    if not (ROOT / next(a for a in load_data_manifest()["assets"] if a["asset_id"] == "crv1_53state_baseline")["dataset"]["local_source_path"]).is_file():
        pytest.skip("local CR model assets not present in fresh clone")
    restore_model_asset("crv1_53state_baseline", tmp_path, registry=registry)
    from scripts.crv1_run import run_condition

    local = run_condition("crv1_53state_baseline")
    isolated = run_condition("crv1_53state_baseline", asset_root=tmp_path)
    assert isolated["asset_resolution_mode"] == "explicit_asset_root"
    assert isolated["dataset_sha256"] == entry["dataset_sha256"]
    for sp in ("ArI", "ArII", "ArIII"):
        assert isolated["fractions"][sp] == pytest.approx(local["fractions"][sp], rel=1e-12, abs=0.0)


def test_solver_full_matrix_residual_and_metrics_missing_markers_if_local_assets_present() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    if not resolve_model_path(entry).is_file():
        pytest.skip("local CR v1.2 dataset not present in fresh clone")
    ds = verify_model_dataset(entry)
    solved = solve_cr_condition(ds, mode="quasineutral", te_eV=1.0, total_ar_m3=1e18)
    assert solved["solution_acceptance"]["full_matrix_residual_ok"] is True
    assert solved["solution_acceptance"]["nonnegative_ok"] is True
    assert solved["solution_acceptance"]["particle_number_conservation_ok"] is True
    assert solved["solution_acceptance"]["charge_neutrality_ok"] is True
    assert solved["constraint_row_replaced"] is True
    assert solved["full_matrix_normalized_residual"] <= 1e-8
    assert solved["dropped_row_residual_m-3_s-1"] is not None
    # Remove one key-line transition and ensure missing metrics are explicitly marked, never silently zeroed.
    payload = ds.model_dump(mode="json")
    payload["snapshot"]["transitions"] = [t for t in payload["snapshot"]["transitions"] if t["transition_id"] != "rad:ArII:T27->ArII:T08"]
    ds_missing = AtomicKineticDataset.model_validate(payload)
    from arspectwin.simulate.cr_model_registry import model_state_roles

    metrics = compute_cr_metrics(ds_missing, solved, model_state_roles(entry, ds))
    assert "ArII_434p93" in metrics["metric_status"]["missing_key_lines"]
    assert metrics["key_ratio_ArII_480p74_over_434p93"] is None
    assert "key_ratio_ArII_480p74_over_434p93" in metrics["metric_status"]["undefined_metrics"]


def test_r11_closure_summary_is_green() -> None:
    path = ROOT / "docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("R1.1 closure summary not generated yet")
    s = json.loads(path.read_text(encoding="utf-8"))
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
