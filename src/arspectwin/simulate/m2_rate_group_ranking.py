"""Test-only ranking of electron-impact rate groups by full-forward signal elasticity."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.kinetics import load_rate_coefficient_snapshot
from arspectwin.simulate.m2_rate_sensitivity import (
    M2RateSensitivityAudit,
    run_m2_rate_sensitivity_from_files,
    write_m2_rate_sensitivity_audit,
)
from arspectwin.simulate.m2_stress import load_m2_solver_stress_config

RankingStatus = Literal["ranked", "incomplete"]


@dataclass(frozen=True)
class M2RateGroupAudit:
    process_group: str
    audit: M2RateSensitivityAudit


@dataclass(frozen=True)
class M2RateGroupRankRow:
    rank: int | None
    process_group: str
    process_ids: tuple[str, ...]
    ranking_status: RankingStatus
    baseline_count: int
    comparable_count: int
    blocked_count: int
    saturated_count: int
    invalid_signal_count: int
    median_absolute_elasticity: float | None
    maximum_absolute_elasticity: float | None


@dataclass(frozen=True)
class M2RateGroupRanking:
    baseline_variant_id: str
    low_factor: float
    high_factor: float
    input_files: tuple[tuple[str, Path, str], ...]
    groups: tuple[M2RateGroupAudit, ...]
    rows: tuple[M2RateGroupRankRow, ...]


@dataclass(frozen=True)
class WrittenM2RateGroupRanking:
    directory: Path
    csv_path: Path
    manifest_path: Path


def _rank_row(audit: M2RateSensitivityAudit, baseline_variant_id: str) -> M2RateGroupRankRow:
    baseline = [row for row in audit.rows if row.variant_id == baseline_variant_id]
    if not baseline:
        raise ValueError(
            f"baseline variant is absent from sensitivity audit: {baseline_variant_id}"
        )
    comparable = [row for row in baseline if row.comparison_status == "paired_success"]
    score_values = [
        abs(row.elasticity) for row in comparable if row.elasticity is not None
    ]
    complete = len(score_values) == len(baseline) and all(
        np.isfinite(score) for score in score_values
    )
    return M2RateGroupRankRow(
        rank=None,
        process_group=audit.process_group,
        process_ids=audit.process_ids,
        ranking_status="ranked" if complete else "incomplete",
        baseline_count=len(baseline),
        comparable_count=len(comparable),
        blocked_count=sum(row.comparison_status == "blocked" for row in baseline),
        saturated_count=sum(row.comparison_status == "saturated" for row in baseline),
        invalid_signal_count=sum(row.comparison_status == "invalid_signal" for row in baseline),
        median_absolute_elasticity=float(np.median(score_values)) if complete else None,
        maximum_absolute_elasticity=max(score_values) if complete else None,
    )


def run_m2_rate_group_ranking_from_files(
    replay_config_path: str | Path,
    grid_config_path: str | Path,
    atomic_snapshot_path: str | Path,
    topology_path: str | Path,
    rate_snapshot_path: str | Path,
    instrument_config_path: str | Path,
    *,
    baseline_variant_id: str = "baseline",
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> M2RateGroupRanking:
    """Rerun every electron-impact group on one grid and rank complete rows."""

    grid = load_m2_solver_stress_config(grid_config_path)
    if baseline_variant_id not in {variant.variant_id for variant in grid.config.variants}:
        raise ValueError(f"baseline variant is absent from grid: {baseline_variant_id}")
    snapshot = load_rate_coefficient_snapshot(rate_snapshot_path)
    groups = sorted({process.process_group for process in snapshot.processes})
    if not groups:
        raise ValueError("rate snapshot has no electron-impact process groups")
    file_args = (
        replay_config_path, grid_config_path, atomic_snapshot_path, topology_path,
        rate_snapshot_path, instrument_config_path,
    )
    audits = tuple(
        M2RateGroupAudit(
            process_group=group,
            audit=run_m2_rate_sensitivity_from_files(
                *file_args, process_group=group,
                low_factor=low_factor, high_factor=high_factor,
            ),
        )
        for group in groups
    )
    input_files = audits[0].audit.input_files
    if any(group.audit.input_files != input_files for group in audits):
        raise ValueError("M2 rate-group ranking inputs changed between groups")
    raw_rows = tuple(_rank_row(group.audit, baseline_variant_id) for group in audits)
    complete = sorted(
        (row for row in raw_rows if row.ranking_status == "ranked"),
        key=lambda row: (-(row.median_absolute_elasticity or 0.0), row.process_group),
    )
    incomplete = sorted(
        (row for row in raw_rows if row.ranking_status == "incomplete"),
        key=lambda row: row.process_group,
    )
    rows = tuple(
        [replace(row, rank=index) for index, row in enumerate(complete, start=1)]
        + incomplete
    )
    return M2RateGroupRanking(
        baseline_variant_id=baseline_variant_id,
        low_factor=low_factor,
        high_factor=high_factor,
        input_files=input_files,
        groups=audits,
        rows=rows,
    )


def write_m2_rate_group_ranking(
    ranking: M2RateGroupRanking,
    output_directory: str | Path,
) -> WrittenM2RateGroupRanking:
    """Write all per-group attempts plus a non-cherry-picked summary and hashes."""

    for name, path, expected_hash in ranking.input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M2 rate-group ranking input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M2 rate-group ranking: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    artifacts: list[dict[str, object]] = []
    for index, group in enumerate(ranking.groups, start=1):
        written = write_m2_rate_sensitivity_audit(group.audit, directory / f"group-{index:03d}")
        artifacts.append({
            "process_group": group.process_group,
            "report_path": str(written.report_path.relative_to(directory)).replace("\\", "/"),
            "csv_path": str(written.csv_path.relative_to(directory)).replace("\\", "/"),
            "report_file_sha256": file_sha256(written.report_path),
            "csv_file_sha256": file_sha256(written.csv_path),
        })
    csv_path = directory / "m2-rate-group-ranking.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M2RateGroupRankRow.__dataclass_fields__))
        for row in ranking.rows:
            values = asdict(row)
            values["process_ids"] = "|".join(row.process_ids)
            writer.writerow(tuple(values.values()))
    payload: dict[str, object] = {
        "schema_version": "1.0.0",
        "validation_status": "synthetic_software_test_only",
        "baseline_variant_id": ranking.baseline_variant_id,
        "low_factor": ranking.low_factor,
        "high_factor": ranking.high_factor,
        "input_file_sha256": {name: sha for name, _, sha in ranking.input_files},
        "group_count": len(ranking.groups),
        "ranked_group_count": sum(row.ranking_status == "ranked" for row in ranking.rows),
        "rows": [asdict(row) for row in ranking.rows],
        "group_artifacts": artifacts,
        "ranking_csv_file_sha256": file_sha256(csv_path),
    }
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    payload["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    manifest_path = directory / "m2-rate-group-ranking.manifest.json"
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM2RateGroupRanking(directory, csv_path, manifest_path)
