# ruff: noqa: E501
"""ADH-13: real source-bound AtomicKineticDataset assembly and single-source scenario verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.dataset_assembly import ProcessProvenance
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    KineticApplicability,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh01_08_atomic_data_hub import _fractions_from_pop, _line_list, _line_ratio
from scripts.run_akd19_23_cr_full_research import (
    NIST_TRANSITIONS_CSV,
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TARGET_STATES_CSV,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context, _verified_adf07_selection

TRACKED_SUMMARY = ROOT / "docs/ADH_13_DATASET_BINDING_SUMMARY.json"


def _baseline_source(process: dict[str, Any]) -> str:
    group = str(process.get("group", ""))
    if process.get("source_id_override"):
        return str(process["source_id_override"])
    if group == "ArI_lxcat_public" or "radiative" in group:
        return "nist-radiative" if "radiative" in group else "lxcat-public-ar"
    if group.startswith("ArII_adf04") or group.startswith("ArIII_adf04"):
        return "openadas-adf04-ssh42"
    if group.startswith("ArI_ionization_ADF07") or group.startswith("ArII_ionization_ADF07"):
        return "openadas-adf07"
    return "akd-research-cross-charge"


def _source_records(processes: list[dict[str, Any]], extra_sources: dict[str, dict[str, Any]] | None = None) -> tuple[SourceRecord, ...]:
    access_date = date(2026, 12, 24)
    entries: list[SourceRecord] = [
        SourceRecord(source_id="akd17-target-states", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(TARGET_STATES_CSV)}", license_status=LicenseStatus.UNKNOWN),
        SourceRecord(source_id="nist-radiative", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(NIST_TRANSITIONS_CSV)}", license_status=LicenseStatus.UNKNOWN),
        SourceRecord(source_id="openadas-adf04-ssh42", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(OPEN_ADAS_MANIFEST)}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="openadas-adf07", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(OPEN_ADAS_MANIFEST)}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="lxcat-public-ar", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(ROOT / 'data/manifests/lxcat_puech_ar_complete_20260911.yaml')}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="akd-research-cross-charge", source_version="local-2026-12-24", access_date=access_date, source_hash=f"sha256:{sha256_file(Path(__file__))}", license_status=LicenseStatus.UNKNOWN),
    ]
    used = {str(p.get("source_id_override")) for p in processes if p.get("source_id_override")}
    extra = extra_sources or {}
    for source_id in sorted(used):
        if any(item.source_id == source_id for item in entries):
            continue
        info = extra.get(source_id, {})
        entries.append(
            SourceRecord(
                source_id=source_id,
                source_version="local-retrieved-2026-12-24",
                access_date=access_date,
                source_hash=f"sha256:{info.get('sha256', sha256_file(Path(__file__)))}",
                license_status=LicenseStatus.RESTRICTED if info.get("restricted", True) else LicenseStatus.UNKNOWN,
            )
        )
    return tuple(entries)


def _build_dataset_from_processes(
    *,
    workbench: DataWorkbench,
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    processes: list[dict[str, Any]],
    snapshot_id: str,
    output_path: Path,
    extra_sources: dict[str, dict[str, Any]] | None = None,
    provenance_tag: str = "baseline",
) -> tuple[Any, list[dict[str, Any]], dict[str, Any]]:
    levels = tuple(
        AtomicLevel(
            level_id=str(row["target_state_id"]),
            species=str(row["species"]),
            display_name=f"{row['species']} {row['nist_conf']} {row['nist_term']} J={row['nist_j']}",
            energy_eV=float(row["energy_eV"]),
            degeneracy=int(row["degeneracy"]),
            source_id="akd17-target-states",
            configuration=str(row["nist_conf"]),
            term=str(row["nist_term"]),
            j_value=str(row["nist_j"]),
        )
        for row in states
    )
    transitions: list[Transition] = []
    kinetic_processes: list[KineticProcess] = []
    provenance: list[ProcessProvenance] = []
    for process in processes:
        kind = str(process["kind"])
        source_id = _baseline_source(process)
        asset_id = str(process.get("source_asset_id", source_id))
        conversion = str(process.get("conversion_method", "baseline_process_table_interpolation"))
        quality_state = str(process.get("quality_state", "research_candidate"))
        if kind == "radiative":
            if process["process_id"] in {t.transition_id for t in transitions}:
                raise ValueError(f"duplicate radiative transition: {process['process_id']}")
            upper = str(process["from_state"])
            lower = str(process["to_state"])
            gap = float(target_by_id[upper]["energy_eV"]) - float(target_by_id[lower]["energy_eV"])
            if gap <= 0.0:
                raise ValueError(f"nonpositive radiative gap: {process['process_id']}")
            a_value = float(process["values"][0])
            transitions.append(
                Transition(
                    transition_id=str(process["process_id"]),
                    upper_level_id=upper,
                    lower_level_id=lower,
                    wavelength_nm=1239.841984 / gap,
                    wavelength_medium=WavelengthMedium.VACUUM,
                    wavelength_kind=WavelengthKind.RITZ,
                    einstein_a_s=a_value,
                    source_id="nist-radiative",
                )
            )
            provenance.append(ProcessProvenance(
                process_id=str(process["process_id"]),
                source_id="nist-radiative",
                source_asset_id="nist_radiative",
                process_group=str(process.get("group", "ArI_nist_m2_radiative")),
                grade=str(process.get("grade", "B")),
                conversion_method=str(process.get("conversion_method", "NIST vacuum energy-gap wavelength + selected A")),
                quality_state=str(process.get("quality_state", "research_baseline")),
                included=True,
            ))
            continue
        if kind not in ("excitation", "deexcitation", "ionization", "recombination"):
            raise ValueError(f"unsupported process kind: {kind}")
        group = str(process.get("group", ""))
        mechanism = None
        quantity = "maxwellian_rate"
        unit = "m3/s"
        if kind == "recombination":
            if "TBR" in group:
                mechanism = "three_body"
                quantity = "maxwellian_three_body_rate"
                unit = "m6/s"
            elif "RR" in group:
                mechanism = "radiative"
            elif "DR" in group:
                mechanism = "dielectronic"
            else:
                raise ValueError(f"unsupported recombination group: {group}")
        values = tuple(float(v) for v in process["values"])
        if len(values) != len(TE_GRID):
            raise ValueError(f"process {process['process_id']} values length != TE_GRID")
        if any(not math.isfinite(v) or v < 0.0 for v in values):
            raise ValueError(f"invalid process values: {process['process_id']}")
        kinetic_processes.append(
            KineticProcess(
                process_id=str(process["process_id"]),
                from_level_id=str(process["from_state"]),
                to_level_id=str(process["to_state"]),
                kind=kind,  # type: ignore[arg-type]
                recombination_mechanism=mechanism,  # type: ignore[arg-type]
                quantity=quantity,  # type: ignore[arg-type]
                unit=unit,  # type: ignore[arg-type]
                axis="electron_temperature_eV",
                grid_eV=TE_GRID,
                values=values,
                source_id=source_id,
                applicability=KineticApplicability(
                    temperature_min_eV=TE_GRID[0],
                    temperature_max_eV=TE_GRID[-1],
                    electron_distribution="Maxwellian",
                    note=f"ADH-13 {provenance_tag}; research-only; quality={quality_state}",
                ),
            )
        )
        provenance.append(ProcessProvenance(
            process_id=str(process["process_id"]),
            source_id=source_id,
            source_asset_id=asset_id,
            process_group=group,
            grade=str(process.get("grade", "C")),
            conversion_method=conversion,
            quality_state=quality_state,
            included=True,
            note=str(process.get("source", ""))[:240],
        ))
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        KineticSpecies(species_id="ArIII", element="Ar", atomic_number=18, charge=2),
    )
    dataset, validation = workbench.builder.assemble_atomic_dataset(
        snapshot_id=snapshot_id,
        sources=_source_records(processes, extra_sources),
        species=species,
        levels=levels,
        transitions=tuple(transitions),
        kinetic_processes=tuple(kinetic_processes),
    )
    write_json(output_path, dataset.model_dump(mode="json"))
    validation["serialization_path"] = output_path.relative_to(ROOT).as_posix()
    validation["serialization_sha256"] = sha256_file(output_path)
    validation["provenance_rows"] = len(provenance)
    validation["provenance_sha256"] = hashlib.sha256(
        json.dumps([item.to_dict() for item in provenance], sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return dataset, [item.to_dict() for item in provenance], validation


def _rate_series(workbench: DataWorkbench, asset_id: str, species: str, process: str) -> np.ndarray:
    bundle = parse_asset(ROOT, workbench.registry.get(asset_id))
    cs = next(item for item in bundle.cross_sections if item.species == species and item.process == process)
    return np.asarray([maxwellian_rate_from_cross_section(cs, float(te)) for te in TE_GRID], dtype=np.float64)


def _replace_ar1_ground_ionization(
    processes: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    rate_values: np.ndarray,
    *,
    source_id: str,
    asset_id: str,
    scenario_name: str,
) -> list[dict[str, Any]]:
    lower = "ArI:T01"
    related = [p for p in processes if p["kind"] == "ionization" and p["from_state"] == lower]
    if not related:
        raise ValueError("missing Ar I ground ionization processes")
    total_old = sum(np.asarray(p["values"], dtype=np.float64) for p in related)
    new_ion_values: dict[str, np.ndarray] = {}
    for p in related:
        new_ion_values[str(p["process_id"])] = np.asarray(p["values"], dtype=np.float64) / total_old * rate_values
    dere_ip = float(_verified_adf07_selection("dere07_ar.dat", 1)["threshold_eV"])
    ion_ids = {str(p["process_id"]): p for p in processes if p["kind"] == "ionization"}
    out: list[dict[str, Any]] = []
    for p in processes:
        copied = dict(p)
        if str(p["process_id"]) in new_ion_values:
            copied["values"] = tuple(float(v) for v in new_ion_values[str(p["process_id"])])
            copied["group"] = f"ArI_ionization_{scenario_name}_scenario"
            copied["grade"] = "C"
            copied["source"] = f"ADH-13 scenario-only {scenario_name} cross-section Maxwell rate replacing Ar I ground total; branch fraction preserved"
            copied["source_id_override"] = source_id
            copied["source_asset_id"] = asset_id
            copied["conversion_method"] = "cross_section log-log dense integration (20000 pts, first-positive to min(Emax,1000 eV)) -> Maxwell rate; branch fraction preserved"
            copied["quality_state"] = "research_candidate_pending_verification"
            out.append(copied)
            continue
        if p["kind"] == "recombination" and p.get("rate_kind") == "m6/s":
            inverse_id = f"ion:{p['to_state']}->{p['from_state']}"
            inverse = ion_ids.get(inverse_id)
            if inverse is not None and inverse_id in new_ion_values:
                final = str(inverse["to_state"])
                threshold = dere_ip - float(target_by_id[lower]["energy_eV"]) + float(target_by_id[final]["energy_eV"])
                tbr = [
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(new_ion_values[inverse_id], TE_GRID, strict=True)
                ]
                copied["values"] = tuple(float(v) for v in tbr)
                copied["group"] = f"ArI_TBR_{scenario_name}_scenario"
                copied["grade"] = "C"
                copied["source"] = f"ADH-13 scenario-only detailed-balance TBR paired to {scenario_name} Ar I ground ionization"
                copied["source_id_override"] = source_id
                copied["source_asset_id"] = asset_id
                copied["conversion_method"] = "three_body_from_ionization paired detailed balance"
                copied["quality_state"] = "research_candidate_pending_verification"
        out.append(copied)
    return out


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh13b", run_id)
    workbench = DataWorkbench(ROOT)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, ref_solution = _load_model_context()
    baseline_pop = np.asarray(ref_solution["population_m3"], dtype=np.float64)

    extra_sources: dict[str, dict[str, Any]] = {}
    aladdin_asset = workbench.registry.get("nifs_aladdin_ar_ionization")
    ieej_asset = workbench.registry.get("nifs_ieej_ar_cross_sections")
    extra_sources["nifs_aladdin_ar_ionization"] = {
        "restricted": True,
        "sha256": sha256_file(ROOT / aladdin_asset.files[0].path),
    }
    extra_sources["nifs_ieej_ar_cross_sections"] = {
        "restricted": True,
        "sha256": sha256_file(ROOT / ieej_asset.files[0].path),
    }
    aladdin_rates = _rate_series(workbench, "nifs_aladdin_ar_ionization", "ArI", "ionization")
    ieej_rates = _rate_series(workbench, "nifs_ieej_ar_cross_sections", "ArI", "ionization")
    scenarios = {
        "baseline": processes,
        "aladdin_ar1_ground": _replace_ar1_ground_ionization(
            processes, target_by_id, aladdin_rates,
            source_id="nifs_aladdin_ar_ionization", asset_id="nifs_aladdin_ar_ionization", scenario_name="aladdin",
        ),
        "ieej_ar1_ground": _replace_ar1_ground_ionization(
            processes, target_by_id, ieej_rates,
            source_id="nifs_ieej_ar_cross_sections", asset_id="nifs_ieej_ar_cross_sections", scenario_name="ieej",
        ),
    }
    rows: list[dict[str, Any]] = []
    provenance_all: list[dict[str, Any]] = []
    datasets: dict[str, Any] = {}
    for name, scenario_processes in scenarios.items():
        dataset_path = output_dir / f"adh13_dataset_{name}.json"
        dataset, provenance, validation = _build_dataset_from_processes(
            workbench=workbench,
            states=states,
            target_by_id=target_by_id,
            processes=scenario_processes,
            snapshot_id=f"adh13-{name}-53state-v1.0.0",
            output_path=dataset_path,
            extra_sources=extra_sources,
            provenance_tag=name,
        )
        datasets[name] = dataset
        for row in provenance:
            row["scenario"] = name
        provenance_all.extend(provenance)
        solved = solve_atomic_kinetic_dataset(
            dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR,
        )
        pops = np.asarray([solved["population_m3"][sid] for sid in state_ids], dtype=np.float64)
        fractions = _fractions_from_pop(states, pops, REFERENCE_TOTAL_AR)
        lines = _line_list(states, scenario_processes, pops)
        ratio_ar2 = _line_ratio(lines, 480.736, 434.93)
        ratio_ar1 = _line_ratio(lines, 811.75, 750.59)
        total_radiance = float(sum(float(line["line_radiance_W_m2_sr"]) for line in lines))
        # ground ionization rate proxy at 2 eV
        ion2 = 0.0
        for p in scenario_processes:
            if p["kind"] == "ionization" and p["from_state"] == "ArI:T01":
                ion2 += float(np.interp(REFERENCE_TE, TE_GRID, np.asarray(p["values"], dtype=np.float64)))
        rows.append({
            "scenario": name,
            "dataset_sha256": validation["serialization_sha256"],
            "dataset_path": validation["serialization_path"],
            "level_count": validation["level_count"],
            "transition_count": validation["transition_count"],
            "kinetic_process_count": validation["kinetic_process_count"],
            "provenance_rows": validation["provenance_rows"],
            "fractions": fractions,
            "max_fraction_change_vs_baseline": None,
            "ArI_ground_total_ionization_at_2eV_m3_s": ion2,
            "ArII_ratio_480p74_over_434p93": ratio_ar2["ratio"],
            "ArI_ratio_811p75_over_750p59": ratio_ar1["ratio"],
            "total_visible_line_radiance_W_m2_sr": total_radiance,
            "relative_residual": solved["relative_residual"],
            "finite_nonnegative": solved["finite_nonnegative"],
        })
    baseline = rows[0]
    for row in rows:
        row["max_fraction_change_vs_baseline"] = max(
            abs(row["fractions"][sp] - baseline["fractions"][sp]) for sp in ("ArI", "ArII", "ArIII")
        )
        row["relative_change_ground_ionization_rate"] = (
            row["ArI_ground_total_ionization_at_2eV_m3_s"] / baseline["ArI_ground_total_ionization_at_2eV_m3_s"] - 1.0
        )
        row["relative_change_total_visible_line_radiance"] = (
            row["total_visible_line_radiance_W_m2_sr"] / baseline["total_visible_line_radiance_W_m2_sr"] - 1.0
        )
    write_csv(output_dir / "adh13_scenario_summary.csv", rows)
    write_csv(output_dir / "adh13_process_provenance.csv", provenance_all)

    # Verify source binding: ALADDIN/IEEJ ground ionization process records must reference their asset IDs and differ in dataset checksum.
    provenance_checks = {
        "baseline_dataset_contains_all_processes": baseline["level_count"] == 53 and baseline["kinetic_process_count"] + baseline["transition_count"] == 1490,
        "baseline_fraction_matches_old_solver": max(abs(baseline["fractions"][sp] - float(_fractions_from_pop(states, baseline_pop, REFERENCE_TOTAL_AR)[sp])) for sp in ("ArI", "ArII", "ArIII")) < 1e-8,
        "aladdin_dataset_checksum_differs": rows[1]["dataset_sha256"] != baseline["dataset_sha256"],
        "ieej_dataset_checksum_differs": rows[2]["dataset_sha256"] != baseline["dataset_sha256"],
        "aladdin_process_binding_present": any(
            row["scenario"] == "aladdin_ar1_ground" and row["process_id"].startswith("ion:ArI:T01->") and row["source_id"] == "nifs_aladdin_ar_ionization"
            for row in provenance_all
        ),
        "ieej_process_binding_present": any(
            row["scenario"] == "ieej_ar1_ground" and row["process_id"].startswith("ion:ArI:T01->") and row["source_id"] == "nifs_ieej_ar_cross_sections"
            for row in provenance_all
        ),
        "aladdin_rate_changed": abs(rows[1]["relative_change_ground_ionization_rate"]) > 0.1,
        "ieej_rate_changed": abs(rows[2]["relative_change_ground_ionization_rate"]) > 0.1,
        "aladdin_population_changed": rows[1]["max_fraction_change_vs_baseline"] > 0.05,
        "ieej_population_changed": rows[2]["max_fraction_change_vs_baseline"] > 0.02,
        "aladdin_spectrum_changed": abs(rows[1]["relative_change_total_visible_line_radiance"]) > 1e-6,
    }
    summary = {
        "milestone": "ADH-13 real source-bound AtomicKineticDataset assembly and scenario validation",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scenario_rows": rows,
        "source_binding_checks": provenance_checks,
        "status": "PASS" if all(provenance_checks.values()) else "CHECK",
        "notes": "Each scenario is materialized as an actual AtomicKineticDataset with per-process provenance CSV; ALADDIN/IEEJ scenarios replace only Ar I ground ionization and paired TBR, proving rate/population/spectrum changes follow dataset selection rather than manifest-only changes.",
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
        "status": summary["status"],
        "scenario_rows": [
            {
                "scenario": row["scenario"],
                "kinetic_process_count": row["kinetic_process_count"],
                "fractions": row["fractions"],
                "relative_change_ground_ionization_rate": row["relative_change_ground_ionization_rate"],
                "max_fraction_change_vs_baseline": row["max_fraction_change_vs_baseline"],
                "relative_change_total_visible_line_radiance": row["relative_change_total_visible_line_radiance"],
            }
            for row in summary["scenario_rows"]
        ],
        "source_binding_checks": summary["source_binding_checks"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
