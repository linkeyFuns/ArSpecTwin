"""Cross-exposure comparison of saved M1 leave-one-band-out results."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_m1_scenario_shape_atlas import _report
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate.m1_band_ablation import (
    build_m1_band_ablation,
    write_m1_band_ablation,
)
from arspectwin.simulate.m1_band_exposure_comparison import (
    build_m1_band_exposure_comparison,
    validate_m1_band_exposure_comparison,
    write_m1_band_exposure_comparison,
)
from arspectwin.simulate.m1_scenario_shape_atlas import (
    build_m1_scenario_shape_atlas,
    write_m1_scenario_shape_atlas,
)


def _ablations(tmp_path: Path, *, second_window: float = 3.0) -> tuple[Path, Path]:
    report_path, scenario_dir, instrument_path = _report(tmp_path, (0.1, 0.2))
    outputs: list[Path] = []
    for index, exposure in enumerate((0.1, 0.2)):
        atlas = build_m1_scenario_shape_atlas(
            report_path, scenario_dir, instrument_path, exposure_s=exposure,
            window_fwhm=second_window if index else 3.0,
        )
        atlas_dir = write_m1_scenario_shape_atlas(atlas, tmp_path / f"atlas-{index}").directory
        ablation = build_m1_band_ablation(atlas_dir)
        outputs.append(write_m1_band_ablation(
            ablation, tmp_path / f"ablation-{index}"
        ).directory)
    return outputs[0], outputs[1]


def test_exposure_comparison_retains_all_rows_and_saturation(tmp_path: Path) -> None:
    directories = _ablations(tmp_path)
    comparison = build_m1_band_exposure_comparison(directories)
    assert comparison.exposures_s == (0.1, 0.2)
    assert len(comparison.rows) == 2 * 2 * (len(comparison.transition_ids) + 1)
    assert len(comparison.summaries) == 4
    assert len(comparison.stabilities) == 2
    assert all(row.status in {"profiled", "saturation_limited", "unavailable"}
               for row in comparison.summaries)
    assert all(row.saturated_pixel_count is not None for row in comparison.summaries)
    assert all(
        stability.top_region_ids == tuple(
            summary.top_region_id for summary in comparison.summaries
            if summary.scenario_id == stability.scenario_id
        )
        for stability in comparison.stabilities
    )
    written = write_m1_band_exposure_comparison(comparison, tmp_path / "comparison")
    assert written.figure_path.is_file()
    assert validate_m1_band_exposure_comparison(written.directory).row_count == len(
        comparison.rows
    )
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_band_exposure_comparison(comparison, written.directory)


def test_exposure_comparison_rejects_incompatible_region_partition(tmp_path: Path) -> None:
    directories = _ablations(tmp_path, second_window=2.0)
    with pytest.raises(ValueError, match="region partition|window"):
        build_m1_band_exposure_comparison(directories)


def test_exposure_comparison_rejects_changed_physical_source(tmp_path: Path) -> None:
    first, second = _ablations(tmp_path)
    ablation = json.loads(
        (first / "m1-band-ablation.manifest.json").read_text(encoding="utf-8")
    )
    atlas = json.loads(Path(ablation["atlas_manifest_path"]).read_text(encoding="utf-8"))
    source_path = Path(next(
        item["path"] for item in atlas["input_files"] if item["label"] == "instrument_config"
    ))
    source_path.write_bytes(source_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="physical input changed"):
        build_m1_band_exposure_comparison((first, second))


def test_exposure_comparison_validator_rejects_tampered_manifest(tmp_path: Path) -> None:
    comparison = build_m1_band_exposure_comparison(_ablations(tmp_path))
    written = write_m1_band_exposure_comparison(comparison, tmp_path / "comparison")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    payload["exposures_s"] = [0.1, 0.3]
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash"):
        validate_m1_band_exposure_comparison(written.directory)


def test_exposure_comparison_cli(tmp_path: Path) -> None:
    first, second = _ablations(tmp_path)
    output = tmp_path / "cli-comparison"
    result = CliRunner().invoke(app, [
        "simulate", "compare-m1-band-exposures", str(output), str(first), str(second),
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert validate_m1_band_exposure_comparison(output).exposure_count == 2
