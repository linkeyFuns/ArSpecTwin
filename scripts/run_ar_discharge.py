"""Run and verify a mixed Ar I / Ar II discharge preset via ScientificModelSpec."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.atomic_io import replace_with_retry
from arspectwin.simulate.scientific_spec import (
    PersistenceOptions,
    PresetTemplateId,
    ScientificSynthesisRequest,
    build_preset_scientific_spec,
)
from backend.errors import SimulatorUnavailableError
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import VirtualLabService

_MIXED_TEMPLATES: dict[str, PresetTemplateId] = {
    "dcms": "ar_discharge_dcms",
    "hipims": "ar_discharge_hipims",
    "ar_i_ar_ii": "ar_i_ar_ii",
}


def run_discharge(preset_id: str, output_directory: Path) -> dict[str, object]:
    """Run one validated mixed Ar I / Ar II synthesis through VirtualLabService.synthesize_spec."""
    if preset_id not in _MIXED_TEMPLATES:
        raise ValueError(f"unknown mixed discharge preset: {preset_id}")
    directory = output_directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    service = VirtualLabService(PROJECT_ROOT, directory)
    spec = build_preset_scientific_spec(_MIXED_TEMPLATES[preset_id])
    res = service.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=spec,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert res.run_id is not None
    replay = service.replay_run(res.run_id)
    if not replay.replay_matched:
        raise ValueError("cold replay verification failed for mixed discharge run")
    summary: dict[str, object] = {
        "preset_id": preset_id,
        "template_id": _MIXED_TEMPLATES[preset_id],
        "run_id": res.run_id,
        "replay_matched": replay.replay_matched,
        "wavelength_medium": res.wavelength_medium,
        "line_counts": res.line_counts,
        "spectrum_sha256": res.spectrum_sha256,
        "broadband_summary": (
            None if res.broadband_summary is None else res.broadband_summary.model_dump(mode="json")
        ),
        "artifacts": res.artifacts,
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
    parser.add_argument("preset", choices=tuple(_MIXED_TEMPLATES))
    parser.add_argument("output_directory", type=Path, help="New local output directory")
    arguments = parser.parse_args()
    try:
        summary = run_discharge(arguments.preset, arguments.output_directory)
    except (OSError, ValueError, SimulatorUnavailableError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
