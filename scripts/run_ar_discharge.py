"""Run and verify a mixed Ar I / Ar II discharge preset from the project checkout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.atomic_io import replace_with_retry
from backend.broadband_ar_i import (
    BroadbandArIRunRequest,
    BroadbandArISimulatorService,
    default_discharge_presets,
)
from backend.m1_simulator import InstrumentParametersOverride, SimulatorUnavailableError

_MIXED_PRESETS = {
    preset.preset_id: preset.assumptions
    for preset in default_discharge_presets(ar_ii_available=True)
    if preset.requires_ar_ii
}


def run_discharge(
    preset_id: str, output_directory: Path, *, exposure_s: float | None = None,
) -> dict[str, object]:
    """Write one validated mixed optical emission run using the workbench's exact inputs."""
    if preset_id not in _MIXED_PRESETS:
        raise ValueError(f"unknown mixed discharge preset: {preset_id}")
    directory = output_directory.resolve()
    service = BroadbandArISimulatorService(runs_root=directory)
    status = service.status()
    if not status.available or not status.ar_ii_available:
        raise SimulatorUnavailableError(status.message)

    request = BroadbandArIRunRequest(
        **_MIXED_PRESETS[preset_id].model_dump(),
        instrument_overrides=(
            None if exposure_s is None else InstrumentParametersOverride(exposure_s=exposure_s)
        ),
    )
    directory.mkdir(parents=True, exist_ok=False)
    run = service.run(request)
    validated = service.validate(run.run_id)
    if not run.ar_i_line_count or not run.ar_ii_line_count:
        raise ValueError("the mixed discharge run needs both Ar I and Ar II lines")

    summary: dict[str, object] = {
        "preset_id": preset_id,
        "run_id": run.run_id,
        "artifact_validation": validated.status,
        "simulation_assumption_only": run.simulation_assumption_only,
        "experimental_validation": run.experimental_validation,
        "wavelength_range_nm": [run.wavelength_min_nm, run.wavelength_max_nm],
        "line_counts": {"Ar I": run.ar_i_line_count, "Ar II": run.ar_ii_line_count},
        "thin_line_radiance_W_m2_sr": {
            "Ar I": run.ar_i_integrated_radiance_W_m2_sr,
            "Ar II": run.ar_ii_integrated_radiance_W_m2_sr,
        },
        "continuum_radiance_W_m2_sr": run.continuum_integrated_radiance_W_m2_sr,
        "emergent_radiance_W_m2_sr": run.emergent_total_radiance_W_m2_sr,
        "source_grid_points": run.source_grid_points,
        "detector_pixels": run.pixel_count,
        "saturated_pixel_count": run.saturated_pixel_count,
        "peak_expected_linear_counts": run.peak_expected_linear_counts,
        "full_well_counts": run.full_well_counts,
        "exposure_s_override": exposure_s,
        "source_sha256": {"Ar I": run.nist_raw_sha256, "Ar II": run.ar_ii_raw_sha256},
        "manifest_sha256": validated.manifest_sha256,
        "artifacts": {
            name: service.artifact(run.run_id, name).relative_to(directory).as_posix()
            for name in run.artifacts
        },
    }
    summary_path = directory / "argon-discharge.json"
    temporary = summary_path.with_suffix(".json.tmp")
    try:
        temporary.write_text(
            json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n",
        )
        replace_with_retry(temporary, summary_path)
    finally:
        temporary.unlink(missing_ok=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preset", choices=tuple(_MIXED_PRESETS))
    parser.add_argument("output_directory", type=Path, help="New local output directory")
    parser.add_argument("--exposure-s", type=float, help="Simulated exposure override in seconds")
    arguments = parser.parse_args()
    try:
        summary = run_discharge(
            arguments.preset, arguments.output_directory, exposure_s=arguments.exposure_s,
        )
    except (OSError, ValueError, SimulatorUnavailableError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
