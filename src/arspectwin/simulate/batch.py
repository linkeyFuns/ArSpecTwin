"""Reproducible batch execution with explicit QC and preserved failed samples."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.io import file_sha256
from arspectwin.simulate.design import ParameterDesign

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
DatasetTier = Literal["tiny", "debug", "benchmark", "full", "audit"]
DetectorMaskSource = Literal["stored_per_pixel", "legacy_unavailable"]
BatchForward = Callable[[dict[str, float], np.random.Generator], "BatchForwardOutput"]


def _batch_mask_contract() -> dict[str, object]:
    return {
        "storage": "per_sample_per_pixel",
        "unavailable_encoding": "all_false_row_with_separate_availability_flag",
        "array_members": {
            "saturated": "saturated_masks",
            "bad_pixel": "bad_pixel_masks",
            "cosmic_ray": "cosmic_ray_masks",
        },
        "availability_members": {
            "saturated": "saturated_mask_available",
            "bad_pixel": "bad_pixel_mask_available",
            "cosmic_ray": "cosmic_ray_mask_available",
        },
    }


class BatchSampleStatus(StrEnum):
    SUCCESS = "success"
    QC_FAILED = "qc_failed"
    MODEL_FAILED = "model_failed"


@dataclass(frozen=True)
class BatchQCPolicy:
    """Numerical and detector-quality thresholds for one batch."""

    max_saturated_fraction: float = 0.0
    max_bad_pixel_fraction: float = 1.0
    max_cosmic_ray_fraction: float = 1.0
    reject_nonfinite: bool = True
    reject_negative: bool = True

    def __post_init__(self) -> None:
        fractions = (
            self.max_saturated_fraction,
            self.max_bad_pixel_fraction,
            self.max_cosmic_ray_fraction,
        )
        if any(not np.isfinite(value) or value < 0.0 or value > 1.0 for value in fractions):
            raise ValueError("QC mask-fraction thresholds must lie between zero and one")


@dataclass(frozen=True)
class BatchForwardOutput:
    """One forward output plus optional detector masks used by QC."""

    values: FloatArray
    saturated_mask: BoolArray | None = None
    bad_pixel_mask: BoolArray | None = None
    cosmic_ray_mask: BoolArray | None = None

    def __post_init__(self) -> None:
        values = np.asarray(self.values, dtype=np.float64)
        if values.ndim != 1 or values.size == 0:
            raise ValueError("batch forward output must be a non-empty one-dimensional array")
        object.__setattr__(self, "values", values)
        for name in ("saturated_mask", "bad_pixel_mask", "cosmic_ray_mask"):
            raw = getattr(self, name)
            if raw is None:
                continue
            mask = np.asarray(raw, dtype=np.bool_)
            if mask.shape != values.shape:
                raise ValueError(f"{name} must match the forward-output shape")
            object.__setattr__(self, name, mask)


@dataclass(frozen=True)
class BatchSampleRecord:
    sample_index: int
    sample_id: str
    parameters: dict[str, float]
    sample_seed: int
    status: BatchSampleStatus
    qc_flags: tuple[str, ...] = ()
    saturated_mask_available: bool = False
    bad_pixel_mask_available: bool = False
    cosmic_ray_mask_available: bool = False
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class BatchDataset:
    dataset_id: str
    tier: DatasetTier
    purpose: str
    validation_status: str
    forward_model_id: str
    input_identity: dict[str, str]
    design_method: str
    design_seed: int
    random_seed: int
    parameter_names: tuple[str, ...]
    parameter_values: FloatArray
    outputs: FloatArray
    saturated_masks: BoolArray
    bad_pixel_masks: BoolArray
    cosmic_ray_masks: BoolArray
    saturated_mask_available: BoolArray
    bad_pixel_mask_available: BoolArray
    cosmic_ray_mask_available: BoolArray
    records: tuple[BatchSampleRecord, ...]
    content_sha256: str


@dataclass(frozen=True)
class WrittenBatchDataset:
    arrays_path: Path
    manifest_path: Path
    data_card_path: Path


@dataclass(frozen=True)
class ValidatedBatchArtifacts:
    schema_version: str
    dataset_id: str
    sample_count: int
    status_counts: dict[str, int]
    content_sha256: str
    per_pixel_masks_stored: bool


@dataclass(frozen=True)
class BatchArtifactArrays:
    """Validated batch arrays with optional legacy-compatible detector masks."""

    schema_version: str
    parameter_values: FloatArray
    outputs: FloatArray
    saturated_masks: BoolArray | None
    bad_pixel_masks: BoolArray | None
    cosmic_ray_masks: BoolArray | None
    saturated_mask_available: BoolArray | None
    bad_pixel_mask_available: BoolArray | None
    cosmic_ray_mask_available: BoolArray | None


@dataclass(frozen=True)
class BatchSampleDetectorMasks:
    """Detector masks for one sample, with explicit legacy availability semantics."""

    source: DetectorMaskSource
    saturated_mask: BoolArray | None
    bad_pixel_mask: BoolArray | None
    cosmic_ray_mask: BoolArray | None


def _mask_fraction(mask: BoolArray | None) -> float:
    return 0.0 if mask is None else float(np.mean(mask))


def _evaluate_qc(output: BatchForwardOutput, policy: BatchQCPolicy) -> tuple[tuple[str, ...], bool]:
    flags: list[str] = []
    fatal = False
    if not np.all(np.isfinite(output.values)):
        flags.append("nonfinite_output")
        fatal = fatal or policy.reject_nonfinite
    if np.any(output.values < 0.0):
        flags.append("negative_output")
        fatal = fatal or policy.reject_negative
    masks = (
        (
            "saturated_pixels_present",
            "saturated_fraction_exceeded",
            output.saturated_mask,
            policy.max_saturated_fraction,
        ),
        (
            "bad_pixels_present",
            "bad_pixel_fraction_exceeded",
            output.bad_pixel_mask,
            policy.max_bad_pixel_fraction,
        ),
        (
            "cosmic_rays_present",
            "cosmic_ray_fraction_exceeded",
            output.cosmic_ray_mask,
            policy.max_cosmic_ray_fraction,
        ),
    )
    for presence_flag, threshold_flag, mask, threshold in masks:
        fraction = _mask_fraction(mask)
        if fraction > 0.0:
            flags.append(presence_flag)
        if fraction > threshold:
            flags.append(threshold_flag)
            fatal = True
    return tuple(flags), fatal


def _validate_batch_identity(
    dataset_id: str,
    tier: DatasetTier,
    purpose: str,
    validation_status: str,
    forward_model_id: str,
    input_identity: dict[str, str],
) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", dataset_id):
        raise ValueError("dataset_id must be a filesystem-safe stable identifier")
    if tier not in {"tiny", "debug", "benchmark", "full", "audit"}:
        raise ValueError(f"unsupported dataset tier: {tier}")
    if not purpose or not validation_status or not forward_model_id:
        message = "batch purpose, validation status, and forward model identity are required"
        raise ValueError(message)
    if not input_identity or any(not key or not value for key, value in input_identity.items()):
        raise ValueError("batch input identities must be non-empty")


def _content_sha256(
    *,
    metadata: dict[str, object],
    parameter_values: FloatArray,
    outputs: FloatArray,
    additional_arrays: tuple[NDArray[Any], ...] = (),
) -> str:
    digest = hashlib.sha256()
    digest.update(json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    for array in (parameter_values, outputs, *additional_arrays):
        contiguous = np.ascontiguousarray(array)
        digest.update(contiguous.dtype.str.encode("ascii"))
        digest.update(json.dumps(contiguous.shape).encode("ascii"))
        digest.update(contiguous.tobytes())
    return digest.hexdigest()


def run_batch_simulation(
    design: ParameterDesign,
    forward: BatchForward,
    *,
    dataset_id: str,
    tier: DatasetTier,
    purpose: str,
    validation_status: str = "unreviewed_synthetic",
    forward_model_id: str,
    input_identity: dict[str, str],
    random_seed: int,
    qc_policy: BatchQCPolicy | None = None,
) -> BatchDataset:
    """Execute every design row and preserve successful, QC-failed, and model-failed samples."""

    _validate_batch_identity(
        dataset_id, tier, purpose, validation_status, forward_model_id, input_identity
    )
    policy = BatchQCPolicy() if qc_policy is None else qc_policy
    parameter_names = tuple(parameter.name for parameter in design.parameters)
    child_sequences = np.random.SeedSequence(random_seed).spawn(design.values.shape[0])
    sample_seeds = tuple(
        int(sequence.generate_state(1, dtype=np.uint64)[0]) for sequence in child_sequences
    )
    records: list[BatchSampleRecord] = []
    output_rows: list[FloatArray | None] = []
    saturated_rows: list[BoolArray | None] = []
    bad_pixel_rows: list[BoolArray | None] = []
    cosmic_ray_rows: list[BoolArray | None] = []
    output_size: int | None = None

    for sample_index, (values, sample_seed) in enumerate(
        zip(design.values, sample_seeds, strict=True)
    ):
        parameters = {
            name: float(value) for name, value in zip(parameter_names, values, strict=True)
        }
        sample_id = f"sample-{sample_index:06d}"
        try:
            output = forward(parameters, np.random.default_rng(sample_seed))
            if not isinstance(output, BatchForwardOutput):
                raise TypeError("batch forward function must return BatchForwardOutput")
            if output_size is None:
                output_size = output.values.size
            elif output.values.size != output_size:
                raise ValueError("batch forward outputs must have one consistent shape")
            flags, qc_failed = _evaluate_qc(output, policy)
            output_rows.append(output.values.copy())
            saturated_rows.append(
                None if output.saturated_mask is None else output.saturated_mask.copy()
            )
            bad_pixel_rows.append(
                None if output.bad_pixel_mask is None else output.bad_pixel_mask.copy()
            )
            cosmic_ray_rows.append(
                None if output.cosmic_ray_mask is None else output.cosmic_ray_mask.copy()
            )
            records.append(
                BatchSampleRecord(
                    sample_index=sample_index,
                    sample_id=sample_id,
                    parameters=parameters,
                    sample_seed=sample_seed,
                    status=(
                        BatchSampleStatus.QC_FAILED
                        if qc_failed
                        else BatchSampleStatus.SUCCESS
                    ),
                    qc_flags=flags,
                    saturated_mask_available=output.saturated_mask is not None,
                    bad_pixel_mask_available=output.bad_pixel_mask is not None,
                    cosmic_ray_mask_available=output.cosmic_ray_mask is not None,
                )
            )
        except Exception as error:  # noqa: BLE001 - preserving model failures is the batch contract.
            output_rows.append(None)
            saturated_rows.append(None)
            bad_pixel_rows.append(None)
            cosmic_ray_rows.append(None)
            records.append(
                BatchSampleRecord(
                    sample_index=sample_index,
                    sample_id=sample_id,
                    parameters=parameters,
                    sample_seed=sample_seed,
                    status=BatchSampleStatus.MODEL_FAILED,
                    error_type=type(error).__name__,
                    error_message=str(error),
                )
            )

    width = 0 if output_size is None else output_size
    outputs = np.full((len(records), width), np.nan, dtype=np.float64)
    saturated_masks = np.zeros((len(records), width), dtype=np.bool_)
    bad_pixel_masks = np.zeros((len(records), width), dtype=np.bool_)
    cosmic_ray_masks = np.zeros((len(records), width), dtype=np.bool_)
    saturated_available = np.zeros(len(records), dtype=np.bool_)
    bad_pixel_available = np.zeros(len(records), dtype=np.bool_)
    cosmic_ray_available = np.zeros(len(records), dtype=np.bool_)
    for record, row_output in zip(records, output_rows, strict=True):
        if row_output is not None and row_output.size == width:
            outputs[record.sample_index] = row_output
    for index, row in enumerate(saturated_rows):
        if row is not None and row.size == width:
            saturated_masks[index] = row
            saturated_available[index] = True
    for index, row in enumerate(bad_pixel_rows):
        if row is not None and row.size == width:
            bad_pixel_masks[index] = row
            bad_pixel_available[index] = True
    for index, row in enumerate(cosmic_ray_rows):
        if row is not None and row.size == width:
            cosmic_ray_masks[index] = row
            cosmic_ray_available[index] = True
    record_payload = [
        {
            "sample_index": record.sample_index,
            "sample_id": record.sample_id,
            "parameters": record.parameters,
            "sample_seed": record.sample_seed,
            "status": record.status.value,
            "qc_flags": record.qc_flags,
            "mask_availability": {
                "saturated": record.saturated_mask_available,
                "bad_pixel": record.bad_pixel_mask_available,
                "cosmic_ray": record.cosmic_ray_mask_available,
            },
            "error_type": record.error_type,
            "error_message": record.error_message,
        }
        for record in records
    ]
    identity: dict[str, object] = {
        "dataset_id": dataset_id,
        "tier": tier,
        "purpose": purpose,
        "validation_status": validation_status,
        "forward_model_id": forward_model_id,
        "input_identity": input_identity,
        "design_method": design.method,
        "design_seed": design.seed,
        "random_seed": random_seed,
        "parameter_names": parameter_names,
        "samples": record_payload,
    }
    return BatchDataset(
        dataset_id=dataset_id,
        tier=tier,
        purpose=purpose,
        validation_status=validation_status,
        forward_model_id=forward_model_id,
        input_identity=dict(input_identity),
        design_method=design.method,
        design_seed=design.seed,
        random_seed=random_seed,
        parameter_names=parameter_names,
        parameter_values=np.asarray(design.values, dtype=np.float64).copy(),
        outputs=outputs,
        saturated_masks=saturated_masks,
        bad_pixel_masks=bad_pixel_masks,
        cosmic_ray_masks=cosmic_ray_masks,
        saturated_mask_available=saturated_available,
        bad_pixel_mask_available=bad_pixel_available,
        cosmic_ray_mask_available=cosmic_ray_available,
        records=tuple(records),
        content_sha256=_content_sha256(
            metadata=identity,
            parameter_values=np.asarray(design.values, dtype=np.float64),
            outputs=outputs,
            additional_arrays=(
                saturated_masks,
                bad_pixel_masks,
                cosmic_ray_masks,
                saturated_available,
                bad_pixel_available,
                cosmic_ray_available,
            ),
        ),
    )


def _manifest(dataset: BatchDataset, arrays_file_sha256: str) -> dict[str, object]:
    return {
        "schema_version": "1.1.0",
        "dataset_id": dataset.dataset_id,
        "tier": dataset.tier,
        "purpose": dataset.purpose,
        "validation_status": dataset.validation_status,
        "forward_model_id": dataset.forward_model_id,
        "input_identity": dataset.input_identity,
        "design_method": dataset.design_method,
        "design_seed": dataset.design_seed,
        "random_seed": dataset.random_seed,
        "parameter_names": dataset.parameter_names,
        "sample_count": len(dataset.records),
        "output_width": dataset.outputs.shape[1],
        "content_sha256": dataset.content_sha256,
        "arrays_file_sha256": arrays_file_sha256,
        "mask_contract": _batch_mask_contract(),
        "samples": [
            {
                "sample_index": record.sample_index,
                "sample_id": record.sample_id,
                "parameters": record.parameters,
                "sample_seed": record.sample_seed,
                "status": record.status.value,
                "qc_flags": record.qc_flags,
                "mask_availability": {
                    "saturated": record.saturated_mask_available,
                    "bad_pixel": record.bad_pixel_mask_available,
                    "cosmic_ray": record.cosmic_ray_mask_available,
                },
                "error_type": record.error_type,
                "error_message": record.error_message,
            }
            for record in dataset.records
        ],
    }


def _data_card(dataset: BatchDataset, arrays_file_sha256: str) -> str:
    statuses = Counter(record.status.value for record in dataset.records)
    flags = Counter(flag for record in dataset.records for flag in record.qc_flags)
    parameter_lines = "\n".join(
        f"- `{name}`: {float(np.min(dataset.parameter_values[:, index])):.8g} to "
        f"{float(np.max(dataset.parameter_values[:, index])):.8g}"
        for index, name in enumerate(dataset.parameter_names)
    )
    identity_lines = "\n".join(
        f"- `{key}`: `{value}`" for key, value in sorted(dataset.input_identity.items())
    )
    status_lines = "\n".join(f"- `{key}`: {value}" for key, value in sorted(statuses.items()))
    flag_lines = (
        "\n".join(f"- `{key}`: {value}" for key, value in sorted(flags.items()))
        if flags
        else "- none"
    )
    return f"""# DATA_CARD: {dataset.dataset_id}

