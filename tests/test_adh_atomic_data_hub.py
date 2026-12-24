# ruff: noqa: E501
"""ADH-01..08 Atomic Data Hub v1.0 lightweight tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.atomic.data_hub import (
    AtomicCatalog,
    DataWorkbench,
    FacTaskConfig,
)
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.fac_backend import (
    FacBackend,
    parse_fac_rr_table,
    rr_maxwellian_rates,
    validate_task,
)
from arspectwin.atomic.data_hub.models import AssetRecord, FileIdentity, QualityCheck, QualityReport

ROOT = Path(__file__).resolve().parents[1]


def test_inventory_and_module_responsibilities() -> None:
    workbench = DataWorkbench(ROOT)
    inventory = workbench.inventory()
    assert inventory["research_only"] is True
    assert inventory["production_admission"] is False
    assert set(inventory["core_modules"]) == {
        "SourceRegistry",
        "DataAdapter_and_models",
        "AtomicCatalog",
        "QualityGate",
        "ComputeBackend_FAC",
        "GapAnalyzer",
        "DatasetBuilder",
        "DataWorkbench_CLI",
    }
    assert "Ar I" in inventory["scope"] and "Ar III" in inventory["scope"]
    assert inventory["principles"]


def test_gap_priorities_and_controlled_fac_configs() -> None:
    workbench = DataWorkbench(ROOT)
    gap = workbench.gap_analysis()
    priorities = [(item["gap_id"], item["priority"]) for item in gap["gaps"]]
    assert priorities[0] == ("GAP-P0-RECOMB-AR2-AR1", "P0")
    assert ("GAP-P0-AR2-4D4F-IONIZATION", "P0") in priorities
    assert ("GAP-P0-AR1-4S4P-IONIZATION", "P0") in priorities
    assert ("GAP-P1-AR2-487P99", "P1") in priorities
    assert ("GAP-P1-NO-A-MAPPING-CONFLICTS", "P1") in priorities
    assert gap["no_parameterized_rates_from_gaps"] is True
    configs = gap["generated_fac_configs"]
    assert "adh_gap_ar2_4d4f_ci" in configs
    assert "adh_gap_ar2_rr_ar1" in configs
    for raw in configs.values():
        task = FacTaskConfig(
            task_id=raw["task_id"],
            calc_type=raw["calc_type"],
            species=raw["species"],
            configs=raw["configs"],
            lower_groups=tuple(raw["lower_groups"]),
            upper_groups=tuple(raw["upper_groups"]),
            temperatures_eV=tuple(raw["temperatures_eV"]),
            output_prefix=raw["output_prefix"],
            mode=raw["mode"],
        )
        validate_task(task)
    unsupported = {item["capability"]: item for item in gap["unsupported_capabilities"]}
    assert any("dielectronic" in key for key in unsupported)
    assert all(item["no_fake_output"] is True for item in gap["unsupported_capabilities"])


def test_fac_backend_rejects_injection_and_planned_is_blocked(tmp_path: Path) -> None:
    backend = FacBackend(tmp_path)
    bad_config = FacTaskConfig(
        task_id="bad_task",
        calc_type="structure",
        species="ar2",
        configs={"g": "1s2 2s2 2p6; rm -rf /"},
        lower_groups=("g",),
        upper_groups=(),
        temperatures_eV=(),
        output_prefix="bad",
    )
    with pytest.raises(ValueError, match="invalid FAC configuration"):
        validate_task(bad_config)
    bad_id = FacTaskConfig(
        task_id="bad id;",
        calc_type="structure",
        species="ar2",
        configs={"g": "1s2 2s2 2p6 3s2 3p5"},
        lower_groups=("g",),
        upper_groups=(),
        temperatures_eV=(),
        output_prefix="bad",
    )
    with pytest.raises(ValueError, match="task_id"):
        validate_task(bad_id)
    planned = FacTaskConfig(
        task_id="planned_task",
        calc_type="rr",
        species="ar2",
        configs={"rn": "1s2 2s2 2p6 3s2 3p6", "ion": "1s2 2s2 2p6 3s2 3p5"},
        lower_groups=("rn",),
        upper_groups=("ion",),
        temperatures_eV=(2.0,),
        output_prefix="planned",
        mode="planned",
    )
    result = backend.run(planned)
    assert result.status == "blocked"
    assert result.exit_code is None
    assert result.parsed["integrity_ok"] is False
    assert "no fabricated output" in result.message


def test_rr_table_parser_and_unit_conversion(tmp_path: Path) -> None:
    path = tmp_path / "sample.rr"
    path.write_text(
        "\n".join(
            [
                "FAC 1.1.5",
                "NELE\t= 18",
                "NTRANS\t= 1",
                "QKMODE\t= 2",
                "MULTIP\t= -100",
                "NPARAMS\t= 4",
                "NTEGRID\t= 1",
                " 1.0",
                "ETYPE\t= 1",
                "NEGRID\t= 4",
                " 0.1",
                " 0.5",
                " 1.0",
                " 2.0",
                "UTYPE\t= 1",
                "NUSR\t= 4",
                " 0.1",
                " 0.5",
                " 1.0",
                " 2.0",
                " 0 0 1 1 15.0 4000",
                " 1.0E-02 2.0E-02 3.0E-02 4.0E-02",
                " 1.0E-01 2.0E-02 4.0E-02 1.0E+01",
                " 5.0E-01 1.0E-02 2.0E-02 1.0E+01",
                " 1.0E+00 5.0E-03 1.0E-02 1.0E+01",
                " 2.0E+00 2.0E-03 4.0E-03 1.0E+01",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    blocks = parse_fac_rr_table(path)
    assert len(blocks) == 1
    assert blocks[0]["lower_index"] == 0 and blocks[0]["upper_index"] == 1
    assert len(blocks[0]["rows"]) == 4
    rates = rr_maxwellian_rates(blocks, [2.0])
    assert len(rates) == 1
    rate = rates[0]["rate_coefficients_m3_s"][0]
    assert rate > 0.0
    # Printed cross sections are in 10^-20 cm^2 = 1e-24 m^2; double sigma must double rate.
    for row in blocks[0]["rows"]:
        row[1] *= 2.0
    doubled = rr_maxwellian_rates(blocks, [2.0])[0]["rate_coefficients_m3_s"][0]
    assert doubled == pytest.approx(2.0 * rate, rel=1e-12)


def test_dataset_builder_strict_vs_research(tmp_path: Path) -> None:
    from arspectwin.atomic.data_hub.dataset_builder import DatasetBuilder
    file_path = tmp_path / "data.txt"
    file_path.write_text("x\n", encoding="utf-8")
    asset = AssetRecord(
        asset_id="synthetic_candidate",
        name="synthetic",
        source="unit-test",
        version="v1",
        reference="test",
        species=("ArII",),
        charge_states=(1,),
        category="rate_coefficient",
        process_types=("ionization",),
        applicability={"eedf": "Maxwellian"},
        files=(FileIdentity(str(file_path), "theory_raw", 2, "hash", True, "theory_raw"),),
        upstream_ids=(),
        derived_from=(),
        review_status="pending",
        limitations=("research_only; production_admission=false",),
        license_status="test",
        authorization_class="test",
        redistribution_allowed=False,
        production_admission=False,
        layer="theory_raw",
    )
    report = QualityReport(
        asset_id="synthetic_candidate",
        state="pending_verification",
        checks=(QualityCheck("parse", True, "error", "ok"),),
        quality_grade="C_candidate",
        license_status="test",
        redistribution_allowed=False,
    )
    builder = DatasetBuilder(tmp_path)
    strict = builder.evaluate_selection(mode="strict", assets=[asset], quality_by_asset={asset.asset_id: report}, conflicts=[])
    assert strict["allowed"] is False
    assert any("strict rejects" in reason for reason in strict["reasons"])
    manifest, decision = builder.build_manifest(
        dataset_id="test",
        dataset_version="v1",
        mode="research_scenario",
        assets=[asset],
        quality_by_asset={asset.asset_id: report},
        state_set=("ArII:T01",),
        process_groups=("group",),
        missing_or_conflicts=[{"item": "gap"}],
        scenario_options={"explicit": True},
        temperature_domain_eV=(1.0, 4.5),
        density_domain_m3=(1e16, 1e17),
        ar3_boundary_scheme="closed",
        rationale="test research scenario",
    )
    assert decision["allowed"] is True
    assert manifest.production_admission is False
    assert manifest.frozen_assets["synthetic_candidate"]
    out = builder.write_manifest(manifest, tmp_path / "manifest.json")
    assert len(out) == 64


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_registry_catalog_quality_with_local_assets(tmp_path: Path) -> None:
    workbench = DataWorkbench(ROOT)
    registry = workbench.registry
    assert len(registry.all_assets()) >= 21
    assert not registry.missing_files()
    quality = workbench.quality_report()
    rows = {row["asset_id"]: row for row in quality["rows"]}
    assert rows["nist_ar_i_vacuum"]["state"] == "pending_verification"
    assert rows["lxcat_4s_mixing"]["state"] == "rejected_conflict"
    assert rows["baseline_ar_i_ii_53state_cr_dataset"]["state"] == "research_usable"
    assert all(row["production_admission"] is False for row in quality["rows"])
    # Adapter-specific unit/separation fields
    nist = parse_asset(ROOT, registry.get("nist_ar_i_vacuum"))
    assert nist.summary.transitions > 0
    adf11 = parse_asset(ROOT, registry.get("open_adas_adf11_acd89"))
    assert adf11.effective_coefficients
    assert all(item.effective_only for item in adf11.effective_coefficients)
    assert "not decomposed" in adf11.summary.mapping_status or "effective" in adf11.summary.mapping_status
    # Catalog query smoke test with isolated path
    catalog = AtomicCatalog(tmp_path / "catalog.json")
    summary = catalog.build(registry, workbench.gate)
    assert summary["asset_count"] >= 21
    ar2 = catalog.query(species="ArII")
    assert len(ar2) >= 10
    assert catalog.query(layer="frozen_cr_dataset")
    assert catalog.query(category="effective_coefficient")
    assert catalog.query(process="recombination")


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_adh_acceptance_summary_and_outputs() -> None:
    summary_path = ROOT / "docs/ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json"
    snapshot_path = ROOT / "docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json"
    if not summary_path.is_file() or not snapshot_path.is_file():
        pytest.skip("ADH summary/snapshot not generated locally")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    assert summary["chain_a"]["status"] == "PASS"
    assert summary["chain_a"]["dataset_validation"]["level_count"] == 53
    assert summary["chain_a"]["dataset_validation"]["effective_coefficients_mixed_with_explicit"] is False
    assert summary["chain_a"]["max_population_relative_difference_vs_old_solver"] < 1e-8
    assert summary["chain_a"]["synthetic_spectrum"]["relative_difference"] < 1e-6
    assert summary["chain_a"]["manifest"]["strict_decision"]["allowed"] is False
    assert summary["chain_a"]["manifest"]["decision"]["allowed"] is True
    chain_b = summary["chain_b"]
    assert chain_b["status"] == "COMPLETED"
    assert chain_b["fac_task"]["exit_code"] == 0
    assert chain_b["cached_reuse"] is False
    assert chain_b["verification"]["structure_identical_to_existing_AKD33"] is True
    assert chain_b["verification"]["matched_rate_blocks_with_AKD33"] > 0
    assert chain_b["candidate_ingest"]["production_admission"] is False
    assert chain_b["candidate_ingest"]["quality_state"] == "pending_verification"
    assert chain_b["cr_scenario_comparison"]["max_new_vs_existing_AKD43_fraction_difference"] < 1e-6
    chain_c = summary["chain_c"]
    assert chain_c["status"] == "PARTIAL_PILOT_COMPLETED_GAP_OPEN"
    assert chain_c["fac_task"]["exit_code"] == 0
    assert chain_c["comparison"]["fac_rr_weighted_rate_m3_s_at_2eV"] > 0
    assert chain_c["comparison"]["independent_reference_adf11_acd_stage1_m3_s_at_2eV"] > 0
    assert chain_c["comparison"]["gap_status"].endswith("PARTIAL_PILOT_ONLY")
    assert chain_c["failure_and_limitation_reasons"]
    assert summary["closed_loop_verdict"]["independent_review"].startswith("OPEN_PENDING")
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert snapshot["metadata_only"] is True
    assert snapshot["research_only"] is True
    assert snapshot["asset_count"] >= 21
    assert any(entry["asset_id"] == "fac_adh_chain_b_ar2_4d4f_ionization" for entry in snapshot["entries"])
    assert any(entry["asset_id"] == "fac_adh_chain_c_ar2_rr_ar1" for entry in snapshot["entries"])
    for entry in snapshot["entries"]:
        assert "values" not in entry
        assert "population_m3" not in entry


@pytest.mark.local_raw_data
@pytest.mark.local_processed_data
def test_adh09_ar1_4s4p_followup_summary() -> None:
    path = ROOT / "docs/ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json"
    if not path.is_file():
        pytest.skip("ADH-09 summary not generated locally")
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    assert summary["status"] == "COMPLETED"
    assert summary["fac_task"]["exit_code"] == 0
    assert summary["fac_task"]["cached_reuse"] is False
    verification = summary["verification"]
    assert verification["mapped_targets"] == ["ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"]
    assert verification["level_count_new"] == 17
    assert verification["new_rate_blocks"] > 0
    assert verification["ar1_4p_mapping_status"].startswith("unresolved")
    ratio_low, ratio_high = summary["calibrated_4s_rates"]["ratio_FACcal_to_baseline_profile_C_range"]
    assert ratio_low > 1.0 and ratio_high > ratio_low
    rows = {row["te_eV"]: row for row in summary["cr_scenario_comparison"]}
    assert abs(rows[2.0]["max_abs_fraction_change"]) < 0.01
    assert rows[2.0]["baseline_fractions"]["ArI"] > rows[2.0]["fac_scenario_fractions"]["ArI"]
    assert summary["candidate_ingest"]["production_admission"] is False
    assert summary["candidate_ingest"]["quality_state"] == "pending_verification"
    snapshot = json.loads((ROOT / "docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json").read_text(encoding="utf-8"))
    assert snapshot["asset_count"] == 29
    assert any(entry["asset_id"] == "fac_adh_ar1_4s4p_ionization" for entry in snapshot["entries"])
