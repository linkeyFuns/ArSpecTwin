from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest

from arspectwin.atomic import nist, snapshot_from_nist_asd_tsv, write_atomic_snapshot_yaml
from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.schemas import AtomicSnapshot, LicenseStatus, WavelengthKind, WavelengthMedium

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


def _write_tsv(tmp_path: Path, text: str = SYNTHETIC_NIST_LIKE_TSV) -> Path:
    raw = tmp_path / "synthetic-nist-like.tsv"
    raw.write_bytes(text.encode("utf-8"))
    return raw


def _parse(
    raw: Path,
    *,
    expected_sha256: str | None = None,
    require_observed_wavelength: bool = False,
) -> AtomicSnapshot:
    return snapshot_from_nist_asd_tsv(
        raw,
        wavelength_min_nm=650.0,
        wavelength_max_nm=950.0,
        access_date=date(2026, 9, 11),
        expected_sha256=expected_sha256,
        require_observed_wavelength=require_observed_wavelength,
    )


def _cell(text: str, column: str, value: str, row: int = 1) -> str:
    lines = text.splitlines()
    fields = lines[row].split("\t")
    fields[lines[0].split("\t").index(column)] = value
    lines[row] = "\t".join(fields)
    return "\n".join(lines) + "\n"


def test_wavelength_catalog_keeps_rows_without_emission_parameters(tmp_path: Path) -> None:
    incomplete = _cell(SYNTHETIC_NIST_LIKE_TSV, "Aki(s^-1)", "", row=1)
    incomplete = _cell(incomplete, "obs_wl_air(nm)", "", row=1)
    raw = _write_tsv(tmp_path, incomplete)
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    fallback, observed = nist.read_nist_asd_wavelength_catalog(raw, expected_sha256=digest)
    assert [fallback.source_row, observed.source_row] == [2, 3]
    assert fallback.wavelength_nm == 700.1
    assert fallback.wavelength_kind is WavelengthKind.RITZ
    assert fallback.einstein_a_s is None
    assert observed.wavelength_nm == 710.0
    assert observed.probability_reference == "T-test"
    assert len(_parse(raw).transitions) == 1
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        nist.read_nist_asd_wavelength_catalog(raw, expected_sha256="a" * 64)


@pytest.mark.parametrize("medium", [WavelengthMedium.AIR, WavelengthMedium.VACUUM])
def test_observed_preferred_and_wavelengths_not_converted(
    tmp_path: Path, medium: WavelengthMedium
) -> None:
    text = SYNTHETIC_NIST_LIKE_TSV
    if medium is WavelengthMedium.VACUUM:
        text = text.replace("_air(nm)", "_vac(nm)")
    snapshot = _parse(_write_tsv(tmp_path, text))
    transition = snapshot.transitions[0]
    assert transition.wavelength_medium is medium
    assert transition.wavelength_kind is WavelengthKind.OBSERVED
    assert transition.wavelength_nm == transition.observed_wavelength_nm == 700.0
    assert transition.ritz_wavelength_nm == 700.1
    assert transition.einstein_a_s == 2.0e6
    levels = {level.level_id: level for level in snapshot.levels}
    assert levels[transition.lower_level_id].energy_eV == 11.0
    assert levels[transition.upper_level_id].energy_eV == 12.0
    assert levels[transition.lower_level_id].degeneracy == 3
    assert levels[transition.upper_level_id].degeneracy == 5
    assert snapshot.snapshot_id == "Ar-I-650-950nm-nist-asd-5.12-2026-09-11"
    assert snapshot.sources[0].source_id == "nist-asd-5.12-Ar-I-2026-09-11"


