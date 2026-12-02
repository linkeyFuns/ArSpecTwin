"""Prepare a solver-neutral BOLSIG+ handoff without claiming external execution."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import LoadedAtomicSnapshot, file_sha256
from arspectwin.atomic.lxcat import (
    LXCatCrossSectionDataset,
    MappedGroundExcitation,
    map_ground_excitation_to_atomic_levels,
)
from arspectwin.kinetics.bolsig import BolsigRunMetadata, ParsedBolsigRateTable
from arspectwin.schemas import StrictModel


class BolsigRunRequestConfig(StrictModel):
    """Human-editable numerical design and exact input identities for one planned run."""

    schema_version: Literal["1.0.0"]
    request_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    atomic_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cross_section_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    run_metadata_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    mapping_tolerance_eV: float = Field(gt=0.0)
    reduced_field_min_Td: float = Field(gt=0.0)
    reduced_field_max_Td: float = Field(gt=0.0)
    points_per_decade: int = Field(ge=1, le=100)
    sampling_rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_logarithmic_grid(self) -> BolsigRunRequestConfig:
        values = (
            self.mapping_tolerance_eV,
            self.reduced_field_min_Td,
            self.reduced_field_max_Td,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("request numerical values must be finite")
        if self.reduced_field_max_Td <= self.reduced_field_min_Td:
            raise ValueError("reduced-field maximum must exceed minimum")
        intervals = (
            math.log10(self.reduced_field_max_Td / self.reduced_field_min_Td)
            * self.points_per_decade
        )
        if not math.isclose(intervals, round(intervals), rel_tol=0.0, abs_tol=1e-10):
            raise ValueError("reduced-field span must contain a whole number of sampling intervals")
        return self


@dataclass(frozen=True)
class LoadedBolsigRunRequestConfig:
    config: BolsigRunRequestConfig
    path: Path
    file_hash: str


class BolsigRequestedProcess(StrictModel):
    column_index: int = Field(ge=1)
    process_id: str = Field(min_length=1)
    atomic_level_id: str = Field(min_length=1)
    process_group: str = Field(min_length=1)
    threshold_eV: float = Field(ge=0.0)
    lxcat_target: str = Field(min_length=1)


class BolsigRunRequest(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: str
    status: Literal["prepared_not_executed"] = "prepared_not_executed"
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    review_status: str
    config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    atomic_snapshot_id: str
    atomic_snapshot_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    lxcat_database_name: str
    cross_section_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    run_metadata_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    rate_snapshot_id: str
    source_database: str
    contributor_database: str
    retrieval_date: str
    redistribution_allowed: bool
    boltzmann_solver: str
    boltzmann_solver_version: str
    eedf_model: str
    gas_temperature_K: float = Field(gt=0.0)
    gas_composition: dict[str, float]
    mapping_tolerance_eV: float = Field(gt=0.0)
    sampling_rationale: str
    reduced_field_Td: tuple[float, ...] = Field(min_length=2)
    processes: tuple[BolsigRequestedProcess, ...] = Field(min_length=1)
    expected_interchange_header: tuple[str, ...] = Field(min_length=2)
    required_external_deliverables: tuple[str, ...] = Field(min_length=1)
    native_solver_input_generated: Literal[False] = False
    rate_coefficients_present: Literal[False] = False
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request_contract(self) -> BolsigRunRequest:
        if any(
            not math.isfinite(value) or value <= 0.0 for value in self.reduced_field_Td
        ):
            raise ValueError("reduced-field grid must be finite and positive")
        if any(
            right <= left
            for left, right in zip(
                self.reduced_field_Td[:-1], self.reduced_field_Td[1:], strict=True
            )
        ):
            raise ValueError("reduced-field grid must be strictly increasing")
        process_ids = [process.process_id for process in self.processes]
        if len(process_ids) != len(set(process_ids)):
            raise ValueError("requested process IDs must be unique")
        expected_indices = list(range(1, len(self.processes) + 1))
        if [process.column_index for process in self.processes] != expected_indices:
            raise ValueError("requested process column indices must be contiguous")
        expected_header = ("reduced_field_Td", *process_ids)
        if self.expected_interchange_header != expected_header:
            raise ValueError("interchange header must exactly follow requested process order")
        return self


@dataclass(frozen=True)
class ValidatedBolsigRunRequestBundle:
    path: Path
    request: BolsigRunRequest
    file_count: int


def validate_bolsig_import_against_request(
    request: BolsigRunRequest,
    parsed: ParsedBolsigRateTable,
    *,
    metadata: BolsigRunMetadata,
    metadata_file_sha256: str,
    atomic: LoadedAtomicSnapshot,
    lxcat_dataset: LXCatCrossSectionDataset,
    lxcat_file_sha256: str,
    mapped_processes: tuple[MappedGroundExcitation, ...],
) -> None:
    """Require a returned rate table to match its frozen external-run request exactly."""

    if parsed.failures:
        raise ValueError(f"rate table contains {len(parsed.failures)} failed rows")
    if metadata_file_sha256 != request.run_metadata_file_sha256:
        raise ValueError("run metadata file hash does not match BOLSIG+ request")
    if metadata.snapshot_id != request.rate_snapshot_id:
        raise ValueError("rate snapshot ID does not match BOLSIG+ request")
    if atomic.file_hash != request.atomic_snapshot_file_sha256:
        raise ValueError("atomic snapshot file hash does not match BOLSIG+ request")
    if atomic.snapshot.snapshot_id != request.atomic_snapshot_id:
        raise ValueError("atomic snapshot ID does not match BOLSIG+ request")
    if lxcat_file_sha256 != request.cross_section_file_sha256:
        raise ValueError("cross-section file hash does not match BOLSIG+ request")
    if lxcat_dataset.database_name != request.lxcat_database_name:
        raise ValueError("LXCat database name does not match BOLSIG+ request")
    if parsed.reduced_field_Td != request.reduced_field_Td:
        raise ValueError("reduced-field grid does not match BOLSIG+ request")
    if tuple(parsed.rate_coefficient_m3_s_by_process) != request.expected_interchange_header[1:]:
        raise ValueError("process column order does not match BOLSIG+ request")
    actual_processes = tuple(
        (
            process.process_id,
            process.atomic_level_id,
            process.process_group,
            process.threshold_eV,
            process.lxcat_target,
        )
        for process in mapped_processes
    )
    requested_processes = tuple(
        (
            process.process_id,
            process.atomic_level_id,
            process.process_group,
            process.threshold_eV,
            process.lxcat_target,
        )
        for process in request.processes
    )
    if actual_processes != requested_processes:
        raise ValueError("mapped processes do not match BOLSIG+ request")


def load_bolsig_run_request_config(path: str | Path) -> LoadedBolsigRunRequestConfig:
    """Load a strict run-request config while retaining exact file identity."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("BOLSIG+ run request config must be a YAML mapping")
    return LoadedBolsigRunRequestConfig(
        config=BolsigRunRequestConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def _strip_sha256(value: str, *, label: str) -> str:
    if not value.startswith("sha256:") or len(value) != 71:
        raise ValueError(f"{label} must use sha256:<64 lowercase hex> format")
    return value.removeprefix("sha256:")


def _assert_bound_hash(actual: str, expected: str, *, label: str) -> None:
    if _strip_sha256(actual, label=label) != expected:
        raise ValueError(f"{label} hash does not match request config")


def _logarithmic_grid(config: BolsigRunRequestConfig) -> tuple[float, ...]:
    decades = math.log10(config.reduced_field_max_Td / config.reduced_field_min_Td)
    intervals = round(decades * config.points_per_decade)
    log_minimum = math.log10(config.reduced_field_min_Td)
    grid = tuple(
        10.0 ** (log_minimum + index / config.points_per_decade)
        for index in range(intervals + 1)
    )
    return (config.reduced_field_min_Td, *grid[1:-1], config.reduced_field_max_Td)


def build_bolsig_run_request(
    *,
    config: BolsigRunRequestConfig,
    config_file_sha256: str,
    metadata: BolsigRunMetadata,
    metadata_file_sha256: str,
    atomic: LoadedAtomicSnapshot,
    lxcat_dataset: LXCatCrossSectionDataset,
    lxcat_file_sha256: str,
) -> BolsigRunRequest:
    """Build a portable request from exact inputs, without native syntax or calculated rates."""

    _assert_bound_hash(
        atomic.file_hash,
        config.atomic_snapshot_sha256,
        label="atomic snapshot file",
    )
    _assert_bound_hash(
        lxcat_file_sha256,
        config.cross_section_sha256,
        label="cross-section file",
    )
    _assert_bound_hash(
        metadata_file_sha256,
        config.run_metadata_sha256,
        label="run metadata file",
    )
    _strip_sha256(config_file_sha256, label="request config file")
    mappings = map_ground_excitation_to_atomic_levels(
        lxcat_dataset,
        atomic.snapshot,
        tolerance_eV=config.mapping_tolerance_eV,
    )
    processes = tuple(
        BolsigRequestedProcess(
            column_index=index,
            process_id=mapping.process_id,
            atomic_level_id=mapping.atomic_level_id,
            process_group=mapping.process_group,
            threshold_eV=mapping.threshold_eV,
            lxcat_target=mapping.lxcat_target,
        )
        for index, mapping in enumerate(mappings, start=1)
    )
    return BolsigRunRequest(
        request_id=config.request_id,
        review_status=config.review_status,
        config_file_sha256=config_file_sha256,
        atomic_snapshot_id=atomic.snapshot.snapshot_id,
        atomic_snapshot_file_sha256=atomic.file_hash,
        lxcat_database_name=lxcat_dataset.database_name,
        cross_section_file_sha256=lxcat_file_sha256,
        run_metadata_file_sha256=metadata_file_sha256,
        rate_snapshot_id=metadata.snapshot_id,
        source_database=metadata.source_database,
        contributor_database=metadata.contributor_database,
        retrieval_date=metadata.retrieval_date.isoformat(),
        redistribution_allowed=metadata.redistribution_allowed,
        boltzmann_solver=metadata.boltzmann_solver,
        boltzmann_solver_version=metadata.boltzmann_solver_version,
        eedf_model=metadata.eedf_model,
        gas_temperature_K=metadata.gas_temperature_K,
        gas_composition=metadata.gas_composition,
        mapping_tolerance_eV=config.mapping_tolerance_eV,
        sampling_rationale=config.sampling_rationale,
        reduced_field_Td=_logarithmic_grid(config),
        processes=processes,
        expected_interchange_header=(
            "reduced_field_Td",
            *(process.process_id for process in processes),
        ),
        required_external_deliverables=(
            "native_solver_input.txt",
            "native_solver_output.txt",
            "rates_interchange.csv",
        ),
        limitations=(
            "No native BOLSIG+ input syntax is generated or assumed by this request.",
            "No solver execution or rate coefficient is present in this bundle.",
            "The reduced-field grid and pure-Ar 300 K condition are simulation assumptions, "
            "not experimental priors or calibration.",
            "No reviewed 4s-to-4p stepwise-excitation source is included.",
        ),
    )


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _request_json(request: BolsigRunRequest) -> str:
    payload = request.model_dump(mode="json", exclude={"content_sha256"})
    payload["content_sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _csv_text(rows: list[list[str]]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows(rows)
    return stream.getvalue()


def _grid_csv(request: BolsigRunRequest) -> str:
    return _csv_text(
        [["reduced_field_Td"], *[[repr(value)] for value in request.reduced_field_Td]]
    )


def _process_map_csv(request: BolsigRunRequest) -> str:
    rows = [
        [
            "column_index",
            "process_id",
            "atomic_level_id",
            "process_group",
            "threshold_eV",
            "lxcat_target",
        ]
    ]
    rows.extend(
        [
            str(process.column_index),
            process.process_id,
            process.atomic_level_id,
            process.process_group,
            repr(process.threshold_eV),
            process.lxcat_target,
        ]
        for process in request.processes
    )
    return _csv_text(rows)


def _interchange_header_csv(request: BolsigRunRequest) -> str:
    return _csv_text([list(request.expected_interchange_header)])


def _instructions(request: BolsigRunRequest) -> str:
    return f"""# External BOLSIG+ handoff: {request.request_id}

Status: `prepared_not_executed`. This directory contains no rate coefficients and no claim that
BOLSIG+ was run.

1. Review `request.json`, `reduced_field_grid.csv`, and `process_map.csv` against the exact local
   cross-section file whose hash is `{request.cross_section_file_sha256}`.
2. Using documented BOLSIG+ {request.boltzmann_solver_version} procedures, create and retain
   `native_solver_input.txt`. Do not treat this bundle as native solver syntax.
3. Run the external solver for every requested reduced-field value and retain the unchanged native
   output as `native_solver_output.txt`.
4. Convert the requested rate coefficients to SI m3/s in `rates_interchange.csv`, using the exact
   column order in `interchange_header.csv`. Do not interpolate missing or failed rows.
5. Import with `arspec data import-bolsig-table`, passing the rate table, run metadata, exact local
   LXCat and atomic files, retained native solver input, and a new output snapshot path. Supply
   `--topology <reduced_cr_topology.yaml>` and `--request-bundle <this_directory>`. The
   importer checks the topology's atomic identity and rejects any returned field grid or process
   column order that differs from this frozen request. Do not silently interpolate missing rows.

Any failed conversion row must remain explicit. The imported snapshot is still pending source and
physics review and does not by itself pass M2/G2.
"""


def _bundle_files(request: BolsigRunRequest) -> dict[str, str]:
    return {
        "request.json": _request_json(request),
        "reduced_field_grid.csv": _grid_csv(request),
        "process_map.csv": _process_map_csv(request),
        "interchange_header.csv": _interchange_header_csv(request),
        "RUN_INSTRUCTIONS.md": _instructions(request),
    }


def write_bolsig_run_request_bundle(
    request: BolsigRunRequest, directory: str | Path
) -> Path:
    """Write a complete request bundle into a new directory only."""

    destination = Path(directory)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite existing BOLSIG+ request bundle: {destination}"
        )
    files = _bundle_files(request)
    destination.mkdir(parents=True)
    for name, text in files.items():
        (destination / name).write_text(text, encoding="utf-8", newline="\n")
    return destination


def load_bolsig_run_request(path: str | Path) -> BolsigRunRequest:
    """Load a request only when its embedded canonical hash is intact."""

    payload: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("BOLSIG+ run request must be a JSON mapping")
    expected = payload.get("content_sha256")
    if not isinstance(expected, str):
        raise ValueError("BOLSIG+ run request is missing content_sha256")
    unhashed = dict(payload)
    del unhashed["content_sha256"]
    actual = hashlib.sha256(_canonical_bytes(unhashed)).hexdigest()
    if actual != expected:
        raise ValueError("BOLSIG+ run request content hash does not match")
    return BolsigRunRequest.model_validate(payload)


def validate_bolsig_run_request_bundle(
    directory: str | Path,
) -> ValidatedBolsigRunRequestBundle:
    """Verify the request hash and every derived handoff file byte-for-byte."""

    bundle = Path(directory)
    request = load_bolsig_run_request(bundle / "request.json")
    expected_files = _bundle_files(request)
    actual_names = {path.name for path in bundle.iterdir() if path.is_file()}
    if actual_names != set(expected_files):
        raise ValueError("BOLSIG+ request bundle file set does not match the contract")
    for name, expected_text in expected_files.items():
        actual_text = (bundle / name).read_text(encoding="utf-8")
        if actual_text != expected_text:
            raise ValueError(f"BOLSIG+ request bundle file does not match request: {name}")
    return ValidatedBolsigRunRequestBundle(
        path=bundle,
        request=request,
        file_count=len(expected_files),
    )
