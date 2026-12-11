from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy.constants import elementary_charge

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.nist import inspect_nist_asd_tsv, snapshot_from_nist_asd_tsv
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardInput,
    BroadbandForwardParameters,
    calculate_broadband_forward,
    calculate_native_vacuum_broadband_forward,
)
from arspectwin.simulate.scene import SceneSource, SceneSpec, execute_scene
from arspectwin.simulate.vacuum_line_forward import predict_vacuum_line_spectrum
from scripts.run_ar_line_catalog import run_line_catalog

_HEADER = (
    "obs_wl_air(nm)\tritz_wl_air(nm)\tAki(s^-1)\tEi(eV)\tEk(eV)\t"
    "conf_i\tterm_i\tJ_i\tg_i\tconf_k\tterm_k\tJ_k\tg_k\n"
)
_AIR_ROW = "620\t621\t2e6\t0\t2\tground\tS\t0\t1\texcited\tP\t1\t3\n"
_VACUUM_ROW = "\t1240\t4e6\t1\t2\tlower\tQ\t1\t3\texcited\tP\t1\t3\n"
_INCOMPLETE_ROW = "1350\t\t\t1\t2\tlower\tQ\t1\t3\texcited\tP\t1\t3\n"
_NO_WAVELENGTH_ROW = "\t\t2e6\t0\t2\tground\tS\t0\t1\texcited\tP\t1\t3\n"
_TSV = _HEADER + _AIR_ROW + _HEADER.replace("_air", "_vac") + (
    _VACUUM_ROW + _INCOMPLETE_ROW + _NO_WAVELENGTH_ROW
)
_DATE = date(2026, 12, 11)
_REPO = Path(__file__).resolve().parents[1]


def _write_source(tmp_path: Path, species: str, tsv: str = _TSV) -> tuple[Path, Path]:
    slug = species.replace(" ", "-")
    raw = tmp_path / f"{slug}.tsv"
    raw.write_bytes(tsv.encode("utf-8"))
    manifest = tmp_path / f"{slug}.yaml"
    manifest.write_text(yaml.safe_dump({
        "source": {"species": species, "access_date": _DATE, "database_version": "5.12"},
        "raw_artifact": {"path": raw.name, "sha256": file_sha256(raw)},
    }), encoding="utf-8")
    return raw, manifest


def test_inspection_uses_production_transition_ids_and_verifies_all_rows(tmp_path: Path) -> None:
    raw, _ = _write_source(tmp_path, "Ar I")
    sha = file_sha256(raw)
    snapshot, coverage = inspect_nist_asd_tsv(
        raw, access_date=_DATE, source_version="5.12", species="Ar I", expected_sha256=sha,
    )
    legacy = snapshot_from_nist_asd_tsv(
        raw, wavelength_min_nm=200, wavelength_max_nm=1100, access_date=_DATE, expected_sha256=sha,
    )
    assert coverage[0].transition_id == legacy.transitions[0].transition_id
    assert [row.source_row for row in coverage] == [2, 4, 5, 6]
    assert [row.transition_id for row in coverage[:2]] == [
        line.transition_id for line in snapshot.transitions
    ]
    assert coverage[1].position is not None
    assert coverage[1].position.wavelength_kind.value == "ritz"
    assert coverage[1].position.wavelength_medium.value == "vacuum"
    assert coverage[2].missing_fields == ("Aki(s^-1)",)
    assert coverage[3].position is None and coverage[3].missing_fields == ("wavelength",)

    raw.write_bytes(raw.read_bytes() + b"1370\t\n")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        inspect_nist_asd_tsv(
            raw, access_date=_DATE, source_version="5.12", species="Ar I", expected_sha256=sha,
        )
    with pytest.raises(ValueError, match="malformed NIST ASD data row 7"):
        inspect_nist_asd_tsv(
            raw, access_date=_DATE, source_version="5.12", species="Ar I",
            expected_sha256=file_sha256(raw),
        )


