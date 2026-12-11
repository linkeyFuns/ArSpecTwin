from __future__ import annotations

import csv
import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy.constants import elementary_charge

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.nist import inspect_nist_asd_tsv, snapshot_from_nist_asd_tsv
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
