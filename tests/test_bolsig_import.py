from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from test_reduced_cr import _atomic_snapshot

from arspectwin.atomic import MappedGroundExcitation
from arspectwin.kinetics import (
    BolsigRunMetadata,
    CRProcessControl,
    CRStateRecord,
    CRStateRole,
    RateProcess,
    ReducedCRTopology,
    build_ground_excitation_snapshot,
    load_reduced_cr_topology,
    parse_bolsig_rate_table_csv,
    simulate_reduced_cr,
    write_bolsig_import_failures_yaml,
    write_rate_coefficient_snapshot_yaml,
)


def _mapped(
    process_id: str,
    level_id: str,
    threshold_eV: float,
    process_group: str = "electron_ground_to_4p",
) -> MappedGroundExcitation:
    return MappedGroundExcitation(
        process_id=process_id,
        atomic_level_id=level_id,
        process_group=process_group,
        threshold_eV=threshold_eV,
        energy_eV=(threshold_eV, threshold_eV + 1.0),
        cross_section_m2=(0.0, 1e-20),
        lxcat_target=f"Ar -> {level_id}",
    )


def _metadata() -> BolsigRunMetadata:
    return BolsigRunMetadata(
        schema_version="1.0.0",
        snapshot_id="synthetic-bolsig-import",
        source_database="LXCat",
        contributor_database="synthetic-test-only",
        retrieval_date=date(2026, 9, 11),
        redistribution_allowed=False,
        boltzmann_solver="BOLSIG+",
        boltzmann_solver_version="synthetic-test-version",
        eedf_model="synthetic test fixture; not a physical result",
        gas_temperature_K=300.0,
        gas_composition={"Ar": 1.0},
    )


def _topology() -> ReducedCRTopology:
    return ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-topology",
        review_status="test_only",
        atomic_snapshot_id="synthetic-atomic",
        atomic_snapshot_sha256="f" * 64,
        states=(
            CRStateRecord(state_id="ar-i-ground", role=CRStateRole.GROUND_RESERVOIR),
            CRStateRecord(state_id="upper-1", role=CRStateRole.FOUR_P, atomic_level_id="upper-1"),
            CRStateRecord(state_id="upper-2", role=CRStateRole.FOUR_P, atomic_level_id="upper-2"),
        ),
        process_controls=(
            CRProcessControl(process_group="electron_ground_to_4p", enabled_by_default=True),
        ),
    )


def test_bolsig_interchange_parser_preserves_failed_rows() -> None:
    parsed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p1\n1,1e-18\n10,not-a-number\n100,1e-15\n"
    )

    assert parsed.reduced_field_Td == (1.0, 100.0)
    assert parsed.rate_coefficient_m3_s_by_process["p1"] == (1e-18, 1e-15)
    assert len(parsed.failures) == 1
    assert parsed.failures[0].row_number == 3
    assert "not numeric" in parsed.failures[0].reason


def test_bolsig_snapshot_refuses_any_failed_row() -> None:
    parsed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p1\n1,1e-18\n10,0\n100,1e-15\n"
    )

    with pytest.raises(ValueError, match="failed rows"):
        build_ground_excitation_snapshot(
            parsed,
            topology=_topology(),
            metadata=_metadata(),
            mapped_processes=(_mapped("p1", "upper-1", 12.0),),
            cross_section_sha256="0" * 64,
            solver_input_sha256="1" * 64,
            solver_output_sha256="2" * 64,
        )


def test_bolsig_snapshot_requires_exact_process_mapping_and_records_hashes() -> None:
    parsed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p1,p2\n1,1e-18,2e-18\n10,1e-17,2e-17\n"
    )
    mapped = (_mapped("p1", "upper-1", 12.0), _mapped("p2", "upper-2", 13.0))

    snapshot = build_ground_excitation_snapshot(
        parsed,
        topology=_topology(),
        metadata=_metadata(),
        mapped_processes=mapped,
        cross_section_sha256="a" * 64,
        solver_input_sha256="b" * 64,
        solver_output_sha256="c" * 64,
        run_request_content_sha256="d" * 64,
        topology_file_sha256="e" * 64,
    )

    assert snapshot.reduced_field_Td == (1.0, 10.0)
    assert snapshot.solver_output_sha256 == "c" * 64
    assert snapshot.run_request_content_sha256 == "d" * 64
    assert snapshot.topology_file_sha256 == "e" * 64
    assert [process.to_state for process in snapshot.processes] == ["upper-1", "upper-2"]
    assert {process.from_state for process in snapshot.processes} == {"ar-i-ground"}
    assert snapshot.processes[0].rate_coefficient_m3_s == (1e-18, 1e-17)

    with pytest.raises(ValueError, match="process columns do not match"):
        build_ground_excitation_snapshot(
            parsed,
            topology=_topology(),
            metadata=_metadata(),
            mapped_processes=mapped[:1],
            cross_section_sha256="a" * 64,
            solver_input_sha256="b" * 64,
            solver_output_sha256="c" * 64,
        )


