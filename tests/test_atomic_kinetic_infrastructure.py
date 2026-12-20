"""Original synthetic inputs exercise engineering gates and algebra only."""

from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_admission import (
    KineticAdmissionManifest,
    KineticArtifact,
    KineticSourceAdmission,
    load_admitted_kinetics,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
    LevelMapping,
    ProcessKind,
)
from arspectwin.kinetics.coupled_cr import (
    build_coupled_cr_system,
    evolve_coupled_cr,
    quasineutral_electron_density,
    solve_coupled_cr_steady,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from backend.main import app

_SPECIES = {
    "g": KineticSpecies(species_id="synthetic-He", element="He", atomic_number=2, charge=0),
    "i": KineticSpecies(species_id="synthetic-He+", element="He", atomic_number=2, charge=1),
    "n": KineticSpecies(species_id="synthetic-Ne", element="Ne", atomic_number=10, charge=0),
}


def channel(key: str, start: str, end: str, kind: ProcessKind, value: float) -> KineticProcess:
    return KineticProcess(
        process_id=key, from_level_id=start, to_level_id=end, kind=kind,
        recombination_mechanism="radiative" if kind == "recombination" else None,
        quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
        grid_eV=(1.0, 3.0), values=(value, value), source_id="synthetic",
    )


def synthetic(
    states: str, *, kinetics: tuple[KineticProcess, ...] = (),
    lines: tuple[tuple[str, str, str, float], ...] = (),
) -> AtomicKineticDataset:
    species = tuple(dict.fromkeys(_SPECIES.get(s, _SPECIES["g"]) for s in states))
    energies = {"g": 0., "e": 1., "h": 2., "i": 0., "n": 0.}
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic", species=species,
        snapshot=AtomicSnapshot(
            schema_version="1.0.0", snapshot_id="synthetic-only",
            sources=(SourceRecord(
                source_id="synthetic", source_version="1", access_date=date(2000, 1, 1),
                source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=tuple(AtomicLevel(
                level_id=state, species=_SPECIES.get(state, _SPECIES["g"]).species_id,
                energy_eV=energies[state], degeneracy=1, display_name=state, source_id="synthetic",
            ) for state in states),
            transitions=tuple(Transition(
                transition_id=key, upper_level_id=upper, lower_level_id=lower, einstein_a_s=rate,
                source_id="synthetic", wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_nm=1239.841984 / (energies[upper] - energies[lower]),
            ) for key, upper, lower, rate in lines),
        ),
        processes=kinetics,
    )


def test_two_level_analytic_transient_steady_and_no_extrapolation() -> None:
    data = synthetic("ge", kinetics=(channel("up", "g", "e", "excitation", 1.5),),
                     lines=(("down", "e", "g", 1.0),))
    network = build_coupled_cr_system(
        data, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2, electron_density_m3=2,
    )
    steady = solve_coupled_cr_steady(network, totals_m3={"He": 10})
    np.testing.assert_allclose(steady, [2.5, 7.5])
    time = np.log(2.0) / 4
    values = evolve_coupled_cr([10, 0], ((network, time), (network, 30 / 4)))
    np.testing.assert_allclose(values[1], [6.25, 3.75], atol=1e-13)
    np.testing.assert_allclose(values[2], steady, rtol=1e-12)
    np.testing.assert_allclose(values.sum(axis=1), 10)
    with pytest.raises(ValueError, match="outside process domain"):
        build_coupled_cr_system(
            data, process_ids=("up",), radiative_ids=("down",),
            electron_temperature_eV=3.01, electron_density_m3=2,
        )


def test_three_level_cascade_and_independent_element_conservation() -> None:
    data = synthetic("gehn", lines=(("he", "h", "e", 3), ("eg", "e", "g", 2)))
    network = build_coupled_cr_system(
        data, process_ids=(), radiative_ids=("he", "eg"),
        electron_temperature_eV=2, electron_density_m3=0,
    )
    endpoint = evolve_coupled_cr([0, 0, 7, 19], ((network, 0.4),))[1]
    upper = 7 * np.exp(-1.2)
    middle = 21 * (np.exp(-0.8) - np.exp(-1.2))
    np.testing.assert_allclose(endpoint, [7 - upper - middle, middle, upper, 19])
    np.testing.assert_allclose(solve_coupled_cr_steady(network, totals_m3={"He": 7, "Ne": 19}),
                               [7, 0, 0, 19])


def test_two_charge_state_balance_electron_closure_and_open_source() -> None:
    ionize = channel("ionize", "g", "i", "ionization", 2.0)
    recombine = channel("return", "i", "g", "recombination", 1.0)
    data = synthetic("gi", kinetics=(ionize, recombine))
    options = dict(process_ids=("ionize", "return"), radiative_ids=(),
                   electron_temperature_eV=2., electron_density_m3=2.)
    system = build_coupled_cr_system(data, **options)
    limit = solve_coupled_cr_steady(system, totals_m3={"He": 9})
    np.testing.assert_allclose(limit, [3, 6])
    assert quasineutral_electron_density(system, limit) == pytest.approx(6)
    half = np.log(2.) / 6
    stage = evolve_coupled_cr([9, 0], ((system, half), (system, half)))
    np.testing.assert_allclose(stage, [[9, 0], [6, 3], [4.5, 4.5]])
    with pytest.raises(ValueError, match="nonlinear"):
        build_coupled_cr_system(data, electron_closure="quasineutral", **options)
    with pytest.raises(ValueError, match="closed"):
        build_coupled_cr_system(data, source_m3_s={"g": 1}, **options)

    open_system = build_coupled_cr_system(
        synthetic("g"), process_ids=(), radiative_ids=(), electron_temperature_eV=2,
        electron_density_m3=0, boundary="open", source_m3_s={"g": 6}, loss_s={"g": 2},
    )
    np.testing.assert_allclose(solve_coupled_cr_steady(open_system), [3])
    np.testing.assert_allclose(evolve_coupled_cr([1], ((open_system, np.log(2.) / 2),))[1], [2])
    with pytest.raises(ValueError, match="open balance"):
        solve_coupled_cr_steady(open_system, totals_m3={"He": 3})
    with pytest.raises(ValueError, match="nonnegative"):
        evolve_coupled_cr([-1], ((open_system, 1.),))


def test_units_axes_mapping_and_missing_reactions() -> None:
    p = channel("up", "g", "e", "excitation", 2.)
    payload = p.model_dump()
    cross_section = KineticProcess.model_validate({
        **payload, "quantity": "cross_section", "axis": "electron_energy_eV", "unit": "cm2",
    })
    assert cross_section.values_si() == pytest.approx((2e-4, 2e-4))
    heat_rate = KineticProcess.model_validate({**payload, "unit": "cm3/s"})
    assert heat_rate.values_si() == pytest.approx((2e-6, 2e-6))
    with pytest.raises(ValueError, match="units"):
        KineticProcess.model_validate({**payload, "unit": "cm2"})
    with pytest.raises(ValueError, match="strictly"):
        KineticProcess.model_validate({**payload, "grid_eV": (2, 2)})
    with pytest.raises(ValueError, match="shape"):
        KineticProcess.model_validate({**payload, "values": (1,)})
    with pytest.raises(ValueError, match="charge identity"):
        synthetic("gi", kinetics=(channel("wrong", "g", "i", "excitation", 1.),))
    for candidates, proof, expected in (
        ((), None, "missing"), (("g", "e"), None, "ambiguous"),
        (("g",), None, "ambiguous"), (("g",), "synthetic review", "unique"),
    ):
        assert LevelMapping(
            source_id="synthetic", source_level_id="external-g", candidates=candidates,
            evidence="original test", review_reference=proof,
        ).status == expected
    with pytest.raises(ValueError, match="one target"):
        LevelMapping(source_id="synthetic", source_level_id="s", evidence="test",
                     candidates=("g", "e"), review_reference="synthetic")
    data = synthetic("ge", kinetics=(cross_section,))
    options = dict(radiative_ids=(), electron_temperature_eV=2., electron_density_m3=1.)
    with pytest.raises(ValueError, match="missing required"):
        build_coupled_cr_system(data, process_ids=("not-covered",), **options)
    with pytest.raises(ValueError, match="elementary thermal rate"):
        build_coupled_cr_system(data, process_ids=("up",), **options)


def test_three_body_and_effective_rates_keep_distinct_density_semantics() -> None:
    ionize = channel("ionize", "g", "i", "ionization", 1.)
    payload = channel("return", "i", "g", "recombination", 2.).model_dump()
    three_body = KineticProcess.model_validate({
        **payload, "recombination_mechanism": "three_body",
        "quantity": "maxwellian_three_body_rate", "unit": "cm6/s", "values": (2e12, 6e12),
    })
    effective = KineticProcess.model_validate({
        **payload, "process_id": "effective", "recombination_mechanism": "effective",
        "quantity": "effective_cr_rate", "density_grid_m3": (1., 2.), "values": (1., 2., 3., 4.),
    })
    assert three_body.values_si() == pytest.approx((2., 6.))
    data = synthetic("gi", kinetics=(ionize, three_body, effective))
    options = dict(radiative_ids=(), electron_temperature_eV=2., electron_density_m3=2.)
    network = build_coupled_cr_system(data, process_ids=("ionize", "return"), **options)
    np.testing.assert_allclose(network.system.matrix_s, [[-2, 16], [2, -16]])
    np.testing.assert_allclose(solve_coupled_cr_steady(network, totals_m3={"He": 9}), [8, 1])
    with pytest.raises(ValueError, match="elementary thermal rate"):
        build_coupled_cr_system(data, process_ids=("effective",), **options)
    with pytest.raises(ValueError, match="density grid"):
        KineticProcess.model_validate({**effective.model_dump(), "density_grid_m3": ()})
    strength = KineticProcess.model_validate({
        **ionize.model_dump(), "quantity": "collision_strength", "unit": "1",
        "axis": "electron_energy_eV",
    })
    with pytest.raises(ValueError, match="elementary thermal rate"):
        build_coupled_cr_system(synthetic("gi", kinetics=(strength,)),
                                process_ids=("ionize",), **options)


def test_local_admission_binds_permission_bytes_coverage_and_states(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    (tmp_path / "processed").mkdir()
    raw = tmp_path / "raw" / "original.txt"
    raw.write_text("original synthetic fixture", encoding="utf-8")
    normalized = tmp_path / "processed" / "kinetic.json"
    fixture = synthetic("ge", kinetics=(channel("up", "g", "e", "excitation", 2.),),
                        lines=(("down", "e", "g", 1.),))
    payload = fixture.model_dump(mode="json")
    payload["origin"] = "external"
    payload["snapshot"]["sources"][0]["source_hash"] = file_sha256(raw)
    payload["mappings"] = [dict(
        source_id="synthetic", source_level_id=f"source-{state}", candidates=(state,),
        evidence="test-only state identity", review_reference="synthetic fixture review",
    ) for state in "ge"]
    data = AtomicKineticDataset.model_validate(payload)
    normalized.write_text(data.model_dump_json(), encoding="utf-8")
    entry = KineticSourceAdmission(
        source_id="synthetic", version="1", citation="original test fixture",
        raw=KineticArtifact(path="raw/original.txt", sha256=file_sha256(raw)),
        authorization="approved_local_research", permission_reference="synthetic receipt",
        scientific_review_reference="synthetic fixture review",
    )
    manifest = KineticAdmissionManifest(
        schema_version="kinetic-admission/1", sources=(entry,), conversion_reference="test-only",
        normalized=KineticArtifact(path="processed/kinetic.json", sha256=file_sha256(normalized)),
        required_process_ids=("up",), required_radiative_ids=("down",),
    )
    receipt = tmp_path / "manifest.json"

    def admit(record=manifest):
        receipt.write_text(record.model_dump_json(), encoding="utf-8")
        return load_admitted_kinetics(
            receipt, data_root=tmp_path, expected_manifest_sha256=file_sha256(receipt),
        )

    verified = admit()
    assert verified.dataset == data
    with pytest.raises(ValueError, match="missing required"):
        admit(manifest.model_copy(update={"required_process_ids": ("missing",)}))
    with pytest.raises(ValueError, match="exactly the admitted"):
        build_coupled_cr_system(verified, process_ids=(), radiative_ids=("down",),
                                electron_temperature_eV=2, electron_density_m3=1)
    system = build_coupled_cr_system(verified, process_ids=("up",), radiative_ids=("down",),
                                     electron_temperature_eV=2, electron_density_m3=1)
    np.testing.assert_allclose(solve_coupled_cr_steady(system, totals_m3={"He": 3}), [1, 2])
    earlier = admit(manifest.model_copy(update={"conversion_reference": "earlier review"}))
    other = build_coupled_cr_system(earlier, process_ids=("up",), radiative_ids=("down",),
                                    electron_temperature_eV=2, electron_density_m3=1)
    with pytest.raises(ValueError, match="share states, provenance"):
        evolve_coupled_cr([3, 0], ((system, 1.), (other, 1.)))
    waiting = entry.model_copy(update={"authorization": "awaiting", "permission_reference": None})
    with pytest.raises(ValueError, match="not authorized"):
        admit(manifest.model_copy(update={"sources": (waiting,)}))
    with pytest.raises(ValueError, match="require local data admission"):
        build_coupled_cr_system(data, process_ids=("up",), radiative_ids=("down",),
                                electron_temperature_eV=2, electron_density_m3=1)
    with pytest.raises(ValueError, match="relative processed"):
        admit(manifest.model_copy(update={"normalized": entry.raw}))
    normalized.write_text("converted bytes changed", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        admit()
    raw.write_text("raw bytes changed", encoding="utf-8")
    with pytest.raises(ValueError, match="raw data hash mismatch"):
        admit()


def test_existing_capabilities_report_blocked_data_without_exposing_new_model() -> None:
    client = TestClient(app)
    response = client.get("/api/scene-lab/virtual/capabilities")
    assert response.status_code == 200
    payload = response.json()
    pending = payload["coupled_cr_readiness"]
    assert pending["status"] == "blocked"
    assert pending["model_id"] in payload["unimplemented_do_not_claim"]
    requirements = pending["requirements"]
    assert any(r["authorization_status"] == "awaiting_authorization" for r in requirements)
    assert any(r["data_status"] == "missing" for r in requirements)
    model_id = pending["model_id"]
    assert model_id not in {record["capability_id"] for record in payload["capabilities"]}
    assert client.get(f"/api/scene-lab/virtual/preset-spec/{model_id}").status_code >= 400
