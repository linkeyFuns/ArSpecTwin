from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from arspectwin.atomic import snapshot_from_nist_asd_tsv, write_atomic_snapshot_yaml
from arspectwin.schemas import LicenseStatus, WavelengthKind, WavelengthMedium

SYNTHETIC_NIST_LIKE_TSV = """\
obs_wl_air(nm)\tritz_wl_air(nm)\tunc_ritz_wl\tintens\tAki(s^-1)\tAcc\tEi(eV)\tEk(eV)\tconf_i\tterm_i\tJ_i\tconf_k\tterm_k\tJ_k\tg_i\tg_k\tType\ttp_ref\tline_ref\t
"700.0"\t"700.1"\t""\t"100r"\t"2.0e+06"\tB\t"11.0"\t"12.0"\t"synthetic.4s"\t"lower*"\t"1"\t"synthetic.4p"\t"upper"\t"2"\t3\t5\t\t"T-test"\t"L-test"\t
"710.0"\t"710.1"\t""\t"20"\t"3.0e+06"\tC\t"12.0"\t"13.0"\t"synthetic.4p"\t"lower"\t"1"\t"synthetic.5s"\t"upper*"\t"2"\t3\t5\t\t"T-test"\t"L-test"\t
"""


def test_nist_parser_filters_locally_and_preserves_provenance(tmp_path: Path) -> None:
    raw = tmp_path / "synthetic-nist-like.tsv"
    raw.write_text(SYNTHETIC_NIST_LIKE_TSV, encoding="utf-8")
    snapshot = snapshot_from_nist_asd_tsv(
        raw,
        wavelength_min_nm=650.0,
        wavelength_max_nm=950.0,
        access_date=date(2026, 9, 11),
        only_4p_to_4s=True,
        require_observed_wavelength=True,
    )
    assert len(snapshot.transitions) == 1
    transition = snapshot.transitions[0]
    assert transition.wavelength_nm == pytest.approx(700.0)
    assert transition.wavelength_medium is WavelengthMedium.AIR
    assert transition.wavelength_kind is WavelengthKind.OBSERVED
    assert transition.relative_intensity == pytest.approx(100.0)
    assert transition.relative_intensity_note == "r"
    assert transition.einstein_a_accuracy_code == "B"
    assert snapshot.sources[0].license_status is LicenseStatus.UNKNOWN
    assert snapshot.sources[0].source_hash.startswith("sha256:")


def test_snapshot_writer_refuses_overwrite(tmp_path: Path) -> None:
    raw = tmp_path / "synthetic-nist-like.tsv"
    raw.write_text(SYNTHETIC_NIST_LIKE_TSV, encoding="utf-8")
    snapshot = snapshot_from_nist_asd_tsv(
        raw,
        wavelength_min_nm=650.0,
        wavelength_max_nm=950.0,
        access_date=date(2026, 9, 11),
        only_4p_to_4s=True,
    )
    output = tmp_path / "snapshot.yaml"
    write_atomic_snapshot_yaml(snapshot, output)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_atomic_snapshot_yaml(snapshot, output)
