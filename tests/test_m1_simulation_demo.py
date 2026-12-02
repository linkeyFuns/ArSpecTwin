"""Saved-results demo contract; fixtures have no plasma-physics interpretation."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_simulation_demo as demo
from arspectwin.simulate.m1_simulation_demo import (
    M1SimulationDemoConfig,
    prepare_demo_predictions,
    render_demo_html,
)


def test_demo_preserves_every_fit_and_failure_without_optimizer() -> None:
    pixel = np.arange(1.0, 9.0) * 1e-7
    mask = np.array([True, False] * 4)
    payload = dict(
        arm_order=["no_prior", "weak"],
        fit_rows=[
            dict(
                sample_index=0,
                prior_arm="no_prior",
                status="converged",
                estimated_physical=[1.0] * 6,
            ),
            dict(sample_index=0, prior_arm="weak", status="fit_failed", estimated_physical=None),
            dict(
                sample_index=1,
                prior_arm="no_prior",
                status="sample_failed",
                estimated_physical=None,
            ),
            dict(sample_index=1, prior_arm="weak", status="sample_failed", estimated_physical=None),
        ],
    )
    selected = np.full((2, 2, 4), np.nan)
    selected[0, 0] = np.array([10.0, 12.0, 14.0, 16.0])
    calls = []

    def full_prediction(physical: list[float]) -> np.ndarray:
        calls.append(physical)
        return np.arange(10.0, 18.0)

    full = prepare_demo_predictions(payload, pixel, mask, selected, full_prediction, sample_count=2)
    assert full.shape == (2, 2, 8)
    assert len(calls) == 1
    assert np.array_equal(full[0, 0, mask], selected[0, 0])
    assert np.isnan(full[0, 1]).all() and np.isnan(full[1]).all()
    payload["fit_rows"] = payload["fit_rows"][:-1]
    with pytest.raises(ValueError, match="inventory"):
        prepare_demo_predictions(payload, pixel, mask, selected, full_prediction, sample_count=2)


def test_demo_rejects_curves_not_matching_saved_fit_pixels() -> None:
    payload = dict(
        arm_order=["no_prior"],
        fit_rows=[
            dict(
                sample_index=0,
                prior_arm="no_prior",
                status="converged",
                estimated_physical=[1.0] * 6,
            )
        ],
    )
    with pytest.raises(ValueError, match="saved"):
        prepare_demo_predictions(
            payload,
            np.arange(8.0),
            np.ones(8, dtype=bool),
            np.ones((1, 1, 8)),
            lambda _: np.full(8, 2.0),
            sample_count=1,
        )


def test_config_has_fixed_display_samples_and_consistent_si_windows() -> None:
    payload = dict(
        schema_version="1.0.0",
        demo_id="fixture",
        source_response_prior_directory="source",
        displayed_sample_indices=[1, 4, 7],
        plot_wavelength_bounds_m=[650e-9, 950e-9],
        focus_wavelength_bounds_m=[749.5e-9, 752.5e-9],
    )
    config = M1SimulationDemoConfig.model_validate(payload)
    assert config.displayed_sample_indices == (1, 4, 7)
    payload["focus_wavelength_bounds_m"] = [550e-9, 560e-9]
    with pytest.raises(ValueError, match="focus"):
        M1SimulationDemoConfig.model_validate(payload)
    payload["focus_wavelength_bounds_m"] = [749.5e-9, 752.5e-9]
    payload["displayed_sample_indices"] = [1, 1]
    with pytest.raises(ValueError, match="unique"):
        M1SimulationDemoConfig.model_validate(payload)


def test_html_is_offline_bilingual_and_escapes_case_labels() -> None:
    payload = dict(
        demo_id="<script>bad()</script>",
        sample_count=2,
        fit_row_count=4,
        source_records=[],
        case_figures=[
            dict(
                file="case-001.png",
                sample_index=1,
                case_id='<img src=x onerror="bad()">',
                sample_status="sampled",
            )
        ],
        ablation_figures=[],
        fit_rows=[],
        arm_order=["no_prior", "weak"],
        fit_pixel_count=8,
    )
    chinese = render_demo_html(payload, chinese=True)
    english = render_demo_html(payload, chinese=False)
    assert 'lang="zh-CN"' in chinese and 'lang="en"' in english
    assert "无噪声" in chinese and "noise-off" in english
    assert "&lt;script&gt;" in chinese and "<script>bad" not in chinese
    assert "<img src=x onerror" not in chinese
    assert 'src="case-001.png"' in chinese
    assert 'src="https://' not in chinese and 'src="http://' not in chinese


def _software_bundle(tmp_path: Path) -> demo.BuiltM1SimulationDemo:
    """Tiny export fixture, deliberately unrelated to physical OES data."""
    source = tmp_path / "software-fixture.txt"
    source.write_text("software-only fixture", encoding="utf-8")
    row = dict(
        sample_index=0,
        case_id="software-fixture",
        noise_mode="off",
        prior_arm="no_prior",
        status="fit_failed",
        estimated_physical=None,
        data_chi_square=None,
        prior_chi_square=None,
        objective_chi_square=None,
    )
    return demo.BuiltM1SimulationDemo(
        dict(
            demo_id="software-fixture",
            config_path="software-fixture-config",
            sample_count=1,
            fit_row_count=1,
            detector_pixel_count=4,
            fit_pixel_count=2,
            case_figures=[],
            ablation_figures=[],
            fit_rows=[row],
            arm_order=["no_prior"],
            summary_by_arm={"second": {"z": 2, "a": 1}, "first": {"z": 3}},
            source_records=[dict(path=str(source), sha256=file_sha256(source))],
        ),
        dict(fitted_counts=np.full((1, 1, 4), np.nan), selected_mask=np.array([True, False] * 2)),
    )


def test_bundle_keeps_failure_csv_nan_arrays_and_refuses_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _software_bundle(tmp_path)
    root = demo.write_m1_simulation_demo(built, tmp_path / "demo")
    monkeypatch.setattr(demo, "build_m1_simulation_demo", lambda _: built)
    demo.validate_m1_simulation_demo(root)
    with (root / "fit-summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1 and rows[0]["status"] == "fit_failed"
    assert rows[0]["T_exc_eV"] == ""
    with np.load(root / demo.ARRAYS_NAME, allow_pickle=False) as arrays:
        assert np.isnan(arrays["fitted_counts"]).all()
    with pytest.raises(ValueError, match="already exists"):
        demo.write_m1_simulation_demo(built, root)


def test_bundle_detects_changed_outputs_and_semantic_csv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = _software_bundle(tmp_path)
    root = demo.write_m1_simulation_demo(built, tmp_path / "demo")
    monkeypatch.setattr(demo, "build_m1_simulation_demo", lambda _: built)
    csv_path = root / "fit-summary.csv"
    csv_path.write_text("altered", encoding="utf-8-sig")
    with pytest.raises(ValueError, match="hash"):
        demo.validate_m1_simulation_demo(root)
    manifest_path = root / demo.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["output_hashes"]["fit-summary.csv"] = file_sha256(csv_path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="CSV content"):
        demo.validate_m1_simulation_demo(root)


def test_bundle_rejects_stale_source_before_creating_output(tmp_path: Path) -> None:
    built = _software_bundle(tmp_path)
    Path(built.payload["source_records"][0]["path"]).write_text("changed", encoding="utf-8")
    root = tmp_path / "demo"
    with pytest.raises(ValueError, match="source changed"):
        demo.write_m1_simulation_demo(built, root)
    assert not root.exists()


def test_html_rejects_nonlocal_image_paths() -> None:
    payload = dict(
        demo_id="fixture",
        sample_count=1,
        fit_row_count=0,
        fit_pixel_count=1,
        case_figures=[
            dict(file="../outside.png", sample_index=0, case_id="fixture", sample_status="failed")
        ],
        ablation_figures=[],
        fit_rows=[],
    )
    with pytest.raises(ValueError, match="local"):
        render_demo_html(payload, chinese=True)
