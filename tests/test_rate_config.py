from __future__ import annotations

from datetime import date

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.kinetics import (
    ElectronImpactProcessRecord,
    ElectronImpactProcessType,
    RateCoefficientSnapshot,
    electron_impact_processes_at_condition,
)


def _synthetic_snapshot() -> RateCoefficientSnapshot:
    return RateCoefficientSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-rate-snapshot",
        source_database="synthetic-test-source",
        contributor_database="synthetic-test-contributor",
        retrieval_date=date(2026, 9, 11),
        redistribution_allowed=False,
        cross_section_sha256="0" * 64,
        boltzmann_solver="synthetic-test-solver",
        boltzmann_solver_version="test-only",
        solver_input_sha256="1" * 64,
        solver_output_sha256="2" * 64,
        eedf_model="synthetic-test-eedf",
        gas_temperature_K=300.0,
        gas_composition={"synthetic-Ar": 1.0},
        reduced_field_Td=(1.0, 10.0, 100.0),
        processes=(
            ElectronImpactProcessRecord(
                process_id="synthetic-excitation",
                from_state="ground",
                to_state="excited",
                process_type=ElectronImpactProcessType.EXCITATION,
                process_group="synthetic_excitation",
                threshold_eV=1.0,
                rate_coefficient_m3_s=(1e-16, 1e-14, 1e-12),
                cross_section_reference="synthetic unit test only",
            ),
        ),
    )


def test_rate_snapshot_converts_coefficient_to_first_order_rate() -> None:
    processes = electron_impact_processes_at_condition(
        _synthetic_snapshot(),
        reduced_field_Td=10.0,
        electron_density_m3=2e16,
    )
    assert processes[0].rate_s == pytest.approx(200.0)


def test_rate_snapshot_rejects_non_normalized_composition() -> None:
    payload = _synthetic_snapshot().model_dump()
    payload["gas_composition"] = {"synthetic-Ar": 0.5}
    with pytest.raises(ValidationError, match="sum to one"):
        RateCoefficientSnapshot.model_validate(payload)


def test_rate_snapshot_refuses_field_extrapolation() -> None:
    with pytest.raises(ValueError, match="outside table range"):
        electron_impact_processes_at_condition(
            _synthetic_snapshot(),
            reduced_field_Td=0.1,
            electron_density_m3=1e16,
        )


def test_rate_snapshot_values_are_finite_arrays() -> None:
    rates = electron_impact_processes_at_condition(
        _synthetic_snapshot(),
        reduced_field_Td=10.0,
        electron_density_m3=1e16,
    )
    assert np.isfinite(rates[0].rate_s)


def test_hypothetical_rate_scale_changes_first_order_rate_without_mutating_snapshot() -> None:
    snapshot = _synthetic_snapshot()
    scaled = electron_impact_processes_at_condition(
        snapshot,
        reduced_field_Td=10.0,
        electron_density_m3=2e16,
        rate_scale_by_process_id={"synthetic-excitation": 1.1},
    )
    assert scaled[0].rate_s == pytest.approx(220.0)
    assert snapshot.processes[0].rate_coefficient_m3_s[1] == 1e-14
    for scale in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="positive and finite"):
            electron_impact_processes_at_condition(
                snapshot,
                reduced_field_Td=10.0,
                electron_density_m3=2e16,
                rate_scale_by_process_id={"synthetic-excitation": scale},
            )
    with pytest.raises(ValueError, match="unknown rate-scale process IDs"):
        electron_impact_processes_at_condition(
            snapshot,
            reduced_field_Td=10.0,
            electron_density_m3=2e16,
            rate_scale_by_process_id={"missing": 1.1},
        )