def test_export_keeps_missing_intensity_blank_and_shares_partition_across_media(
    tmp_path: Path,
) -> None:
    _, ar_i = _write_source(tmp_path, "Ar I")
    _, ar_ii = _write_source(tmp_path, "Ar II")
    output = tmp_path / "output"
    summary = run_line_catalog(
        output, excitation_temperature_eV=1.0, neutral_argon_density_m3=1e18,
        ar_ii_density_m3=2e18, line_of_sight_m=0.01, ar_i_manifest=ar_i,
        ar_ii_manifest=ar_ii, source_root=tmp_path,
    )
    ledger = output / "line-catalog.csv"
    assert summary["artifact"] == {"path": ledger.name, "sha256": file_sha256(ledger)}
    with ledger.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["status"] for row in rows] == [
        "calculated", "calculated", "incomplete_transition", "missing_wavelength",
    ] * 2
    field = "integrated_line_radiance_W_m2_sr"
    partition = 1 + 3 * math.exp(-1) + 3 * math.exp(-2)
    column = 1e18 * 0.01 * 3 * math.exp(-2) / partition
    expected = column * 2e6 * 2 * elementary_charge / (4 * math.pi)
    assert float(rows[0][field]) == pytest.approx(expected, rel=1e-13, abs=0.0)
    assert float(rows[1][field]) == pytest.approx(expected, rel=1e-13, abs=0.0)
    assert float(rows[4][field]) == pytest.approx(2 * expected, rel=1e-13, abs=0.0)
    assert rows[2][field] == rows[3][field] == ""


def test_catalog_exports_species_with_only_incomplete_transition_rows(tmp_path: Path) -> None:
    _, ar_i = _write_source(tmp_path, "Ar I", _HEADER + _INCOMPLETE_ROW)
    _, ar_ii = _write_source(tmp_path, "Ar II", _TSV)
    summary = run_line_catalog(
        tmp_path / "catalog", excitation_temperature_eV=1.0,
        neutral_argon_density_m3=1e18, ar_ii_density_m3=2e18,
        line_of_sight_m=0.01, ar_i_manifest=ar_i, ar_ii_manifest=ar_ii,
        source_root=tmp_path,
    )
    coverage = summary["coverage"]
    assert isinstance(coverage, dict)
    assert coverage["Ar I"]["calculated_lines"] == 0
    assert coverage["Ar I"]["incomplete_transition_rows"] == 1
    assert coverage["Ar I"]["missing_field_counts"] == {"Aki(s^-1)": 1}


def _write_instrument(tmp_path: Path, medium: str) -> Path:
    model = tmp_path / "segment.yaml"
    model.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "model_id": "synthetic-test-infrared",
        "simulation_assumption_only": True,
        "wavelength_medium": medium,
        "wavelength_min_nm": 1235.0,
        "wavelength_max_nm": 1245.0,
        "ilsf_wavelength_nm": [1235.0, 1245.0],
        "ilsf_fwhm_nm": [0.25, 0.25],
        "ilsf_lorentz_fraction": [0.0, 0.0],
        "response_wavelength_nm": [1235.0, 1245.0],
        "relative_response": [0.5, 0.5],
        "pixel_count": 120,
        "exposure_s": 0.1,
        "conversion_counts_m2_sr_per_joule": 1e2,
        "dark_rate_counts_s": 2.0,
        "read_noise_std_counts": 0.0,
        "full_well_counts": 65535.0,
        "adc_bits": 16,
        "nonlinearity_curvature": 0.0,
    }), encoding="utf-8")
    return model