@pytest.mark.parametrize("vacuum", [False, True])
@pytest.mark.parametrize("require_observed", [False, True])
def test_ritz_fallback_and_require_observed_filter(
    tmp_path: Path, vacuum: bool, require_observed: bool
) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "obs_wl_air(nm)", "")
    text = _cell(text, "ritz_wl_air(nm)", "", row=2)
    if vacuum:
        text = text.replace("_air(nm)", "_vac(nm)")
    snapshot = _parse(_write_tsv(tmp_path, text), require_observed_wavelength=require_observed)
    assert len(snapshot.transitions) == (1 if require_observed else 2)
    if not require_observed:
        fallback = snapshot.transitions[0]
        assert fallback.wavelength_nm == fallback.ritz_wavelength_nm == 700.1
        assert fallback.wavelength_kind is WavelengthKind.RITZ
        assert fallback.observed_wavelength_nm is None
    observed = snapshot.transitions[-1]
    assert observed.wavelength_nm == 710.0
    assert observed.wavelength_kind is WavelengthKind.OBSERVED
    assert observed.ritz_wavelength_nm is None
    expected_medium = WavelengthMedium.VACUUM if vacuum else WavelengthMedium.AIR
    assert all(item.wavelength_medium is expected_medium for item in snapshot.transitions)


@pytest.mark.parametrize("observed", ["649.9", "950.1"])
def test_observed_outside_range_is_not_replaced_by_in_range_ritz(
    tmp_path: Path, observed: str
) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "obs_wl_air(nm)", observed)
    snapshot = _parse(_write_tsv(tmp_path, text))
    assert [item.wavelength_nm for item in snapshot.transitions] == [710.0]


def test_wavelength_limits_remain_inclusive(tmp_path: Path) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "obs_wl_air(nm)", "650.0")
    text = _cell(text, "obs_wl_air(nm)", "950.0", row=2)
    snapshot = _parse(_write_tsv(tmp_path, text))
    assert [item.wavelength_nm for item in snapshot.transitions] == [650.0, 950.0]


@pytest.mark.parametrize("prefix", ["", "sha256:"])
@pytest.mark.parametrize("bom_crlf", [False, True])
def test_expected_hash_uses_raw_bytes_and_canonical_digest(
    tmp_path: Path, prefix: str, bom_crlf: bool
) -> None:
    text = SYNTHETIC_NIST_LIKE_TSV
    if bom_crlf:
        text = "\ufeff" + text.replace("\n", "\r\n")
    raw = _write_tsv(tmp_path, text)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    snapshot = _parse(raw, expected_sha256=prefix + digest.upper())
    assert snapshot.sources[0].source_hash == "sha256:" + digest
    assert snapshot == _parse(raw)


def test_raw_hash_drift_rejected_even_when_parsed_values_unchanged(tmp_path: Path) -> None:
    raw = _write_tsv(tmp_path)
    before = _parse(raw)
    raw.write_bytes(SYNTHETIC_NIST_LIKE_TSV.encode("utf-8") + b"\n")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        _parse(raw, expected_sha256=before.sources[0].source_hash)
    after = _parse(raw)
    assert before.sources[0].source_hash != after.sources[0].source_hash
    assert before.levels == after.levels
    assert before.transitions == after.transitions
    assert before.snapshot_id == after.snapshot_id


@pytest.mark.parametrize("expected", ["", "sha256:bad", "g" * 64])
def test_malformed_expected_hash_rejected(tmp_path: Path, expected: str) -> None:
    with pytest.raises(ValueError, match="expected SHA-256"):
        _parse(_write_tsv(tmp_path), expected_sha256=expected)


