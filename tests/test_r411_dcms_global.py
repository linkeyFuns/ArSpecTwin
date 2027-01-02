"""Analytical DCMS closure and cross-entry contract checks without research assets."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from scipy.constants import Boltzmann, elementary_charge
from typer.testing import CliRunner

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess, KineticSpecies
from arspectwin.cli_commands import core
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord
from arspectwin.simulate.cr_research import LoadedCRResearchModel
from arspectwin.simulate.dcms_global import MODEL_ID, DCMSGlobalRequest, run_dcms_global
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV
from backend.main import app
from backend.routers import scene_lab_cr_research


@pytest.fixture
def model() -> LoadedCRResearchModel:
    ground, ion = "ArI:T01", "ArII:T01"
    processes = tuple(
        KineticProcess(
            process_id=kind,
            from_level_id=start,
            to_level_id=end,
            kind=kind,
            recombination_mechanism=mechanism,
            quantity="maxwellian_rate",
            unit="m3/s",
            axis="electron_temperature_eV",
            grid_eV=(1.0, 2.0, 4.5),
            values=(2e-15,) * 3,
            source_id="test",
        )
        for kind, start, end, mechanism in (
            ("ionization", ground, ion, None),
            ("recombination", ion, ground, "radiative"),
        )
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=MODEL_ID,
        transitions=(),
        sources=(
            SourceRecord(
                source_id="test",
                source_version="1",
                access_date=date(2027, 1, 2),
                source_hash=f"sha256:{'0' * 64}",
                license_status="unknown",
            ),
        ),
        levels=(
            AtomicLevel(
                level_id=ground,
                species="ArI",
                display_name="g",
                energy_eV=0,
                degeneracy=1,
                source_id="test",
            ),
            AtomicLevel(
                level_id=ion,
                species="ArII",
                display_name="ion",
                energy_eV=0,
                degeneracy=1,
                source_id="test",
            ),
        ),
    )
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=snapshot,
        processes=processes,
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
    )
    return LoadedCRResearchModel(
        {"model_id": MODEL_ID, "dataset_sha256": "f" * 64}, dataset, "test", 0.0
    )


def request_at(nodes: list[dict[str, object]], target_W: float | None) -> DCMSGlobalRequest:
    return DCMSGlobalRequest.model_validate(
        {
            "schema_version": "dcms-global/1",
            "pressure_Pa": Boltzmann * 400 * 1e18,
            "gas_temperature_K": 400,
            "pressure_eos": "heavy_ideal_gas",
            "los_m": 0.05,
            "transport_reference": "analytic fixture",
            "nodes": nodes,
            "boundary": {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 1600},
            "electron_power": None
            if target_W is None
            else {
                "volume_m3": 1e-3,
                "absorbed_power_W": target_W,
                "power_tolerance_W": 1e-8,
                "elastic_loss_coefficient_W_m3": 1e-36,
                "free_free_loss_coefficient_W_m3": 1e-36,
                "electron_wall_energy_eV": 2,
                "secondary_yield_per_lost_charge": 0.25,
                "secondary_energy_eV": 3,
                "rr_captured_energy_eV": 0.5,
                "dr_captured_energy_eV": 0,
                "reference": "analytic fixture",
            },
        }
    )


def test_analytic_density_power_and_retained_bracket_status(model: LoadedCRResearchModel) -> None:
    # n_i / n_e = N*k / (nu + (k+alpha)*n_e). The positive root is 1e17 m^-3.
    required_W = 1e-3 * (
        1.8e20 * AR_I_IONIZATION_EV * elementary_charge
        + 2e19 * 0.5 * elementary_charge
        + 0.1
        + elementary_charge * (2e20 * 2 - 4e19 * 3)
    )
    bracket = {"te_eV": 2, "density_bracket_m3": [1e16, 1e18]}
    result = run_dcms_global(
        request_at(
            [
                bracket,
                {"te_eV": 2, "density_bracket_m3": [1e17, 1e18]},
                {"te_eV": 2, "density_bracket_m3": [1e14, 1e16]},
                {"te_eV": 2, "ne_m3": 1e17},
            ],
            required_W,
        ),
        loaded=model,
    )
    assert [point.status for point in result.points] == [
        "closed",
        "no_charge_bracket",
        "no_charge_bracket",
        "fixed_density",
    ]
    best = result.points[0]
    assert best.ne_m3 == pytest.approx(1e17, rel=1e-8)
    assert best.required_absorbed_power_W == pytest.approx(required_W, rel=1e-8)
    assert best.electron_particle_relative_residual == pytest.approx(0, abs=1e-14)
    assert best.atomic_energy_relative_residual == pytest.approx(0, abs=1e-14)
    mismatch = run_dcms_global(request_at([bracket], required_W * 2), loaded=model).points[0]
    assert mismatch.status == "power_mismatch"
    assert mismatch.power_residual_W == pytest.approx(required_W)
    # At N=8e17 the analytical ratio only reaches one in the zero-density limit.
    near_vacuum = request_at(
        [{"te_eV": 2, "density_bracket_m3": [lower, 1e16]} for lower in (1, 10, 1e10)],
        None,
    )
    near_vacuum = near_vacuum.model_copy(update={"pressure_Pa": Boltzmann * 400 * 8e17})
    no_roots = run_dcms_global(near_vacuum, loaded=model).points
    for no_root in no_roots:
        assert no_root.status == "no_charge_bracket"
        assert no_root.ne_m3 is None
        assert no_root.bracket_charge_relative_residuals is not None
        assert abs(no_root.bracket_charge_relative_residuals[0]) < 1e-6
    assert all(point.reason and "unresolved" in point.reason for point in no_roots[:2])
    with pytest.raises(ValueError, match="frozen"):
        request_at([{"te_eV": 1.3, "ne_m3": 1e17}], None)
    with pytest.raises(ValueError, match="greater than 0"):
        request_at([{"te_eV": 2, "density_bracket_m3": [0, 1e17]}], None)
    request = request_at([{"te_eV": 2, "ne_m3": 1e17}], None).model_dump(mode="json")
    request["boundary"].update(hot_electron_fraction=0.1, hot_electron_temperature_eV=4.5)
    DCMSGlobalRequest.model_validate(request)
    with pytest.raises(ValueError, match="single electron component"):
        DCMSGlobalRequest.model_validate({**request, "pressure_eos": "two_temperature_ideal_gas"})


def test_cli_api_parity_without_optional_power(
    model: LoadedCRResearchModel,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from arspectwin.simulate import dcms_global

    request = request_at([{"te_eV": 2, "ne_m3": 1e17}], None)
    expected = run_dcms_global(request, loaded=model)
    assert expected.points[0].required_absorbed_power_W is None
    monkeypatch.setattr(dcms_global, "load_cr_research_model", lambda *args, **kwargs: model)
    monkeypatch.setattr(scene_lab_cr_research, "_load_research_model_or_http", lambda _id: model)
    source, output = tmp_path / "request.json", tmp_path / "result.json"
    source.write_text(request.model_dump_json(), encoding="utf-8")
    cli = CliRunner().invoke(core.app, ["dcms-global", str(source), "--out", str(output)])
    assert cli.exit_code == 0, cli.output
    assert dcms_global.DCMSGlobalResult.model_validate_json(output.read_bytes()) == expected
    with TestClient(app) as client:
        response = client.post(
            "/api/scene-lab/virtual/coupled-cr/dcms-global", json=request.model_dump(mode="json")
        )
    assert response.status_code == 200, response.text
    assert dcms_global.DCMSGlobalResult.model_validate(response.json()) == expected
    retry = CliRunner().invoke(core.app, ["dcms-global", str(source), "--out", str(output)])
    assert retry.exit_code == 1
    assert dcms_global.DCMSGlobalResult.model_validate_json(output.read_bytes()) == expected