def test_vacuum_export_predicts_mixed_counts_outside_old_band(tmp_path: Path) -> None:
    _, ar_i = _write_source(tmp_path, "Ar I", _TSV.replace("_air", "_vac"))
    _, ar_ii = _write_source(tmp_path, "Ar II", _TSV.replace("_air", "_vac"))
    model = _write_instrument(tmp_path, "vacuum")
    output = tmp_path / "vacuum"
    summary = run_line_catalog(
        output, excitation_temperature_eV=1.0, neutral_argon_density_m3=1e18,
        ar_ii_density_m3=2e18, line_of_sight_m=0.01, ar_i_manifest=ar_i,
        ar_ii_manifest=ar_ii, source_root=tmp_path,
        vacuum_instrument=model, gas_temperature_K=300.0,
    )
    prediction = summary["vacuum_prediction"]
    assert isinstance(prediction, dict)
    assert prediction["source_policy"] == "vacuum_only_exports"
    assert prediction["by_species"]["Ar I"]["selected_lines"] == 1
    assert prediction["by_species"]["Ar II"]["selected_lines"] == 1
    coverage = summary["coverage"]
    assert isinstance(coverage, dict)
    assert coverage["Ar I"]["by_vacuum_band"]["above_1100_nm"] == {
        "position_rows": 2, "calculated_lines": 1,
    }
    radiance = sum(
        species["selected_line_radiance_W_m2_sr"] for species in prediction["by_species"].values()
    )
    assert prediction["analytic_in_band_radiance_W_m2_sr"] == pytest.approx(radiance)
    assert prediction["source_quadrature_relative_error"] < 2e-4
    for key, artifact in prediction["artifacts"].items():
        assert file_sha256(output / key) == artifact["sha256"]
    assert (output / "instrument.yaml").read_bytes() == model.read_bytes()
    with np.load(output / "vacuum-spectrum.npz") as arrays:
        assert arrays["expected_linear_counts"].shape == (120,)
        assert not arrays["saturated_mask"].any()
        assert arrays["expected_linear_counts"].sum() == pytest.approx(
            radiance * 0.5 * 0.1 * 1e2 + 120 * 0.2, rel=2e-4,
        )
        assert arrays["pixel_centers_m"][arrays["expected_linear_counts"].argmax()] == (
            pytest.approx(1240e-9, abs=0.05e-9)
        )