def test_parser_reads_once_and_uses_verified_bytes_after_file_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _write_tsv(tmp_path)
    expected = hashlib.sha256(SYNTHETIC_NIST_LIKE_TSV.encode("utf-8")).hexdigest()
    original_read = Path.read_bytes
    reads: list[Path] = []

    def read_then_change(path: Path) -> bytes:
        reads.append(path)
        content = original_read(path)
        path.write_bytes(b"\xffchanged after reading")
        return content

    monkeypatch.setattr(Path, "read_bytes", read_then_change)
    snapshot = _parse(raw, expected_sha256=expected)
    assert reads == [raw.resolve()]
    assert snapshot.sources[0].source_hash == "sha256:" + expected
    assert [item.wavelength_nm for item in snapshot.transitions] == [700.0, 710.0]


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [
        (float("nan"), 950.0),
        (650.0, float("nan")),
        (float("inf"), 950.0),
        (650.0, float("inf")),
        (float("-inf"), 950.0),
        (650.0, float("-inf")),
        (0.0, 950.0),
        (-1.0, 950.0),
        (950.0, 950.0),
        (950.0, 650.0),
    ],
)
def test_invalid_wavelength_limits_rejected(tmp_path: Path, minimum: float, maximum: float) -> None:
    with pytest.raises(
        ValueError, match="wavelength limits must be finite, positive and increasing"
    ):
        snapshot_from_nist_asd_tsv(
            _write_tsv(tmp_path),
            wavelength_min_nm=minimum,
            wavelength_max_nm=maximum,
            access_date=date(2026, 9, 11),
        )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("obs_wl_air(nm)", "obs_wl_air(A)"),
        ("obs_wl_air(nm)", "obs_wl_vac(cm^-1)"),
        ("obs_wl_air(nm)", "obs_wl_unknown(nm)"),
        ("obs_wl_air(nm)", "obs_wl_vacuum(nm)"),
        ("ritz_wl_air(nm)", "ritz_wl_air(A)"),
        ("ritz_wl_air(nm)", "ritz_wl_vac(nm)"),
        ("Ei(eV)", "Ei(cm^-1)"),
        ("Ek(eV)", "Ek(Ry)"),
        ("Ei(eV)", "Ei"),
        ("Aki(s^-1)", "Aki(10^8 s^-1)"),
        ("Aki(s^-1)", "Aki(ms^-1)"),
    ],
)
def test_unsupported_header_rejected(tmp_path: Path, old: str, new: str) -> None:
    text = SYNTHETIC_NIST_LIKE_TSV.replace(old, new)
    with pytest.raises(ValueError, match="unsupported NIST ASD"):
        _parse(_write_tsv(tmp_path, text))


@pytest.mark.parametrize("later_header", [False, True])
@pytest.mark.parametrize("column", ["obs_wl_air(nm)", "ritz_wl_air(nm)", "g_i", "Ei(eV)", ""])
def test_duplicate_header_columns_rejected(tmp_path: Path, column: str, later_header: bool) -> None:
    lines = SYNTHETIC_NIST_LIKE_TSV.splitlines()
    bad_header = lines[0] + "\t" + column + "\n"
    text = SYNTHETIC_NIST_LIKE_TSV + bad_header if later_header else bad_header
    with pytest.raises(ValueError, match="duplicate column"):
        _parse(_write_tsv(tmp_path, text))


def test_segmented_nist_export_preserves_each_rows_explicit_medium(tmp_path: Path) -> None:
    header, first, second = SYNTHETIC_NIST_LIKE_TSV.splitlines()
    vacuum_header = header.replace("_air(nm)", "_vac(nm)")
    text = "\n".join([header, first, vacuum_header, second]) + "\n"
    snapshot = _parse(_write_tsv(tmp_path, text))
    assert [item.wavelength_medium for item in snapshot.transitions] == [
        WavelengthMedium.AIR,
        WavelengthMedium.VACUUM,
    ]
    assert [item.wavelength_nm for item in snapshot.transitions] == [700.0, 710.0]


def test_out_of_band_header_changes_do_not_relabel_selected_lines(tmp_path: Path) -> None:
    header, first, second = SYNTHETIC_NIST_LIKE_TSV.splitlines()
    vacuum_header = header.replace("_air(nm)", "_vac(nm)")
    infrared = second.replace("710.0", "2000.0").replace("710.1", "2000.1")
    ultraviolet = second.replace("710.0", "100.0").replace("710.1", "100.1")
    text = "\n".join([vacuum_header, ultraviolet, header, first, vacuum_header, infrared]) + "\n"
    snapshot = _parse(_write_tsv(tmp_path, text))
    assert len(snapshot.transitions) == 1
    assert snapshot.transitions[0].wavelength_medium is WavelengthMedium.AIR
    assert snapshot.transitions[0].wavelength_nm == 700.0


