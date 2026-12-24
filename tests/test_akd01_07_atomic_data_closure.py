"""AKD-01..AKD-09 atomic data closure tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from scripts.akd_common import write_csv, write_json
from scripts.akd_open_adas_research import (
    load_nist_ar_ii_states,
    map_cllike_terms_to_nist,
    map_ssh42_levels_to_nist,
    parse_adf04_research,
    parse_adf11_research,
)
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
from scripts.run_akd12_local_data_intake_closure import GAP_CLASSIFICATION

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
    assert record["file_count"] == 8
    assert record["total_bytes"] == 84837358
    assert record["validation"]["production_admission"] is False
    assert all(item["tracked_in_release"] is False for item in record["files"])
    assert all(len(item["sha256"]) == 64 for item in record["files"])
    for item in record["files"]:
        raw_path = ROOT / item["path"]
        if raw_path.is_file():
            assert raw_path.stat().st_size == item["bytes"]
            assert hashlib.sha256(raw_path.read_bytes()).hexdigest() == item["sha256"]


def test_open_adas_research_parsers_synthetic() -> None:
    adf04_text = "\n".join([
        "Ar+ 1        18         2        222848.3(3P)",
        "    1     3p5(2P)       (2)1( 2.5)               0.0   {1}1.00",
        "    2     3s3p6(2S)     (2)0( 0.5)          108721.0   {X}",
        "   -1",
        " 2.00    3       4.00+03 8.00+03",
        "   2   1 1.18+08 1.92+00 1.95+00 1.20-01",
        "  -1",
        "  -1  -1",
        "C synthetic end",
    ])
    adf04 = parse_adf04_research(
        adf04_text, filename="synthetic.dat", source_sha256="0" * 64
    )
    assert adf04.symbol == "Ar+"
    assert len(adf04.levels) == 2
    assert len(adf04.transitions) == 1
    assert adf04.temperatures_K == (4000.0, 8000.0)
    assert adf04.transitions[0].effective_collision_strengths == (1.92, 1.95)
    assert adf04.transitions[0].bethe_limit == 0.12
    assert adf04.production_admission is False
    adf11_text = "\n".join([
        "   2   2   2    1    2     /SYNTHETIC /X  ADF11",
        " -------------------------------------------------------------------------------",
        "  10.00000  11.00000",
        "    .00000   1.00000",
        " --------------------/ IPRT= 1  / IGRD= 1  /IONIS   / Z1= 1   / DATE= 01.01.00",
        " -1.0 -2.0",
        " -3.0 -4.0",
        " --------------------/ IPRT= 1  / IGRD= 1  /IONIS   / Z1= 2   / DATE= 01.01.00",
        " -5.0 -6.0",
        " -7.0 -8.0",
    ])
    adf11 = parse_adf11_research(
        adf11_text, filename="synthetic11.dat", source_sha256="0" * 64
    )
    assert len(adf11.blocks) == 2
    assert adf11.blocks[0].kind == "IONIS"
    assert adf11.blocks[0].log10_coefficients == ((-1.0, -2.0), (-3.0, -4.0))
    assert adf11.effective_coefficient_only is True
    assert adf11.state_resolved_decomposition_allowed is False
    assert adf11.production_admission is False


def test_open_adas_research_real_files_if_present() -> None:
    raw_dir = ROOT / "data/raw/open_adas"
    required = [
        raw_dir / name
        for name in (
            "cllike_dcg07_ar1.dat",
            "ssh42_cs_ic_ar1.dat",
            "scd89_ar.dat",
            "acd89_ar.dat",
            "szd97_ar_ar1.dat",
        )
    ]
    nist_path = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
    if not all(path.is_file() for path in required + [nist_path]):
        pytest.skip("local OPEN-ADAS or NIST Ar II raw files are not present")
    cllike = parse_adf04_research(
        required[0].read_text(encoding="utf-8", errors="replace"),
        filename=required[0].name,
        source_sha256="0" * 64,
    )
    ssh42 = parse_adf04_research(
        required[1].read_text(encoding="utf-8", errors="replace"),
        filename=required[1].name,
        source_sha256="0" * 64,
    )
    assert (
        len(cllike.levels),
        len(cllike.transitions),
        len(cllike.temperatures_K),
    ) == (40, 780, 8)
    assert (
        len(ssh42.levels),
        len(ssh42.transitions),
        len(ssh42.temperatures_K),
    ) == (531, 140715, 14)
    assert cllike.transitions[0].bethe_limit is not None
    for path in required[2:4]:
        parsed = parse_adf11_research(
            path.read_text(encoding="utf-8", errors="replace"),
            filename=path.name,
            source_sha256="0" * 64,
        )
        assert len(parsed.blocks) == 18
        assert parsed.density_count == 26 and parsed.temperature_count == 48
        assert all(
            len(row) == 26
            for block in parsed.blocks
            for row in block.log10_coefficients
        )
    adf07 = parse_adf07(
        required[4].read_text(encoding="utf-8", errors="replace")
    )
    assert len(adf07.reactions) == 3
    assert all(
        reaction.initial_charge == 1 and reaction.final_charge == 2
        for reaction in adf07.reactions
    )
    assert all(len(reaction.temperatures_eV) == 24 for reaction in adf07.reactions)
    for name in ("dere07_ar.dat", "ca09_ar.dat"):
        path = raw_dir / name
        if path.is_file():
            stage_table = parse_adf07(
                path.read_text(encoding="utf-8", errors="replace")
            )
            assert len(stage_table.reactions) == 18
            first = stage_table.reactions[0]
            assert (first.initial_charge, first.final_charge) == (0, 1)
    states, info = load_nist_ar_ii_states(nist_path)
    assert info["source_rows"] == 2858
    assert info["unique_state_entries"] == 417
    _, cllike_summary = map_cllike_terms_to_nist(cllike, states)
    assert cllike_summary["mapped_multiplet_groups"] == 40
    assert cllike_summary["within_0.2_eV"] == 40
    _, ssh_summary = map_ssh42_levels_to_nist(ssh42, states)
    assert ssh_summary["unique_adf_identity_keys"] == 394
    assert ssh_summary["duplicate_adf_identity_rows"] == 137
    assert ssh_summary["counts"]["unique_both"] == 108
    assert ssh_summary["counts"]["unique_both_within_0.05_eV"] == 2


def test_akd12_local_data_intake_index_and_gap_policy() -> None:
    assert len(GAP_CLASSIFICATION) == 18
    assert all(
        item["remaining_research_blocker"] in {"none", "source_insufficient"}
        for item in GAP_CLASSIFICATION.values()
    )
    index_path = ROOT / "docs/AKD_LOCAL_DATA_INTAKE_INDEX.json"
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    assert payload["asset_count"] == 17
    assert payload["gap_priority_count"] == 18
    assert payload["production_admission"] is False
    assert len(payload["categories_with_no_research_source_blocker"]) == 8
    assert len(payload["categories_remaining_source_insufficient"]) == 10
    by_id = {item["asset_id"]: item for item in payload["assets"]}
    for asset_id in (
        "open_adas_adf04_cllike",
        "open_adas_adf04_ssh42",
        "open_adas_adf04_ssh42_ar2",
        "open_adas_adf07_szd97",
        "open_adas_adf07_dere07",
        "open_adas_adf07_ca09",
        "open_adas_adf11_scd89",
        "open_adas_adf11_acd89",
    ):
        asset = by_id[asset_id]
        assert asset["authorization_class"] == "owner_authorized_personal_research_only"
        assert asset["redistribution_allowed"] is False
        assert asset["production_admission"] is False
    assert by_id["nist_ar_i_vacuum"]["authorization_class"] == "public_scientific_data_with_review"
    assert (
        by_id["nifs_photoabsorption_ar"]["authorization_class"]
        == "public_scientific_data_with_review"
    )
    assert by_id["nifs_photoabsorption_ar"]["redistribution_allowed"] == "review_required"
    assert by_id["nifs_photoabsorption_ar"]["production_admission"] is False
    assert by_id["lxcat_puech_ar"]["redistribution_allowed"] is False
    assert all(item["production_admission"] is False for item in payload["assets"])
    summary_path = ROOT / payload["run_root"] / "summary.json"
    if summary_path.is_file():
        assert (
            hashlib.sha256(summary_path.read_bytes()).hexdigest()
            == payload["summary_sha256"]
        )
        gap_path = ROOT / payload["run_root"] / "gap_closure_status.csv"
        assert (
            hashlib.sha256(gap_path.read_bytes()).hexdigest()
            == payload["gap_closure_csv_sha256"]
        )


def test_akd13_open_adas_network_intake_assets() -> None:
    record = json.loads(
        (ROOT / "docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json").read_text(
            encoding="utf-8"
        )
    )
    names = {item["filename"] for item in record["files"]}
    assert {"dere07_ar.dat", "ca09_ar.dat", "ssh42_cs_ic_ar2.dat"} <= names
    index = json.loads(
        (ROOT / "docs/AKD_LOCAL_DATA_INTAKE_INDEX.json").read_text(encoding="utf-8")
    )
    asset_ids = {item["asset_id"] for item in index["assets"]}
    assert {
        "open_adas_adf07_dere07",
        "open_adas_adf07_ca09",
        "open_adas_adf04_ssh42_ar2",
    } <= asset_ids
    assert "electron_impact_ionization_ground" in (
        index["categories_with_no_research_source_blocker"]
    )
    assert "ArIII_excitation" in (
        index["categories_with_no_research_source_blocker"]
    )
    gap_path = ROOT / index["run_root"] / "gap_closure_status.csv"
    if gap_path.is_file():
        assert hashlib.sha256(gap_path.read_bytes()).hexdigest() == (
            index["gap_closure_csv_sha256"]
        )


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
