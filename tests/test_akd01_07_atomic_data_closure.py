"""AKD-01..AKD-09 atomic data closure tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from scripts.akd_common import write_csv, write_json
from scripts.run_akd01_03_audit import _parity
from scripts.run_akd04_07_validation import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _line_radiances,
    _sha_manifest,
    build_public_dataset,
    solve_dataset,
)
from scripts.run_akd04_fac_summary import _parse_levels, _parse_rate_table
from scripts.run_akd08_key_data_curation import _curate_ar_iii

ROOT = Path(__file__).resolve().parents[1]


def test_common_writers_and_parity(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample.csv"
    write_csv(csv_path, [{"a": 1, "b": "x"}])
    assert csv_path.read_text(encoding="utf-8").strip().splitlines() == ["a,b", "1,x"]
    json_path = tmp_path / "sample.json"
    write_json(json_path, {"ok": True})
    assert '"ok": true' in json_path.read_text(encoding="utf-8")
    assert _parity("3s2.3p6") == "even"
    assert _parity("3s2.3p5.4s") == "odd"


def test_public_dataset_matches_m2_and_is_not_admitted() -> None:
    required = ROOT / "data/raw/lxcat_puech_ar_complete_20260911.txt"
    if not required.is_file():
        pytest.skip("local restricted LXCat export is not present in this checkout")
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    dataset, audit = build_public_dataset(loaded, _sha_manifest())
    assert len(dataset.snapshot.levels) == 15
    assert len(dataset.snapshot.transitions) == 31
    assert len(dataset.processes) == 108
    assert audit["public_pairs"] == 54
    assert audit["admitted_for_production"] is False
    assert dataset.origin == "external"
    solved = solve_dataset(
        dataset, electron_temperature_eV=REFERENCE_TE,
        electron_density_m3=REFERENCE_NE, total_argon_m3=REFERENCE_TOTAL_AR,
    )
    assert solved["relative_residual"] < 1e-9
    assert np.isclose(sum(solved["population_m3"]), REFERENCE_TOTAL_AR, rtol=1e-10)
    lines = _line_radiances(dataset, solved["state_ids"], solved["population_m3"])
    assert any("ar-i-transition-" in key and value > 0 for key, value in lines.items())


def test_fac_level_parser(tmp_path: Path) -> None:
    path = tmp_path / "sample.lev"
    path.write_text(
        "FAC 1.1.5\n  ILEV  IBASE    ENERGY       P   VNL         2J\n"
        "     0     -1  0.00000000E+00 1   301          3 1*2.2*8.3*7 3p5\n"
        "     1     -1  1.78100473E-01 1   301          1 1*2.2*8.3*7 3p5\n",
        encoding="utf-8",
    )
    levels = _parse_levels(path)
    assert len(levels) == 2
    assert levels[0]["energy_eV"] == 0.0
    assert levels[1]["degeneracy"] == 2
    assert levels[1]["parity"] == "odd"


def test_fac_pfac_rate_table_parser(tmp_path: Path) -> None:
    path = tmp_path / "sample.cer"
    path.write_text(
        "#     0\t 3\t    2\t 5\t 1.5800E+01\t    2\t1\n"
        " 1.00000000E+00\t 3.3885E-01\t 8.9622E-06\t 3.5356E-03\t 9.3512E-08\n"
        " 2.00000000E+00\t 3.2211E-01\t 1.6576E-02\t 3.6383E-03\t 1.8723E-04\n",
        encoding="utf-8",
    )
    blocks = _parse_rate_table(path)
    assert len(blocks) == 1
    assert blocks[0]["lower_index"] == 0
    assert blocks[0]["upper_index"] == 2
    assert len(blocks[0]["rows"]) == 2


def test_key_data_index_tracks_curated_ar_lines() -> None:
    index_path = ROOT / "docs/AKD_KEY_DATA_INDEX.json"
    assert index_path.is_file()
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    files = payload["files"]
    assert files["akd_ar_iii_nist_key_lines.csv"]["rows"] == 105
    assert files["akd_ar_iii_boundary_states.csv"]["rows"] == 62
    assert files["akd_ar_i_key_lines.csv"]["rows"] == 29
    assert files["akd_ar_ii_nist_key_lines.csv"]["rows"] == 120
    assert files["akd_key_gap_priorities.csv"]["rows"] == 18
    raw_sha = payload["sources"]["NIST_ArIII"]["raw_sha256"]
    assert len(raw_sha) == 64 and all(ch in "0123456789abcdef" for ch in raw_sha)
    manifest = ROOT / payload["sources"]["NIST_ArIII"]["manifest"]
    assert manifest.is_file()
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == (
        payload["sources"]["NIST_ArIII"]["manifest_sha256"]
    )
    assert payload["no_fabrication"] is True
    assert len(payload["known_gaps"]) >= 3


def test_open_adas_personal_use_record_matches_manifest() -> None:
    record_path = ROOT / "docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    manifest_path = ROOT / record["manifest"]
    assert manifest_path.is_file()
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == record["manifest_sha256"]
    assert record["file_count"] == 5
    assert record["total_bytes"] == 19295498
    assert record["validation"]["production_admission"] is False
    assert all(item["tracked_in_release"] is False for item in record["files"])
    assert all(len(item["sha256"]) == 64 for item in record["files"])
    for item in record["files"]:
        raw_path = ROOT / item["path"]
        if raw_path.is_file():
            assert raw_path.stat().st_size == item["bytes"]
            assert hashlib.sha256(raw_path.read_bytes()).hexdigest() == item["sha256"]


def test_ar_iii_curation_preserves_excited_ground_configuration_energy() -> None:
    rows = [{
        "obs_wl_vac(nm)": "302.48607", "ritz_wl_vac(nm)": "", "intens": "1", "Aki(s^-1)": "2.6e+08",
        "Ei(eV)": "0.0", "Ek(eV)": "1.737019",
        "conf_i": "3s2.3p4", "term_i": "3P", "J_i": "2", "g_i": "5",
        "conf_k": "3s2.3p4", "term_k": "1D", "J_k": "2", "g_k": "5",
        "Type": "", "line_ref": "synthetic-test",
    }]
    lines, states, summary = _curate_ar_iii(rows, "0" * 64)
    assert len(lines) == 1 and summary["unique_states_in_visible_or_ground"] == 2
    excited = [state for state in states if state["term"] == "1D" and state["j"] == "2"]
    assert len(excited) == 1
    assert excited[0]["energy_eV"] == 1.737019
    assert sum(1 for state in states if float(state["energy_eV"]) == 0.0) == 1
