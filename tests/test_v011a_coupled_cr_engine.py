"""Synthetic mathematical validation of the V0.11-A coupled-CR engine and pipeline.

All atomic levels, transitions, rates and line data here are original synthetic
fixtures. They are not real argon atomic data and carry no production claim.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
    KineticSpecies,
    KineticUncertainty,
    ProcessKind,
)
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.kinetics.coupled_cr import (
    CoupledCRSystem,
    build_coupled_cr_system,
    evolve_coupled_cr,
    quasineutral_electron_density,
    solve_coupled_cr_steady,
)
from arspectwin.kinetics.system import steady_state_residual
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_forward import (
    CoupledCRPeriod,
    load_synthetic_kinetic_dataset,
    run_coupled_cr_forward,
    validate_coupled_cr_forward_artifact,
    write_coupled_cr_forward_artifact,
)

_SOURCE_ID = "synthetic-v011a"
_WAVELENGTH_FACTOR_NM_EV = 1239.841984


def _record_uncertainty(relative: float = 0.05) -> KineticUncertainty:
    return KineticUncertainty(kind="relative", value=relative)


def _kinetic(
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: ProcessKind,
    values: tuple[float, float] = (1.0, 1.0),
    *,
    unit: str = "m3/s",
    quantity: str = "maxwellian_rate",
    grid_eV: tuple[float, ...] = (1.0, 3.0),
    mechanism: str | None = None,
    applicability: KineticApplicability | None = None,
    uncertainty: KineticUncertainty | None = None,
) -> KineticProcess:
    return KineticProcess.model_validate({
        "process_id": process_id,
        "from_level_id": from_level_id,
        "to_level_id": to_level_id,
        "kind": kind,
        "recombination_mechanism": mechanism,
        "quantity": quantity,
        "unit": unit,
        "axis": "electron_temperature_eV",
        "grid_eV": grid_eV,
        "density_grid_m3": (),
        "values": values,
        "source_id": _SOURCE_ID,
        "applicability": applicability,
        "uncertainty": uncertainty,
    })


def _dataset(
    species: tuple[KineticSpecies, ...],
    level_defs: tuple[tuple[str, str, float, int], ...],
    transition_defs: tuple[tuple[str, str, str, float, float | None], ...],
    processes: tuple[KineticProcess, ...],
    *,
    snapshot_id: str = "synthetic-v011a-snapshot",
) -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=species,
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=snapshot_id,
            sources=(SourceRecord(
                source_id=_SOURCE_ID,
                source_version="1",
                access_date=date(2026, 12, 20),
                source_hash="sha256:" + "a" * 64,
                license_status=LicenseStatus.REVIEWED,
            ),),
            levels=tuple(AtomicLevel(
                level_id=level_id,
                species=species_id,
                energy_eV=energy,
                degeneracy=degeneracy,
                display_name=level_id,
                source_id=_SOURCE_ID,
            ) for level_id, species_id, energy, degeneracy in level_defs),
            transitions=tuple(Transition(
                transition_id=transition_id,
                upper_level_id=upper,
                lower_level_id=lower,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_nm=_WAVELENGTH_FACTOR_NM_EV / (upper_energy - lower_energy),
                einstein_a_s=a_value,
                einstein_a_relative_uncertainty=relative_uncertainty,
                source_id=_SOURCE_ID,
            ) for transition_id, upper, lower, a_value, relative_uncertainty in transition_defs
                for upper_energy, lower_energy in [(
                    next(item[2] for item in level_defs if item[0] == upper),
                    next(item[2] for item in level_defs if item[0] == lower),
                )]),
        ),
        processes=processes,
    )


def _two_level_dataset() -> AtomicKineticDataset:
    return _dataset(
        species=(
            KineticSpecies(
                species_id="synthetic-He", element="He", atomic_number=2, charge=0,
            ),
        ),
        level_defs=(("g", "synthetic-He", 0.0, 1), ("e", "synthetic-He", 1.0, 3)),
        transition_defs=(("down", "e", "g", 1.0, 0.02),),
        processes=(
            _kinetic(
                "up", "g", "e", "excitation", (1.5, 1.5),
                applicability=KineticApplicability(
                    temperature_min_eV=1.5, temperature_max_eV=2.5,
                    density_min_m3=1.0, density_max_m3=3.0,
                    electron_distribution="maxwellian",
                ),
                uncertainty=_record_uncertainty(),
            ),
        ),
    )


def _pipeline_dataset() -> AtomicKineticDataset:
    species = (
        KineticSpecies(
            species_id="ArI", element="Ar", atomic_number=18, charge=0,
        ),
        KineticSpecies(
            species_id="ArII", element="Ar", atomic_number=18, charge=1,
        ),
    )
    level_defs = (
        ("ArI:g", "ArI", 0.0, 1),
        ("ArI:s", "ArI", 2.0, 3),
        ("ArI:p", "ArI", 3.8, 5),
        ("ArII:g", "ArII", 0.0, 4),
        ("ArII:e", "ArII", 1.9, 6),
    )
    transitions = (
        ("line-s-g", "ArI:s", "ArI:g", 10.0, 0.05),
        ("line-p-s", "ArI:p", "ArI:s", 20.0, 0.08),
        ("line-II-e-g", "ArII:e", "ArII:g", 15.0, 0.06),
    )
    processes = (
        _kinetic("I-exc-g-s", "ArI:g", "ArI:s", "excitation", (1.0e-17, 1.5e-17),
                 grid_eV=(1.0, 4.0), uncertainty=_record_uncertainty()),
        _kinetic("I-deexc-s-g", "ArI:s", "ArI:g", "deexcitation", (2.0e-17, 2.0e-17),
                 grid_eV=(1.0, 4.0)),
        _kinetic("I-exc-s-p", "ArI:s", "ArI:p", "excitation", (1.0e-17, 1.0e-17),
                 grid_eV=(1.0, 4.0)),
        _kinetic("I-deexc-p-s", "ArI:p", "ArI:s", "deexcitation", (2.0e-17, 2.0e-17),
                 grid_eV=(1.0, 4.0)),
        _kinetic("I-ionize", "ArI:g", "ArII:g", "ionization", (1.0e-18, 1.0e-18),
                 grid_eV=(1.0, 4.0)),
        _kinetic("II-recombine", "ArII:g", "ArI:g", "recombination",
                 (1.0e-18, 1.0e-18), grid_eV=(1.0, 4.0), mechanism="radiative"),
        _kinetic("II-three-body", "ArII:g", "ArI:g", "recombination",
                 (1.0e-36, 1.0e-36), unit="m6/s",
                 quantity="maxwellian_three_body_rate", grid_eV=(1.0, 4.0),
                 mechanism="three_body"),
        _kinetic("II-exc-g-e", "ArII:g", "ArII:e", "excitation", (1.0e-17, 1.0e-17),
                 grid_eV=(1.0, 4.0)),
        _kinetic("II-deexc-e-g", "ArII:e", "ArII:g", "deexcitation", (2.0e-17, 2.0e-17),
                 grid_eV=(1.0, 4.0)),
    )
    return _dataset(species, level_defs, transitions, processes,
                    snapshot_id="synthetic-v011a-pipeline")


def _instrument():
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=64,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def test_two_level_analytic_metadata_records_and_applicability() -> None:
    data = _two_level_dataset()
    network = build_coupled_cr_system(
        data,
        process_ids=("up",),
        radiative_ids=("down",),
        electron_temperature_eV=2.0,
        electron_density_m3=2.0,
    )
    assert network.electron_temperature_eV == 2.0
    assert network.electron_density_m3 == 2.0
    assert network.receipt_applicability is None
    kinetic_records = [r for r in network.process_records if r.channel == "kinetic"]
    radiative_records = [r for r in network.process_records if r.channel == "radiative"]
    assert len(kinetic_records) == 1 and kinetic_records[0].process_id == "up"
    assert kinetic_records[0].applicability == KineticApplicability(
        temperature_min_eV=1.5, temperature_max_eV=2.5,
        density_min_m3=1.0, density_max_m3=3.0,
        electron_distribution="maxwellian",
    )
    assert kinetic_records[0].uncertainty == _record_uncertainty()
    assert kinetic_records[0].quantity == "maxwellian_rate"
    assert radiative_records[0].uncertainty == KineticUncertainty(kind="relative", value=0.02)
    assert radiative_records[0].unit == "1/s"

    steady = solve_coupled_cr_steady(network, totals_m3={"He": 10.0})
    np.testing.assert_allclose(steady, [2.5, 7.5])
    residual = steady_state_residual(network.system, steady)
    assert np.linalg.norm(residual) < 1.0e-10
    half_time = np.log(2.0) / 4.0
    values = evolve_coupled_cr([10.0, 0.0], ((network, half_time), (network, 7.5)))
    np.testing.assert_allclose(values[1], [6.25, 3.75], atol=1.0e-13)
    np.testing.assert_allclose(values[2], steady, rtol=1.0e-12)
    np.testing.assert_allclose(values.sum(axis=1), 10.0)

    with pytest.raises(ValueError, match="must come from build_coupled_cr_system"):
        CoupledCRSystem()
    with pytest.raises(ValueError, match="must come from build_coupled_cr_system"):
        dataclasses.replace(network, origin="external")
    with pytest.raises(ValueError, match="electron temperature outside declared"):
        build_coupled_cr_system(
            data, process_ids=("up",), radiative_ids=("down",),
            electron_temperature_eV=2.6, electron_density_m3=2.0,
        )


def test_radiative_cascade_with_spectator_element_and_open_boundary() -> None:
    species = (
        KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),
        KineticSpecies(
            species_id="synthetic-Ne", element="Ne", atomic_number=10, charge=0,
        ),
    )
    data = _dataset(
        species,
        (
            ("g", "synthetic-He", 0.0, 1),
            ("e", "synthetic-He", 1.0, 1),
            ("h", "synthetic-He", 2.0, 1),
            ("n", "synthetic-Ne", 0.0, 1),
        ),
        (("he", "h", "e", 3.0, None), ("eg", "e", "g", 2.0, None)),
        (),
    )
    network = build_coupled_cr_system(
        data, process_ids=(), radiative_ids=("he", "eg"),
        electron_temperature_eV=2.0, electron_density_m3=0.0,
    )
    endpoint = evolve_coupled_cr([0.0, 0.0, 7.0, 19.0], ((network, 0.4),))[1]
    upper = 7.0 * np.exp(-1.2)
    middle = 21.0 * (np.exp(-0.8) - np.exp(-1.2))
    np.testing.assert_allclose(endpoint, [7.0 - upper - middle, middle, upper, 19.0])
    steady = solve_coupled_cr_steady(network, totals_m3={"He": 7.0, "Ne": 19.0})
    np.testing.assert_allclose(steady, [7.0, 0.0, 0.0, 19.0])

    one_state = _dataset(
        species[:1], (("g", "synthetic-He", 0.0, 1),), (), (),
    )
    open_network = build_coupled_cr_system(
        one_state, process_ids=(), radiative_ids=(), electron_temperature_eV=2.0,
        electron_density_m3=0.0, boundary="open",
        source_m3_s={"g": 6.0}, loss_s={"g": 2.0},
    )
    np.testing.assert_allclose(solve_coupled_cr_steady(open_network), [3.0])
    half = np.log(2.0) / 2.0
    np.testing.assert_allclose(
        evolve_coupled_cr([1.0], ((open_network, half),))[1], [2.0],
    )
    boundary_records = [
        record for record in open_network.process_records if record.channel == "boundary"
    ]
    assert [record.process_id for record in boundary_records] == ["boundary-loss:g"]
    with pytest.raises(ValueError, match="open balance"):
        solve_coupled_cr_steady(open_network, totals_m3={"He": 3.0})
    with pytest.raises(ValueError, match="closed populations"):
        build_coupled_cr_system(
            one_state, process_ids=(), radiative_ids=(), electron_temperature_eV=2.0,
            electron_density_m3=0.0, boundary="closed", source_m3_s={"g": 1.0},
        )


def test_multi_charge_state_two_body_three_body_and_quasineutral_diagnostic() -> None:
    species = tuple(
        KineticSpecies(
            species_id=f"synthetic-Ar{q}+", element="Ar", atomic_number=18, charge=q,
        ) for q in (0, 1, 2)
    )
    data = _dataset(
        species,
        (
            ("g0", "synthetic-Ar0+", 0.0, 1),
            ("g1", "synthetic-Ar1+", 0.0, 1),
            ("g2", "synthetic-Ar2+", 0.0, 1),
        ),
        (),
        (
            _kinetic("p01", "g0", "g1", "ionization", (1.0, 1.0)),
            _kinetic("p10", "g1", "g0", "recombination", (2.0, 2.0),
                     mechanism="radiative"),
            _kinetic("p12", "g1", "g2", "ionization", (3.0, 3.0)),
            _kinetic(
                "p21", "g2", "g1", "recombination", (4.0e12, 4.0e12),
                unit="cm6/s", quantity="maxwellian_three_body_rate",
                mechanism="three_body", uncertainty=_record_uncertainty(0.1),
            ),
        ),
    )
    network = build_coupled_cr_system(
        data,
        process_ids=("p01", "p10", "p12", "p21"),
        radiative_ids=(),
        electron_temperature_eV=2.0,
        electron_density_m3=1.0,
    )
    steady = solve_coupled_cr_steady(network, totals_m3={"Ar": 9.0})
    np.testing.assert_allclose(steady, [4.8, 2.4, 1.8], rtol=1.0e-12)
    assert quasineutral_electron_density(network, steady) == pytest.approx(6.0)
    assert steady.sum() == pytest.approx(9.0)
    values = evolve_coupled_cr([9.0, 0.0, 0.0], ((network, 40.0),))
    np.testing.assert_allclose(values[-1], steady, rtol=1.0e-9, atol=1.0e-12)
    np.testing.assert_allclose(values.sum(axis=1), 9.0, rtol=1.0e-12)
    assert all(record.uncertainty == _record_uncertainty(0.1)
               for record in network.process_records if record.process_id == "p21")


def test_time_dependent_temperature_and_density_drive_with_long_time_limit() -> None:
    data = _dataset(
        (
            KineticSpecies(
                species_id="synthetic-He", element="He", atomic_number=2, charge=0,
            ),
        ),
        (("g", "synthetic-He", 0.0, 1), ("e", "synthetic-He", 1.0, 3)),
        (("down", "e", "g", 1.0, None),),
        (_kinetic(
            "up", "g", "e", "excitation", (1.0, 2.0), grid_eV=(1.0, 3.0),
        ),),
    )
    options = dict(process_ids=("up",), radiative_ids=("down",))
    first = build_coupled_cr_system(
        data, electron_temperature_eV=1.0, electron_density_m3=1.0, **options,
    )
    second = build_coupled_cr_system(
        data, electron_temperature_eV=3.0, electron_density_m3=2.0, **options,
    )
    assert (first.electron_temperature_eV, first.electron_density_m3) == (1.0, 1.0)
    assert (second.electron_temperature_eV, second.electron_density_m3) == (3.0, 2.0)
    values = evolve_coupled_cr(
        [10.0, 0.0], ((first, 0.2), (second, 0.3)),
    )
    excited_first = 5.0 + (0.0 - 5.0) * np.exp(-0.4)
    excited_second = 8.0 + (excited_first - 8.0) * np.exp(-1.5)
    np.testing.assert_allclose(
        values, [[10.0, 0.0], [10.0 - excited_first, excited_first],
                 [10.0 - excited_second, excited_second]], rtol=1.0e-13, atol=1.0e-14,
    )
    steady_second = solve_coupled_cr_steady(second, totals_m3={"He": 10.0})
    np.testing.assert_allclose(steady_second, [2.0, 8.0], rtol=1.0e-12)
    long_time = evolve_coupled_cr([10.0, 0.0], ((second, 80.0),))[-1]
    np.testing.assert_allclose(long_time, steady_second, rtol=1.0e-12, atol=1.0e-14)
    assert np.linalg.norm(
        steady_state_residual(second.system, long_time)
    ) < 1.0e-10


def _ar23_dataset() -> AtomicKineticDataset:
    species = (
        KineticSpecies(
            species_id="ArI", element="Ar", atomic_number=18, charge=0,
        ),
        KineticSpecies(
            species_id="ArII", element="Ar", atomic_number=18, charge=1,
        ),
    )
    levels: list[tuple[str, str, float, int]] = [("ArI:g", "ArI", 0.0, 1)]
    levels += [
        (f"ArI:4s{i + 1}", "ArI", 11.6 + 0.1 * i, 3) for i in range(4)
    ]
    levels += [
        (f"ArI:4p{i + 1}", "ArI", 13.0 + 0.1 * i, 5) for i in range(10)
    ]
    levels += [
        ("ArII:g1", "ArII", 0.0, 6), ("ArII:g2", "ArII", 0.4, 4),
    ]
    levels += [
        (f"ArII:4s{i + 1}", "ArII", 15.0 + 0.1 * i, 4) for i in range(3)
    ]
    levels += [
        (f"ArII:4p{i + 1}", "ArII", 18.0 + 0.1 * i, 6) for i in range(3)
    ]
    transitions: list[tuple[str, str, str, float, float | None]] = [
        (f"ArI:4s{i + 1}->g", f"ArI:4s{i + 1}", "ArI:g", 50.0, None)
        for i in range(4)
    ]
    for j in range(10):
        for k in sorted({j % 4, (j + 1) % 4}):
            transitions.append((
                f"ArI:4p{j + 1}->4s{k + 1}", f"ArI:4p{j + 1}",
                f"ArI:4s{k + 1}", 100.0, None,
            ))
    transitions += [
        (f"ArII:4s{i + 1}->g1", f"ArII:4s{i + 1}", "ArII:g1", 80.0, None)
        for i in range(3)
    ]
    for j in range(3):
        for k in sorted({j % 3, (j + 1) % 3}):
            transitions.append((
                f"ArII:4p{j + 1}->4s{k + 1}", f"ArII:4p{j + 1}",
                f"ArII:4s{k + 1}", 120.0, None,
            ))
    transitions.append(("ArII:g2->g1", "ArII:g2", "ArII:g1", 30.0, None))

    processes: list[KineticProcess] = []
    for i in range(4):
        s = f"ArI:4s{i + 1}"
        processes.append(_kinetic(f"I:g->{s}", "ArI:g", s, "excitation",
                                  (1.0e-18, 1.0e-18)))
        processes.append(_kinetic(f"I:{s}->g", s, "ArI:g", "deexcitation",
                                  (2.0e-18, 2.0e-18)))
    for j in range(10):
        s = f"ArI:4s{j % 4 + 1}"
        p = f"ArI:4p{j + 1}"
        processes.append(_kinetic(f"I:{s}->{p}", s, p, "excitation",
                                  (1.5e-18, 1.5e-18)))
        processes.append(_kinetic(f"I:{p}->{s}", p, s, "deexcitation",
                                  (2.5e-18, 2.5e-18)))
    processes.append(_kinetic("I:g->II:g1", "ArI:g", "ArII:g1", "ionization",
                              (5.0e-19, 5.0e-19)))
    processes.append(_kinetic("I:4s1->II:g2", "ArI:4s1", "ArII:g2", "ionization",
                              (5.0e-19, 5.0e-19)))
    processes.append(_kinetic("II:g1->I:g", "ArII:g1", "ArI:g", "recombination",
                              (1.0e-18, 1.0e-18), mechanism="radiative"))
    processes.append(_kinetic(
        "II:g1->I:g:three_body", "ArII:g1", "ArI:g", "recombination",
        (1.0e-36, 1.0e-36), unit="m6/s",
        quantity="maxwellian_three_body_rate", mechanism="three_body",
    ))
    processes.append(_kinetic("II:g2->I:4s1", "ArII:g2", "ArI:4s1", "recombination",
                              (1.0e-18, 1.0e-18), mechanism="radiative"))
    processes.append(_kinetic("II:g1->g2", "ArII:g1", "ArII:g2", "excitation",
                              (1.0e-18, 1.0e-18)))
    processes.append(_kinetic("II:g2->g1", "ArII:g2", "ArII:g1", "deexcitation",
                              (2.0e-18, 2.0e-18)))
    for i in range(3):
        s = f"ArII:4s{i + 1}"
        p = f"ArII:4p{i + 1}"
        processes.append(_kinetic(f"II:g1->{s}", "ArII:g1", s, "excitation",
                                  (1.0e-18, 1.0e-18)))
        processes.append(_kinetic(f"II:{s}->g1", s, "ArII:g1", "deexcitation",
                                  (2.0e-18, 2.0e-18)))
        processes.append(_kinetic(f"II:{s}->{p}", s, p, "excitation",
                                  (1.5e-18, 1.5e-18)))
        processes.append(_kinetic(f"II:{p}->{s}", p, s, "deexcitation",
                                  (2.5e-18, 2.5e-18)))
    return _dataset(
        species, tuple(levels), tuple(transitions), tuple(processes),
        snapshot_id="synthetic-v011a-23-state",
    )


def test_synthetic_23_state_multi_level_multi_charge_network() -> None:
    data = _ar23_dataset()
    assert len(data.snapshot.levels) == 23
    process_ids = tuple(process.process_id for process in data.processes)
    radiative_ids = tuple(transition.transition_id for transition in data.snapshot.transitions)
    network = build_coupled_cr_system(
        data,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e18,
    )
    assert len(network.system.state_ids) == 23
    total = 1.0e18
    steady = solve_coupled_cr_steady(network, totals_m3={"Ar": total})
    assert steady.shape == (23,)
    assert np.all(np.isfinite(steady)) and np.all(steady >= 0.0)
    assert steady.sum() == pytest.approx(total, rel=1.0e-12)
    residual = steady_state_residual(network.system, steady)
    scale = max(
        float(np.linalg.norm(network.system.matrix_s, ord=2) * np.linalg.norm(steady)),
        np.finfo(np.float64).tiny,
    )
    assert float(np.linalg.norm(residual) / scale) < 1.0e-9
    charge_density = quasineutral_electron_density(network, steady)
    ar_ii_population = sum(
        value for value, charge in zip(steady, network.charge_by_state, strict=True)
        if charge == 1
    )
    assert charge_density == pytest.approx(ar_ii_population)
    initial = np.zeros(23)
    initial[0] = total
    trace = evolve_coupled_cr(initial, ((network, 60.0),))
    endpoint = trace[-1]
    assert np.all(np.isfinite(endpoint)) and np.all(endpoint >= 0.0)
    np.testing.assert_allclose(endpoint.sum(), total, rtol=1.0e-12)
    np.testing.assert_allclose(endpoint, steady, rtol=1.0e-6, atol=1.0e10)


def test_full_synthetic_forward_pipeline_artifact_and_reading(tmp_path: Path) -> None:
    dataset = _pipeline_dataset()
    dataset_path = tmp_path / "synthetic-kinetic-dataset.json"
    dataset_path.write_text(dataset.model_dump_json(), encoding="utf-8")
    loaded = load_synthetic_kinetic_dataset(dataset_path)
    assert loaded == dataset
    external_payload = dataset.model_dump(mode="json")
    external_payload["origin"] = "external"
    external_path = tmp_path / "external-kinetic-dataset.json"
    external_path.write_text(json.dumps(external_payload), encoding="utf-8")
    with pytest.raises(ValueError, match="origin='synthetic'"):
        load_synthetic_kinetic_dataset(external_path)

    process_ids = tuple(process.process_id for process in loaded.processes)
    radiative_ids = tuple(
        transition.transition_id for transition in loaded.snapshot.transitions
    )
    wavelength = np.linspace(300.0e-9, 800.0e-9, 1001)
    common = dict(
        data=loaded,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )
    steady = run_coupled_cr_forward(
        periods=(CoupledCRPeriod(electron_temperature_eV=2.0, electron_density_m3=1.0e17),),
        mode="steady",
        totals_m3={"Ar": 1.0e18},
        **common,
    )
    assert steady.mode == "steady"
    assert len(steady.state_ids) == 5
    assert steady.populations_m3.shape == (1, 5)
    assert steady.final_population_m3.sum() == pytest.approx(1.0e18, rel=1.0e-12)
    assert steady.relative_residual is not None and steady.relative_residual < 1.0e-9
    assert steady.max_element_conservation_error is not None
    assert steady.max_element_conservation_error < 1.0e-9
    assert steady.synthetic_test_only is True
    assert steady.scientific_validation == "not_validated"
    assert steady.forward.instrument_observation is not None
    observation = steady.forward.instrument_observation
    assert np.all(np.isfinite(observation.expected_linear_counts))
    assert np.all(observation.expected_linear_counts >= 0.0)
    assert observation.expected_linear_counts.sum() > 0.0
    assert steady.forward.conservation.count_balance_relative_error is not None
    assert steady.forward.conservation.count_balance_relative_error < 1.0e-12
    assert steady.intrinsic.transition_ids == radiative_ids

    artifact_dir = tmp_path / "coupled-cr-artifact"
    written = write_coupled_cr_forward_artifact(steady, artifact_dir)
    assert written.arrays_path.is_file() and written.manifest_path.is_file()
    validated = validate_coupled_cr_forward_artifact(artifact_dir)
    assert validated.state_ids == steady.state_ids
    assert validated.mode == "steady"
    assert validated.synthetic_test_only is True
    assert validated.population_rows == 1
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "synthetic_software_test_only"
    assert manifest["origin"] == "synthetic"
    assert manifest["scientific_validation"] == "not_validated"
    assert manifest["production_model_release"] == "not_released"
    assert manifest["selected_process_ids"] == list(process_ids)
    assert manifest["selected_radiative_ids"] == list(radiative_ids)
    assert manifest["process_records"]
    with pytest.raises(FileExistsError):
        write_coupled_cr_forward_artifact(steady, artifact_dir)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_coupled_cr_forward_artifact(artifact_dir)


def test_full_pipeline_transient_multi_period_and_validation_guards(tmp_path: Path) -> None:
    dataset = _pipeline_dataset()
    process_ids = tuple(process.process_id for process in dataset.processes)
    radiative_ids = tuple(
        transition.transition_id for transition in dataset.snapshot.transitions
    )
    wavelength = np.linspace(300.0e-9, 800.0e-9, 1001)
    periods = (
        CoupledCRPeriod(1.5, 1.0e17, duration_s=0.5),
        CoupledCRPeriod(3.0, 2.0e17, duration_s=0.8),
    )
    result = run_coupled_cr_forward(
        dataset,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
        periods=periods,
        mode="transient",
        initial_population_m3=(1.0e18, 0.0, 0.0, 0.0, 0.0),
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )
    assert result.mode == "transient"
    assert result.populations_m3.shape == (3, 5)
    np.testing.assert_allclose(result.times_s, [0.0, 0.5, 1.3])
    assert result.durations_s == (0.5, 0.8)
    np.testing.assert_allclose(result.populations_m3.sum(axis=1), 1.0e18, rtol=1.0e-12)
    assert np.all(result.populations_m3 >= 0.0)
    assert result.relative_residual is None
    assert result.max_element_conservation_error is not None
    assert result.max_element_conservation_error < 1.0e-9
    assert result.forward.instrument_observation is not None
    artifact_dir = tmp_path / "coupled-cr-transient-artifact"
    written = write_coupled_cr_forward_artifact(result, artifact_dir)
    validated = validate_coupled_cr_forward_artifact(artifact_dir)
    assert validated.mode == "transient"
    assert validated.population_rows == 3
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert [item["duration_s"] for item in manifest["electron_conditions"]] == [0.5, 0.8]

    with pytest.raises(ValueError, match="at least one radiative transition"):
        run_coupled_cr_forward(
            dataset, process_ids=process_ids, radiative_ids=(),
            periods=(CoupledCRPeriod(2.0, 1.0e17),), mode="steady",
            totals_m3={"Ar": 1.0e18}, wavelength_m=wavelength,
            wavelength_medium=WavelengthMedium.VACUUM, line_of_sight_m=0.1,
            gaussian_sigma_m=0.05e-9, lorentz_hwhm_m=0.01e-9,
            instrument_model=_instrument(),
        )
    with pytest.raises(ValueError, match="exactly one operating period"):
        run_coupled_cr_forward(
            dataset, process_ids=process_ids, radiative_ids=radiative_ids,
            periods=periods[:1] * 2, mode="steady", totals_m3={"Ar": 1.0e18},
            wavelength_m=wavelength, wavelength_medium=WavelengthMedium.VACUUM,
            line_of_sight_m=0.1, gaussian_sigma_m=0.05e-9, lorentz_hwhm_m=0.01e-9,
            instrument_model=_instrument(),
        )
    with pytest.raises(ValueError, match="initial population"):
        run_coupled_cr_forward(
            dataset, process_ids=process_ids, radiative_ids=radiative_ids,
            periods=periods, mode="transient", wavelength_m=wavelength,
            wavelength_medium=WavelengthMedium.VACUUM, line_of_sight_m=0.1,
            gaussian_sigma_m=0.05e-9, lorentz_hwhm_m=0.01e-9,
            instrument_model=_instrument(),
        )


def test_open_boundary_pipeline_records_period_source_and_loss_terms(tmp_path: Path) -> None:
    dataset = _dataset(
        (KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        (("g", "synthetic-He", 0.0, 1), ("e", "synthetic-He", 2.0, 3)),
        (("down", "e", "g", 1.0, None),),
        (_kinetic("up", "g", "e", "excitation", (1.0, 1.0)),),
        snapshot_id="synthetic-v011a-open-pipeline",
    )
    wavelength = np.linspace(300.0e-9, 800.0e-9, 1001)
    result = run_coupled_cr_forward(
        dataset,
        process_ids=("up",),
        radiative_ids=("down",),
        periods=(CoupledCRPeriod(
            2.0, 1.0, duration_s=0.0,
            source_m3_s=(("g", 6.0),), loss_s=(("g", 2.0),),
        ),),
        mode="steady",
        boundary="open",
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )
    np.testing.assert_allclose(result.final_population_m3, [3.0, 3.0], rtol=1.0e-12)
    assert result.relative_residual is not None and result.relative_residual < 1.0e-9
    assert result.max_element_conservation_error is None
    assert result.forward.instrument_observation is not None
    assert result.forward.instrument_observation.expected_linear_counts.sum() > 0.0
    boundary_records = [
        record for record in result.networks[0].process_records if record.channel == "boundary"
    ]
    assert [record.process_id for record in boundary_records] == ["boundary-loss:g"]
    written = write_coupled_cr_forward_artifact(result, tmp_path / "open-artifact")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    condition = manifest["electron_conditions"][0]
    assert condition["source_m3_s"] == {"g": 6.0}
    assert condition["loss_s"] == {"g": 2.0}
    assert validate_coupled_cr_forward_artifact(tmp_path / "open-artifact").population_rows == 1
