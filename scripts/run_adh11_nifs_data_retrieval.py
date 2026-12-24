# ruff: noqa: E501
"""ADH-11: ingest retrieved NIFS ALADDIN/IEEJ Ar cross sections and cross-check Maxwellian rates."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from arspectwin.atomic.data_hub import AtomicCatalog, DataWorkbench
from arspectwin.atomic.data_hub.adapters import NormalizedBundle, parse_asset
from arspectwin.atomic.data_hub.models import AssetRecord, FileIdentity, ParsedSummary
from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh01_08_atomic_data_hub import TRACKED_CATALOG_SNAPSHOT, _catalog_snapshot
from scripts.run_akd19_23_cr_full_research import TE_GRID
from scripts.run_akd31_38_science_convergence import _loglog_rate_at, _verified_adf07_selection

TRACKED_SUMMARY = ROOT / "docs/ADH_11_NIFS_DATA_RETRIEVAL_SUMMARY.json"
NEW_ASSET_IDS = ("nifs_aladdin_ar_ionization", "nifs_ieej_ar_cross_sections")


def _maxwellian_rate(cs: Any, temp_eV: float) -> float:
    energies_eV = np.asarray(cs.energy_grid_eV, dtype=np.float64)
    sigma_m2 = np.asarray(cs.cross_section_m2, dtype=np.float64)
    positive = (energies_eV > 0.0) & (sigma_m2 > 0.0)
    if not np.any(positive):
        return 0.0
    e_min = float(energies_eV[positive].min())
    e_max = min(float(energies_eV.max()), 1000.0)
    dense_eV = np.geomspace(e_min, e_max, 20000)
    dense_sigma = np.exp(
        np.interp(np.log(dense_eV), np.log(energies_eV[positive]), np.log(sigma_m2[positive]))
    )
    e_j = dense_eV * ELEMENTARY_CHARGE_C
    velocity = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
    kt_j = temp_eV * ELEMENTARY_CHARGE_C
    f_e = (2.0 / math.sqrt(pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
    return float(np.trapezoid(dense_sigma * velocity * f_e, e_j))


def _evaluate_new_assets(run_dir: Path) -> dict[str, Any]:
    workbench = DataWorkbench(ROOT)
    catalog_path = ROOT / "data/catalog/atomic_data_hub_catalog.json"
    catalog = AtomicCatalog(catalog_path)
    catalog.load()
    if not catalog.entries:
        catalog.build(workbench.registry, workbench.gate)
    asset_rows: list[dict[str, Any]] = []
    bundles: dict[str, NormalizedBundle] = {}
    for asset_id in NEW_ASSET_IDS:
        asset = workbench.registry.get(asset_id)
        bundle = parse_asset(ROOT, asset)
        report = workbench.gate.evaluate(asset, bundle)
        bundles[asset_id] = bundle
        catalog.upsert_candidate(asset, bundle, report)
        asset_rows.append(
            {
                "asset_id": asset_id,
                "adapter": bundle.summary.adapter,
                "source_unit": bundle.summary.source_unit,
                "canonical_unit": bundle.summary.canonical_unit,
                "conversion_factor_to_si": bundle.summary.conversion_factor_to_si,
                "processes": bundle.summary.processes,
                "records": bundle.summary.records,
                "quality_state": report.state,
                "quality_grade": report.quality_grade,
                "license_status": asset.license_status,
                "redistribution_allowed": asset.redistribution_allowed,
                "production_admission": False,
                "warnings": list(bundle.summary.warnings),
                "notes": list(bundle.summary.notes),
            }
        )
    return {
        "workbench": workbench,
        "catalog": catalog,
        "bundles": bundles,
        "asset_rows": asset_rows,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh11", run_id)
    state = _evaluate_new_assets(output_dir)
    workbench = state["workbench"]
    catalog: AtomicCatalog = state["catalog"]
    bundles: dict[str, NormalizedBundle] = state["bundles"]

    adf_ar1 = _verified_adf07_selection("dere07_ar.dat", 1)
    adf_ar2 = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    aladdin = bundles["nifs_aladdin_ar_ionization"]
    ieej = bundles["nifs_ieej_ar_cross_sections"]
    ar1_aladdin = next(cs for cs in aladdin.cross_sections if cs.species == "ArI")
    ar2_aladdin = next(cs for cs in aladdin.cross_sections if cs.species == "ArII")
    ieej_ion = next(cs for cs in ieej.cross_sections if cs.process == "ionization")

    crosscheck_rows: list[dict[str, Any]] = []
    rate_rows: list[dict[str, Any]] = []
    for te in TE_GRID:
        te_f = float(te)
        ar1_aladdin_rate = _maxwellian_rate(ar1_aladdin, te_f)
        ar2_aladdin_rate = _maxwellian_rate(ar2_aladdin, te_f)
        ieej_rate = _maxwellian_rate(ieej_ion, te_f)
        adf1_rate = _loglog_rate_at(te_f, adf_ar1)
        adf2_rate = _loglog_rate_at(te_f, adf_ar2)
        crosscheck_rows.append(
            {
                "te_eV": te_f,
                "aladdin_ar1_ground_rate_m3_s": ar1_aladdin_rate,
                "adf07_ar1_ground_dere07_m3_s": adf1_rate,
                "ratio_aladdin_ar1_to_adf07": ar1_aladdin_rate / max(adf1_rate, 1e-300),
                "aladdin_ar2_ground_rate_m3_s": ar2_aladdin_rate,
                "adf07_ar2_ground_szd97_m3_s": adf2_rate,
                "ratio_aladdin_ar2_to_adf07": ar2_aladdin_rate / max(adf2_rate, 1e-300),
                "ieej_ar1_ionization_rate_m3_s": ieej_rate,
                "ratio_ieej_ar1_to_adf07": ieej_rate / max(adf1_rate, 1e-300),
                "ratio_ieej_ar1_to_aladdin_ar1": ieej_rate / max(ar1_aladdin_rate, 1e-300),
            }
        )
        rate_rows.extend(
            [
                {
                    "te_eV": te_f,
                    "source_id": "nifs_aladdin_ar_ionization",
                    "process_id": ar1_aladdin.process_id,
                    "species": "ArI",
                    "charge": 0,
                    "process": "ionization",
                    "rate_m3_s": ar1_aladdin_rate,
                    "status": "research_candidate_pending_verification",
                },
                {
                    "te_eV": te_f,
                    "source_id": "nifs_aladdin_ar_ionization",
                    "process_id": ar2_aladdin.process_id,
                    "species": "ArII",
                    "charge": 1,
                    "process": "ionization",
                    "rate_m3_s": ar2_aladdin_rate,
                    "status": "research_candidate_pending_verification",
                },
                {
                    "te_eV": te_f,
                    "source_id": "nifs_ieej_ar_cross_sections",
                    "process_id": ieej_ion.process_id,
                    "species": "ArI",
                    "charge": 0,
                    "process": "ionization",
                    "rate_m3_s": ieej_rate,
                    "status": "research_candidate_pending_verification",
                },
            ]
        )
    write_csv(output_dir / "adh11_cross_section_rate_crosscheck.csv", crosscheck_rows)
    rate_csv = output_dir / "adh11_nifs_ar_ionization_maxwellian_rates.csv"
    write_csv(rate_csv, rate_rows)

    # Register derived normalized candidate rate table into catalog.
    derived_asset = AssetRecord(
        asset_id="derived_nifs_ar_ionization_rates",
        name="Derived Maxwellian ionization rate candidates from NIFS ALADDIN/IEEJ cross sections",
        source="Derived by Atomic Data Hub from NIFS ALADDIN and NIFS/IEEJ public cross sections",
        version="adh11-2026-12-24",
        reference="Maxwellian integration of retrieved public cross sections; research candidate only",
        species=("ArI", "ArII"),
        charge_states=(0, 1),
        category="rate_coefficient",
        process_types=("ionization", "rate_coefficient"),
        applicability={"temperature_range_eV": "1.0-4.5", "eedf": "Maxwellian"},
        files=(
            FileIdentity(
                path=rate_csv.relative_to(ROOT).as_posix(),
                role="normalized_candidate",
                bytes=rate_csv.stat().st_size,
                sha256=sha256_file(rate_csv),
                exists=True,
                layer="normalized_candidate",
            ),
        ),
        upstream_ids=NEW_ASSET_IDS,
        derived_from=NEW_ASSET_IDS,
        review_status="pending_independent_review",
        limitations=(
            "maxwellian integration uses printed cross-section energy grids without extrapolation",
            "ALADDIN is ground-state only; IEEJ excitation channels grouped; no excited-state rates",
            "research candidate pending independent review and manual approval; production_admission=false",
        ),
        license_status="public_scientific_data_with_review",
        authorization_class="public_scientific_data_with_review",
        redistribution_allowed="review_required",
        production_admission=False,
        quality_state="pending_verification",
        layer="normalized_candidate",
        tags=("nifs", "derived", "ionization", "candidate"),
    )
    derived_bundle = NormalizedBundle(
        summary=ParsedSummary(
            asset_id=derived_asset.asset_id,
            adapter="maxwellian_cross_section_integration",
            source_unit="cross sections eV/m^2 -> Maxwellian rate m^3/s",
            canonical_unit="m^3/s",
            conversion_factor_to_si=1.0,
            records=len(rate_rows),
            levels=0,
            transitions=0,
            processes=3,
            grids={"temperature_eV": [float(TE_GRID[0]), float(TE_GRID[-1]), len(TE_GRID)]},
            mapping_status="ground-state ArI/ArII ALADDIN + grouped ArI IEEJ ionization",
            notes=(
                "derived from NIFS ALADDIN Ar+00/Ar+01 ground ionization and IEEJ Ar ionization",
                "rate integration uses log-log interpolation onto 20000-point dense grid from first positive cross section to min(Emax,1000 eV); no extrapolation below first positive point",
            ),
            warnings=("derived research candidate pending review; not production admitted",),
        )
    )
    derived_report = workbench.gate.evaluate(derived_asset, derived_bundle)
    workbench.registry.register(derived_asset)
    catalog.upsert_candidate(derived_asset, derived_bundle, derived_report)
    catalog.save()
    snapshot = _catalog_snapshot(catalog)
    write_json(TRACKED_CATALOG_SNAPSHOT, snapshot)

    ref2 = next(row for row in crosscheck_rows if abs(float(row["te_eV"]) - 2.0) < 1e-9)
    summary = {
        "milestone": "ADH-11 NIFS ALADDIN/IEEJ Ar cross-section retrieval and hub ingestion",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Public NIFS ALADDIN Ar ground ionization + NIFS/IEEJ Ar grouped cross sections; ground/grouped only",
        "retrieved_raw_assets": state["asset_rows"],
        "new_catalog_assets": len(NEW_ASSET_IDS) + 1,
        "catalog_asset_count_after": len(catalog.entries),
        "derived_candidate": {
            "asset_id": derived_asset.asset_id,
            "quality_state": derived_report.state,
            "quality_grade": derived_report.quality_grade,
            "production_admission": False,
            "rate_table_local_path": rate_csv.relative_to(ROOT).as_posix(),
        },
        "crosscheck_at_2eV": ref2,
        "crosscheck_rows": crosscheck_rows,
        "crosscheck_summary": {
            "aladdin_ar1_to_adf07_ratio_2eV": ref2["ratio_aladdin_ar1_to_adf07"],
            "aladdin_ar2_to_adf07_ratio_2eV": ref2["ratio_aladdin_ar2_to_adf07"],
            "ieej_ar1_to_adf07_ratio_2eV": ref2["ratio_ieej_ar1_to_adf07"],
            "ieej_ar1_to_aladdin_ar1_ratio_2eV": ref2["ratio_ieej_ar1_to_aladdin_ar1"],
            "ratio_ranges_over_1_4p5eV": {
                "aladdin_ar1_to_adf07": [
                    min(float(r["ratio_aladdin_ar1_to_adf07"]) for r in crosscheck_rows),
                    max(float(r["ratio_aladdin_ar1_to_adf07"]) for r in crosscheck_rows),
                ],
                "aladdin_ar2_to_adf07": [
                    min(float(r["ratio_aladdin_ar2_to_adf07"]) for r in crosscheck_rows),
                    max(float(r["ratio_aladdin_ar2_to_adf07"]) for r in crosscheck_rows),
                ],
                "ieej_ar1_to_adf07": [
                    min(float(r["ratio_ieej_ar1_to_adf07"]) for r in crosscheck_rows),
                    max(float(r["ratio_ieej_ar1_to_adf07"]) for r in crosscheck_rows),
                ],
                "ieej_ar1_to_aladdin_ar1": [
                    min(float(r["ratio_ieej_ar1_to_aladdin_ar1"]) for r in crosscheck_rows),
                    max(float(r["ratio_ieej_ar1_to_aladdin_ar1"]) for r in crosscheck_rows),
                ],
            },
        },
        "source_status_notes": [
            "NIFS ALADDIN free public query and two table pages retrieved locally (raw local-only, not tracked).",
            "NIFS/IEEJ Ar.dat retrieved locally (raw local-only, not tracked).",
            "New NIFS Rails AMDIS REC simple-search POST returned 0/server argument error; no data fabricated and recombination gap remains open.",
            "IAEA AMDIS remains HTTP 403 from this environment; no bypass attempted.",
            "Stark-B remains restricted until 2027-01-04; no bypass attempted.",
        ],
        "gap_impact": {
            "GAP-P0-AR1-4S4P-IONIZATION": "ground-state evaluated cross-check added; excited 4s/4p absolute ionization still open",
            "GAP-P0-AR2-4D4F-IONIZATION": "Ar II ground cross-check added; 4D/4F excited-state data still open",
            "GAP-P0-RECOMB-AR2-AR1": "not closed; NIFS new REC search not accessible programmatically in this attempt",
        },
        "catalog_snapshot": TRACKED_CATALOG_SNAPSHOT.relative_to(ROOT).as_posix(),
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "catalog_asset_count_after": summary["catalog_asset_count_after"],
        "crosscheck_at_2eV": summary["crosscheck_at_2eV"],
        "crosscheck_summary": summary["crosscheck_summary"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
