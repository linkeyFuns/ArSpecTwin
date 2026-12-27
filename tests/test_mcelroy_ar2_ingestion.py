# ruff: noqa: E501
"""McElroy 2024 Ar II ADF04 ITYP=3 ingestion, signed-limit parsing, SI conversion and audit invariants."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from arspectwin.atomic.adf_parsers import (
    fixed_configuration_key,
    fixed_configuration_parity,
    parse_adf04_fixed_ityp3,
)
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.models import AssetRecord, FileIdentity
from arspectwin.atomic.data_hub.registry import SourceRegistry, sha256_file
from arspectwin.atomic.kinetic_adapters import (
    KELVIN_TO_EV,
    adf04_fixed_rate_processes_from_parsed,
)
from arspectwin.simulate.cr_model_registry import get_model_entry, load_registry, match_condition

ROOT = Path(__file__).resolve().parents[1]
RAW_DAT = ROOT / "data/raw/mcelroy_ar2_2024/ar_ii_correct_bp_3.dat"
EXPECTED_SHA = "2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100"


def _level_line(index: int, config: str, coupling: str, energy_cm1: float) -> str:
    return f"{index:5d} {config:<18s}{coupling:>12s}{energy_cm1:20.4f}"


def _transition_line(upper: int, lower: int, fields: tuple[str, ...]) -> str:
    return f"{upper:4d}{lower:4d}" + "".join(f"{field:>8s}" for field in fields)


def _synthetic_fixed_text(*, extra_equal_energy: bool = False) -> str:
    lines = [
        "Ar+ 1        18         2        222848.(3P)",
        _level_line(1, "3s23p5(2P)", "(2)1( 1.5)", 0.0),
        _level_line(2, "3s23p5(2P)", "(2)1( 0.5)", 1431.6328),
        _level_line(3, "3s3p6(2S)", "(2)0( 0.5)", 108721.5716),
    ]
    if extra_equal_energy:
        lines.append(_level_line(4, "3s23p5(2P)", "(2)1( 0.5)", 108721.5716))
    lines.append("   -1")
    lines.append(" 2.00    3 1.00+04 2.00+04")
    # The positive Upsilon field is 8 chars and the signed limit "-1.53+03" is also 8 chars,
    # so the concatenated line has no whitespace between them; only fixed slicing preserves the sign.
    lines.append(_transition_line(2, 1, ("5.27-02", "3.50+00", "2.00+00", "-1.53+03")))
    lines.append(_transition_line(3, 1, ("1.32+08", "2.00+00", "1.50+00", "1.50+02")))
    if extra_equal_energy:
        lines.append(_transition_line(4, 3, ("0.00+00", "1.00+00", "1.00+00", "1.00+02")))
    lines.append("  -1")
    lines.append(" -1 -1")
    lines.append("C trailing comment")
    return "\n".join(lines) + "\n"


def _synthetic_asset(path: Path) -> AssetRecord:
    return AssetRecord(
        asset_id="mcelroy_synthetic_bp",
        name="synthetic McElroy-style ADF04",
        source="unit-test fixture",
        version="synthetic",
        reference="DOI 10.1016/j.jqsrt.2024.109080",
        species=("ArII",),
        charge_states=(1,),
        category="mixed",
        process_types=("levels", "excitation", "deexcitation"),
        applicability={"temperature_K": [10000.0, 20000.0]},
        files=(
            FileIdentity(
                path=path.name,
                role="raw_source",
                bytes=path.stat().st_size,
                sha256=sha256_file(path),
                exists=True,
                layer="raw_source",
            ),
        ),
        upstream_ids=(),
        derived_from=(),
        review_status="machine_parsed_pending_human_review",
        limitations=("synthetic fixture only",),
        license_status="author_authorized_commercial_and_noncommercial_citation_required",
        authorization_class="author_authorized_commercial_and_noncommercial_citation_required",
        redistribution_allowed="authorized_commercial_and_noncommercial_with_citation",
        production_admission=False,
        quality_state="pending_verification",
        layer="raw_source",
    )


def test_fixed_column_parser_preserves_signed_limit_and_fixed_fields() -> None:
    text = _synthetic_fixed_text()
    assert " 2.00+00-1.53+03" in text
    dataset = parse_adf04_fixed_ityp3(text, filename="synthetic.dat", source_sha256="abc")
    assert dataset.ityp == 3 and dataset.ion_charge == 1 and dataset.nuclear_charge == 18
    assert dataset.header_note == "222848.(3P)"
    assert dataset.ionisation_potential_cm1 == 222848.0
    assert dataset.temperatures_K == (10000.0, 20000.0)
    assert len(dataset.levels) == 3
    assert dataset.levels[0].configuration == "3s23p5(2P)"
    assert fixed_configuration_key(dataset.levels[0].configuration) == "3s23p5"
    assert fixed_configuration_parity(dataset.levels[0].configuration) == "odd"
    assert dataset.levels[2].term == "2S" and dataset.levels[2].parity == "even"
    assert dataset.levels[0].two_j == 3 and dataset.levels[0].degeneracy == 4
    assert dataset.levels[1].two_j == 1 and dataset.levels[1].degeneracy == 2
    gap_eV = dataset.levels[1].excitation_energy_eV - dataset.levels[0].excitation_energy_eV
    assert math.isclose(gap_eV, 0.1774998451, rel_tol=0.0, abs_tol=1e-9)
    first, second = dataset.transitions
    assert (first.upper_index, first.lower_index) == (2, 1)
    assert first.einstein_a_s == pytest.approx(0.0527, abs=1e-12)
    assert first.effective_collision_strengths == (3.5, 2.0)
    assert len(first.effective_collision_strengths) == 2
    assert first.born_bethe_limit == -1530.0
    assert first.born_bethe_limit_raw == "-1.53+03"
    assert (second.upper_index, second.lower_index) == (3, 1)
    assert second.born_bethe_limit == 150.0
    assert second.born_bethe_limit_raw == "1.50+02"


def test_fixed_column_parser_rejects_short_line_and_non_ityp3() -> None:
    text = _synthetic_fixed_text()
    short = text.replace(_transition_line(2, 1, ("5.27-02", "3.50+00", "2.00+00", "-1.53+03")), "   2   1 5.27-02")
    with pytest.raises(ValueError, match="fixed 184 columns"):
        parse_adf04_fixed_ityp3(short, filename="short.dat", source_sha256="abc")
    bad_ityp = text.replace(" 2.00    3 1.00+04 2.00+04", " 2.00    2 1.00+04 2.00+04")
    with pytest.raises(ValueError, match="ITYP=2"):
        parse_adf04_fixed_ityp3(bad_ityp, filename="ityp.dat", source_sha256="abc")


def test_fixed_adapter_preserves_raw_semantics_without_cross_sections(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.dat"
    path.write_text(_synthetic_fixed_text(), encoding="utf-8")
    bundle = parse_asset(tmp_path, _synthetic_asset(path))
    assert bundle.summary.adapter == "mcelroy_ar2_adf04_fixed"
    assert bundle.summary.levels == 3 and bundle.summary.transitions == 2
    assert bundle.summary.records == 5 and bundle.summary.processes == 0
    assert len(bundle.levels) == 3 and len(bundle.collision_strengths) == 2
    assert len(bundle.cross_sections) == 0
    assert bundle.levels[0].level_id == "mcelroy_synthetic_bp:L001"
    assert bundle.levels[0].species == "ArII" and bundle.levels[0].charge == 1
    assert bundle.levels[0].j_value == "3/2" and bundle.levels[0].degeneracy == 4
    strength = bundle.collision_strengths[0]
    assert strength.temperature_grid_K == (10000.0, 20000.0)
    assert strength.effective_collision_strengths == (3.5, 2.0)
    assert strength.born_bethe_limit == -1530.0
    assert "Upsilon" in strength.source_unit
    assert bundle.summary.grids["born_bethe_limit_negative_count"] == 1
    assert bundle.summary.grids["born_bethe_limit_positive_count"] == 1
    assert bundle.summary.grids["positive_upsilon_count"] == 4


def test_fixed_upsilon_to_si_rates_and_equal_energy_audit() -> None:
    parsed = parse_adf04_fixed_ityp3(
        _synthetic_fixed_text(extra_equal_energy=True), filename="synthetic.dat", source_sha256="abc"
    )
    te_grid = (10000.0 * KELVIN_TO_EV, 20000.0 * KELVIN_TO_EV)
    endpoints = {1: "g", 2: "fs", 3: "up", 4: "eq"}
    degeneracies = {1: 4, 2: 2, 3: 2, 4: 2}
    processes, audit = adf04_fixed_rate_processes_from_parsed(
        parsed,
        endpoints_by_index=endpoints,
        source_id="mcelroy-test",
        temperature_grid_eV=te_grid,
        process_id_prefix="mcelroy-test",
        lower_energies_target_eV={1: 0.0, 2: 0.1774998451, 3: 13.475, 4: 13.475},
        target_degeneracies=degeneracies,
    )
    assert audit["converted_pairs"] == 2 and len(processes) == 4
    assert audit["skipped_zero_gap_pairs"] == 1
    assert audit["skipped_unmapped_transitions"] == 0
    assert audit["equal_or_reversed_energy_pairs"][0]["source_upper_index"] == 4
    assert audit["equal_or_reversed_energy_pairs"][0]["source_lower_index"] == 3
    assert audit["max_detailed_balance_relative_error"] < 1e-12
    assert audit["upsilon_or_bethe_treated_as_cross_section"] is False
    assert audit["units"] == "m3/s"
    assert all(p.quantity == "maxwellian_rate" and p.unit == "m3/s" for p in processes)
    assert all(p.from_level_id != "eq" and p.to_level_id != "eq" for p in processes)
    by_id = {p.process_id: p for p in processes}
    exc = by_id["mcelroy-test:exc:g->fs"]
    deexc = by_id["mcelroy-test:deexc:fs->g"]
    gap = 1431.6328 * 1.239841984e-4
    expected_exc = 8.629e-6 * 3.5 / (4.0 * math.sqrt(10000.0)) * math.exp(-gap / te_grid[0]) * 1e-6
    assert exc.values[0] == pytest.approx(expected_exc, rel=1e-12)
    assert exc.values[0] == pytest.approx(6.1448677055e-14, rel=1e-3)
    assert deexc.values[0] == pytest.approx(1.510075e-13, rel=1e-3)
    assert deexc.values[0] / exc.values[0] == pytest.approx((4.0 / 2.0) * math.exp(gap / te_grid[0]), rel=1e-12)
    assert max(max(p.values) for p in processes) < 1.0
    with pytest.raises(ValueError, match="outside native ADF04 grid"):
        adf04_fixed_rate_processes_from_parsed(
            parsed, endpoints_by_index=endpoints, source_id="mcelroy-test",
            temperature_grid_eV=(100.0, 200.0), target_degeneracies=degeneracies,
        )
    with pytest.raises(ValueError, match="degeneracy mismatch"):
        adf04_fixed_rate_processes_from_parsed(
            parsed, endpoints_by_index=endpoints, source_id="mcelroy-test",
            temperature_grid_eV=te_grid, target_degeneracies={1: 3, 2: 2, 3: 2, 4: 2},
        )


def test_mcelroy_registry_metadata_portable() -> None:
    registry = SourceRegistry(ROOT)
    asset = registry.get("mcelroy_ar2_2024_correct_bp_3")
    assert "10.1016/j.jqsrt.2024.109080" in asset.reference
    assert "commercial and non-commercial" in asset.reference
    assert "2026-12-27" in asset.reference
    assert asset.license_status == "author_authorized_commercial_and_noncommercial_citation_required"
    assert asset.redistribution_allowed == "authorized_commercial_and_noncommercial_with_citation"
    assert asset.production_admission is False and asset.layer == "raw_source"
    assert asset.category == "mixed"
    assert "effective_collision_strength" in asset.process_types
    assert any("not a cross section" in item for item in asset.limitations)


def test_mcelroy_source_and_mapping_summaries_if_present() -> None:
    source_path = ROOT / "docs/MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json"
    mapping_path = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
    if not source_path.is_file() or not mapping_path.is_file():
        pytest.skip("McElroy audit summaries not generated yet")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    assert source["status"] == "PASS_RESEARCH_CANDIDATE" and all(source["checks"].values())
    assert source["raw"]["sha256"] == EXPECTED_SHA
    assert source["parser"]["level_count"] == 250
    assert source["parser"]["transition_count"] == 31125
    assert source["parser"]["temperature_count"] == 20
    assert source["parser"]["positive_upsilon_count"] == 622500
    assert source["parser"]["negative_limit_count"] == 8101
    assert source["parser"]["positive_limit_count"] == 22846
    assert source["parser"]["zero_limit_count"] == 178
    assert source["parser"]["tiny_a_le_1e-20_count"] == 6662
    assert source["parser"]["equal_or_reversed_energy_pair_count"] == 7
    assert source["parser"]["max_native_detailed_balance_relative_error"] < 1e-12
    hand = source["hand_check_10000K"]
    assert hand["expected_A"] == 0.0527 and hand["A_s-1"] == pytest.approx(0.0527, abs=1e-12)
    assert hand["upsilon"] == pytest.approx(3.50, abs=1e-12)
    assert hand["delta_E_eV"] == pytest.approx(0.17750, abs=1e-5)
    assert hand["k_exc_m3_s"] == pytest.approx(6.145e-14, rel=1e-4)
    assert hand["k_deexc_m3_s"] == pytest.approx(1.510e-13, rel=1e-4)
    assert source["colradpy_crosscheck"]["colradpy_available"] is True
    assert source["colradpy_crosscheck"]["levels_match"] is True
    assert source["colradpy_crosscheck"]["upsilon_max_abs_diff"] == 0.0
    assert source["colradpy_crosscheck"]["limit_sign_mismatch_count"] == 8101
    assert mapping["status"] == "PASS_RESEARCH_CANDIDATE" and all(mapping["checks"].values())
    assert mapping["source_sha256"] == EXPECTED_SHA
    assert len(mapping["mapping_rows"]) == 45
    assert len({row["state_id"] for row in mapping["mapping_rows"]}) == 45
    assert len({row["mcelroy_index"] for row in mapping["mapping_rows"]}) == 45
    assert all(row["sequence_index_matching_used"] is False for row in mapping["mapping_rows"])
    assert all(row["model_degeneracy"] == row["mcelroy_degeneracy"] for row in mapping["mapping_rows"])
    assert len(mapping["ambiguity_evidence"]) == 6
    assert mapping["source_a_comparison"]["overlap_with_mcelroy_count"] == 182
    assert mapping["source_a_comparison"]["nist_priority_kept_count"] == 182
    assert mapping["source_a_comparison"]["missing_in_mcelroy"] == []
    for path in (source_path, mapping_path):
        assert path.stat().st_size < 1_000_000


@pytest.mark.local_raw_data
def test_mcelroy_raw_file_parse_local() -> None:
    if not RAW_DAT.is_file():
        pytest.skip("local McElroy raw DAT file not present")
    digest = sha256_file(RAW_DAT)
    assert digest == EXPECTED_SHA
    assert RAW_DAT.stat().st_size == 5772799
    dataset = parse_adf04_fixed_ityp3(
        RAW_DAT.read_text(encoding="utf-8", errors="replace"),
        filename=RAW_DAT.name,
        source_sha256=digest,
    )
    assert len(dataset.levels) == 250
    assert len(dataset.transitions) == 31125
    assert len(dataset.temperatures_K) == 20
    assert sum(1 for t in dataset.transitions for v in t.effective_collision_strengths if v > 0) == 622500
    assert sum(1 for t in dataset.transitions if t.born_bethe_limit < 0) == 8101
    first = next(t for t in dataset.transitions if t.upper_index == 2 and t.lower_index == 1)
    assert first.born_bethe_limit == pytest.approx(0.9, abs=1e-12)
    assert first.born_bethe_limit_raw == "9.00-01"
    assert first.einstein_a_s == pytest.approx(0.0527, abs=1e-12)
    assert first.effective_collision_strengths[1] == pytest.approx(3.50, abs=1e-12)  # 10000 K
    registry = SourceRegistry(ROOT)
    asset = registry.get("mcelroy_ar2_2024_correct_bp_3")
    raw_file = asset.files[0]
    assert raw_file.exists is True and raw_file.sha256 == EXPECTED_SHA
    assert raw_file.bytes == 5772799


def test_mcelroy_source_record_fields_are_complete() -> None:
    payload: dict[str, Any] = json.loads((ROOT / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json").read_text(encoding="utf-8"))
    assert payload["doi"] == "10.1016/j.jqsrt.2024.109080"
    assert "commercial and non-commercial" in payload["authorization_scope"]
    assert payload["authorization_date"] == "2026-12-27"
    assert "original correspondence date was not separately supplied" in payload["authorization_date_basis"]
    assert payload["raw_file"]["sha256"] == EXPECTED_SHA
    assert payload["raw_file"]["bytes"] == 5772799
    assert payload["raw_file"]["expected_counts"] == {
        "levels": 250, "transitions": 31125, "temperatures": 20, "positive_upsilon": 622500,
    }
    assert payload["production_admission"] is False


def test_mcelroy_single_factor_summary_if_present() -> None:
    path = ROOT / "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json"
    if not path.is_file():
        pytest.skip("McElroy single-factor summary not generated yet")
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["research_only"] is True and summary["production_admission"] is False
    assert summary["source"]["raw_sha256"] == EXPECTED_SHA
    assert summary["source"]["doi"] == "10.1016/j.jqsrt.2024.109080"
    replacement = summary["replacement"]
    assert replacement["removed_old_internal_processes"] == 1962
    assert replacement["removed_source_counts"] == {"openadas-adf04-ssh42": 1962}
    assert replacement["added_mcelroy_processes"] == 1980
    assert replacement["base_process_count"] == 260071
    assert replacement["new_process_count"] == 260089
    assert replacement["base_transition_count"] == replacement["new_transition_count"]
    assert replacement["nist_transitions_kept_unchanged"] is True
    model = summary["model"]
    assert model["level_count"] == 560 and model["process_count"] == 260089
    assert len(model["dataset_sha256"]) == 64
    audit = summary["conversion_audit"]
    assert audit["converted_pairs"] == 990 and audit["max_detailed_balance_relative_error"] < 1e-12
    assert audit["upsilon_or_bethe_treated_as_cross_section"] is False
    assert len(summary["conditions"]) == 12
    assert {row["condition"] for row in summary["conditions"]} == {
        f"fixed_Te{t}_ne{n}" for t in ("1", "1.5", "2") for n in ("1e+16", "1e+17", "1e+18")
    } | {"quasineutral_Te1", "quasineutral_Te1.5", "quasineutral_Te2"}
    for row in summary["conditions"]:
        assert set(row["base_fractions"]) == {"ArI", "ArII", "ArIII"}
        assert set(row["new_fractions"]) == {"ArI", "ArII", "ArIII"}
        assert row["key_ArII_line_count"] > 0
        assert row["key_ratio_ArII_480p74_over_434p93"]["base"] is not None
        assert row["key_ratio_ArII_480p74_over_434p93"]["new"] is not None
    assert len(summary["transients"]) == 2
    for transient in summary["transients"].values():
        assert transient["mass_error_new"] < 1e-8
        assert transient["final_vs_steady_ArI_difference_new"] < 1e-3
    assert path.stat().st_size < 1_000_000


def test_mcelroy_250_state_comparison_summary_if_present() -> None:
    path = ROOT / "docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json"
    if not path.is_file():
        pytest.skip("McElroy 250-state comparison summary not generated yet")
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["unified_model_candidate"] is False
    assert summary["promotion_decision"] == "NOT_PROMOTED_INTERNAL_COMPARISON_ONLY_CROSS_CHARGE_FOR_205_NEW_STATES_UNCLOSED"
    assert "not zero-filled" in summary["cross_charge_closure_statement"]
    assert summary["model_250"]["level_count"] == 250
    assert summary["model_250"]["process_count"] == 2 * (31125 - 7)
    assert summary["model_45_internal"]["level_count"] == 45
    assert summary["model_45_internal"]["process_count"] == 1980
    assert summary["model_45_internal"]["transition_count"] == 990
    assert summary["conversion_250"]["converted_pairs"] == 31118
    assert summary["conversion_250"]["skipped_zero_gap_pairs"] == 7
    assert summary["conversion_250"]["max_detailed_balance_relative_error"] < 1e-12
    assert summary["conversion_45"]["converted_pairs"] == 990
    assert summary["equal_energy_pairs_skipped_250"] == 7
    assert summary["nist_priority_audit"]["matched_priority_pairs"] >= 182
    assert len(summary["conditions"]) == 12
    for row in summary["conditions"]:
        assert row["solver_acceptance_45"]["full_matrix_residual_ok"] is True
        assert row["solver_acceptance_250"]["full_matrix_residual_ok"] is True
        assert row["ground_fraction_45"] > 0 and row["ground_fraction_250"] > 0
        assert row["key_line_ratio_ArII_480p74_over_434p93_45"] is not None
        assert row["key_line_ratio_ArII_480p74_over_434p93_250"] is not None
    assert path.stat().st_size < 1_000_000


@pytest.mark.local_processed_data
def test_mcelroy_models_local_if_present() -> None:
    for summary_name, model_key in (
        ("docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json", "model"),
        ("docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json", "model_250"),
        ("docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json", "model_45_internal"),
    ):
        summary_path = ROOT / summary_name
        if not summary_path.is_file():
            pytest.skip(f"{summary_name} not generated yet")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        info = summary[model_key]
        model_path = ROOT / info["dataset_path"]
        if not model_path.is_file():
            pytest.skip(f"local McElroy model missing: {info['dataset_path']}")
        assert sha256_file(model_path) == info["dataset_sha256"]


def test_mcelroy_release_summary_manifest_and_report_if_present() -> None:
    summary_path = ROOT / "docs/MCELROY_2024_AR2_RELEASE_SUMMARY.json"
    manifest_path = ROOT / "docs/MCELROY_2024_AR2_ASSET_MANIFEST.json"
    if not summary_path.is_file() or not manifest_path.is_file():
        pytest.skip("McElroy release summaries not generated yet")
    s = json.loads(summary_path.read_text(encoding="utf-8"))
    am = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert s["status"] == "PASS_RESEARCH_CANDIDATE" and all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["model_id"] == "crv13_mcelroy45_explicit_560"
    assert s["role"] == "explicit_research_candidate"
    assert s["dataset_sha256"] == "19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477"
    assert s["level_count"] == 560 and s["process_count"] == 260089 and s["transition_count"] == 86260
    assert s["default_model_decision"] == "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE"
    assert s["unified_model_status"] == "EXPLICIT_RESEARCH_CANDIDATE_ONLY_DEFAULT_CRV12_UNCHANGED"
    assert s["comparison_250_unified_candidate"] is False
    assert "NOT_PROMOTED" in s["comparison_250_promotion_decision"]
    reg_accept = s["regression_acceptance"]
    assert reg_accept["passed_conditions"] == 0 and reg_accept["total_conditions"] == 12
    assert reg_accept["acceptance_gate_passed"] is False and reg_accept["default_changed"] is False
    assert "REGRESSION_CRITERIA_FAILED" in reg_accept["decision"]
    assert s["isolated_restore"]["sha256"] == s["dataset_sha256"]
    assert s["isolated_restore"]["explicit_asset_root"] is True
    assert s["system_temp_restore"]["sha256"] == s["dataset_sha256"]
    assert s["cli_example"]["asset_resolution_mode"] == "explicit_asset_root"
    assert s["cli_example"]["population_count"] == 560
    assert s["cli_example"]["condition_match"] == "NO_EVIDENCE_BOUND"
    assert s["cli_example"]["in_primary_applicability_domain"] is False
    assert s["source"]["raw_sha256"] == EXPECTED_SHA
    assert s["source"]["doi"] == "10.1016/j.jqsrt.2024.109080"
    assert "commercial and non-commercial" in s["source"]["authorization_scope"]
    assert am["status"] == "PASS_RESEARCH_CANDIDATE" and all(am["checks"].values())
    assert am["asset_count"] == len(am["assets"])
    assert am["total_bytes"] == sum(item["bytes"] for item in am["assets"])
    assert all(item["restore_verified"] for item in am["assets"])
    assert any(item["path"] == s["stable_local_model_path"] and item["sha256"] == s["dataset_sha256"] for item in am["assets"])
    registry = json.loads((ROOT / "configs/models/cr_model_registry_v1.0.0.json").read_text(encoding="utf-8"))
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
    entry = next(m for m in registry["models"] if m["model_id"] == "crv13_mcelroy45_explicit_560")
    assert entry["role"] == "explicit_research_candidate"
    assert entry["research_only"] is True and entry["production_admission"] is False
    assert entry["dataset_sha256"] == s["dataset_sha256"]
    assert "0/12" in entry["scientific_meaning"]
    if entry.get("applicability_basis") == "same_source_cutoff_and_solver":
        assert entry.get("evidence_summary") == "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json"
        assert (ROOT / "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json").is_file()
        acceptance = json.loads((ROOT / "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json").read_text(encoding="utf-8"))
        assert acceptance["model_identity"]["dataset_sha256"] == entry["dataset_sha256"]
    else:
        assert "evidence_summary" not in entry
    assert entry["asset_id"] == "crv13_mcelroy45_explicit_560"
    manifest = json.loads((ROOT / "configs/models/cr_data_manifest_v1.0.0.json").read_text(encoding="utf-8"))
    asset = next(a for a in manifest["assets"] if a.get("asset_id") == "crv13_mcelroy45_explicit_560")
    assert asset["dataset"]["sha256"] == s["dataset_sha256"]
    assert asset["dataset"]["local_source_path"] == s["stable_local_model_path"]
    assert asset["local_only"] is True and asset["restore_mode"] == "local_copy_to_explicit_asset_root"
    assert asset["canonical_relpath"] == "crv13_mcelroy45_explicit_560/dataset.json"
    report = ROOT / "docs/MCELROY_2024_AR2_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert f"{am['total_bytes']:,}" in text
    for phrase in (
        "McElroy 2024", "crv13_mcelroy45_explicit_560", "crv12_306state",
        "HISTORICAL_MODEL_UPDATE_ONLY", "0/12", "不构成实验验证", "NO_EVIDENCE_BOUND",
        "PASS", "FAIL", "8,101", "250 态", "固定列", "作者授权", "ColRadPy",
    ):
        assert phrase in text, phrase
    for marker in ("{src[", "{mp[", "{sf[", "{cmp250[", "{rel[", "{assets[", "TODO", "PLACEHOLDER"):
        assert marker not in text
    for path in (summary_path, manifest_path, report):
        assert path.stat().st_size < 1_000_000


@pytest.mark.local_processed_data
def test_mcelroy_release_local_model_and_assets_if_present() -> None:
    summary_path = ROOT / "docs/MCELROY_2024_AR2_RELEASE_SUMMARY.json"
    if not summary_path.is_file():
        pytest.skip("McElroy release summary not generated yet")
    s = json.loads(summary_path.read_text(encoding="utf-8"))
    model = ROOT / s["stable_local_model_path"]
    if not model.is_file():
        pytest.skip(f"stable local McElroy model missing: {s['stable_local_model_path']}")
    assert sha256_file(model) == s["dataset_sha256"]
    prov = ROOT / s["provenance_csv_path"]
    if not prov.is_file():
        pytest.skip(f"local McElroy provenance missing: {s['provenance_csv_path']}")
    manifest = json.loads((ROOT / "configs/models/cr_data_manifest_v1.0.0.json").read_text(encoding="utf-8"))
    asset = next(a for a in manifest["assets"] if a["asset_id"] == "crv13_mcelroy45_explicit_560")
    assert sha256_file(prov) == asset["provenance"]["sha256"]
    am_path = ROOT / "docs/MCELROY_2024_AR2_ASSET_MANIFEST.json"
    if not am_path.is_file():
        pytest.skip("McElroy asset manifest missing")
    am = json.loads(am_path.read_text(encoding="utf-8"))
    for item in am["assets"]:
        target = ROOT / item["path"]
        if not target.is_file():
            pytest.skip(f"local McElroy asset missing: {item['path']}")
        assert sha256_file(target) == item["sha256"], item["path"]
        restored = ROOT / s["output_root"] / "restored_assets" / item["canonical_relpath"]
        if restored.is_file():
            assert sha256_file(restored) == item["sha256"], item["canonical_relpath"]

def test_m9_historical_applicability_label_remains_fixed() -> None:
    registry = load_registry()
    m9 = get_model_entry(registry, "crv13_m9_explicit_560")
    assert m9["applicability_basis"] == "historical_adjacent_model_update"
    matched = match_condition(
        m9, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18,
    )
    assert matched["condition_match"] == "MATCHED_STRUCTURED_CONDITION"
    assert matched["applicability_status"] == "HISTORICAL_MODEL_UPDATE_ONLY"
    assert matched["truncation_passed"] is None
    assert matched["in_primary_applicability_domain"] is False
    m10 = get_model_entry(registry, "crv13_m10_explicit_560")
    assert m10["applicability_basis"] == "same_source_cutoff_and_solver"