def test_bolsig_writers_preserve_failure_and_snapshot_identity(tmp_path: Path) -> None:
    failed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p1\n1,1e-18\n10,bad\n100,1e-15\n"
    )
    failure_path = write_bolsig_import_failures_yaml(
        failed,
        tmp_path / "import.failures.yaml",
        solver_output_sha256="d" * 64,
    )
    assert "row_number: 3" in failure_path.read_text(encoding="utf-8")
    assert "status: failed" in failure_path.read_text(encoding="utf-8")
    original_failure = failure_path.read_bytes()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_bolsig_import_failures_yaml(
            failed, failure_path, solver_output_sha256="e" * 64
        )
    assert failure_path.read_bytes() == original_failure

    parsed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p1\n1,1e-18\n10,1e-17\n"
    )
    snapshot = build_ground_excitation_snapshot(
        parsed,
        topology=_topology(),
        metadata=_metadata(),
        mapped_processes=(_mapped("p1", "upper-1", 12.0),),
        cross_section_sha256="a" * 64,
        solver_input_sha256="b" * 64,
        solver_output_sha256="c" * 64,
    )
    snapshot_path = write_rate_coefficient_snapshot_yaml(snapshot, tmp_path / "snapshot.yaml")
    assert "solver_output_sha256: ccccc" in snapshot_path.read_text(encoding="utf-8")
    original_snapshot = snapshot_path.read_bytes()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_rate_coefficient_snapshot_yaml(snapshot, snapshot_path)
    assert snapshot_path.read_bytes() == original_snapshot


def test_bolsig_snapshot_rejects_target_outside_topology() -> None:
    parsed = parse_bolsig_rate_table_csv("reduced_field_Td,p1\n1,1e-18\n10,1e-17\n")
    with pytest.raises(ValueError, match="not a target state in the CR topology"):
        build_ground_excitation_snapshot(
            parsed,
            topology=_topology(),
            metadata=_metadata(),
            mapped_processes=(_mapped("p1", "unknown-upper", 12.0),),
            cross_section_sha256="a" * 64,
            solver_input_sha256="b" * 64,
            solver_output_sha256="c" * 64,
        )


def test_bolsig_snapshot_binds_committed_fifteen_state_topology() -> None:
    topology_path = (
        Path(__file__).resolve().parents[1]
        / "configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml"
    )
    topology = load_reduced_cr_topology(topology_path).topology
    upper_4p = next(state for state in topology.states if state.role is CRStateRole.FOUR_P)
    parsed = parse_bolsig_rate_table_csv("reduced_field_Td,p1\n1,1e-18\n10,1e-17\n")
    snapshot = build_ground_excitation_snapshot(
        parsed,
        topology=topology,
        metadata=_metadata(),
        mapped_processes=(_mapped("p1", upper_4p.state_id, 12.0),),
        cross_section_sha256="a" * 64,
        solver_input_sha256="b" * 64,
        solver_output_sha256="c" * 64,
    )
    assert len(topology.states) == 15
    assert snapshot.processes[0].from_state == "ar-i-ground"
    assert snapshot.processes[0].to_state == upper_4p.state_id


def test_imported_rates_feed_closed_synthetic_forward_network() -> None:
    topology = ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-import-to-forward",
        review_status="test_only",
        atomic_snapshot_id="synthetic-atomic",
        atomic_snapshot_sha256="f" * 64,
        states=(
            CRStateRecord(state_id="ar-i-ground", role=CRStateRole.GROUND_RESERVOIR),
            CRStateRecord(state_id="4s", role=CRStateRole.FOUR_S, atomic_level_id="4s"),
            CRStateRecord(state_id="4p", role=CRStateRole.FOUR_P, atomic_level_id="4p"),
        ),
        process_controls=tuple(
            CRProcessControl(process_group=group, enabled_by_default=True, required=True)
            for group in (
                "electron_ground_to_4s",
                "electron_ground_to_4p",
                "radiative_4p_to_4s",
                "effective_4s_to_ground",
            )
        ),
    )
    parsed = parse_bolsig_rate_table_csv(
        "reduced_field_Td,p4s,p4p\n1,2e-18,1e-18\n10,2e-17,1e-17\n"
    )
    rates = build_ground_excitation_snapshot(
        parsed,
        topology=topology,
        metadata=_metadata(),
        mapped_processes=(
            _mapped("p4s", "4s", 1.0, "electron_ground_to_4s"),
            _mapped("p4p", "4p", 2.0),
        ),
        cross_section_sha256="a" * 64,
        solver_input_sha256="b" * 64,
        solver_output_sha256="c" * 64,
    )
    result = simulate_reduced_cr(
        topology,
        _atomic_snapshot(),
        rates,
        reduced_field_Td=1.0,
        electron_density_m3=1e18,
        total_argon_density_m3=1.0,
        additional_processes=(
            RateProcess(
                process_id="synthetic-4s-return",
                from_state="4s",
                to_state="ar-i-ground",
                rate_s=1.0,
                process_group="effective_4s_to_ground",
            ),
        ),
    )
    assert set(result.population_by_state) == {"ar-i-ground", "4s", "4p"}
    assert sum(result.population_by_state.values()) == pytest.approx(1.0)
    assert all(value > 0.0 for value in result.population_by_state.values())


@pytest.mark.parametrize(
    "text, message",
    [
        ("wrong,p1\n1,1e-18\n10,1e-17\n", "first column"),
        ("reduced_field_Td,p1,p1\n1,1e-18,2e-18\n", "unique"),
        ("reduced_field_Td,p1\n10,1e-17\n1,1e-18\n", "strictly increasing"),
    ],
)
def test_bolsig_interchange_parser_rejects_invalid_table_shape(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_bolsig_rate_table_csv(text)
