"""Test-only full-forward sensitivity to a named electron-impact rate group."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.kinetics import load_rate_coefficient_snapshot
from arspectwin.simulate.m2_forward_replay import _run_m2_forward_stress_from_files
from arspectwin.simulate.m2_forward_stress import M2ForwardStressAudit, M2ForwardStressRecord

SensitivityStatus = Literal["paired_success", "blocked", "saturated", "invalid_signal"]
_STATUSES: tuple[SensitivityStatus, ...] = (
    "paired_success", "blocked", "saturated", "invalid_signal"
)


@dataclass(frozen=True)
class M2RateSensitivityScenario:
    scale_factor: float
    audit: M2ForwardStressAudit


@dataclass(frozen=True)
class M2RateSensitivityRow:
    variant_id: str
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    low_attempt_index: int
    base_attempt_index: int
    high_attempt_index: int
    low_status: str
    base_status: str
    high_status: str
    low_reason_code: str | None
    base_reason_code: str | None
    high_reason_code: str | None
    low_expected_signal_counts_sum: float | None
    base_expected_signal_counts_sum: float | None
    high_expected_signal_counts_sum: float | None
    low_relative_signal_change: float | None
    high_relative_signal_change: float | None
    elasticity: float | None
    comparison_status: SensitivityStatus


@dataclass(frozen=True)
class M2RateSensitivityAudit:
    process_group: str
    process_ids: tuple[str, ...]
    input_files: tuple[tuple[str, Path, str], ...]
    scenarios: tuple[M2RateSensitivityScenario, ...]
    rows: tuple[M2RateSensitivityRow, ...]

    @property
    def comparison_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.comparison_status == status for row in self.rows)
            for status in _STATUSES
        }


@dataclass(frozen=True)
class WrittenM2RateSensitivityAudit:
    directory: Path
    csv_path: Path
    report_path: Path


def _record_identity(record: M2ForwardStressRecord) -> tuple[object, ...]:
    return (
        record.attempt_index,
        record.variant_id,
        record.reduced_field_Td,
        record.electron_density_m3,
        record.total_argon_density_m3,
    )


def _comparison_row(
    low: M2ForwardStressRecord,
    base: M2ForwardStressRecord,
    high: M2ForwardStressRecord,
    low_factor: float,
    high_factor: float,
) -> M2RateSensitivityRow:
    if _record_identity(low) != _record_identity(base) or (
        _record_identity(high) != _record_identity(base)
    ):
        raise ValueError("M2 rate sensitivity scenarios have nonmatching attempts")
    signals = (
        low.expected_signal_counts_sum,
        base.expected_signal_counts_sum,
        high.expected_signal_counts_sum,
    )
    low_change: float | None = None
    high_change: float | None = None
    elasticity: float | None = None
    if any(record.status != "success" for record in (low, base, high)):
        status: SensitivityStatus = "blocked"
    elif any(any(record.saturated_mask or ()) for record in (low, base, high)):
        status = "saturated"
    elif any(signal is None or not np.isfinite(signal) or signal <= 0.0 for signal in signals):
        status = "invalid_signal"
    else:
        low_signal, base_signal, high_signal = signals
        assert low_signal is not None and base_signal is not None and high_signal is not None
        low_ratio = low_signal / base_signal
        high_ratio = high_signal / base_signal
        if not np.isfinite(low_ratio) or not np.isfinite(high_ratio):
            status = "invalid_signal"
        else:
            status = "paired_success"
            low_change = low_ratio - 1.0
            high_change = high_ratio - 1.0
            elasticity = float(
                (np.log(high_signal) - np.log(low_signal))
                / np.log(high_factor / low_factor)
            )
    return M2RateSensitivityRow(
        variant_id=base.variant_id,
        reduced_field_Td=base.reduced_field_Td,
        electron_density_m3=base.electron_density_m3,
        total_argon_density_m3=base.total_argon_density_m3,
        low_attempt_index=low.attempt_index,
        base_attempt_index=base.attempt_index,
        high_attempt_index=high.attempt_index,
        low_status=low.status,
        base_status=base.status,
        high_status=high.status,
        low_reason_code=low.reason_code,
        base_reason_code=base.reason_code,
        high_reason_code=high.reason_code,
        low_expected_signal_counts_sum=low.expected_signal_counts_sum,
        base_expected_signal_counts_sum=base.expected_signal_counts_sum,
        high_expected_signal_counts_sum=high.expected_signal_counts_sum,
        low_relative_signal_change=low_change,
        high_relative_signal_change=high_change,
        elasticity=elasticity,
        comparison_status=status,
    )


def run_m2_rate_sensitivity_from_files(
    replay_config_path: str | Path,
    grid_config_path: str | Path,
    atomic_snapshot_path: str | Path,
    topology_path: str | Path,
    rate_snapshot_path: str | Path,
    instrument_config_path: str | Path,
    *,
    process_group: str,
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> M2RateSensitivityAudit:
    """Rerun the same file-bound grid at low, neutral, and high hypothetical rate scales."""

    if not np.isfinite(low_factor) or not np.isfinite(high_factor) or not (
        0.0 < low_factor < 1.0 < high_factor
    ):
        raise ValueError("rate factors must satisfy 0 < low < 1 < high")
    paths = (
        ("replay_config", Path(replay_config_path).resolve()),
        ("grid_config", Path(grid_config_path).resolve()),
        ("atomic_snapshot", Path(atomic_snapshot_path).resolve()),
        ("topology", Path(topology_path).resolve()),
        ("rate_snapshot", Path(rate_snapshot_path).resolve()),
        ("instrument_config", Path(instrument_config_path).resolve()),
    )
    input_files = tuple((name, path, file_sha256(path)) for name, path in paths)
    rate_snapshot = load_rate_coefficient_snapshot(rate_snapshot_path)
    process_ids = tuple(
        process.process_id for process in rate_snapshot.processes
        if process.process_group == process_group
    )
    if not process_ids:
        raise ValueError(f"rate process group is absent from snapshot: {process_group}")
    file_args = (
        replay_config_path, grid_config_path, atomic_snapshot_path, topology_path,
        rate_snapshot_path, instrument_config_path,
    )
    scenarios = tuple(
        M2RateSensitivityScenario(
            scale_factor=factor,
            audit=_run_m2_forward_stress_from_files(
                *file_args,
                rate_scale_by_process_id=dict.fromkeys(process_ids, factor),
            ),
        )
        for factor in (low_factor, 1.0, high_factor)
    )
    for name, path, expected_hash in input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M2 rate sensitivity input changed during run: {name}")
    scenario_records = tuple(scenario.audit.records for scenario in scenarios)
    if len({len(records) for records in scenario_records}) != 1:
        raise ValueError("M2 rate sensitivity scenarios have different attempt counts")
    rows = tuple(
        _comparison_row(low, base, high, low_factor, high_factor)
        for low, base, high in zip(*scenario_records, strict=True)
    )
    return M2RateSensitivityAudit(process_group, process_ids, input_files, scenarios, rows)


def write_m2_rate_sensitivity_audit(
    audit: M2RateSensitivityAudit,
    output_directory: str | Path,
) -> WrittenM2RateSensitivityAudit:
    """Write every scenario attempt plus a comparison CSV without overwriting prior work."""

    for name, path, expected_hash in audit.input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M2 rate sensitivity input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M2 rate sensitivity: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    csv_path = directory / "m2-rate-sensitivity.csv"
    report_path = directory / "m2-rate-sensitivity.json"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M2RateSensitivityRow.__dataclass_fields__))
        for row in audit.rows:
            writer.writerow(tuple(asdict(row).values()))
    payload: dict[str, object] = {
        "schema_version": "1.0.0",
        "validation_status": "synthetic_software_test_only",
        "process_group": audit.process_group,
        "process_ids": list(audit.process_ids),
        "input_file_sha256": {name: sha for name, _, sha in audit.input_files},
        "rate_snapshot_file_sha256": next(
            sha for name, _, sha in audit.input_files if name == "rate_snapshot"
        ),
        "scale_factors": [scenario.scale_factor for scenario in audit.scenarios],
        "comparison_status_counts": audit.comparison_status_counts,
        "rows": [asdict(row) for row in audit.rows],
        "scenarios": [
            {
                "scale_factor": scenario.scale_factor,
                "forward_audit": scenario.audit.manifest_record(),
            }
            for scenario in audit.scenarios
        ],
        "csv_file_sha256": file_sha256(csv_path),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                           allow_nan=False)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with report_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM2RateSensitivityAudit(directory, csv_path, report_path)
