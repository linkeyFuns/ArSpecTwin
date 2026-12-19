"""V0.10-B controlled argon/charge ledger closure tests (synthetic inputs).

The layer-C ledger is algebraic bookkeeping under explicit independent-population
assumptions; it is not ionization kinetics and does not close the energy budget.
All compositions below are synthetic software test fixtures.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from arspectwin.atomic.io import file_sha256
from arspectwin.run import _canonical, _digest
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.composition_closure import (
    evaluate_argon_charge_inventory,
    inventory_for_population,
)
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    ScientificModelSpec,
    build_preset_scientific_spec,
)
from backend.main import app
from backend.virtual_lab import (
    ArgonChargeInventorySummary,
    VirtualLabService,
    VirtualSynthesizeResponse,
    _argon_inventory_summary,
)

ENDPOINT = "/api/scene-lab/virtual"


def _evaluate(
    *,
    neutral: float = 1.0e20,
    ratio: float | None = 0.01,
    parameterization: str = "density_ratio",
    electron: float | None = 1.0e18,
    mode: str = "require_quasineutral_argon_only",
    total: float | None = None,
):
    return evaluate_argon_charge_inventory(
        neutral_argon_density_m3=neutral,
        resolved_ar_ii_density_ratio=ratio,
        ar_ii_abundance_parameterization=parameterization,  # type: ignore[arg-type]
        ar_ii_excitation_temperature_eV=1.8,
        input_electron_density_m3=electron,
        charge_balance_mode=mode,  # type: ignore[arg-type]
        declared_total_argon_density_m3=total,
    )


def _spec_raw(
    *,
    electron_density: float | None = 1.0e18,
    mode: str = "require_quasineutral_argon_only",
    total: float | None = 1.01e20,
    ratio: float | None = 0.01,
    ionization_fraction: float | None = None,
    neutral: float = 1.0e20,
) -> dict[str, object]:
    base = build_preset_scientific_spec("ar_i_ar_ii")
    pop = BoltzmannNeutralGasPopulationSpec(
        excitation_temperature_eV=0.7,
        neutral_argon_density_m3=neutral,
        line_of_sight_m=0.05,
        ar_ii_to_ar_i_density_ratio=ratio if ionization_fraction is None else None,
        single_ionization_fraction=ionization_fraction,
        ar_ii_excitation_temperature_eV=1.8,
        charge_balance_mode=mode,  # type: ignore[arg-type]
        total_argon_density_m3=total,
    )
    raw = base.model_dump(mode="json")
    raw["population_model"] = pop.model_dump(mode="json")
    raw["radiation_structure"] = {
        **raw["radiation_structure"],
        "electron_density_m3": electron_density,
    }
    return raw


def test_consistent_quasineutral_closure_via_density_ratio_and_fraction() -> None:
    inventory, violations = _evaluate(total=1.01e20, electron=1.0e18)
    assert violations == ()
    assert inventory.consistent and inventory.quasineutral_enforced
    assert inventory.argon_density_m3 == 1.0e20
    assert inventory.ion_density_m3 == pytest.approx(1.0e18)
    assert inventory.total_argon_density_m3 == pytest.approx(1.01e20)
    assert inventory.required_electron_density_m3 == pytest.approx(1.0e18)
    assert inventory.argon_nuclei_residual_m3 == 0.0
    assert inventory.charge_number_residual_m3 == 0.0
    assert inventory.population_model == "independent_species_boltzmann"
    assert inventory.ar_ii_abundance_parameterization == "density_ratio"

    fraction = 0.01
    required = 1.0e20 * fraction / (1.0 - fraction)
    inv_x, viol_x = _evaluate(
        ratio=fraction / (1.0 - fraction),
        parameterization="single_ionization_fraction",
        electron=required,
        total=1.0e20 + required,
    )
    assert viol_x == ()
    assert inv_x.consistent
    assert inv_x.ar_ii_abundance_parameterization == "single_ionization_fraction"
    assert inv_x.required_electron_density_m3 == pytest.approx(required)


def test_inconsistent_electron_density_reports_residual_and_rejects() -> None:
    inventory, violations = _evaluate(electron=5.0e16)
    assert not inventory.consistent
    assert inventory.quasineutral_consistent is False
    assert inventory.charge_number_residual_m3 == pytest.approx(9.5e17)
    assert len(violations) == 1
    text = violations[0]
    assert "准中性账本不一致" in text
    assert "1e+18" in text and "5e+16" in text and "9.5e+17" in text


def test_declared_total_argon_mismatch_reports_nuclei_residual() -> None:
    inventory, violations = _evaluate(total=1.02e20, electron=1.0e18)
    assert not inventory.consistent
    assert not inventory.nuclei_consistent
    assert inventory.argon_nuclei_residual_m3 == pytest.approx(1.01e20 - 1.02e20)
    assert any("总氩账本不一致" in item for item in violations)
    assert any("-1e+18" in item or "-1e18" in item for item in violations)


def test_independent_mode_allows_mismatch_but_reports_residuals() -> None:
    inventory, violations = _evaluate(electron=5.0e16, mode="independent")
    assert violations == ()
    assert inventory.consistent  # no enforced charge constraint declared
    assert not inventory.quasineutral_enforced
    assert inventory.quasineutral_consistent is False
    assert inventory.charge_number_residual_m3 == pytest.approx(9.5e17)

    no_electron, no_e_violations = _evaluate(electron=None, mode="independent")
    assert no_e_violations == ()
    assert no_electron.charge_number_residual_m3 is None
    assert no_electron.quasineutral_consistent is None

    total_inventory, total_violations = _evaluate(
        mode="independent", total=1.02e20, electron=None
    )
    assert not total_inventory.consistent
    assert not total_inventory.nuclei_consistent
    assert any("总氩账本不一致" in item for item in total_violations)


def test_enforced_mode_requires_electron_and_ar_ii_composition() -> None:
    missing_electron_inventory, missing_electron = _evaluate(electron=None)
    assert not missing_electron_inventory.consistent
    assert any("electron_density_m3" in item for item in missing_electron)

    no_ar_ii_inventory, no_ar_ii = _evaluate(
        ratio=None, parameterization="none", electron=0.0
    )
    assert not no_ar_ii_inventory.consistent
    assert any("Ar II 组成" in item for item in no_ar_ii)


def test_single_ionization_fraction_spec_path_and_preflight() -> None:
    fraction = 0.01
    required = 1.0e20 * fraction / (1.0 - fraction)
    spec = ScientificModelSpec.model_validate(
        _spec_raw(
            ionization_fraction=fraction,
            electron_density=required,
            total=1.0e20 + required,
        )
    )
    assert isinstance(spec.population_model, BoltzmannNeutralGasPopulationSpec)
    assert spec.population_model.single_ionization_fraction == pytest.approx(fraction)
    inventory, violations = inventory_for_population(
        spec.population_model, spec.radiation_structure.electron_density_m3
    )
    assert violations == ()
    assert inventory.consistent
    assert inventory.ar_ii_abundance_parameterization == "single_ionization_fraction"
    assert inventory.required_electron_density_m3 == pytest.approx(required)
    assert evaluate_scientific_compatibility(spec).compatible


def test_invalid_mode_and_nonfinite_inputs_are_rejected() -> None:
    with pytest.raises(ValueError, match="charge_balance_mode"):
        evaluate_argon_charge_inventory(
            neutral_argon_density_m3=1.0e20,
            resolved_ar_ii_density_ratio=0.01,
            ar_ii_abundance_parameterization="density_ratio",
            ar_ii_excitation_temperature_eV=1.8,
            input_electron_density_m3=1.0e18,
            charge_balance_mode="bogus",  # type: ignore[arg-type]
            declared_total_argon_density_m3=None,
        )
    with pytest.raises(ValueError, match="有限正数"):
        _evaluate(neutral=float("nan"))
    with pytest.raises(ValueError, match="有限正数"):
        _evaluate(total=float("nan"))
    with pytest.raises(ValueError, match="有限非负数"):
        _evaluate(electron=float("inf"))


def test_zero_ionization_requires_zero_electrons_when_enforced() -> None:
    ok_inventory, ok_violations = _evaluate(ratio=0.0, electron=0.0, total=1.0e20)
    assert ok_violations == ()
    assert ok_inventory.consistent
    _, bad_violations = _evaluate(ratio=0.0, electron=1.0e10, total=1.0e20)
    assert any("准中性账本不一致" in item for item in bad_violations)


def test_closure_tolerance_boundary() -> None:
    _, inside = _evaluate(electron=1.0e18 * (1.0 + 1.0e-10))
    assert inside == ()
    _, outside = _evaluate(electron=1.0e18 * (1.0 + 1.0e-6))
    assert outside and "准中性账本不一致" in outside[0]


def test_default_serialization_stays_legacy_compatible() -> None:
    pop = BoltzmannNeutralGasPopulationSpec(
        excitation_temperature_eV=0.7,
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.05,
        ar_ii_to_ar_i_density_ratio=0.01,
        ar_ii_excitation_temperature_eV=1.8,
    )
    dumped = pop.model_dump(mode="json")
    assert "charge_balance_mode" not in dumped
    assert "total_argon_density_m3" not in dumped

    base = build_preset_scientific_spec("ar_i_ar_ii")
    raw = base.model_dump(mode="json")
    raw["population_model"] = dumped
    legacy = ScientificModelSpec.model_validate(raw)
    assert evaluate_scientific_compatibility(legacy).compatible


def test_schema_requires_explicit_electron_and_both_species_for_closure() -> None:
    with pytest.raises(ValidationError, match="electron_density_m3"):
        ScientificModelSpec.model_validate(_spec_raw(electron_density=None))

    pure_ar_i = build_preset_scientific_spec("ar_i")
    raw_pure = pure_ar_i.model_dump(mode="json")
    pure_pop = BoltzmannNeutralGasPopulationSpec(
        excitation_temperature_eV=0.7,
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.05,
        charge_balance_mode="require_quasineutral_argon_only",
    )
    raw_pure["population_model"] = pure_pop.model_dump(mode="json")
    raw_pure["radiation_structure"] = {
        **raw_pure["radiation_structure"],
        "electron_density_m3": 0.0,
    }
    with pytest.raises(ValidationError, match="species"):
        ScientificModelSpec.model_validate(raw_pure)

    with pytest.raises(ValidationError):
        BoltzmannNeutralGasPopulationSpec(
            excitation_temperature_eV=0.7,
            neutral_argon_density_m3=1.0e20,
            line_of_sight_m=0.05,
            ar_ii_to_ar_i_density_ratio=0.01,
            ar_ii_excitation_temperature_eV=1.8,
            total_argon_density_m3=0.0,
        )


def test_preflight_checks_closure_consistency_and_total_argon() -> None:
    consistent = ScientificModelSpec.model_validate(_spec_raw())
    assert evaluate_scientific_compatibility(consistent).compatible

    bad_e = ScientificModelSpec.model_validate(_spec_raw(electron_density=5.0e16))
    result = evaluate_scientific_compatibility(bad_e)
    assert not result.compatible
    assert any("准中性账本不一致" in reason for reason in result.rejection_reasons)

    bad_total = ScientificModelSpec.model_validate(_spec_raw(total=1.02e20))
    total_result = evaluate_scientific_compatibility(bad_total)
    assert not total_result.compatible
    assert any("总氩账本不一致" in reason for reason in total_result.rejection_reasons)

    independent_total = ScientificModelSpec.model_validate(
        _spec_raw(mode="independent", total=1.02e20, electron_density=None)
    )
    independent_result = evaluate_scientific_compatibility(independent_total)
    assert not independent_result.compatible
    assert any("总氩账本不一致" in reason for reason in independent_result.rejection_reasons)

    # A closure spec may carry electron_density for the ledger even without continuum/Stark,
    # while an electron temperature remains rejected when no physical process consumes it.
    raw_with_temp = _spec_raw()
    raw_with_temp["radiation_structure"] = {
        **raw_with_temp["radiation_structure"],
        "electron_temperature_eV": 2.5,
    }
    temp_result = evaluate_scientific_compatibility(
        ScientificModelSpec.model_validate(raw_with_temp)
    )
    assert not temp_result.compatible
    assert any("electron_temperature_eV" in reason for reason in temp_result.rejection_reasons)


def test_inventory_summary_helper_and_response_contract_fields() -> None:
    pop = BoltzmannNeutralGasPopulationSpec(
        excitation_temperature_eV=0.7,
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.05,
        ar_ii_to_ar_i_density_ratio=0.01,
        ar_ii_excitation_temperature_eV=1.8,
        charge_balance_mode="require_quasineutral_argon_only",
        total_argon_density_m3=1.01e20,
    )
    summary = _argon_inventory_summary(pop, 1.0e18)
    assert isinstance(summary, ArgonChargeInventorySummary)
    assert summary.consistent and summary.quasineutral_enforced
    assert summary.assumption_note and "不是电离动力学" in summary.assumption_note

    with pytest.raises(ValueError, match="准中性账本不一致"):
        _argon_inventory_summary(pop, 5.0e16)

    schema = app.openapi()["components"]["schemas"]
    assert "ArgonChargeInventorySummary" in schema
    assert "composition_inventory" in schema["VirtualSynthesizeResponse"]["properties"]
    assert "composition_inventory" in schema["VirtualObserveResponse"]["properties"]
    assert "composition_inventory" in VirtualSynthesizeResponse.model_fields


def test_check_compatibility_endpoint_reports_closure_residuals() -> None:
    client = TestClient(app)
    consistent = client.post(
        f"{ENDPOINT}/spec/check-compatibility",
        json={
            "scientific_spec": ScientificModelSpec.model_validate(
                _spec_raw()
            ).model_dump(mode="json")
        },
    )
    assert consistent.status_code == 200 and consistent.json()["compatible"] is True

    inconsistent = client.post(
        f"{ENDPOINT}/spec/check-compatibility",
        json={"scientific_spec": ScientificModelSpec.model_validate(
            _spec_raw(electron_density=5.0e16)
        ).model_dump(mode="json")},
    )
    assert inconsistent.status_code == 200
    payload = inconsistent.json()
    assert payload["compatible"] is False
    assert any("准中性账本不一致" in item for item in payload["rejection_reasons"])

    missing_electron = client.post(
        f"{ENDPOINT}/spec/check-compatibility",
        json={"scientific_spec": _spec_raw(electron_density=None)},
    )
    assert missing_electron.status_code == 422

    synthesis = client.post(
        f"{ENDPOINT}/spec/synthesize",
        json={
            "scientific_spec": ScientificModelSpec.model_validate(
                _spec_raw(electron_density=5.0e16)
            ).model_dump(mode="json")
        },
    )
    assert synthesis.status_code == 422
    assert "准中性账本不一致" in synthesis.json()["detail"]


@pytest.mark.local_raw_data
def test_closure_synthesis_and_observe_expose_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", service)
    client = TestClient(app)
    spec = ScientificModelSpec.model_validate(_spec_raw()).model_dump(mode="json")
    response = client.post(
        f"{ENDPOINT}/spec/synthesize",
        json={
            "scientific_spec": spec,
            "persistence_options": {"save_artifacts": True},
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    inventory = payload["composition_inventory"]
    assert inventory["consistent"] is True
    assert inventory["quasineutral_enforced"] is True
    assert inventory["required_electron_density_m3"] == pytest.approx(1.0e18)
    assert inventory["input_electron_density_m3"] == pytest.approx(1.0e18)
    assert inventory["argon_nuclei_residual_m3"] == 0.0
    assert inventory["charge_number_residual_m3"] == pytest.approx(0.0)
    assert math.isclose(inventory["total_argon_density_m3"], 1.01e20, rel_tol=1e-12)

    archived = client.get(payload["artifacts"]["result.json"])
    assert archived.status_code == 200, archived.text
    assert archived.json()["composition_inventory"]["consistent"] is True
    assert archived.json()["composition_inventory"]["required_electron_density_m3"] == (
        pytest.approx(1.0e18)
    )
    replayed = client.post(f"{ENDPOINT}/runs/{payload['run_id']}/replay")
    assert replayed.status_code == 200, replayed.text
    assert replayed.json()["replay_matched"] is True

    presets = client.get(f"{ENDPOINT}/presets").json()["builtin_presets"]
    instrument = next(p for p in presets if p["config_id"] == "array-standard-v08")
    instrument.update(band_min_nm=430.0, band_max_nm=490.0)
    observed = client.post(f"{ENDPOINT}/spec/observe", json={
        "physics_cache_id": payload["physics_cache_id"],
        "require_cached": True,
        "instrument": instrument,
        "parent_run_id": payload["run_id"],
        "persistence_options": {"save_artifacts": True},
    })
    assert observed.status_code == 200, observed.text
    observation = observed.json()
    assert observation["composition_inventory"] == inventory
    assert observation["instrument_enabled"] is True
    assert sum(observation["expected_observation"]) > 0.0
    archived_observation = client.get(observation["artifacts"]["result.json"])
    assert archived_observation.status_code == 200, archived_observation.text
    assert archived_observation.json()["composition_inventory"] == inventory
    replayed_observation = client.post(f"{ENDPOINT}/runs/{observation['run_id']}/replay")
    assert replayed_observation.status_code == 200, replayed_observation.text
    assert replayed_observation.json()["replay_matched"] is True

    scanned = client.post(f"{ENDPOINT}/sweep", json={
        "scientific_spec": spec, "parameter": "excitation_temperature_eV",
        "values": [0.7, 0.8], "instruments": [instrument], "save_artifacts": True,
    })
    assert scanned.status_code == 200, scanned.text
    dataset = scanned.json()
    assert dataset["physical_synthesis_count"] == dataset["total_observations"] == 2
    replayed_sweep = client.post(f"{ENDPOINT}/sweeps/{dataset['run_id']}/replay")
    assert replayed_sweep.status_code == 200, replayed_sweep.text
    assert replayed_sweep.json()["replay_matched"] is True


@pytest.mark.parametrize(
    ("mode", "total", "locked_axes"),
    [
        (
            "require_quasineutral_argon_only", None,
            {"ar_ii_to_ar_i_density_ratio", "electron_density_m3"},
        ),
        (
            "require_quasineutral_argon_only", 1.01e20,
            {"ar_ii_to_ar_i_density_ratio", "electron_density_m3"},
        ),
        ("independent", 1.01e20, {"ar_ii_to_ar_i_density_ratio"}),
        ("independent", None, set()),
    ],
)
def test_composition_restricts_only_dependent_sweep_axes(
    mode: str, total: float | None, locked_axes: set[str],
) -> None:
    client = TestClient(app)
    spec = ScientificModelSpec.model_validate(_spec_raw(mode=mode, total=total))
    raw = spec.model_dump(mode="json")
    raw["radiation_structure"].update(include_continuum=True, electron_temperature_eV=2.0)
    axes = client.post(f"{ENDPOINT}/spec/sweep-axes", json=raw)
    assert axes.status_code == 200, axes.text
    available = {axis["parameter"] for axis in axes.json()}
    assert {"excitation_temperature_eV", "electron_temperature_eV"} <= available
    assert {"ar_ii_to_ar_i_density_ratio", "electron_density_m3"} - available == locked_axes

    presets = client.get(f"{ENDPOINT}/presets").json()["builtin_presets"]
    instrument = next(p for p in presets if p["config_id"] == "array-standard-v08")
    # Both values are inside the old relative tolerance. Only genuinely independent axes
    # should be accepted for new scans, even when small changes could pass the residual check.
    current = {"ar_ii_to_ar_i_density_ratio": 0.01, "electron_density_m3": 1e18}
    for parameter in locked_axes:
        value = current[parameter]
        response = client.post(f"{ENDPOINT}/sweep", json={
            "scientific_spec": raw, "parameter": parameter,
            "values": [value, value * (1 + 1e-12)], "instruments": [instrument],
        })
        assert response.status_code == 422, response.text
        assert "不能独立扫描" in response.json()["detail"]


@pytest.mark.local_raw_data
@pytest.mark.parametrize("medium", ["vacuum", "air"])
def test_continuum_density_and_origin_are_distinct_from_the_charge_ledger(
    medium: str,
) -> None:
    client = TestClient(app)
    spec = ScientificModelSpec.model_validate(_spec_raw(mode="independent", total=None))
    integrated_radiance = {}
    for explicit_ion in (False, True):
        raw = spec.model_dump(mode="json")
        raw["spectral_representation"]["wavelength_medium"] = medium
        if not explicit_ion:
            raw["preset_id"] = "ar_i"
            raw["species_composition"].update(species=["Ar I"], coupling_regime="single_species")
            raw["population_model"].update(
                ar_ii_to_ar_i_density_ratio=None, ar_ii_excitation_temperature_eV=None,
            )
        raw["radiation_structure"].update(
            include_continuum=True, electron_density_m3=2e18, electron_temperature_eV=2.0,
        )
        response = client.post(f"{ENDPOINT}/spec/synthesize", json={"scientific_spec": raw})
        assert response.status_code == 200, response.text
        result = response.json()
        ledger = result["composition_inventory"]
        assert ledger["continuum_ion_density_m3"] == pytest.approx(1e18 if explicit_ion else 2e18)
        assert ledger["continuum_ion_density_basis"] == (
            "explicit_argon_ion" if explicit_ion else "electron_density_proxy"
        )
        expected_ion = 1e20 * 0.01 if explicit_ion else 0.0
        assert ledger["ion_density_m3"] == pytest.approx(expected_ion)
        assert ledger["required_electron_density_m3"] == pytest.approx(expected_ion)
        assert ledger["input_electron_density_m3"] == pytest.approx(2e18)
        integrated_radiance[explicit_ion] = result["broadband_summary"]["continuum_total_W_m2_sr"]
        assert integrated_radiance[explicit_ion] > 0
    # At fixed electron density, temperature, and path length, continuum emission
    # in this thin model is proportional to the ion density used by the continuum.
    assert integrated_radiance[False] / integrated_radiance[True] == pytest.approx(2.0, rel=1e-6)


@pytest.mark.local_raw_data
def test_independent_mode_with_total_argon_scans_electron_density() -> None:
    client = TestClient(app)
    spec = ScientificModelSpec.model_validate(_spec_raw(mode="independent", total=1.01e20))
    raw = spec.model_dump(mode="json")
    raw["radiation_structure"] = {
        **raw["radiation_structure"],
        "include_continuum": True,
        "electron_temperature_eV": 2.0,
    }
    presets = client.get(f"{ENDPOINT}/presets").json()["builtin_presets"]
    instrument = next(p for p in presets if p["config_id"] == "array-standard-v08")
    instrument.update(band_min_nm=430.0, band_max_nm=490.0)

    axes = client.post(f"{ENDPOINT}/spec/sweep-axes", json=raw)
    assert axes.status_code == 200, axes.text
    available = {axis["parameter"] for axis in axes.json()}
    assert "electron_density_m3" in available
    assert "ar_ii_to_ar_i_density_ratio" not in available

    response = client.post(f"{ENDPOINT}/sweep", json={
        "scientific_spec": raw, "parameter": "electron_density_m3",
        "values": [5.0e17, 2.0e18], "instruments": [instrument],
    })
    assert response.status_code == 200, response.text
    dataset = response.json()
    assert dataset["physical_synthesis_count"] == dataset["total_observations"] == 2


@pytest.mark.local_raw_data
def test_legacy_archive_without_continuum_inventory_fields_replays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", service)
    client = TestClient(app)
    raw = _spec_raw(mode="independent", electron_density=2.0e18, total=None)
    raw["radiation_structure"] = {
        **raw["radiation_structure"],
        "include_continuum": True,
        "electron_temperature_eV": 2.0,
    }
    response = client.post(
        f"{ENDPOINT}/spec/synthesize",
        json={"scientific_spec": raw, "persistence_options": {"save_artifacts": True}},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    inventory = payload["composition_inventory"]
    assert inventory["continuum_ion_density_m3"] == pytest.approx(1.0e18)
    assert inventory["continuum_ion_density_basis"] == "explicit_argon_ion"

    # Synthetic pre-V0.10-D archive fixture: drop the two new inventory fields and
    # recompute artifact/receipt digests so the archive integrity checks still pass.
    output = tmp_path / "runs" / "virtual_lab" / payload["run_id"] / "output"
    result_path = output / "result.json"
    stored_result = json.loads(result_path.read_bytes())
    stored_inventory = stored_result["composition_inventory"]
    assert stored_inventory.pop("continuum_ion_density_m3") == pytest.approx(1.0e18)
    assert stored_inventory.pop("continuum_ion_density_basis") == "explicit_argon_ion"
    result_path.write_bytes(_canonical(stored_result) + b"\n")
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for entry in manifest["artifacts"]:
        if entry["path"] == "result.json":
            entry.update(bytes=result_path.stat().st_size, sha256=file_sha256(result_path))
    manifest_path.write_bytes(_canonical(manifest) + b"\n")
    receipt_path = output / "receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    receipt.pop("content_sha256")
    receipt["manifest_sha256"] = file_sha256(manifest_path)
    receipt["content_sha256"] = _digest(receipt)
    receipt_path.write_bytes(_canonical(receipt) + b"\n")

    archived = client.get(payload["artifacts"]["result.json"])
    assert archived.status_code == 200, archived.text
    archived_inventory = archived.json()["composition_inventory"]
    assert "continuum_ion_density_m3" not in archived_inventory
    assert "continuum_ion_density_basis" not in archived_inventory
    replayed = client.post(f"{ENDPOINT}/runs/{payload['run_id']}/replay")
    assert replayed.status_code == 200, replayed.text
    assert replayed.json()["replay_matched"] is True
