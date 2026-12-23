# ruff: noqa: E501
"""AKD-01..AKD-03: atomic-data gap matrix, source catalog, state/process coverage and literature requests.

Research-only audit of the existing main atomic-data stack. No production changes and no
restricted raw data are copied into tracked locations or external services.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json, write_yaml

DATA = ROOT / "data"
MANIFESTS = DATA / "manifests"
OUT_ROOT = ROOT / "outputs" / "akd01-akd07"


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"not a mapping: {path}")
    return payload


def _parity(configuration: str | None) -> str:
    if not configuration:
        return "unknown"
    text = configuration.replace(" ", "")
    odd = 0
    index = 0
    while index < len(text):
        if text[index] in "spdf":
            orbital = text[index]
            index += 1
            digits = ""
            while index < len(text) and text[index].isdigit():
                digits += text[index]
                index += 1
            count = int(digits) if digits else 1
            if orbital in {"p", "f"} and count % 2 == 1:
                odd += 1
        else:
            index += 1
    return "odd" if odd % 2 else "even"


def _nist_nearest(levels: list[Any], energy_eV: float) -> tuple[Any | None, float]:
    if not levels:
        return None, float("inf")
    best = min(levels, key=lambda item: abs(float(item.energy_eV) - energy_eV))
    return best, abs(float(best.energy_eV) - energy_eV)


def _manifest_hashes() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, path in {
        "nist_ar_i": MANIFESTS / "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
        "nist_ar_ii": MANIFESTS / "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
        "puech": MANIFESTS / "lxcat_puech_ar_complete_20260911.yaml",
        "ngfsrdw": MANIFESTS / "ar_i_ngfsrdw_stage157_v0.2.0.yaml",
        "mixing": MANIFESTS / "ar_i_4s_mixing_stage158_v0.2.0.yaml",
    }.items():
        manifest = _load_yaml(path)
        if name == "puech":
            raw = ROOT / manifest["raw_artifact"]["path"]
            expected = str(manifest["raw_artifact"]["sha256"]).removeprefix("sha256:")
            actual = sha256_file(raw)
            result[name] = {
                "manifest": path.relative_to(ROOT).as_posix(), "manifest_sha256": sha256_file(path),
                "raw": raw.relative_to(ROOT).as_posix(), "raw_sha256": actual,
                "hash_ok": actual == expected, "review_status": manifest.get("review_status"),
                "rights": manifest.get("rights"),
            }
        elif name in {"ngfsrdw", "mixing"}:
            rows = []
            all_ok = True
            for record in manifest.get("files", []):
                raw = ROOT / record["path"]
                expected = str(record["sha256"]).removeprefix("sha256:")
                actual = sha256_file(raw)
                all_ok = all_ok and actual == expected
                rows.append({
                    "path": record["path"], "sha256": actual, "hash_ok": actual == expected,
                    "initial_state": record.get("initial_state"), "selected_process_count": len(record.get("selected_process_ids", [])),
                })
            result[name] = {
                "manifest": path.relative_to(ROOT).as_posix(), "manifest_sha256": sha256_file(path),
                "files": rows, "hash_ok": all_ok,
                "review_status": manifest.get("review_status", manifest.get("human_review_granted")),
                "redistribution_allowed": manifest.get("redistribution_allowed"),
                "commercial_use_allowed": manifest.get("commercial_use_allowed"),
            }
        else:
            raw = ROOT / manifest["raw_artifact"]["path"]
            expected = str(manifest["raw_artifact"]["sha256"]).removeprefix("sha256:")
            actual = sha256_file(raw)
            result[name] = {
                "manifest": path.relative_to(ROOT).as_posix(), "manifest_sha256": sha256_file(path),
                "raw": raw.relative_to(ROOT).as_posix(), "raw_sha256": actual,
                "hash_ok": actual == expected, "review_status": manifest.get("review_status"),
                "rights": manifest.get("source", {}).get("rights_status"),
                "database_version": manifest.get("source", {}).get("database_version"),
            }
    return result


def _build_gap_and_mapping(
    dataset: Any, loaded: Any, hashes: dict[str, Any], nist_levels: dict[str, list[Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    m2_levels = list(loaded.atomic_loaded.snapshot.levels)
    m2_by_energy = {round(level.energy_eV, 6): level for level in m2_levels}

    def state_block(level_id: str) -> dict[str, Any]:
        level = levels.get(level_id)
        if level is None:
            return {
                "level_id": level_id, "species": "missing", "charge_state": "missing",
                "configuration": "", "term": "", "j": "", "parity": "unknown",
                "degeneracy": "", "energy_eV": "",
            }
        charge = "Ar I (Ar)" if level.species == "ArI" else "Ar II (Ar+)" if level.species == "ArII" else level.species
        return {
            "level_id": level.level_id, "species": level.species, "charge_state": charge,
            "configuration": level.configuration or "", "term": level.term or "",
            "j": level.j_value or "", "parity": _parity(level.configuration),
            "degeneracy": level.degeneracy, "energy_eV": level.energy_eV,
        }

    gap_rows: list[dict[str, Any]] = []
    row_index = 0

    def add_row(
        *,
        from_id: str,
        to_id: str,
        category: str,
        required_quantity: str,
        required_coverage: str,
        current_source: str,
        current_quality: str,
        candidates: str,
        license_conditions: str,
        blocks: str,
        sensitivity: str,
        status: str,
        notes: str = "",
        charge_state_override: str | None = None,
    ) -> None:
        nonlocal row_index
        row_index += 1
        lower = state_block(from_id)
        upper = state_block(to_id)
        gap_rows.append({
            "row_id": f"G{row_index:04d}",
            "charge_state": charge_state_override or lower["charge_state"],
            "species": lower["species"],
            "from_level_id": from_id, "to_level_id": to_id,
            "from_configuration": lower["configuration"], "from_term": lower["term"],
            "from_j": lower["j"], "from_parity": lower["parity"],
            "from_g": lower["degeneracy"], "from_energy_eV": lower["energy_eV"],
            "to_configuration": upper["configuration"], "to_term": upper["term"],
            "to_j": upper["j"], "to_parity": upper["parity"],
            "to_g": upper["degeneracy"], "to_energy_eV": upper["energy_eV"],
            "process_category": category,
            "required_physical_quantity": required_quantity,
            "required_coverage": required_coverage,
            "current_source": current_source,
            "current_data_quality": current_quality,
            "candidate_alternative_sources": candidates,
            "license_and_use_conditions": license_conditions,
            "blocks_capability": blocks,
            "sensitivity_target_lines_and_parameters": sensitivity,
            "status": status, "notes": notes,
        })

    def classify_process(process: Any) -> tuple[str, str, str]:
        pid = process.process_id
        kind = str(process.kind)
        if kind == "excitation":
            if pid.startswith("exc:I:ArI:g"):
                return "electron_impact_excitation_ground", "Maxwellian k m3/s; energy-resolved sigma m2 for EEDF", "high: Ar I 4s/4p populations, line ratios, Te"
            if pid.startswith("exc:I:ArI:4s") and "->ArI:4p" in pid:
                return "electron_impact_excitation_stepwise", "Maxwellian k m3/s; energy-resolved sigma m2", "high: metastable/4p feed, 811/750/696 nm lines"
            if pid.startswith("exc:I:ArI:4s") and "->ArI:4s" in pid:
                return "electron_impact_excitation_4s_mixing", "Maxwellian k m3/s; energy-resolved sigma m2", "high: 4s metastable balance and line ratios"
            if pid.startswith("exc:II:"):
                return "ArII_electron_impact_excitation", "state-resolved collision strength Omega/Upsilon, sigma m2, Maxwellian k m3/s", "high: Ar II visible line ratios and Ar+ internal populations"
        if kind == "deexcitation":
            if pid.startswith("deexc:I:ArI:4p") or pid.startswith("deexc:I:ArI:4s"):
                return "electron_impact_deexcitation_ArI", "Maxwellian k m3/s (detailed balance link)", "high: excited-state depopulation"
            if pid.startswith("deexc:II:"):
                return "ArII_electron_impact_deexcitation", "state-resolved k m3/s or detailed-balance reverse", "high: Ar II visible line ratios and Ar+ internal populations"
        if kind == "ionization":
            if pid.startswith("ion:I:g->"):
                return "electron_impact_ionization_ground", "Maxwellian k m3/s; sigma m2", "high: Ar II fraction / charge balance"
            if pid.startswith("ion:I:ArI:4s"):
                return "electron_impact_stepwise_ionization", "Maxwellian k m3/s; sigma m2", "high: Ar II fraction near threshold"
            if pid.startswith("ion:II:"):
                return "ArII_electron_impact_ionization", "state-resolved sigma m2 / Maxwellian k m3/s", "high: Ar III boundary / charge balance"
        if kind == "recombination" and pid.startswith("rr:"):
            return "radiative_recombination", "state-resolved effective k m3/s; radiative/recombination cross-section", "high: Ar II/Ar I charge balance"
        if kind == "recombination" and pid.startswith("dr:"):
            return "dielectronic_recombination", "state-resolved effective k m3/s / ADF09-like strength", "high: Ar II/Ar I low-Te balance"
        if kind == "recombination" and pid.startswith("tbr:"):
            return "three_body_recombination", "state-resolved k m6/s", "high: high-density charge balance"
        return f"other_{kind}", "Maxwellian k m3/s", "medium"

    for process in dataset.processes:
        category, required, sensitivity = classify_process(process)
        source = process.source_id
        if source == "atm01-hypothesis" or source.startswith("atm01"):
            quality = "parameterized_theoretical_hypothesis; not measured; no uncertainty distribution"
            candidates = "NIST ASD, OPEN-ADAS ADF04/07/08/09/11, IAEA AMDIS/NIFS CollisionDB, literature (McElroy 2024; Tayal & Henry 1996), FAC independent calculation"
            license_text = "public metadata verifiable; OPEN-ADAS/local LXCat require review/permission; synthetic hypothesis has no external license"
            status = "present_parameterized_only_not_validated"
        elif "hyp" in source:
            quality = "parameterized_theoretical_hypothesis"
            candidates = "OPEN-ADAS, NIST, LXCat, literature, FAC"
            license_text = "source review required; no measured license"
            status = "present_parameterized_only_not_validated"
        else:
            quality = str(source)
            candidates = "OPEN-ADAS, NIST, LXCat, literature, FAC"
            license_text = "pending review"
            status = "present_pending_review"
        if process.from_level_id.startswith("ArII:") or process.to_level_id.startswith("ArII:") or process.from_level_id.startswith("ArIII:") or process.to_level_id.startswith("ArIII:"):
            blocks = "Ar_III_boundary" if ("ArIII:" in process.from_level_id or "ArIII:" in process.to_level_id) else "Ar_II_CR_and_coupled_charge_model"
        elif process.from_level_id.startswith("ArI:"):
            blocks = "Ar_I_CR_validated"
        else:
            blocks = "Ar_II_CR_and_coupled_charge_model"
        add_row(
            from_id=process.from_level_id, to_id=process.to_level_id,
            category=category, required_quantity=required,
            required_coverage="Te 1.0-4.5 eV (target 0.5-6 eV); ne 1e15-1e22 m-3; EEDF for sigma",
            current_source=source, current_quality=quality,
            candidates=candidates, license_conditions=license_text,
            blocks=blocks,
            sensitivity=sensitivity, status=status,
            notes=f"model assay: {getattr(process.quantity, 'value', process.quantity)} {process.unit}",
        )

    transitions = dataset.snapshot.transitions
    for transition in transitions:
        is_escape = "resonance_escape" in transition.transition_id
        is_synthetic_ar2 = transition.transition_id.startswith("ArII:") or transition.source_id.startswith("atm01-hyp-ar2")
        if is_synthetic_ar2:
            quality = "synthetic representative Ar II level/A-value in parameterized model; not NIST/M2 reference; human review pending"
            status = "present_synthetic_representative_not_validated"
            candidates = "NIST ASD Ar II (with corrected air/vacuum convention), OPEN-ADAS ADF04, McElroy 2024/Tayal & Henry 1996, FAC independent calculation"
        elif is_escape:
            quality = "NIST A * explicit beta trapping assumption (beta_1s4=0.01, beta_1s2=0.1)"
            status = "present_machine_parsed_pending_human_review"
            candidates = "NIST ASD 5.12, laboratory optical-depth measurements"
        else:
            quality = "NIST ASD reference/M2 machine snapshot; human review pending"
            status = "present_machine_parsed_pending_human_review"
            candidates = "NIST ASD 5.12, VALD, OPEN-ADAS ADF04, laboratory optical-depth measurements"
        add_row(
            from_id=transition.upper_level_id, to_id=transition.lower_level_id,
            category="effective_resonance_escape_decay" if is_escape else "spontaneous_radiative_emission",
            required_quantity="Einstein A s-1 + vacuum/air wavelength nm" if not is_escape else "beta*A effective escape rate s-1 + gamma/gas assumptions",
            required_coverage="all target Ar I/Ar II visible/NIR branches; wavelength 300-1150 nm; effect on trapping",
            current_source=transition.source_id,
            current_quality=quality,
            candidates=candidates,
            license_conditions="NIST rights review required before redistribution/commercial use; local research snapshot only" if not is_synthetic_ar2 else "synthetic model assumption; no external experimental licence; future replacement requires licensed NIST/OPEN-ADAS/author data",
            blocks="spectral_forward_model_Ar_II" if transition.transition_id.startswith("ArII:") else "spectral_forward_model_Ar_I",
            sensitivity="high: target OES line intensity and line ratios" if not is_escape else "medium-high: resonance-state populations and trapping",
            status=status,
            notes=f"lambda={transition.wavelength_nm:.6f} nm {transition.wavelength_medium.value}; A={transition.einstein_a_s:.6g} s-1",
        )

    # Dedicated 54-pair public EEDF collision audit (already on main).
    def add_public_channel(family: str, mapped: Any, source_label: str) -> None:
        if family == "ground":
            _lower_energy, upper_m2 = 0.0, loaded.atomic_loaded.snapshot.levels
            target = next(level for level in upper_m2 if level.level_id == mapped.atomic_level_id)
            lower_aligned = "ArI:g"
            upper_aligned = next((lid for lid, st in levels.items() if st.species == "ArI" and abs(st.energy_eV - target.energy_eV) < 1e-4), target.level_id)
        else:
            lower_m2 = next(level for level in loaded.atomic_loaded.snapshot.levels if level.level_id == mapped.lower_level_id)
            upper_m2 = next(level for level in loaded.atomic_loaded.snapshot.levels if level.level_id == mapped.upper_level_id)
            lower_aligned = next((lid for lid, st in levels.items() if st.species == "ArI" and abs(st.energy_eV - lower_m2.energy_eV) < 1e-4), lower_m2.level_id)
            upper_aligned = next((lid for lid, st in levels.items() if st.species == "ArI" and abs(st.energy_eV - upper_m2.energy_eV) < 1e-4), upper_m2.level_id)
        threshold = getattr(mapped, "threshold_eV", None)
        if threshold is None:
            threshold = getattr(getattr(mapped, "process", None), "threshold_eV", None)
        process_id = getattr(mapped, "process_id", None)
        if process_id is None:
            process_id = getattr(getattr(mapped, "process", None), "process_id", None)
        add_row(
            from_id=lower_aligned, to_id=upper_aligned,
            category=f"public_54_channel_{family}",
            required_quantity="cross_section m2 on increasing eV grid + EEDF/Maxwellian forward/reverse rate",
            required_coverage="EEDF energy coverage above threshold; Te 1.0-4.5 eV; ne 1e15-1e22 m-3",
            current_source=source_label,
            current_quality="local raw file SHA-256 verified; machine mapped; human_review_granted=false; theoretical/summary cross section",
            candidates="same 54 local channels + NIST/OPEN-ADAS/McElroy 2024/independent FAC cross-check",
            license_conditions="LXCat Puech/NGFSRDW: redistribution_allowed=false, commercial_use_allowed=false; local research only until permission",
            blocks="research_EEDF_integration_available; production_model_admission_blocked_pending_human_review",
            sensitivity="high: EEDF rate coefficients, metastable/4p populations and line ratios",
            status="available_research_only_pending_review",
            notes=f"family={family}; process_id={process_id}; threshold_eV={threshold}",
        )

    for mapped in loaded.ground_mapped:
        add_public_channel("ground", mapped, "LXCat Puech Ar local export (data/raw/lxcat_puech_ar_complete_20260911.txt)")
    for mapped in loaded.stepwise_mapped:
        add_public_channel("stepwise", mapped, "LXCat NGFSRDW local export (4 files, manifest ar_i_ngfsrdw_stage157_v0.2.0)")
    for mapped in loaded.mixing_mapped:
        add_public_channel("mixing", mapped, "LXCat 4s mixing local export (3 files, manifest ar_i_4s_mixing_stage158_v0.2.0)")

    required_missing = [
        ("ArI:g", "ArII:g1", "photoionization", "bound-free sigma m2 / partial photoionization", "photon 15.76-100 eV", "no local Ar I photoionization table", "NIST, OPEN-ADAS, TOPbase/VAMDC, literature", "Ar II/Ar I photo-driven charge balance; blocked in current external-bath model"),
        ("ArI:4s1", "ArII:g1", "photoionization_excited", "bound-free sigma m2", "photon threshold ~3.4-4.2 eV", "no local excited-state photoionization table", "TOPbase/VAMDC/NIST/literature/FAC", "radiation transport and excited-state photoionization"),
        ("ArII:g1", "ArIII:g1", "electron_impact_ionization_ArII_ArIII", "sigma m2 / Maxwellian k m3/s", "Te 1-10 eV / incident 27.6 eV+", "no local Ar II ionization data; current 23-state model truncates at Ar II", "OPEN-ADAS ADF07 (szd97#ar.dat candidate), IAEA AMDIS, NIST, FAC/DW calculation", "Ar III boundary / high-density charge balance"),
        ("ArII:g1", "ArIII:g1", "photoionization_ArII_ArIII", "bound-free sigma m2", "photon 27.6-150 eV", "absent", "TOPbase/VAMDC/NIST/FAC", "Ar III boundary"),
        ("ArIII:g1", "ArII:g1", "radiative_dielectronic_recombination_ArIII", "state-resolved RR/DR k m3/s", "Te 1-10 eV, low-density coronal and CR", "absent (Ar III not in local snapshot)", "OPEN-ADAS ADF08/ADF09/ADF11 (Ar+ low-charge gap), literature, FAC", "Ar III boundary / recombination closure"),
        ("ArIII:g1", "ArII:g1", "three_body_recombination_ArIII", "k m6/s", "ne 1e16-1e22 m-3", "absent", "OPEN-ADAS ADF11 effective only as cross-check, literature, FAC", "high-density Ar III boundary"),
        ("ArII:4p1", "ArII:4s1", "ArII_excitation_data_validated", "fine-structure collision strength Omega / effective Upsilon / sigma", "Te 0.5-10 eV / E 0-500 eV", "aligned model contains representative synthetic ArII rates only", "OPEN-ADAS ADF04 (cllike_dcg07#ar1.dat, ssh42_cs_ic#ar1.dat), McElroy 2024, Tayal & Henry 1996, FAC", "Ar II visible line ratios (476/480/488 nm) and Ar+ internal populations"),
        ("ArIII:g1", "ArIII:4s1", "ArIII_excitation", "collision strength / rate", "Te 1-10 eV", "absent; Ar III boundary not modelled", "NIST/OPEN-ADAS/ADMC/FAC", "Ar III spectral boundary"),
    ]
    for from_id, to_id, category, quantity, coverage, _current, candidates, blocks in required_missing:
        add_row(
            from_id=from_id, to_id=to_id, category=category,
            required_quantity=quantity, required_coverage=coverage,
            current_source="none_local", current_quality="missing",
            candidates=candidates,
            license_conditions="public database metadata/search allowed; no redistribution of restricted files; obtain permission for candidate files",
            blocks=blocks, sensitivity="high: charge-state distribution, Ar II/Ar III line ratios, applicability boundary",
            status="missing_required_for_capability",
            notes="required capability gap; not zero-filled and not replaced by arbitrary charge-state allocation",
            charge_state_override="Ar II (Ar+) -> Ar III (Ar2+)" if "ArIII" in to_id or "ArIII" in from_id else None,
        )
    add_row(
        from_id="Ar2+:molecular_ion", to_id="Ar2+:molecular_ion", category="species_identity_exclusion",
        required_quantity="not an atomic Ar I/Ar II/Ar III channel", required_coverage="n/a",
        current_source="not_applicable", current_quality="explicitly filtered out of atomic snapshot search",
        candidates="molecular Ar2+ database requires separate project scope", license_conditions="n/a",
        blocks="none for atomic model; prevents accidental Ar2+ conflation", sensitivity="none",
        status="excluded_scope_boundary",
        notes="Search/catalog distinguishes Ar I (neutral), Ar II/Ar+ (singly ionized), Ar III/Ar2+ (doubly ionized) and molecular Ar2+; molecular ion is not conflated with atomic Ar II.",
        charge_state_override="molecular ion Ar2+ (Ar-Ar+)",
    )

    # State mapping CSV for existing states plus explicit ArIII boundary placeholders.
    state_rows: list[dict[str, Any]] = []
    for level in dataset.snapshot.levels:
        m2_match = m2_by_energy.get(round(level.energy_eV, 6)) if level.species == "ArI" and level.energy_eV > 0 else None
        nist_list = nist_levels.get(level.species, [])
        nist_best, nist_diff = _nist_nearest(nist_list, level.energy_eV)
        if level.species == "ArI":
            mapping_status = "machine_matched_to_m2_and_nist_pending_human_review" if nist_diff <= 0.02 else "partially_matched_pending_review"
        else:
            mapping_status = "machine_matched_to_nist_pending_human_review" if nist_diff <= 0.02 else "representative_level_not_uniquely_mapped"
        state_rows.append({
            "model_level_id": level.level_id, "species": level.species,
            "charge_state": "Ar I (neutral)" if level.species == "ArI" else "Ar II (Ar+)",
            "configuration": level.configuration or "", "display_name": level.display_name,
            "term": level.term or "", "j_value": level.j_value or "",
            "parity": _parity(level.configuration), "degeneracy": level.degeneracy,
            "energy_eV": level.energy_eV, "source_id": level.source_id,
            "m2_level_id": m2_match.level_id if m2_match else "",
            "nist_level_id": nist_best.level_id if nist_best else "",
            "nist_energy_diff_eV": nist_diff if nist_best else "",
            "mapping_status": mapping_status,
            "mapping_evidence": "energy match <=1e-4 eV for M2; nearest local NIST energy within 0.02 eV for review" if level.species == "ArI" else "nearest local NIST Ar II energy; representative synthetic Ar II levels require human review",
        })
    for placeholder, label in (
        ("ArIII:g1", "Ar III (Ar2+) ground boundary placeholder"),
        ("ArIII:4s1", "Ar III (Ar2+) 4s boundary placeholder"),
        ("ArIII:g_photo", "Ar III photoionization boundary placeholder"),
    ):
        state_rows.append({
            "model_level_id": placeholder, "species": "ArIII", "charge_state": "Ar III (Ar2+)",
            "configuration": "", "display_name": label, "term": "", "j_value": "", "parity": "unknown",
            "degeneracy": "", "energy_eV": "", "source_id": "none_local",
            "m2_level_id": "", "nist_level_id": "", "nist_energy_diff_eV": "",
            "mapping_status": "missing_no_local_nist_asd_snapshot",
            "mapping_evidence": "boundary requirement only; no values fabricated; obtain NIST/OPEN-ADAS/FAC data before use",
        })

    # Aggregate process coverage by category.
    by_category: dict[str, dict[str, Any]] = {}
    for row in gap_rows:
        cat = row["process_category"]
        entry = by_category.setdefault(cat, {
            "process_category": cat, "row_count": 0, "present_configured_or_machine_parsed": 0,
            "available_public_research_only": 0, "validated_public": 0, "missing_or_parameterized_only": 0,
            "blocks_count": 0, "notes": "",
        })
        entry["row_count"] += 1
        status = row["status"]
        if status in {"present_machine_parsed_pending_human_review", "present_pending_review"}:
            entry["present_configured_or_machine_parsed"] += 1
        elif status == "available_research_only_pending_review":
            entry["available_public_research_only"] += 1
        else:
            entry["missing_or_parameterized_only"] += 1
        if status in {"missing_required_for_capability", "present_synthetic_representative_not_validated", "present_parameterized_only_not_validated"} or "blocked" in row["blocks_capability"] or "missing" in row["blocks_capability"]:
            entry["blocks_count"] += 1
    for cat, entry in by_category.items():
        if cat.startswith("public_54_channel"):
            entry["notes"] = "54 public Ar I pairs: legally usable for local research EEDF integration, not production-admitted until human review and admission"
        elif cat.startswith("ArII") or "recombination" in cat or "ionization" in cat:
            entry["notes"] = "validated state-resolved public data missing or only synthetic parameterization present"
        else:
            entry["notes"] = "existing model inventory"
    coverage_rows = [by_category[key] for key in sorted(by_category)]
    return gap_rows, state_rows, coverage_rows


def _source_catalog(hashes: dict[str, Any]) -> dict[str, Any]:
    queries = [
        "electron impact excitation cross sections", "effective collision strengths",
        "fine structure resolved excitation", "metastable excitation", "stepwise ionization",
        "electron impact ionization", "radiative recombination", "dielectronic recombination",
        "three-body recombination", "photoionization", "argon isonuclear sequence",
        "collisional radiative model argon",
    ]
    sources = [
        {
            "source_id": "local-nist-asd-ar-i-ii", "category": "NIST ASD",
            "name": "NIST ASD 5.12 local vacuum exports Ar I / Ar II",
            "url": "https://physics.nist.gov/PhysRefData/ASD/lines_form.html",
            "access_date": "2026-12-11", "search_date": "2026-12-23",
            "species_scope": ["Ar I", "Ar II"], "access_status": "local_raw_file_hash_verified",
            "license_status": "review_required_before_redistribution_or_commercial_use",
            "usable_artifacts": [hashes["nist_ar_i"]["raw"], hashes["nist_ar_ii"]["raw"]],
            "restrictions": "machine_parsed_pending_human_review; local research only, no release redistribution",
            "notes": "NIST ASD contains energy levels, wavelengths, A-values; no electron-impact collision rates in these exports",
        },
        {
            "source_id": "local-lxcat-puech-ngfsrdw", "category": "LXCat",
            "name": "LXCat Ar contributors: Puech, NGFSRDW, IST-Lisbon/Biagi/BSR (metadata only for non-local)",
            "url": "https://www.lxcat.net/",
            "access_date": "2026-09-11/2026-12-03", "search_date": "2026-12-23",
            "species_scope": ["Ar I"], "access_status": "local_puech_and_ngfsrdw_files_hash_verified",
            "license_status": "local_exports_redistribution_allowed=false; commercial_use_allowed=false",
            "usable_artifacts": ["data/raw/lxcat_puech_ar_complete_20260911.txt", "data/raw/ngfsrdw_20261203/"],
            "restrictions": "no redistribution; NGFSRDW unreviewed; zero_onset assumption recorded",
            "notes": "Puech: 14 ground excitation + 1 ionization + elastic; NGFSRDW: 34 stepwise + 6 mixing mapped pairs. LXCat contributors Puech/NGFSRDW/IST-Lisbon/Biagi/BSR/Morgan metadata checked; non-local contributors not downloaded without licence review.",
        },
        {
            "source_id": "open-adas", "category": "OPEN-ADAS",
            "name": "OPEN-ADAS Ar I/Ar II/Ar III candidate entries (ADF04/ADF07/ADF08/09/ADF11)",
            "url": "https://open.adas.ac.uk/",
            "access_date": "metadata_seen", "search_date": "2026-12-23",
            "species_scope": ["Ar I", "Ar II (Ar+)", "Ar III (Ar2+)"],
            "access_status": "public_metadata_only; permission_request_recorded_in_V010F_2026-12-20; no new raw download",
            "license_status": "personal_use_downloads; commercial/redistribution requires written permission",
            "usable_artifacts": [],
            "restrictions": "Do not resend or duplicate existing OPEN-ADAS permission request; do not redistribute raw .dat without written response",
            "notes": "Candidate entries: cllike_dcg07#ar1.dat (term-resolved, cannot split J), ssh42_cs_ic#ar1.dat (fine-structure candidate, state mapping not unique), szd97#ar.dat (Ar+ ionization ADF07), scd89/ acd89 ADF11 effective coefficients. Local download blocked/awaiting permission.",
        },
        {
            "source_id": "iaea-amdis-nifs", "category": "IAEA AMDIS / NIFS / ALADDIN",
            "name": "IAEA ALADDIN/AMDIS (CollisionDB) and NIFS atomic/molecular numerical database",
            "url": "https://www-amdis.iaea.org/ALADDIN/ ; https://dpc.nifs.ac.jp/DB/ ; https://amdis.iaea.org/",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II (Ar+)", "Ar III (Ar2+)"],
            "access_status": "metadata/search discovery only; registration or query interface may apply",
            "license_status": "evaluated/bibliographic database; verify terms/attribution per record",
            "usable_artifacts": [],
            "restrictions": "No automated scraping or bypass of registration; record exact query/evaluated provenance before import",
            "notes": "NIFS database includes electron-impact excitation/ionization/recombination (AMDIS EXC/REC) records and critical evaluations; IAEA CollisionDB/ALADDIN is primary evaluated collision source. Needs targeted query for Ar I/Ar II/Ar III fine-structure records; not yet admitted locally.",
        },
        {
            "source_id": "vamdc-vald-topbase", "category": "VAMDC / VALD / TOPbase",
            "name": "VAMDC portal, VALD, TOPbase atomic structure/photoionization",
            "url": "https://www.vamdc.org/ ; https://vald.astro.uu.se/ ; https://topbase.obspm.fr/",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II (Ar+)"],
            "access_status": "public metadata search; no authenticated bulk download performed",
            "license_status": "record-dependent; attribution/terms must be checked per node",
            "usable_artifacts": [],
            "restrictions": "Do not equate accessible web pages with redistribution rights",
            "notes": "Relevant mainly for radiative/photoionization/atomic-structure cross-checks; no local Ar photoionization or new VALD/TOPbase table imported. TOPbase/VAMDC query needed for Ar I/Ar II photoionization and oscillator strengths.",
        },
        {
            "source_id": "lanl-atomic", "category": "LANL",
            "name": "LANL public atomic physics data services",
            "url": "https://www.lanl.gov/ ; https://trac.lanl.gov/",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II"],
            "access_status": "metadata search; dedicated LANL Ar atomic collision dataset not identified in top web search",
            "license_status": "unknown/site terms; must verify before download",
            "usable_artifacts": [],
            "restrictions": "No blind download or redistribution",
            "notes": "Search found LANL atomic-physics references and generic data services; no Ar-specific electron-impact collision dataset was identified for immediate legal import. Re-query LANL atomic data group/OSTI records if needed.",
        },
        {
            "source_id": "nasa-ntrs-osti", "category": "NASA NTRS / OSTI",
            "name": "NASA NTRS and DOE OSTI technical reports",
            "url": "https://ntrs.nasa.gov/ ; https://www.osti.gov/",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II"],
            "access_status": "metadata search; reports accessible via public search pages subject to report terms",
            "license_status": "US government report terms vary; verify per record before reuse",
            "usable_artifacts": [],
            "restrictions": "No fabricated report data; use only records with clear publication/rights metadata",
            "notes": "OSTI/NTRS searches recovered general atomic-data reports and Atomic Data and Nuclear Data Tables references; no machine-readable Ar-specific CR dataset with clear reuse licence was located in top hits. Continue bibliographic/author request route for tables.",
        },
        {
            "source_id": "zenodo-figshare-dryad", "category": "Zenodo / Figshare / Dryad",
            "name": "Zenodo/Figshare/Dryad public dataset repositories",
            "url": "https://zenodo.org/ ; https://figshare.com/ ; https://datadryad.org/",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II", "Ar III"],
            "access_status": "Zenodo API query executed; top hits were not Ar atomic collision datasets",
            "license_status": "record-dependent (many CC licenses); check each record",
            "usable_artifacts": [],
            "restrictions": "Do not download unrelated/liquid-argon neutrino datasets or treat them as Ar atomic data",
            "notes": "Zenodo API query 'argon electron impact excitation cross sections' returned mostly molecular/neutrino records (e.g., N2O, O2, MicroBooNE liquid argon) rather than Ar atomic collision tables; no Ar-specific FAC/atomic gross-section dataset identified in top 5. Figshare/Dryad web metadata search also did not identify a clear reusable Ar atomic dataset; targeted author/database requests remain.",
        },
        {
            "source_id": "fac-code", "category": "Independent theoretical calculation",
            "name": "Flexible Atomic Code (FAC / pfac) public source",
            "url": "https://github.com/flexible-atomic-code/fac",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II (Ar+)", "Ar III (Ar2+)"],
            "access_status": "public GPLv3 source cloned in independent WSL environment; compiler build attempted",
            "license_status": "GPL-3.0 for FAC source; independent execution/file exchange does not change repository licensing",
            "usable_artifacts": ["WSL ~/akd-fac/fac (independent environment, not tracked)"],
            "restrictions": "Unvalidated FAC output only independent theoretical candidate; no experimental/authoritative claim; do not link GPL code into repository core",
            "notes": "FAC supports Dirac-Fock structure, transition probabilities, electron-impact excitation/ionization and CR; near-threshold resonances absent in distorted-wave mode must not be hidden by scaling.",
        },
        {
            "source_id": "literature-2021-2024-1996", "category": "Literature / author data",
            "name": "Chung et al. 2021 (Atoms 9,100); McElroy et al. 2024 (JQSRT 325,109080); Tayal & Henry 1996 (JPhysB 29,3443)",
            "url": "https://doi.org/10.3390/atoms9040100 ; https://doi.org/10.1016/j.jqsrt.2024.109080 ; https://doi.org/10.1088/0953-4075/29/15/017",
            "search_date": "2026-12-23", "species_scope": ["Ar I", "Ar II (Ar+)"],
            "access_status": "metadata/abstract fetched via Crossref/publisher/MDPI; full raw data not automatically downloaded",
            "license_status": "Chung 2021 CC BY 4.0; McElroy 2024 CC BY 4.0 (paper; raw data availability must be checked); Tayal 1996 paywalled",
            "usable_artifacts": [],
            "restrictions": "Do not redistribute paywalled tables without permission; email drafts only, not sent until owner authorization",
            "notes": "Chung 2021 data availability: 'Numerical data for cross sections can be obtained from the authors upon request.' McElroy 2024 authors: McElroy, Ramsbottom, Ballance, Badnell, O'Mullane, Loch, Williamson. Tayal & Henry 1996 R-matrix 9/19-state effective collision strengths; article access not subscribed.",
        },
    ]
    return {
        "schema_version": "akd-source-catalog/1.0.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "search_queries": queries,
        "distinction_rule": "Exact species matching: Ar I (neutral), Ar II/Ar+ (charge +1 atomic ion), Ar III/Ar2+ (charge +2 atomic ion), molecular Ar2+ (Ar-Ar+ dimer) is excluded from atomic kinetics and catalogued separately.",
        "deduplication_rule": "A source gets one canonical source_id with local path/SHA-256 or public URL; mirror/retrieval aliases are recorded inside the same record, never double-counted.",
        "sources": sources,
    }


def _conflict_rows(hashes: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "conflict_id": "CONF-01", "topic": "Ar II visible vacuum wavelength",
            "source_a": "aligned model Ar II visible 476.487/480.602/487.986 nm (labelled vacuum)",
            "source_b": "NIST ASD Ar II vacuum snapshot nearest 476.620/480.736/488.123 nm",
            "observed_difference": "0.1327/0.1344/0.1366 nm vs NIST vacuum; after standard-air conversion NIST wavelengths match aligned values to <=0.0006 nm",
            "assessment": "resolved as air/vacuum convention mismatch for visible Ar II lines: aligned values are standard-air wavelengths but labelled vacuum; synthetic state energies not changed",
            "resolution_required": "human NIST review; keep frozen production snapshot unchanged; label visible Ar II positions standard-air and re-derive vacuum energies explicitly in research mapping",
        },
        {
            "conflict_id": "CONF-02", "topic": "Ar I ground excitation rates",
            "source_a": "aligned parameterized theoretical hypothesis rates",
            "source_b": "local LXCat Puech public cross sections Maxwellian-averaged",
            "observed_difference": "Puech/aligned ratio 0.0745-1.331, median 0.184 (from ATM-12 audit)",
            "assessment": "model hypothesis differs substantially from public data; not interchangeable",
            "resolution_required": "replace only in research candidate; human scientific review before production",
        },
        {
            "conflict_id": "CONF-03", "topic": "Ar I stepwise/mixing rates",
            "source_a": "aligned parameterized theoretical hypothesis rates",
            "source_b": "local LXCat NGFSRDW/mixing zero_onset Maxwellian-averaged cross sections",
            "observed_difference": "NGFSRDW/aligned ratio 0.372-1126, median 33.7",
            "assessment": "large threshold/resonance/parameterization discrepancy; NGFSRDW review_status unreviewed",
            "resolution_required": "independent FAC/literature cross-check and human review; no arbitrary rescaling",
        },
        {
            "conflict_id": "CONF-04", "topic": "Ar I population/radiance between 15-state public and 23-state parameterized models",
            "source_a": "M2 15-state public-rate model (Puech/NGFSRDW)",
            "source_b": "aligned 23-state parameterized model",
            "observed_difference": "excited population ratio 0.0014-0.582; 29-line radiance ratio median 0.161, log-correlation 0.980",
            "assessment": "relative pattern correlated, absolute intensity and population partitioning not validated",
            "resolution_required": "new data-driven research candidate and uncertainty analysis; no experimental claim",
        },
        {
            "conflict_id": "CONF-05", "topic": "Wavelength medium convention",
            "source_a": "M2 public snapshot transition wavelength (air values as listed in manifest/snapshot)",
            "source_b": "aligned NIST snapshot transition wavelength (vacuum values)",
            "observed_difference": "~0.13-0.18 nm at 667-812 nm for matched lines; mapping must use transition ID",
            "assessment": "documented convention mismatch; energy/radiance comparisons use transition IDs and explicit unit conversion",
            "resolution_required": "keep vacuum/air declaration explicit in all merged outputs",
        },
        {
            "conflict_id": "CONF-06", "topic": "Ar II kinetic data provenance",
            "source_a": "aligned Ar II representative states and synthetic collisions/recombination",
            "source_b": "OPEN-ADAS ADF04/ADF07 and McElroy 2024/Tayal 1996 public literature metadata",
            "observed_difference": "no local validated Ar II electron-impact/ionization/recombination tables; candidate ADF04 state mapping non-unique",
            "assessment": "Ar II CR remains blocked from validated public data; current Ar II rates are hypotheses",
            "resolution_required": "obtain licensed tables/author data, unique NIST state mapping, or validated FAC+literature comparison",
        },
        {
            "conflict_id": "CONF-07", "topic": "Ar III boundary",
            "source_a": "existing model truncates charge states at Ar II",
            "source_b": "target capability requires Ar II->Ar III ionization/photoionization and Ar III recombination boundary",
            "observed_difference": "absent local Ar III snapshot and processes",
            "assessment": "cannot claim high-density/Ar III charge balance; boundary remains blocked",
            "resolution_required": "NIST/OPEN-ADAS/FAC Ar III dataset and scientific decision on self-consistent charge feedback",
        },
    ]


def _author_drafts() -> str:
    return """# AKD-03 作者数据申请邮件草稿（未发送）