def test_vuv_narrow_line_is_resolved_and_checked_before_pixel_prediction() -> None:
    instrument = build_generic_silicon_oes_model(
        exposure_s=0.03, conversion_counts_m2_sr_per_joule=1.0,
        ilsf_fwhm_m=0.01e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0, full_well_counts=1e30,
        wavelength_min_m=45e-9, wavelength_max_m=47e-9, pixel_count=256,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    result = predict_vacuum_line_spectrum(
        np.asarray([46.1234567e-9]), np.asarray([1.0]),
        gas_temperature_K=0.03, instrument=instrument,
    )
    assert result.analytic_in_band_radiance_W_m2_sr == pytest.approx(1.0)
    assert result.source_quadrature_relative_error is not None
    assert result.source_quadrature_relative_error < 1e-3
    assert np.max(result.detector.expected_linear_counts) > 0.0
    with pytest.raises(ValueError, match="vacuum source quadrature did not resolve"):
        predict_vacuum_line_spectrum(
            np.asarray([46.1234567e-9]), np.asarray([1.0]),
            gas_temperature_K=1e-20, instrument=instrument,
        )


def test_vacuum_line_scene_rejects_an_excessive_ilsf_workload() -> None:
    instrument = build_generic_silicon_oes_model(
        exposure_s=0.03, conversion_counts_m2_sr_per_joule=1.0,
        ilsf_fwhm_m=10e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0, full_well_counts=1e30,
        wavelength_min_m=400e-9, wavelength_max_m=500e-9, pixel_count=256,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    with pytest.raises(ValueError, match="1500 line grid budget"):
        predict_vacuum_line_spectrum(
            np.full(1501, 450e-9), np.ones(1501), gas_temperature_K=300,
            instrument=instrument, enforce_work_budget=True,
        )


def test_vacuum_plasma_uses_native_broadening_continuum_and_transfer(tmp_path: Path) -> None:
    raw, _ = _write_source(tmp_path, "Ar I", _HEADER.replace("_air", "_vac") + _AIR_ROW)
    atomic = snapshot_from_nist_asd_tsv(
        raw, wavelength_min_nm=600, wavelength_max_nm=640, access_date=_DATE,
        expected_sha256=file_sha256(raw),
    )
    instrument = build_generic_silicon_oes_model(
        exposure_s=0.01, conversion_counts_m2_sr_per_joule=1.0,
        ilsf_fwhm_m=0.1e-9, dark_rate_counts_s=0.0, read_noise_std_counts=0.0,
        full_well_counts=1e30, wavelength_min_m=619e-9, wavelength_max_m=621e-9,
        pixel_count=96, wavelength_medium=WavelengthMedium.VACUUM,
    )
    params = BroadbandForwardParameters(
        wavelength_min_nm=619, wavelength_max_nm=621, excitation_temperature_eV=1.0,
        photon_energy_convention="level_energy_difference", broadening_mode="physical_plasma",
        include_vdw_broadening=False, include_stark_broadening=False,
        self_absorption_mode="boltzmann_lower_levels", include_continuum=True,
    )
    inputs = BroadbandForwardInput(
        parameters=params, instrument=instrument, neutral_snapshot=atomic,
    )
    spec = SceneSpec(
        run_id="a11f17a00002",
        sources=(SceneSource(role="atomic_export", sha256=file_sha256(raw)),),
        wavelength_medium=WavelengthMedium.VACUUM, transfer="uniform_slab",
        observation="array_expected_counts", evidence="simulation_assumption_only",
    )
    scene = execute_scene(spec, inputs)
    result = scene.native
    assert scene.capabilities.supports_absorption
    assert scene.emergent is not scene.intrinsic
    assert result.lines.neutral_count == 1
    assert result.assumptions.maximum_natural_hwhm_pm > 0
    assert result.radiance.continuum_total_W_m2_sr > 0
    assert 0 < result.radiance.emergent_total_W_m2_sr < result.radiance.thin_total_W_m2_sr
    assert result.lines.inverted_count == 0
    assert result.radiance.finite_window_line_radiance_W_m2_sr is not None
    assert result.radiance.line_quadrature_relative_error < 1e-3
    assert {p.role for p in result.populations} == {"emission", "absorption"}
    assert np.sum(result.detector.expected_linear_counts) > 0
    with pytest.raises(ValueError, match="requires an air-medium"):
        calculate_broadband_forward(inputs)
    with pytest.raises(ValueError, match="no reviewed 4s override"):
        calculate_native_vacuum_broadband_forward(BroadbandForwardInput(
            params.model_copy(update={"self_absorption_mode": "explicit_4s_metastable_override"}),
            atomic, instrument,
        ))
    ar_ii = snapshot_from_nist_asd_tsv(
        raw, wavelength_min_nm=600, wavelength_max_nm=640, access_date=_DATE,
        expected_sha256=file_sha256(raw), species="Ar II",
    )
    with pytest.raises(ValueError, match="requires a pure Ar I snapshot"):
        calculate_native_vacuum_broadband_forward(BroadbandForwardInput(
            params, ar_ii, instrument,
        ))
    with pytest.raises(ValueError, match="window must cover"):
        calculate_native_vacuum_broadband_forward(BroadbandForwardInput(
            params.model_copy(update={"wavelength_min_nm": 619.5}), atomic, instrument,
        ))
    with pytest.raises(ValueError, match="vacuum plasma source quadrature did not resolve"):
        calculate_native_vacuum_broadband_forward(BroadbandForwardInput(
            params.model_copy(update={
                "broadening_mode": "manual", "intrinsic_gaussian_sigma_pm": 1e-11,
            }), atomic, instrument,
        ))


@pytest.mark.parametrize(
    ("medium", "message"),
    [
        ("air", "vacuum-medium spectrometer"),
        ("vacuum", "Ar I requires a vacuum-only source export"),
    ],
)
def test_vacuum_export_rejects_mismatched_media(
    tmp_path: Path, medium: str, message: str,
) -> None:
    _, ar_i = _write_source(tmp_path, "Ar I")
    _, ar_ii = _write_source(tmp_path, "Ar II")
    model = _write_instrument(tmp_path, medium)
    output = tmp_path / "rejected"
    with pytest.raises(ValueError, match=message):
        run_line_catalog(
            output, excitation_temperature_eV=1.0, neutral_argon_density_m3=1e18,
            ar_ii_density_m3=2e18, line_of_sight_m=0.01, ar_i_manifest=ar_i,
            ar_ii_manifest=ar_ii, source_root=tmp_path,
            vacuum_instrument=model, gas_temperature_K=300.0,
        )
    assert not output.exists()


@pytest.mark.local_raw_data
def test_full_vacuum_cli_matches_asd_holdings_and_predicts_all_available_lines(
    tmp_path: Path,
) -> None:
    required = tuple(_REPO / "data" / "raw" / f"nist_asd_{ion}_vacuum_20261211.tsv"
                     for ion in ("ArI", "ArII"))
    if not all(path.is_file() for path in required):
        pytest.skip("the pinned full-vacuum ASD exports are local data")
    output = tmp_path / "full-vacuum"
    subprocess.run(
        [
            sys.executable, "-m", "scripts.run_ar_line_catalog", str(output), "--full-vacuum",
            "--excitation-temperature-ev", "0.9", "--gas-temperature-k", "300",
            "--neutral-argon-density-m3", "1e20", "--ar-ii-density-m3", "1e17",
            "--line-of-sight-m", "0.05", "--vacuum-instrument",
            "configs/simulate/synthetic_ar_vacuum_45_7000nm_v0.1.0.yaml",
        ],
        cwd=_REPO, check=True, capture_output=True, text=True, timeout=120,
    )
    summary = json.loads((output / "line-catalog.json").read_text(encoding="utf-8"))
    prediction = summary["vacuum_prediction"]
    assert prediction["source_policy"] == "vacuum_only_exports"
    for species, rows, complete, low, high in (
        ("Ar I", 461, 428, 6, 90),
        ("Ar II", 2858, 307, 10, 1),
    ):
        result = summary["coverage"][species]
        assert result["data_rows"] == rows
        assert result["missing_wavelength_rows"] == 0
        assert result["rows_with_tabulated_probability_and_position"] == complete
        assert result["calculated_lines"] == complete
        assert result["by_vacuum_band"]["below_200_nm"]["calculated_lines"] == low
        assert result["by_vacuum_band"]["above_1100_nm"]["calculated_lines"] == high
        assert prediction["by_species"][species]["selected_lines"] == complete
    artifact = output / summary["artifact"]["path"]
    assert file_sha256(artifact) == summary["artifact"]["sha256"]
    with artifact.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3319
    assert len({(row["species"], row["source_row"]) for row in rows}) == len(rows)
    assert {row["wavelength_medium"] for row in rows} == {"vacuum"}
    assert all(
        bool(row["integrated_line_radiance_W_m2_sr"]) == (row["status"] == "calculated")
        for row in rows
    )
    calculated = [row for row in rows if row["status"] == "calculated"]
    ids = {row["transition_id"] for row in calculated}
    assert len(ids) == len(calculated) == 735
    ir_line = max(calculated, key=lambda row: float(row["wavelength_nm"]))
    assert ir_line["species"] == "Ar II"
    assert float(ir_line["wavelength_nm"]) == 6985.274
    assert float(ir_line["integrated_line_radiance_W_m2_sr"]) > 0
    assert prediction["source_quadrature_relative_error"] < 2e-4
    npz = output / "vacuum-spectrum.npz"
    assert file_sha256(npz) == prediction["artifacts"][npz.name]["sha256"]
    with np.load(npz) as arrays:
        counts = arrays["expected_linear_counts"]
        assert counts.shape == (4096,)
        assert not arrays["saturated_mask"].any()
        assert counts.sum() == pytest.approx(prediction["throughput"]["expected_total_counts_sum"])
