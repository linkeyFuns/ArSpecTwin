"""Truth-free observation packets from a completed native simulation dataset.

Selection is case/profile/noise-mode based and fixed before computing the spectra.
Status, NaNs, raw masks and invalid weights survive; no truth arrays are loaded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.infer import m1_observation_inputs as packets

NATIVE_KEYS = (
    "pixel_centers_m",
    "pixel_edges_m",
    "spectra_counts",
    "sigma_counts",
    "usable_mask",
    "exposure_s",
    "sample_indices",
)


def _safe_file(root: Path, relative: str) -> Path:
    candidate = root / relative
    if (
        Path(relative).is_absolute()
        or ".." in Path(relative).parts
        or any(p.is_symlink() for p in (candidate, *candidate.parents))
        or not candidate.resolve().is_relative_to(root)
    ):
        raise ValueError("native array path escapes frozen dataset")
    return candidate.resolve()


def export_native_observation(
    dataset_directory: str | Path,
    partitions_path: str | Path,
    directory: str | Path,
    *,
    packet_id: str,
    profile_id: str,
    case_id: str,
    expected_group: str,
    expected_split: Literal["train", "validation", "test"],
    additional_bindings: list[dict[str, Any]] | None = None,
) -> Path:
    """Export exactly one predeclared noisy row, including an upstream failed slot.

    This adapter is for native datasets exported by the existing CPU job workflow.
    A single noisy replicate is required; missing/ambiguous rows are explicit errors.
    Provenance hashes cover the source dataset, partitions and original inputs, but
    provenance metadata is not provided to the numerical fitter as a truth vector.
    """
    root = Path(dataset_directory).resolve()
    partition_file = Path(partitions_path).resolve()
    if native.inspect_instrument_dataset(root)["status"] != "completed":
        raise ValueError("completed native dataset required")
    manifest = json.loads((root / native.MANIFEST).read_bytes())
    if manifest["method"] != native.METHOD or manifest["source_binding"] != "verified_file_bound":
        raise ValueError("verified file-bound native dataset required")
    native._check_sources(manifest["source_bindings"])
    domains = [d for d in manifest["domains"] if d["profile_id"] == profile_id]
    matches = [
        r
        for r in manifest["sample_records"]
        if r["profile_id"] == profile_id
        and r["case_id"] == case_id
        and r["noise_mode"] == "shot_read"
    ]
    if len(domains) != 1 or len(matches) != 1:
        raise ValueError("exactly one native domain and one predeclared noisy row required")
    row, domain = matches[0], domains[0]
    partitions = json.loads(partition_file.read_bytes())
    split_rows = [r for r in partitions["rows"] if r["sample_index"] == row["sample_index"]]
    if len(split_rows) != 1:
        raise ValueError("exactly one frozen partition row required")
    split = split_rows[0]
    if (
        any(split[k] != row[k] for k in ("profile_id", "case_id", "source_physical_group"))
        or row["source_physical_group"] != expected_group
        or split["split"] != expected_split
    ):
        raise ValueError("native observation does not match predeclared physical group/split")
    array_path = _safe_file(root, domain["array_file"])
    if file_sha256(array_path) != manifest["output_hashes"].get(domain["array_file"]):
        raise ValueError("native array hash mismatch")
    bindings = [
        dict(path=str(p.resolve()), sha256=file_sha256(p), role=role)
        for p, role in (
            (array_path, "native_observation_source"),
            (root / native.MANIFEST, "source_manifest"),
            (root / native.STATE, "source_state"),
            (partition_file, "frozen_partitions"),
            (Path(__file__), "native_dataset_adapter"),
        )
    ]
    bindings.extend(
        dict(path=b["path"], sha256=b["sha256"], role=f"native_provenance_{i}")
        for i, b in enumerate(manifest["source_bindings"])
    )
    bindings.extend(additional_bindings or [])
    packets.check_sources(bindings)
    with np.load(array_path, allow_pickle=False) as archive:
        values = {k: archive[k] for k in NATIVE_KEYS}
        indices = values["sample_indices"]
        position = row["domain_row_index"]
        if (
            indices.ndim != 1
            or not 0 <= position < len(indices)
            or indices[position] != row["sample_index"]
            or np.count_nonzero(indices == row["sample_index"]) != 1
        ):
            raise ValueError("native row/sample index alignment mismatch")
        arrays = dict(
            pixel_centers_m=values["pixel_centers_m"].copy(),
            pixel_edges_m=values["pixel_edges_m"].copy(),
            observed_counts=values["spectra_counts"][[position]].copy(),
            sigma_counts=values["sigma_counts"][[position]].copy(),
            usable_mask=values["usable_mask"][[position]].copy(),
            exposure_s=values["exposure_s"][[position]].copy(),
        )
    ready = (
        row["job_status"] == "completed"
        and row["case_status"] in {"ready", "saturation_limited"}
        and row["status"] in {"sampled", "saturation_limited"}
    )
    source_status = "/".join(row[k] for k in ("job_status", "case_status", "status"))
    medium = domain["instrument"]["wavelength_medium"]
    if medium not in {"air", "vacuum"}:
        raise ValueError("explicit wavelength medium required")
    packets.check_sources(bindings)  # Detect input drift during export.
    return packets.write_observation_packet(
        directory,
        packet_id=packet_id,
        source_kind="simulation_development",
        wavelength_medium=medium,
        arrays=arrays,
        records=[
            dict(
                observation_id=f"{profile_id}-{case_id}",
                status="ready" if ready else "blocked",
                source_status=source_status,
                error_message=None if ready else (row.get("error_message") or source_status),
                source_global_index=row["sample_index"],
                source_profile_id=profile_id,
                source_split=expected_split,
            )
        ],
        source_bindings=bindings,
    )