> 生成说明：以下为草稿，不包含编造的邮箱地址；发送前须由负责人授权并核实通讯作者联系方式。OPEN-ADAS 书面许可申请已在 V0.10-F 记录（2026-12-20 已提交），本流程不重复发送该申请。草稿均未自动发送。

## 草稿 1：McElroy et al. 2024 (Ar II atomic structure/excitation/CR)

收件人：[通讯作者邮箱待核实；作者：N.E. McElroy, C.A. Ramsbottom, C.P. Ballance, N.R. Badnell, M.G. O'Mullane, S.D. Loch, E.N. Williamson]
主题：Request for Ar II atomic structure and electron-impact excitation data (JQSRT 325, 109080, 2024)

正文：
Dear Dr. McElroy and co-authors,

We are building an open, provenance-tracked atomic-data workflow for low-temperature argon plasma collisional-radiative modelling in the ArSpecTwin project. We read your 2024 JQSRT article “Atomic structure, electron-impact excitation and collisional-radiative modelling for Ar II” (DOI: 10.1016/j.jqsrt.2024.109080). We would be grateful if you could share machine-readable data for the Ar II model, specifically:

1. Fine-structure energy-level table with configurations, terms, J, parity, statistical weights and energies (eV/cm^-1).
2. Einstein A-values (s^-1) and wavelengths (with medium/air-vacuum convention).
3. Energy-resolved electron-impact excitation collision strengths or cross sections, including threshold and resonance treatment.
4. Maxwellian effective collision strengths (Upsilon) on the temperature grid, with stated interpolation/averaging convention.
5. State-resolved electron-impact ionization and recombination (RR/DR/TBR/effective) data if available.
6. Applicable temperature/density/energy ranges, estimated uncertainties, and any known limitations.
7. The data-use licence or conditions under which we may retain and use the data for academic research, and how you would like the data to be cited/acknowledged.

Please let us know whether the data are already deposited in an open repository or whether a data-sharing agreement is needed. We will not redistribute restricted files without explicit permission.

Best regards,
[Name / Institution / verified return address]

## 草稿 2：Chung et al. 2021 (Population Kinetics Modeling of Low-Temperature Argon Plasma)

收件人：[通讯作者邮箱待核实；作者：Hyun-Kyung Chung, Mi-Young Song 等，Atoms 2021, 9(4), 100]
主题：Request for numerical cross-section / population-kinetics data (Atoms 2021, 9, 100)

正文：
Dear Dr. Chung and co-authors,

We are developing a provenance-tracked Ar low-temperature plasma CR workflow and read your Atoms 2021 paper “Population Kinetics Modeling of Low-Temperature Argon Plasma” (DOI: 10.3390/atoms9040100), whose Data Availability Statement states that numerical cross-section data can be obtained from the authors upon request. We would like to request:

1. The numerical cross sections / rate coefficients used for electron-impact excitation, de-excitation, ionization and recombination (with units and energy/temperature grids).
2. Ar I/Ar II level list, radiative A-values, and any wall quenching/neutralization assumptions used in the model.
3. Applicable Te/ne ranges, EEDF/radiation-trapping assumptions and uncertainties.
4. Data-use/licence conditions and preferred citation/acknowledgement text.

We will keep any shared files local and will not redistribute them without permission.

Best regards,
[Name / Institution / verified return address]

## 草稿 3：Tayal & Henry 1996 (Ar II collision strengths)

收件人：[通讯作者/作者邮箱待核实；作者：S. S. Tayal and R. J. W. Henry, J. Phys. B 29, 3443 (1996)]
主题：Request for Ar II R-matrix collision-strength tables (J. Phys. B 29, 3443, 1996)

正文：
Dear Dr. Tayal and Dr. Henry,

We are comparing independent Ar II electron-impact excitation data for low-temperature argon plasma diagnostics. Our institution does not have subscription access to J. Phys. B 29, 3443 (1996), “Collision strengths for electron impact excitation of inelastic transitions in Ar II” (DOI: 10.1088/0953-4075/29/15/017). We would be grateful for machine-readable tables or reprints of:

1. Target-state energies, configurations, terms, J/parity and statistical weights for the 9- and 19-state close-coupling calculations.
2. Energy-resolved collision strengths including resonance treatment and energy grids.
3. Maxwellian effective collision strengths on the stated temperature grid.
4. Applicable conditions, estimated uncertainties and data-use/licence terms.

Please advise the best route to obtain the tables legally and how to cite them.

Best regards,
[Name / Institution / verified return address]

## 草稿 4：LXCat Puech/NGFSRDW contributor data-use clarification (not a duplicate OPEN-ADAS request)

收件人：[LXCat 贡献者/数据库联系人，邮箱待核实]
主题：Clarification of local research use of Ar LXCat Puech/NGFSRDW exports

正文：
Dear LXCat contributor/contact,

Our project has locally obtained Puech and NGFSRDW Ar LXCat exports under the LXCat reference/terms and is retaining them only in a local research directory (no redistribution). We would like to confirm whether our intended local academic research use—computing Maxwellian/EEDF collision rates and documenting provenance/hash in research outputs—is permitted, and whether any additional attribution or written permission is required for publication of derived rate tables. We will not redistribute raw contributor files or incorporate them into a commercial product.

Best regards,
[Name / Institution / verified return address]
"""


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd0103", run_id)
    dataset = build_atm01_dataset()
    repository = M2PublicSourceRepository.for_project_root(ROOT)
    loaded = repository.load_public_inputs()
    hashes = _manifest_hashes()

    # Parse local NIST levels for state mapping audit.
    nist_levels: dict[str, list[Any]] = {}
    for species, _key, manifest_path in (
        ("ArI", "nist_ar_i", MANIFESTS / "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"),
        ("ArII", "nist_ar_ii", MANIFESTS / "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"),
    ):
        manifest = _load_yaml(manifest_path)
        snapshot, coverage = inspect_nist_asd_tsv(
            ROOT / manifest["raw_artifact"]["path"],
            access_date=date.fromisoformat(str(manifest["source"]["access_date"])),
            source_version=str(manifest["source"]["database_version"]),
            expected_sha256=str(manifest["raw_artifact"]["sha256"]),
            species=str(manifest["source"]["species"]),
        )
        nist_levels[species] = list(snapshot.levels) if snapshot else []
    gap_rows, state_rows, coverage_rows = _build_gap_and_mapping(dataset, loaded, hashes, nist_levels)
    conflict_rows = _conflict_rows(hashes)
    catalog = _source_catalog(hashes)

    write_csv(output_dir / "atomic_data_gap_matrix.csv", gap_rows)
    write_csv(output_dir / "state_mapping.csv", state_rows)
    write_csv(output_dir / "process_coverage.csv", coverage_rows)
    write_csv(output_dir / "source_conflict_report.csv", conflict_rows)
    write_json(output_dir / "source_catalog.json", catalog)
    write_yaml(output_dir / "model_applicability.yaml", {
        "schema_version": "akd-model-applicability/1.0.0",
        "temperature_eV": [1.0, 4.5],
        "electron_density_m3": [1.0e15, 1.0e22],
        "pressure_pa": [1.0, 1000.0],
        "gas_temperature_k": [300.0, 1000.0],
        "electron_distribution": "Maxwellian baseline; non-Maxwellian EEDF only within cross-section covered energy grid",
        "state_spaces": {
            "existing_parameterized_model": {"states": 23, "species": ["Ar I", "Ar II"], "origin": "synthetic parameterized hypotheses", "production_blocked": True},
            "public_neutral_15state_candidate": {"states": 15, "species": ["Ar I"], "collision_pairs": 54, "radiative_lines": 29, "resonance_escape_branches": 2, "origin": "local NIST + LXCat Puech/NGFSRDW", "status": "research_candidate_pending_human_review"},
            "ArII_data_driven": {"states": 0, "status": "blocked_missing_validated_public_data"},
            "ArIII_boundary": {"states": 0, "status": "blocked_missing_local_snapshot", "required_processes": ["ionization", "photoionization", "recombination"]},
        },
        "source_restrictions": {
            "nist": "review_required_before_redistribution_or_commercial_use",
            "lxcat_puech_ngfsrdw": "redistribution_allowed=false; commercial_use_allowed=false; local research only",
            "open_adas": "written permission request already recorded in V0.10-F; do not duplicate",
        },
        "missing_capabilities": [
            "validated Ar II electron-impact excitation/ionization/recombination",
            "Ar I photoionization and Ar II photoionization",
            "Ar III charge-state boundary and recombination",
            "experimental E4-E6 validation",
        ],
        "evidence_boundary": "E3 research only; no production gate, contract, EXP-AR, m2_eedf or layer D change",
    })
    (output_dir / "akd03_author_request_drafts.md").write_text(_author_drafts(), encoding="utf-8", newline="\n")
    write_json(output_dir / "data_quality_report.json", {
        "schema_version": "akd-data-quality/1.0.0",
        "run_id": run_id,
        "evidence_level": "E1/E2 source audit + E3 research readiness; no E4-E6",
        "manifest_hashes": hashes,
        "m2_public_inputs": {
            "availability": list(repository.source_availability()),
            "ground_mapped_channels": len(loaded.ground_mapped),
            "stepwise_mapped_channels": len(loaded.stepwise_mapped),
            "mixing_mapped_channels": len(loaded.mixing_mapped),
            "total_54_pairs": len(loaded.ground_mapped) + len(loaded.stepwise_mapped) + len(loaded.mixing_mapped),
            "legal_use_for_research": "yes, local Puech/NGFSRDW exports are hash-verified and already used in existing M2 research; no redistribution; commercial use prohibited",
            "may_enter_coupled_model_after_scientific_review": "conditionally yes for research-isolated EEDF/Maxwellian integration; production admission requires human scientific review and license/permission confirmation",
            "human_review_granted": False,
        },
        "nist_match_summary": {
            "ar_i_levels_parsed": len(nist_levels["ArI"]),
            "ar_ii_levels_parsed": len(nist_levels["ArII"]),
        },
        "state_mapping_counts": {
            "total_rows": len(state_rows),
            "by_status": {status: sum(1 for row in state_rows if row["mapping_status"] == status) for status in sorted({row["mapping_status"] for row in state_rows})},
        },
        "gap_matrix_counts": {
            "rows": len(gap_rows),
            "by_status": {status: sum(1 for row in gap_rows if row["status"] == status) for status in sorted({row["status"] for row in gap_rows})},
            "by_category": {cat: sum(1 for row in gap_rows if row["process_category"] == cat) for cat in sorted({row["process_category"] for row in gap_rows})},
        },
        "conflicts": len(conflict_rows),
        "known_blockers": [
            "Ar II validated state-resolved excitation/ionization/recombination data absent locally",
            "Ar III boundary absent locally",
            "NIST/LXCat human review and licence confirmation pending",
            "OPEN-ADAS permission awaiting; do not duplicate request",
            "no local experimental OES spectra for E4-E6",
        ],
        "no_fabrication": True,
    })
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "AKD-01..03", "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed,
        "gap_rows": len(gap_rows), "state_rows": len(state_rows),
        "process_coverage_rows": len(coverage_rows), "conflicts": len(conflict_rows),
        "catalog_sources": len(catalog["sources"]),
        "public_54_pairs": len(loaded.ground_mapped) + len(loaded.stepwise_mapped) + len(loaded.mixing_mapped),
        "artifacts": [path.name for path in sorted(output_dir.iterdir())],
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