def test_repeated_header_cannot_change_units(tmp_path: Path) -> None:
    header = SYNTHETIC_NIST_LIKE_TSV.splitlines()[0].replace("Ei(eV)", "Ei(cm^-1)")
    with pytest.raises(ValueError, match="unsupported NIST ASD Ei header"):
        _parse(_write_tsv(tmp_path, SYNTHETIC_NIST_LIKE_TSV + header + "\n"))


def test_identical_repeated_header_is_allowed(tmp_path: Path) -> None:
    header, first, second = SYNTHETIC_NIST_LIKE_TSV.splitlines()
    raw = _write_tsv(tmp_path, "\n".join([header, first, "", header, second]) + "\n")
    assert [item.wavelength_nm for item in _parse(raw).transitions] == [700.0, 710.0]


def test_inspection_returns_coverage_when_no_complete_transitions(tmp_path: Path) -> None:
    incomplete = _cell(SYNTHETIC_NIST_LIKE_TSV, "Aki(s^-1)", "", row=1)
    raw = _write_tsv(
        tmp_path, incomplete.splitlines()[0] + "\n" + incomplete.splitlines()[1] + "\n",
    )
    snapshot, coverage = inspect_nist_asd_tsv(
        raw, species="Ar I", source_version="5.12", access_date=date(2026, 12, 11),
        expected_sha256="sha256:" + hashlib.sha256(raw.read_bytes()).hexdigest(),
    )
    assert snapshot is None
    assert len(coverage) == 1
    assert coverage[0].position is not None
    assert coverage[0].position.wavelength_nm == 700.0
    assert coverage[0].transition_id is None
    assert "Aki(s^-1)" in coverage[0].missing_fields
    with pytest.raises(ValueError, match="no complete NIST ASD transitions"):
        _parse(raw)


@pytest.mark.parametrize("column", ["g_i", "g_k"])
@pytest.mark.parametrize(
    "value",
    [
        "3.5",
        "5.9",
        "3.0000000000000001",
        "2.9999999999999999",
        "0",
        "-1",
        "NaN",
        "Inf",
        "-Infinity",
        "1e999",
    ],
)
def test_degeneracy_must_be_finite_positive_integer(
    tmp_path: Path, column: str, value: str
) -> None:
    raw = _write_tsv(tmp_path, _cell(SYNTHETIC_NIST_LIKE_TSV, column, value))
    with pytest.raises(ValueError, match="finite"):
        _parse(raw)


def test_integral_degeneracy_is_not_reinterpreted(tmp_path: Path) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "g_i", "3.0")
    text = _cell(text, "g_k", "5e0")
    changed = _parse(_write_tsv(tmp_path, text))
    original = _parse(_write_tsv(tmp_path))
    assert changed.levels == original.levels
    assert changed.transitions == original.transitions


@pytest.mark.parametrize("value", ["1e999", "-1e999", "NaN", "Inf", "-Infinity"])
def test_number_rejects_nonfinite_values(value: str) -> None:
    with pytest.raises(ValueError, match="number must be finite"):
        nist._number(value)


@pytest.mark.parametrize(
    "column", ["obs_wl_air(nm)", "ritz_wl_air(nm)", "Aki(s^-1)", "Ei(eV)", "Ek(eV)", "intens"]
)
def test_numeric_overflow_in_record_rejected(tmp_path: Path, column: str) -> None:
    raw = _write_tsv(tmp_path, _cell(SYNTHETIC_NIST_LIKE_TSV, column, "1e999"))
    with pytest.raises(ValueError, match="number must be finite"):
        _parse(raw)