## Scope

- Tier: `{dataset.tier}`
- Purpose: {dataset.purpose}
- Validation status: `{dataset.validation_status}`
- Forward model: `{dataset.forward_model_id}`
- Samples: {len(dataset.records)}
- Design: `{dataset.design_method}`, seed `{dataset.design_seed}`
- Stochastic seed: `{dataset.random_seed}`

This card reports a generated simulation artifact. It is not an experimental validation claim.

## Input identity

{identity_lines}

## Parameter coverage

{parameter_lines}

## Sample status

{status_lines}

## QC flags

{flag_lines}

All model failures and QC-failed rows remain in the manifest. Model-failed outputs are represented
by NaN rows; QC-failed outputs remain intact. Neither status may be silently removed downstream.
Per-pixel saturation, bad-pixel, and cosmic-ray masks are stored beside the outputs. Separate
per-sample availability flags distinguish an unavailable mask from an available all-false mask.

## Integrity

- Canonical content SHA-256: `{dataset.content_sha256}`
- NPZ file SHA-256: `{arrays_file_sha256}`
"""


def write_batch_dataset(dataset: BatchDataset, output_directory: str | Path) -> WrittenBatchDataset:
    """Write arrays, a complete sample manifest, and a data card without overwriting artifacts."""

    directory = Path(output_directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    arrays_path = directory / f"{dataset.dataset_id}.npz"
    manifest_path = directory / f"{dataset.dataset_id}.manifest.json"
    data_card_path = directory / f"{dataset.dataset_id}.DATA_CARD.md"
    existing = [path for path in (arrays_path, manifest_path, data_card_path) if path.exists()]
    if existing:
        raise FileExistsError(f"refusing to overwrite existing batch artifacts: {existing}")

    np.savez_compressed(
        arrays_path,
        parameter_values=dataset.parameter_values,
        outputs=dataset.outputs,
        saturated_masks=dataset.saturated_masks,
        bad_pixel_masks=dataset.bad_pixel_masks,
        cosmic_ray_masks=dataset.cosmic_ray_masks,
        saturated_mask_available=dataset.saturated_mask_available,
        bad_pixel_mask_available=dataset.bad_pixel_mask_available,
        cosmic_ray_mask_available=dataset.cosmic_ray_mask_available,
    )
    arrays_hash = file_sha256(arrays_path).removeprefix("sha256:")
    manifest_path.write_text(
        json.dumps(_manifest(dataset, arrays_hash), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    data_card_path.write_text(_data_card(dataset, arrays_hash), encoding="utf-8")
    return WrittenBatchDataset(
        arrays_path=arrays_path,
        manifest_path=manifest_path,
        data_card_path=data_card_path,
    )


def validate_batch_artifacts(
    manifest_path: str | Path,
    arrays_path: str | Path,
) -> ValidatedBatchArtifacts:
    """Independently verify a written manifest, array file, row alignment, and content hash."""

    manifest_file = Path(manifest_path).resolve()
    arrays_file = Path(arrays_path).resolve()
    raw: Any = json.loads(manifest_file.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("batch manifest must be a JSON object")
    manifest: dict[str, Any] = raw
    schema_version = str(manifest.get("schema_version"))
    if schema_version not in {"1.0.0", "1.1.0"}:
        raise ValueError(f"unsupported batch artifact schema version: {schema_version}")
    required = {
        "dataset_id",
        "tier",
        "purpose",
        "validation_status",
        "forward_model_id",
        "input_identity",
        "design_method",
        "design_seed",
        "random_seed",
        "parameter_names",
        "sample_count",
        "output_width",
        "content_sha256",
        "arrays_file_sha256",
        "samples",
    }
    schema_fields = {"schema_version"}
    if schema_version == "1.1.0":
        schema_fields.add("mask_contract")
    if set(manifest) != required | schema_fields:
        missing = sorted(required - set(manifest))
        extra = sorted(set(manifest) - required - schema_fields)
        message = f"batch manifest fields do not match schema; missing={missing}, extra={extra}"
        raise ValueError(message)
    actual_file_hash = file_sha256(arrays_file).removeprefix("sha256:")
    if actual_file_hash != manifest["arrays_file_sha256"]:
        raise ValueError("batch arrays file hash does not match manifest")
    with np.load(arrays_file, allow_pickle=False) as archive:
        expected_members = {"parameter_values", "outputs"}
        if schema_version == "1.1.0":
            expected_members |= {
                "saturated_masks",
                "bad_pixel_masks",
                "cosmic_ray_masks",
                "saturated_mask_available",
                "bad_pixel_mask_available",
                "cosmic_ray_mask_available",
            }
        if set(archive.files) != expected_members:
            raise ValueError("batch array archive contains unexpected members")
        parameter_values = np.asarray(archive["parameter_values"], dtype=np.float64)
        outputs = np.asarray(archive["outputs"], dtype=np.float64)
        if schema_version == "1.1.0":
            bool_members = (
                "saturated_masks",
                "bad_pixel_masks",
                "cosmic_ray_masks",
                "saturated_mask_available",
                "bad_pixel_mask_available",
                "cosmic_ray_mask_available",
            )
            if any(archive[name].dtype != np.dtype(np.bool_) for name in bool_members):
                raise ValueError("batch mask and availability arrays must have boolean dtype")
            saturated_masks = np.asarray(archive["saturated_masks"], dtype=np.bool_)
            bad_pixel_masks = np.asarray(archive["bad_pixel_masks"], dtype=np.bool_)
            cosmic_ray_masks = np.asarray(archive["cosmic_ray_masks"], dtype=np.bool_)
            saturated_available = np.asarray(
                archive["saturated_mask_available"], dtype=np.bool_
            )
            bad_pixel_available = np.asarray(
                archive["bad_pixel_mask_available"], dtype=np.bool_
            )
            cosmic_ray_available = np.asarray(
                archive["cosmic_ray_mask_available"], dtype=np.bool_
            )

    sample_count = int(manifest["sample_count"])
    output_width = int(manifest["output_width"])
    parameter_names = tuple(str(name) for name in manifest["parameter_names"])
    samples = manifest["samples"]
    if not isinstance(samples, list) or len(samples) != sample_count:
        raise ValueError("batch manifest sample count does not match sample records")
    if parameter_values.shape != (sample_count, len(parameter_names)):
        raise ValueError("batch parameter array shape does not match manifest")
    if outputs.shape != (sample_count, output_width):
        raise ValueError("batch output array shape does not match manifest")
    if schema_version == "1.1.0":
        mask_contract = manifest.get("mask_contract")
        if mask_contract != _batch_mask_contract():
            raise ValueError("batch mask contract is missing or unsupported")
        masks = (saturated_masks, bad_pixel_masks, cosmic_ray_masks)
        availability = (
            saturated_available,
            bad_pixel_available,
            cosmic_ray_available,
        )
        if any(mask.shape != outputs.shape for mask in masks):
            raise ValueError("per-pixel mask arrays must match the output array shape")
        if any(available.shape != (sample_count,) for available in availability):
            raise ValueError("mask availability arrays must match the sample count")
        for mask, available in zip(masks, availability, strict=True):
            if np.any(mask[~available]):
                raise ValueError("unavailable mask rows must use the all-false encoding")

    valid_statuses = {status.value for status in BatchSampleStatus}
    status_counts: Counter[str] = Counter()
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict) or sample.get("sample_index") != index:
            raise ValueError("batch sample indices must be complete and ordered")
        if sample.get("sample_id") != f"sample-{index:06d}":
            raise ValueError("batch sample ID does not match its index")
        status = sample.get("status")
        if status not in valid_statuses:
            raise ValueError(f"unknown batch sample status: {status}")
        status_counts[str(status)] += 1
        parameters = sample.get("parameters")
        if not isinstance(parameters, dict) or set(parameters) != set(parameter_names):
            raise ValueError("batch sample parameters do not match parameter names")
        expected_row = np.asarray([float(parameters[name]) for name in parameter_names])
        if not np.array_equal(expected_row, parameter_values[index]):
            raise ValueError("batch sample parameters do not match parameter array row")
        if status == BatchSampleStatus.MODEL_FAILED.value and not np.isnan(outputs[index]).all():
            raise ValueError("model-failed sample output must be an all-NaN row")
        if schema_version == "1.1.0":
            declared = sample.get("mask_availability")
            if not isinstance(declared, dict) or set(declared) != {
                "saturated",
                "bad_pixel",
                "cosmic_ray",
            }:
                raise ValueError("sample mask availability is missing or invalid")
            actual_availability = {
                "saturated": bool(saturated_available[index]),
                "bad_pixel": bool(bad_pixel_available[index]),
                "cosmic_ray": bool(cosmic_ray_available[index]),
            }
            if declared != actual_availability:
                raise ValueError("sample mask availability disagrees with array flags")
            if status == BatchSampleStatus.MODEL_FAILED.value and any(
                actual_availability.values()
            ):
                raise ValueError("model-failed samples must mark detector masks unavailable")

    identity: dict[str, object] = {
        "dataset_id": manifest["dataset_id"],
        "tier": manifest["tier"],
        "purpose": manifest["purpose"],
        "validation_status": manifest["validation_status"],
        "forward_model_id": manifest["forward_model_id"],
        "input_identity": manifest["input_identity"],
        "design_method": manifest["design_method"],
        "design_seed": manifest["design_seed"],
        "random_seed": manifest["random_seed"],
        "parameter_names": parameter_names,
        "samples": samples,
    }
    additional_arrays: tuple[NDArray[Any], ...] = ()
    if schema_version == "1.1.0":
        additional_arrays = (
            saturated_masks,
            bad_pixel_masks,
            cosmic_ray_masks,
            saturated_available,
            bad_pixel_available,
            cosmic_ray_available,
        )
    content_hash = _content_sha256(
        metadata=identity,
        parameter_values=parameter_values,
        outputs=outputs,
        additional_arrays=additional_arrays,
    )
    if content_hash != manifest["content_sha256"]:
        raise ValueError("batch canonical content hash does not match manifest")
    return ValidatedBatchArtifacts(
        schema_version=schema_version,
        dataset_id=str(manifest["dataset_id"]),
        sample_count=sample_count,
        status_counts=dict(sorted(status_counts.items())),
        content_sha256=content_hash,
        per_pixel_masks_stored=schema_version == "1.1.0",
    )


def load_batch_artifact_arrays(
    manifest_path: str | Path,
    arrays_path: str | Path,
) -> BatchArtifactArrays:
    """Validate and load batch arrays, returning ``None`` masks only for legacy artifacts."""

    validated = validate_batch_artifacts(manifest_path, arrays_path)
    with np.load(Path(arrays_path).resolve(), allow_pickle=False) as archive:
        parameter_values = np.asarray(
            archive["parameter_values"], dtype=np.float64
        ).copy()
        outputs = np.asarray(archive["outputs"], dtype=np.float64).copy()
        if not validated.per_pixel_masks_stored:
            return BatchArtifactArrays(
                schema_version=validated.schema_version,
                parameter_values=parameter_values,
                outputs=outputs,
                saturated_masks=None,
                bad_pixel_masks=None,
                cosmic_ray_masks=None,
                saturated_mask_available=None,
                bad_pixel_mask_available=None,
                cosmic_ray_mask_available=None,
            )
        return BatchArtifactArrays(
            schema_version=validated.schema_version,
            parameter_values=parameter_values,
            outputs=outputs,
            saturated_masks=np.asarray(archive["saturated_masks"], dtype=np.bool_).copy(),
            bad_pixel_masks=np.asarray(archive["bad_pixel_masks"], dtype=np.bool_).copy(),
            cosmic_ray_masks=np.asarray(archive["cosmic_ray_masks"], dtype=np.bool_).copy(),
            saturated_mask_available=np.asarray(
                archive["saturated_mask_available"], dtype=np.bool_
            ).copy(),
            bad_pixel_mask_available=np.asarray(
                archive["bad_pixel_mask_available"], dtype=np.bool_
            ).copy(),
            cosmic_ray_mask_available=np.asarray(
                archive["cosmic_ray_mask_available"], dtype=np.bool_
            ).copy(),
        )


def batch_sample_detector_masks(
    arrays: BatchArtifactArrays,
    sample_index: int,
) -> BatchSampleDetectorMasks:
    """Return complete stored masks, rejecting partial new-format mask availability."""

    sample_count = arrays.outputs.shape[0]
    if sample_index < 0 or sample_index >= sample_count:
        raise IndexError("batch sample index is outside the stored arrays")
    if arrays.schema_version == "1.0.0":
        return BatchSampleDetectorMasks(
            source="legacy_unavailable",
            saturated_mask=None,
            bad_pixel_mask=None,
            cosmic_ray_mask=None,
        )
    mask_arrays = (
        arrays.saturated_masks,
        arrays.bad_pixel_masks,
        arrays.cosmic_ray_masks,
    )
    availability_arrays = (
        arrays.saturated_mask_available,
        arrays.bad_pixel_mask_available,
        arrays.cosmic_ray_mask_available,
    )
    if any(value is None for value in (*mask_arrays, *availability_arrays)):
        raise ValueError("new-format batch artifact is missing detector mask arrays")
    saturated, bad_pixel, cosmic_ray = mask_arrays
    saturated_available, bad_pixel_available, cosmic_ray_available = availability_arrays
    assert saturated is not None and bad_pixel is not None and cosmic_ray is not None
    assert saturated_available is not None
    assert bad_pixel_available is not None
    assert cosmic_ray_available is not None
    if not (
        saturated_available[sample_index]
        and bad_pixel_available[sample_index]
        and cosmic_ray_available[sample_index]
    ):
        raise ValueError("stored detector masks are unavailable for this batch sample")
    return BatchSampleDetectorMasks(
        source="stored_per_pixel",
        saturated_mask=saturated[sample_index],
        bad_pixel_mask=bad_pixel[sample_index],
        cosmic_ray_mask=cosmic_ray[sample_index],
    )
