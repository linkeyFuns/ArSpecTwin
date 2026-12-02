"""Read line-level M1 predictions from an intact simulation-only preview artifact."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.preview import validate_m1_simulation_preview_artifact


@dataclass(frozen=True)
class M1PreviewLineRow:
    transition_id: str
    wavelength_nm: float
    integrated_radiance_W_m2_sr: float
    fraction_of_total_line_radiance: float


@dataclass(frozen=True)
class M1PreviewLineSummary:
    preview_id: str
    manifest_file_hash: str
    lines: tuple[M1PreviewLineRow, ...]


def summarize_m1_preview_lines(output_directory: str | Path) -> M1PreviewLineSummary:
    """Summarize saved intrinsic line radiances, not measured detector line counts."""

    directory = Path(output_directory).resolve()
    validated = validate_m1_simulation_preview_artifact(directory)
    manifest_path = directory / "spectrum-preview.manifest.json"
    arrays_path = directory / "spectrum-preview.npz"
    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest: Any = json.load(stream)
    if not isinstance(manifest, dict):
        raise ValueError("M1 preview manifest must be a JSON object")
    transition_ids = manifest["selected_transition_ids"]
    with np.load(arrays_path, allow_pickle=False) as arrays:
        wavelengths_nm = arrays["selected_line_wavelength_m"] * 1e9
        radiances = arrays["integrated_line_radiance_W_m2_sr"]
        total = float(np.sum(radiances))
        if not np.isfinite(total) or total <= 0.0:
            raise ValueError("M1 preview total intrinsic line radiance must be positive")
        lines = tuple(
            M1PreviewLineRow(
                transition_id=str(transition_id),
                wavelength_nm=float(wavelength_nm),
                integrated_radiance_W_m2_sr=float(radiance),
                fraction_of_total_line_radiance=float(radiance / total),
            )
            for transition_id, wavelength_nm, radiance in zip(
                transition_ids, wavelengths_nm, radiances, strict=True
            )
        )
    if (
        file_sha256(manifest_path) != validated.manifest_file_hash
        or file_sha256(arrays_path) != validated.arrays_file_hash
    ):
        raise ValueError("M1 preview changed during line-summary inspection")
    return M1PreviewLineSummary(
        preview_id=validated.preview_id,
        manifest_file_hash=validated.manifest_file_hash,
        lines=lines,
    )