@pytest.mark.parametrize(
    ("text", "expected"), [("[700.0]", 700.0), ("(700.1)", 700.1), ("=2e6", 2e6), ("", None)]
)
def test_number_preserves_supported_annotations(text: str, expected: float | None) -> None:
    assert nist._number(text) == expected


@pytest.mark.parametrize(
    "column",
    [
        "Aki(s^-1)",
        "Ei(eV)",
        "Ek(eV)",
        "g_i",
        "g_k",
        "conf_i",
        "conf_k",
        "term_i",
        "term_k",
        "J_i",
        "J_k",
    ],
)
def test_incomplete_records_are_still_filtered(tmp_path: Path, column: str) -> None:
    raw = _write_tsv(tmp_path, _cell(SYNTHETIC_NIST_LIKE_TSV, column, ""))
    snapshot = _parse(raw)
    assert [item.wavelength_nm for item in snapshot.transitions] == [710.0]
    assert len(snapshot.levels) == 2


def test_missing_wavelengths_and_short_records_are_filtered(tmp_path: Path) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "obs_wl_air(nm)", "")
    text = _cell(text, "ritz_wl_air(nm)", "")
    text = "Synthetic export preamble\n\n" + text + "720.0\t720.1\n"
    snapshot = _parse(_write_tsv(tmp_path, text))
    assert [item.wavelength_nm for item in snapshot.transitions] == [710.0]


def test_no_complete_matching_transitions_still_rejected(tmp_path: Path) -> None:
    text = _cell(SYNTHETIC_NIST_LIKE_TSV, "Aki(s^-1)", "")
    text = _cell(text, "Aki(s^-1)", "", row=2)
    with pytest.raises(ValueError, match="no complete NIST ASD transitions"):
        _parse(_write_tsv(tmp_path, text))


def _shared_levels_tsv() -> str:
    header, first, _ = SYNTHETIC_NIST_LIKE_TSV.splitlines()
    text = "\n".join([header, first, first]) + "\n"
    text = _cell(text, "obs_wl_air(nm)", "705.0", row=2)
    return _cell(text, "ritz_wl_air(nm)", "705.1", row=2)


def test_consistent_shared_levels_are_deduplicated(tmp_path: Path) -> None:
    snapshot = _parse(_write_tsv(tmp_path, _shared_levels_tsv()))
    assert len(snapshot.levels) == 2
    assert len(snapshot.transitions) == 2
    first, second = snapshot.transitions
    assert first.lower_level_id == second.lower_level_id
    assert first.upper_level_id == second.upper_level_id


@pytest.mark.parametrize("column", ["g_i", "g_k"])
def test_same_level_id_with_conflicting_degeneracy_rejected(tmp_path: Path, column: str) -> None:
    text = _cell(_shared_levels_tsv(), column, "7", row=2)
    with pytest.raises(ValueError, match="conflicting degeneracy.*level ID"):
        _parse(_write_tsv(tmp_path, text))


@pytest.mark.parametrize(
    ("column", "attribute"),
    [
        ("conf_i", "configuration"),
        ("conf_k", "configuration"),
        ("term_i", "term"),
        ("term_k", "term"),
        ("J_i", "j_value"),
        ("J_k", "j_value"),
    ],
)
def test_same_level_id_with_conflicting_identity_attributes_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, column: str, attribute: str
) -> None:
    # Force a stable-ID collision without changing the production identity algorithm.
    def colliding_id(
        configuration: str,
        term: str,
        j_value: str,
        energy_eV: float,
        *,
        species_slug: str = "ar_i",
    ) -> str:
        return f"synthetic-level-{energy_eV:g}"

    monkeypatch.setattr(nist, "_stable_level_id", colliding_id)
    text = _cell(_shared_levels_tsv(), column, "different", row=2)
    with pytest.raises(ValueError, match=f"conflicting {attribute}.*level ID"):
        _parse(_write_tsv(tmp_path, text))
