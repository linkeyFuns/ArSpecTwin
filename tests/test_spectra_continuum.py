"""Unit tests for Stage A3 electron-ion continuum emission and Ar II NIST parsing."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c as speed_of_light

from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.spectra.continuum import (
    CONTINUUM_SI_PREFACTOR,
    electron_ion_continuum_spectrum,
)


def test_continuum_si_prefactor_matches_rybicki_lightman() -> None:
    # Full 4*pi per-Hz prefactor: 4*pi * CONTINUUM_SI_PREFACTOR / c ~ 6.84e-51 W m^3 K^(1/2) Hz^-1
    full_4pi_nu = 4.0 * math.pi * CONTINUUM_SI_PREFACTOR / float(speed_of_light)
    assert math.isclose(full_4pi_nu, 6.84e-51, rel_tol=1.5e-2)


def test_continuum_scales_with_ne_ni_and_length() -> None:
    wl = np.linspace(300e-9, 1000e-9, 501)
    c1 = electron_ion_continuum_spectrum(
        wl,
        electron_density_m3=1e18,
        ion_density_m3=1e18,
        electron_temperature_eV=2.0,
        line_of_sight_m=0.05,
    )
    c2 = electron_ion_continuum_spectrum(
        wl,
        electron_density_m3=2e18,
        ion_density_m3=3e18,
        electron_temperature_eV=2.0,
        line_of_sight_m=0.10,
    )
    assert np.allclose(c2.total_W_m2_sr_m / c1.total_W_m2_sr_m, 12.0, rtol=1e-12)
    assert c1.integrated_free_free_W_m2_sr > 0.0
    assert c1.integrated_free_bound_W_m2_sr > 0.0
    assert math.isclose(
        c1.integrated_total_W_m2_sr,
        c1.integrated_free_free_W_m2_sr + c1.integrated_free_bound_W_m2_sr,
        rel_tol=1e-12,
    )


def test_continuum_toggles_and_validation() -> None:
    wl = np.linspace(400e-9, 800e-9, 101)
    only_ff = electron_ion_continuum_spectrum(
        wl,
        electron_density_m3=1e19,
        ion_density_m3=1e19,
        electron_temperature_eV=2.0,
        line_of_sight_m=0.05,
        include_free_bound=False,
    )
    assert only_ff.integrated_free_bound_W_m2_sr == 0.0
    assert only_ff.integrated_free_free_W_m2_sr > 0.0
    with pytest.raises(ValueError, match="electron_temperature_eV"):
        electron_ion_continuum_spectrum(
            wl,
            electron_density_m3=1e18,
            ion_density_m3=1e18,
            electron_temperature_eV=0.0,
            line_of_sight_m=0.05,
        )


def test_nist_parser_supports_ar_ii_species(tmp_path: Path) -> None:
    tsv = tmp_path / "ar_ii_sample.txt"
    tsv.write_text(
        "\t".join(
            [
                "obs_wl_air(nm)",
                "ritz_wl_air(nm)",
                "Aki(s^-1)",
                "Ei(eV)",
                "Ek(eV)",
                "conf_i",
                "term_i",
                "J_i",
                "conf_k",
                "term_k",
                "J_k",
                "g_i",
                "g_k",
            ]
        )
        + "\n"
        + "\t".join(
            [
                "434.80635",
                "434.80639",
                "1.171e+08",
                "16.64385439",
                "19.49453389",
                "3s2.3p4.(3P).4s",
                "4P",
                "5/2",
                "3s2.3p4.(3P).4p",
                "4D*",
                "7/2",
                "6",
                "8",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    snap = snapshot_from_nist_asd_tsv(
        tsv,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=date(2026, 12, 7),
        species="Ar II",
    )
    assert snap.snapshot_id.startswith("Ar-II-")
    assert all(lvl.species == "Ar II" for lvl in snap.levels)
    assert all(lvl.level_id.startswith("ar-ii-level-") for lvl in snap.levels)
    assert len(snap.transitions) == 1
    assert snap.transitions[0].transition_id.startswith("ar-ii-transition-")


@pytest.mark.local_raw_data
def test_real_nist_ar_ii_raw_export_parses_296_lines() -> None:
    raw_path = Path("data/raw/nist_asd_ArII_nist_export_20261207.txt")
    if not raw_path.is_file():
        pytest.skip("local Ar II NIST raw export not present")
    snap = snapshot_from_nist_asd_tsv(
        raw_path,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=date(2026, 12, 7),
        species="Ar II",
        expected_sha256="2d911f494d8edaba7de4f03ac4eeaac5a0fc50295d8b4eeb4c6abd9764f8b9af",
    )
    assert len(snap.transitions) == 296
    assert any(abs(tr.wavelength_nm - 434.80635) < 1e-3 for tr in snap.transitions)
    assert any(abs(tr.wavelength_nm - 487.98634) < 1e-3 for tr in snap.transitions)
