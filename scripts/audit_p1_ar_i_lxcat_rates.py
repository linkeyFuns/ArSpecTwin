"""P1 Ar I LXCat data review, candidate rates, and impact assessment.

Reads only local SHA-verified Puech and NGFSRDW v0.2.0 exports, audits source
inventory / mappings / thresholds / rights, computes exposed Maxwellian rates
with the existing integrators, and evaluates an in-memory 23-state candidate
with sourced Ar I excitation/de-excitation rates. Production models, rates,
defaults, gates, and data manifests are not modified.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic.io import file_sha256, read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics.electron_average import average_excitation_rate, maxwellian_reference
from arspectwin.kinetics.ionization_average import average_ionization_maxwellian
from arspectwin.kinetics.maxwellian_network import maxwellian_deexcitation_coefficient
from arspectwin.kinetics.mixing_4s import map_4s_mixing, read_mixing_export
from arspectwin.kinetics.ngfsrdw_stepwise import (
    average_ngfsrdw_maxwellian,
    map_ngfsrdw_processes,
)
from arspectwin.simulate.ar_coupled_theory import (
    _TE_GRID,
    ALIGNED_MIXING_PAIRS,
    ALIGNED_STEPWISE_PAIRS,
    ATM01Assumptions,
    atm01_line_table,
    build_aligned_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

_ROOT = Path(__file__).resolve().parents[1]
_PUECH_MANIFEST = Path("data/manifests/lxcat_puech_ar_complete_20260911.yaml")
_STEPWISE_MANIFEST = Path("data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml")
_MIXING_MANIFEST = Path("data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml")
_P1_TE_GRID = tuple(float(te) for te in _TE_GRID)
_REFERENCE_TE_EV = 2.0
_REFERENCE_NE_M3 = 1.0e17
_REFERENCE_TOTAL_ARGON_M3 = 1.0e18
_LINE_OF_SIGHT_M = 0.05
_PASCHEN_4S = {"1s5": "ArI:4s1", "1s4": "ArI:4s2", "1s3": "ArI:4s3", "1s2": "ArI:4s4"}
_PASCHEN_4P = {f"2p{number}": f"ArI:4p{11 - number}" for number in range(1, 11)}


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected a YAML mapping: {path}")
    return payload


def _aligned_id_map(atomic: Any, dataset: AtomicKineticDataset) -> dict[str, str]:
    result: dict[str, str] = {}
    aligned_excited = [
        level for level in dataset.snapshot.levels
        if level.species == "ArI"
        and (
            ".4s" in (level.configuration or "")
            or ".4p" in (level.configuration or "")
        )
    ]
    for level in atomic.levels:
        matches = [
            candidate for candidate in aligned_excited
            if abs(candidate.energy_eV - level.energy_eV) < 1e-8
            and candidate.degeneracy == level.degeneracy
        ]
        if len(matches) != 1:
            raise ValueError(
                f"expected exact aligned Ar I match for {level.level_id}; found {len(matches)}"
            )
        result[level.level_id] = matches[0].level_id
    if len(result) != 14:
        raise ValueError(f"expected 14 Ar I 4s/4p atomic levels; found {len(result)}")
    return result


def _puech_inventory(root: Path, atomic: Any, aligned_ids: dict[str, str]) -> dict[str, Any]:
    manifest = _load_yaml(root / _PUECH_MANIFEST)
    raw_rel = str(manifest["raw_artifact"]["path"])
    raw_bytes, raw_hash = read_verified_bytes(
        root / raw_rel, "sha256:" + str(manifest["raw_artifact"]["sha256"]).removeprefix("sha256:")
    )
    dataset = parse_lxcat_cross_sections(raw_bytes.decode("utf-8"))
    if dataset.database_name.removesuffix(" database") != str(manifest["source"]["database"]):
        raise ValueError("Puech database identity differs from manifest")
    counts = Counter(process.collision_type.value for process in dataset.processes)
    if (
        len(dataset.processes) != int(manifest["parsed_counts"]["total_processes"])
        or counts["EXCITATION"] != int(manifest["parsed_counts"]["excitation"])
        or counts["ELASTIC"] != int(manifest["parsed_counts"]["elastic"])
        or counts["IONIZATION"] != int(manifest["parsed_counts"]["ionization"])
    ):
        raise ValueError("Puech process counts differ from manifest")
    mapped = map_ground_excitation_to_atomic_levels(dataset, atomic, tolerance_eV=0.01)
    if len(mapped) != 14:
        raise ValueError(f"expected 14 mapped Puech ground excitations; found {len(mapped)}")
    mapped_rows = []
    mapped_pairs = set()
    thresholds = []
    for process in mapped:
        aligned_target = aligned_ids[process.atomic_level_id]
        mapped_pairs.add(("ArI:g", aligned_target))
        energy = next(
            level.energy_eV for level in atomic.levels
            if level.level_id == process.atomic_level_id
        )
        thresholds.append(abs(process.threshold_eV - energy))
        mapped_rows.append({
            "source_process_id": process.process_id,
            "lxcat_target": process.lxcat_target,
            "atomic_level_id": process.atomic_level_id,
            "aligned_upper_id": aligned_target,
            "process_group": process.process_group,
            "threshold_eV": process.threshold_eV,
            "atomic_gap_eV": energy,
            "threshold_minus_gap_eV": process.threshold_eV - energy,
            "energy_points": len(process.energy_eV),
            "energy_min_eV": process.energy_eV[0],
            "energy_max_eV": process.energy_eV[-1],
        })
    ion_processes = [
        process for process in dataset.processes
        if process.collision_type is LXCatCollisionType.IONIZATION
    ]
    if len(ion_processes) != 1:
        raise ValueError("expected exactly one Puech ground ionization process")
    ion = ion_processes[0]
    unused_excitations = [
        process for process in dataset.processes
        if process.collision_type is LXCatCollisionType.EXCITATION
        and process.process_id not in {row["source_process_id"] for row in mapped_rows}
    ]
    return {
        "manifest": _PUECH_MANIFEST.as_posix(),
        "manifest_sha256": file_sha256(root / _PUECH_MANIFEST),
        "raw_artifact": raw_rel,
        "raw_sha256": raw_hash,
        "database_name": dataset.database_name,
        "process_counts": dict(counts),
        "total_processes": len(dataset.processes),
        "mapped": mapped,
        "mapped_rows": mapped_rows,
        "mapped_pairs": mapped_pairs,
        "unused_excitation_count": len(unused_excitations),
        "threshold_max_abs_minus_gap_eV": max(thresholds),
        "ionization_process": ion,
        "ionization_identity": {
            "process_id": ion.process_id,
            "target": ion.target,
            "threshold_eV": ion.threshold_eV,
            "energy_points": len(ion.energy_eV),
            "energy_min_eV": ion.energy_eV[0],
            "energy_max_eV": ion.energy_eV[-1],
            "metadata": dict(ion.metadata),
        },
        "review_status": manifest.get("review_status"),
        "rights": manifest.get("rights", {}),
    }


def _ngfsrdw_inventory(root: Path, atomic: Any, aligned_ids: dict[str, str]) -> dict[str, Any]:
    step_manifest = _load_yaml(root / _STEPWISE_MANIFEST)
    all_step_processes = []
    step_files = []
    for record in step_manifest["files"]:
        rel = str(record["path"])
        raw_bytes, raw_hash = read_verified_bytes(
            root / rel, "sha256:" + str(record["sha256"]).removeprefix("sha256:")
        )
        dataset = parse_lxcat_cross_sections(raw_bytes.decode("utf-8"))
        expected = len(record.get("selected_process_ids", []))
        if len(dataset.processes) != expected:
            raise ValueError(f"stepwise process count mismatch for {rel}")
        all_step_processes.extend(dataset.processes)
        step_files.append({
            "initial_state": record["initial_state"],
            "path": rel,
            "sha256": raw_hash,
            "process_count": len(dataset.processes),
        })
    step_mapped = map_ngfsrdw_processes(tuple(all_step_processes), atomic)
    step_rows = []
    step_rate_objects = []
    supported_pairs = set()
    unsupported_pairs = set()
    for mapped in step_mapped:
        lower_aligned = aligned_ids[mapped.lower_level_id]
        upper_aligned = aligned_ids[mapped.upper_level_id]
        record = {
            "lower_level_id": lower_aligned,
            "upper_level_id": upper_aligned,
            "lower_paschen": mapped.lower_paschen,
            "upper_paschen": mapped.upper_paschen,
            "source_process_id": mapped.process.process_id,
            "nominal_threshold_eV": mapped.process.threshold_eV,
            "atomic_gap_eV": mapped.atomic_gap_eV,
            "threshold_minus_gap_eV": mapped.threshold_minus_atomic_gap_eV,
            "first_energy_eV": mapped.process.energy_eV[0],
            "last_energy_eV": mapped.process.energy_eV[-1],
            "energy_points": len(mapped.process.energy_eV),
            "threshold_interval_supported": mapped.threshold_interval_supported,
            "cross_section_points": len(mapped.process.cross_section_m2),
        }
        step_rows.append(record)
        pair = (lower_aligned, upper_aligned)
        if mapped.threshold_interval_supported:
            supported_pairs.add(pair)
            step_rate_objects.append({
                "lower_level_id": lower_aligned,
                "upper_level_id": upper_aligned,
                "source_process_id": mapped.process.process_id,
                "_mapped": mapped,
            })
        else:
            unsupported_pairs.add(pair)
    if supported_pairs != set(ALIGNED_STEPWISE_PAIRS):
        raise ValueError("NGFSRDW supported 34-pair subset differs from aligned model topology")
    all_step_inventory = {
        (lower, f"ArI:4p{index}")
        for lower in ("ArI:4s1", "ArI:4s2", "ArI:4s3", "ArI:4s4")
        for index in range(1, 11)
    }
    missing_rows = []
    for pair in sorted(all_step_inventory - supported_pairs):
        lower, upper = pair
        matched = next(
            (row for row in step_rows
             if row["lower_level_id"] == lower and row["upper_level_id"] == upper),
            None,
        )
        missing_rows.append({
            "lower_level_id": lower,
            "upper_level_id": upper,
            "lower_paschen": matched["lower_paschen"] if matched else None,
            "upper_paschen": matched["upper_paschen"] if matched else None,
            "status": "missing_threshold_interval" if matched else "absent_from_export",
            "source_process_id": matched["source_process_id"] if matched else None,
            "nominal_threshold_eV": matched["nominal_threshold_eV"] if matched else None,
            "atomic_gap_eV": matched["atomic_gap_eV"] if matched else None,
            "first_energy_eV": matched["first_energy_eV"] if matched else None,
        })
    if len(missing_rows) != 6:
        raise ValueError(f"expected 6 missing stepwise pairs; found {len(missing_rows)}")

    mixing_manifest = _load_yaml(root / _MIXING_MANIFEST)
    mixing_files = []
    mixing_processes_keep_first = []
    mixing_processes_keep_last = []
    mixing_conflicts = []
    for record in mixing_manifest["files"]:
        rel = str(record["path"])
        raw_bytes, raw_hash = read_verified_bytes(
            root / rel, "sha256:" + str(record["sha256"]).removeprefix("sha256:")
        )
        text = raw_bytes.decode("utf-8")
        reject_error: str | None = None
        try:
            rejected = read_mixing_export(text, duplicate_policy="reject")
            first = rejected
            last = read_mixing_export(text, duplicate_policy="keep_last")
        except ValueError as error:
            reject_error = str(error)
            first = read_mixing_export(text, duplicate_policy="keep_first")
            last = read_mixing_export(text, duplicate_policy="keep_last")
        mixing_conflicts.extend(first.conflicts)
        expected = len(record.get("selected_process_ids", []))
        if len(first.dataset.processes) != expected:
            raise ValueError(f"mixing process count mismatch for {rel}")
        mixing_files.append({
            "initial_state": record["initial_state"],
            "path": rel,
            "sha256": raw_hash,
            "process_count": len(first.dataset.processes),
            "reject_error": reject_error,
            "conflict_count": len(first.conflicts),
        })
        mixing_processes_keep_first.extend(first.dataset.processes)
        mixing_processes_keep_last.extend(last.dataset.processes)
    mixing_first = map_4s_mixing(tuple(mixing_processes_keep_first), atomic)
    mixing_last = map_4s_mixing(tuple(mixing_processes_keep_last), atomic)
    mixing_rows = []
    mixing_rate_objects = []
    mixing_pairs = set()
    for mapped in mixing_first:
        lower_aligned = aligned_ids[mapped.lower_level_id]
        upper_aligned = aligned_ids[mapped.upper_level_id]
        mixing_pairs.add((lower_aligned, upper_aligned))
        mixing_rate_objects.append({
            "lower_level_id": lower_aligned,
            "upper_level_id": upper_aligned,
            "source_process_id": mapped.process.process_id,
            "_mapped": mapped,
        })
        mixing_rows.append({
            "lower_level_id": lower_aligned,
            "upper_level_id": upper_aligned,
            "lower_paschen": mapped.lower_paschen,
            "upper_paschen": mapped.upper_paschen,
            "source_process_id": mapped.process.process_id,
            "nominal_threshold_eV": mapped.process.threshold_eV,
            "atomic_gap_eV": mapped.atomic_gap_eV,
            "threshold_minus_gap_eV": mapped.threshold_minus_atomic_gap_eV,
            "first_energy_eV": mapped.process.energy_eV[0],
            "last_energy_eV": mapped.process.energy_eV[-1],
            "energy_points": len(mapped.process.energy_eV),
            "threshold_interval_supported": mapped.threshold_interval_supported,
        })
    if mixing_pairs != set(ALIGNED_MIXING_PAIRS) or len(mixing_first) != 6:
        raise ValueError("NGFSRDW mixing pairs differ from aligned model six-pair topology")
    return {
        "stepwise_manifest": _STEPWISE_MANIFEST.as_posix(),
        "stepwise_manifest_sha256": file_sha256(root / _STEPWISE_MANIFEST),
        "stepwise_files": step_files,
        "stepwise_mapped_count": len(step_mapped),
        "stepwise_supported_count": len(supported_pairs),
        "stepwise_unsupported_count": len(unsupported_pairs),
        "stepwise_rows": step_rows,
        "stepwise_rate_objects": step_rate_objects,
        "stepwise_missing_rows": missing_rows,
        "stepwise_review_status": step_manifest.get("review_status"),
        "stepwise_redistribution_allowed": step_manifest.get("redistribution_allowed"),
        "stepwise_commercial_use_allowed": step_manifest.get("commercial_use_allowed"),
        "stepwise_human_review_granted": step_manifest.get("human_review_granted"),
        "threshold_model_physically_validated": step_manifest.get(
            "threshold_model_physically_validated"
        ),
        "mixing_manifest": _MIXING_MANIFEST.as_posix(),
        "mixing_manifest_sha256": file_sha256(root / _MIXING_MANIFEST),
        "mixing_files": mixing_files,
        "mixing_mapped_keep_first": mixing_first,
        "mixing_mapped_keep_last": mixing_last,
        "mixing_conflicts": mixing_conflicts,
        "mixing_rows": mixing_rows,
        "mixing_rate_objects": mixing_rate_objects,
        "mixing_review_status": mixing_manifest.get("review_status"),
        "mixing_redistribution_allowed": mixing_manifest.get("redistribution_allowed"),
        "mixing_commercial_use_allowed": mixing_manifest.get("commercial_use_allowed"),
        "mixing_human_review_granted": mixing_manifest.get("human_review_granted"),
        "mixing_duplicate_conflict_policy": mixing_manifest.get("duplicate_conflict_policy"),
    }


def _compute_candidate_rates(
    puech: dict[str, Any],
    ngfsrdw: dict[str, Any],
    dataset: AtomicKineticDataset,
) -> dict[str, Any]:
    aligned_levels = {level.level_id: level for level in dataset.snapshot.levels}
    temperatures = [float(te) for te in _P1_TE_GRID]
    rate_rows: list[dict[str, Any]] = []
    candidate_rates: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_policy_rows(
        group: str,
        lower: str,
        upper: str,
        paschen_lower: str | None,
        paschen_upper: str | None,
        source_process_id: str,
        policy: str,
        threshold: float | None,
        gap: float,
        rates: list[float],
    ) -> None:
        for temperature, rate in zip(temperatures, rates, strict=True):
            lower_level = aligned_levels[lower]
            upper_level = aligned_levels[upper]
            down = maxwellian_deexcitation_coefficient(
                rate,
                gap_eV=upper_level.energy_eV - lower_level.energy_eV,
                temperature_eV=temperature,
                lower_degeneracy=lower_level.degeneracy,
                upper_degeneracy=upper_level.degeneracy,
            )
            rate_rows.append({
                "group": group,
                "lower_level_id": lower,
                "upper_level_id": upper,
                "lower_paschen": paschen_lower or "",
                "upper_paschen": paschen_upper or "",
                "source_process_id": source_process_id,
                "threshold_policy": policy,
                "electron_temperature_eV": temperature,
                "atomic_gap_eV": gap,
                "source_threshold_eV": "" if threshold is None else threshold,
                "threshold_minus_gap_eV": "" if threshold is None
                else threshold - gap,
                "k_exc_m3_s": rate,
                "k_deexc_m3_s": down,
            })
        candidate_rates[(group, lower, upper, policy)] = {
            "source_process_id": source_process_id,
            "threshold_eV": threshold,
            "gap_eV": gap,
            "paschen_lower": paschen_lower,
            "paschen_upper": paschen_upper,
            "values": tuple(float(value) for value in rates),
        }

    # Puech ground -> 4s/4p: single threshold-compatible table policy.
    for mapped in puech["mapped"]:
        upper = next(
            row["aligned_upper_id"] for row in puech["mapped_rows"]
            if row["source_process_id"] == mapped.process_id
        )
        gap = aligned_levels[upper].energy_eV
        rates = []
        for temperature in temperatures:
            pdf = maxwellian_reference(
                temperature, max_energy_eV=40 * temperature, points=4001
            )
            rates.append(average_excitation_rate(mapped, pdf).rate_coefficient_m3_s)
        add_policy_rows(
            "ground_to_4s" if upper.startswith("ArI:4s") else "ground_to_4p",
            "ArI:g", upper, None, None, mapped.process_id, "puech_table",
            mapped.threshold_eV, gap, rates,
        )

    # NGFSRDW stepwise 4s -> 4p, supported 34; missing five excluded.
    for mapped in ngfsrdw.get("stepwise_rate_objects", []):
        lower = mapped["lower_level_id"]
        upper = mapped["upper_level_id"]
        gap = aligned_levels[upper].energy_eV - aligned_levels[lower].energy_eV
        for policy in ("zero_onset", "clipped_table"):
            rates = [
                average_ngfsrdw_maxwellian(
                    mapped["_mapped"].process, temperature, onset_policy=policy
                ).rate_coefficient_m3_s
                for temperature in temperatures
            ]
            add_policy_rows(
                "stepwise_4s_to_4p", lower, upper,
                mapped["_mapped"].lower_paschen, mapped["_mapped"].upper_paschen,
                mapped["source_process_id"], policy, mapped["_mapped"].process.threshold_eV,
                gap, rates,
            )

    # NGFSRDW 4s mixing six pairs; keep_first primary; keep_last sensitivity.
    for mapped in ngfsrdw.get("mixing_rate_objects", []):
        lower = mapped["lower_level_id"]
        upper = mapped["upper_level_id"]
        gap = aligned_levels[upper].energy_eV - aligned_levels[lower].energy_eV
        for policy in ("zero_onset", "clipped_table"):
            rates = [
                average_ngfsrdw_maxwellian(
                    mapped["_mapped"].process, temperature, onset_policy=policy
                ).rate_coefficient_m3_s
                for temperature in temperatures
            ]
            add_policy_rows(
                "mixing_4s", lower, upper,
                mapped["_mapped"].lower_paschen, mapped["_mapped"].upper_paschen,
                mapped["source_process_id"], policy, mapped["_mapped"].process.threshold_eV,
                gap, rates,
            )

    return {"rows": rate_rows, "rates": candidate_rates}


def _build_candidate_dataset(
    dataset: AtomicKineticDataset,
    candidate_rates: dict[tuple[str, str, str], dict[str, Any]],
    policy_for_ngfsrdw: str,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    baseline_processes = {process.process_id: process for process in dataset.processes}
    updates: dict[str, tuple[float, ...]] = {}
    source_for_process: dict[str, str] = {}
    for (group, lower, upper, policy), record in candidate_rates.items():
        expected_policy = "puech_table" if group.startswith("ground_to_") else policy_for_ngfsrdw
        if policy != expected_policy:
            continue
        exc_id = f"exc:I:{lower}->{upper}"
        deexc_id = f"deexc:I:{upper}->{lower}"
        if exc_id not in baseline_processes or deexc_id not in baseline_processes:
            raise ValueError(f"candidate pair missing from aligned baseline: {exc_id}")
        if len(record["values"]) != len(_TE_GRID):
            raise ValueError("candidate rate grid must equal aligned model temperature grid")
        forward = record["values"]
        backward = []
        level_by_id = {level.level_id: level for level in dataset.snapshot.levels}
        lower_level = level_by_id[lower]
        upper_level = level_by_id[upper]
        for index, temperature in enumerate(_TE_GRID):
            backward.append(maxwellian_deexcitation_coefficient(
                forward[index],
                gap_eV=upper_level.energy_eV - lower_level.energy_eV,
                temperature_eV=float(temperature),
                lower_degeneracy=lower_level.degeneracy,
                upper_degeneracy=upper_level.degeneracy,
            ))
        updates[exc_id] = forward
        updates[deexc_id] = tuple(backward)
        source_for_process[exc_id] = record["source_process_id"]
        source_for_process[deexc_id] = record["source_process_id"]
    if len(updates) != 108:
        raise ValueError(f"expected 108 Ar I excitation/de-excitation updates; got {len(updates)}")
    new_processes = [
        process.model_copy(update={"values": updates[process.process_id]})
        if process.process_id in updates else process
        for process in dataset.processes
    ]
    payload = dataset.model_dump() | {
        "processes": [process.model_dump() for process in new_processes],
        "origin": "synthetic",
    }
    candidate = AtomicKineticDataset.model_validate(payload)
    return candidate, {
        "updated_process_count": len(updates),
        "updated_pair_count": len(updates) // 2,
        "primary_ngfsrdw_policy": policy_for_ngfsrdw,
        "source_process_for_process": source_for_process,
    }


def _rate_comparison(
    dataset: AtomicKineticDataset,
    candidate_rates: dict[tuple[str, str, str], dict[str, Any]],
    policy_for_ngfsrdw: str,
) -> list[dict[str, Any]]:
    baseline = {process.process_id: process for process in dataset.processes}
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    rows = []
    for (group, lower, upper, policy), record in sorted(candidate_rates.items()):
        expected_policy = "puech_table" if group.startswith("ground_to_") else policy_for_ngfsrdw
        if policy != expected_policy:
            continue
        exc_id = f"exc:I:{lower}->{upper}"
        deexc_id = f"deexc:I:{upper}->{lower}"
        base_exc = baseline[exc_id]
        base_deexc = baseline[deexc_id]
        for index, temperature in enumerate(_TE_GRID):
            candidate_value = float(record["values"][index])
            candidate_down = maxwellian_deexcitation_coefficient(
                candidate_value,
                gap_eV=record["gap_eV"],
                temperature_eV=float(temperature),
                lower_degeneracy=levels[lower].degeneracy,
                upper_degeneracy=levels[upper].degeneracy,
            )
            baseline_value = float(base_exc.values[index])
            baseline_down = float(base_deexc.values[index])
            rows.append({
                "group": group,
                "lower_level_id": lower,
                "upper_level_id": upper,
                "lower_paschen": record["paschen_lower"],
                "upper_paschen": record["paschen_upper"],
                "source_process_id": record["source_process_id"],
                "threshold_policy": policy,
                "electron_temperature_eV": float(temperature),
                "excitation_ratio": candidate_value / baseline_value,
                "deexcitation_ratio": candidate_down / baseline_down,
                "candidate_k_exc_m3_s": candidate_value,
                "baseline_k_exc_m3_s": baseline_value,
            })
    return rows


def _summarize_ratio(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_group: dict[str, list[float]] = {}
    ref_group: dict[str, list[float]] = {}
    for row in rows:
        group = str(row["group"])
        by_group.setdefault(group, []).append(float(row["excitation_ratio"]))
        if abs(float(row["electron_temperature_eV"]) - _REFERENCE_TE_EV) < 1e-9:
            ref_group.setdefault(group, []).append(float(row["excitation_ratio"]))
    result = {}
    for group in sorted(by_group):
        values = by_group[group]
        ref = ref_group.get(group, [])
        result[group] = {
            "pair_count": len(ref),
            "ratio_at_2eV_min": min(ref) if ref else None,
            "ratio_at_2eV_median": float(np.median(ref)) if ref else None,
            "ratio_at_2eV_max": max(ref) if ref else None,
            "ratio_1_4p5_min": min(values),
            "ratio_1_4p5_max": max(values),
            "ratio_1_4p5_median": float(np.median(values)),
        }
    return result


def _ionization_comparison(
    puech: dict[str, Any],
    dataset: AtomicKineticDataset,
) -> list[dict[str, Any]]:
    ion = puech["ionization_process"]
    baseline = {process.process_id: process for process in dataset.processes}
    g1 = baseline["ion:I:g->ArII:g1"]
    g2 = baseline["ion:I:g->ArII:g2"]
    rows = []
    for index, temperature in enumerate(_TE_GRID):
        baseline_sum = float(g1.values[index]) + float(g2.values[index])
        for policy in ("zero_onset", "clipped_table"):
            result = average_ionization_maxwellian(
                ion, float(temperature), onset_policy=policy
            )
            rows.append({
                "source_process_id": ion.process_id,
                "threshold_policy": policy,
                "electron_temperature_eV": float(temperature),
                "puech_threshold_eV": ion.threshold_eV,
                "nist_ionization_energy_eV": 15.7596119,
                "threshold_minus_nist_eV": float(ion.threshold_eV or 0.0) - 15.7596119,
                "puech_k_m3_s": result.rate_coefficient_m3_s,
                "baseline_ground_ionization_sum_m3_s": baseline_sum,
                "puech_over_baseline": result.rate_coefficient_m3_s / baseline_sum,
                "uncovered_probability": result.uncovered_probability,
            })
    return rows


def _mixing_duplicate_sensitivity(
    root: Path,
    atomic: Any,
    aligned_ids: dict[str, str],
    ngfsrdw: dict[str, Any],
) -> list[dict[str, Any]]:
    # Rebuild first/last mapped objects and compare rates for all six pairs.
    mixing_manifest = _load_yaml(root / _MIXING_MANIFEST)
    first_procs, last_procs = [], []
    for record in mixing_manifest["files"]:
        raw_bytes, _ = read_verified_bytes(
            root / str(record["path"]),
            "sha256:" + str(record["sha256"]).removeprefix("sha256:"),
        )
        text = raw_bytes.decode("utf-8")
        try:
            first = read_mixing_export(text, duplicate_policy="reject")
        except ValueError:
            first = read_mixing_export(text, duplicate_policy="keep_first")
        last = read_mixing_export(text, duplicate_policy="keep_last")
        first_procs.extend(first.dataset.processes)
        last_procs.extend(last.dataset.processes)
    first_map = {
        (aligned_ids[m.lower_level_id], aligned_ids[m.upper_level_id]): m
        for m in map_4s_mixing(tuple(first_procs), atomic)
    }
    last_map = {
        (aligned_ids[m.lower_level_id], aligned_ids[m.upper_level_id]): m
        for m in map_4s_mixing(tuple(last_procs), atomic)
    }
    rows = []
    for pair in sorted(first_map):
        a = first_map[pair]
        b = last_map[pair]
        for policy in ("zero_onset", "clipped_table"):
            for temperature in _P1_TE_GRID:
                ra = average_ngfsrdw_maxwellian(
                    a.process, float(temperature), onset_policy=policy
                ).rate_coefficient_m3_s
                rb = average_ngfsrdw_maxwellian(
                    b.process, float(temperature), onset_policy=policy
                ).rate_coefficient_m3_s
                if ra != rb:
                    rows.append({
                        "lower_level_id": pair[0],
                        "upper_level_id": pair[1],
                        "lower_paschen": a.lower_paschen,
                        "upper_paschen": a.upper_paschen,
                        "threshold_policy": policy,
                        "electron_temperature_eV": float(temperature),
                        "keep_first_k_m3_s": ra,
                        "keep_last_k_m3_s": rb,
                        "relative_difference": abs(rb - ra) / ra,
                    })
    return rows


def _steady_state_impact(
    dataset: AtomicKineticDataset,
    candidate_zero: AtomicKineticDataset,
    candidate_clipped: AtomicKineticDataset,
) -> dict[str, Any]:
    baseline = solve_atm01_steady(
        dataset,
        electron_temperature_eV=_REFERENCE_TE_EV,
        electron_density_m3=_REFERENCE_NE_M3,
        total_argon_m3=_REFERENCE_TOTAL_ARGON_M3,
    )
    zero = solve_atm01_steady(
        candidate_zero,
        electron_temperature_eV=_REFERENCE_TE_EV,
        electron_density_m3=_REFERENCE_NE_M3,
        total_argon_m3=_REFERENCE_TOTAL_ARGON_M3,
    )
    clipped = solve_atm01_steady(
        candidate_clipped,
        electron_temperature_eV=_REFERENCE_TE_EV,
        electron_density_m3=_REFERENCE_NE_M3,
        total_argon_m3=_REFERENCE_TOTAL_ARGON_M3,
    )
    base_pop = dict(zip(baseline.state_ids, baseline.population_m3, strict=True))
    zero_pop = dict(zip(zero.state_ids, zero.population_m3, strict=True))
    clip_pop = dict(zip(clipped.state_ids, clipped.population_m3, strict=True))
    state_rows = []
    for state_id in baseline.state_ids:
        state_rows.append({
            "state_id": state_id,
            "baseline_population_m3": float(base_pop[state_id]),
            "zero_onset_candidate_population_m3": float(zero_pop[state_id]),
            "clipped_table_candidate_population_m3": float(clip_pop[state_id]),
            "zero_over_baseline": float(zero_pop[state_id]) / float(base_pop[state_id]),
            "clipped_over_zero": float(clip_pop[state_id]) / float(zero_pop[state_id]),
        })
    base_lines = atm01_line_table(
        dataset, baseline.state_ids, baseline.population_m3, line_of_sight_m=_LINE_OF_SIGHT_M,
    )
    zero_lines = atm01_line_table(
        candidate_zero, zero.state_ids, zero.population_m3, line_of_sight_m=_LINE_OF_SIGHT_M,
    )
    clip_lines = atm01_line_table(
        candidate_clipped, clipped.state_ids, clipped.population_m3,
        line_of_sight_m=_LINE_OF_SIGHT_M,
    )
    zero_by_id = {row["transition_id"]: row for row in zero_lines}
    clip_by_id = {row["transition_id"]: row for row in clip_lines}
    line_rows = []
    for base_row in base_lines:
        if base_row["species"] != "ArI":
            continue
        tid = base_row["transition_id"]
        zero_row = zero_by_id[tid]
        clip_row = clip_by_id[tid]
        base_rad = float(base_row["integrated_line_radiance_W_m2_sr"])
        zero_rad = float(zero_row["integrated_line_radiance_W_m2_sr"])
        clip_rad = float(clip_row["integrated_line_radiance_W_m2_sr"])
        line_rows.append({
            "transition_id": tid,
            "wavelength_nm": base_row["wavelength_nm"],
            "upper_level_id": base_row["upper_level_id"],
            "lower_level_id": base_row["lower_level_id"],
            "baseline_radiance_W_m2_sr": base_rad,
            "zero_onset_radiance_W_m2_sr": zero_rad,
            "clipped_table_radiance_W_m2_sr": clip_rad,
            "zero_over_baseline": zero_rad / base_rad if base_rad else None,
            "clipped_over_zero": clip_rad / zero_rad if zero_rad else None,
        })
    max_clip_diff = max(
        (abs(row["clipped_over_zero"] - 1.0) for row in line_rows
         if row["clipped_over_zero"] is not None),
        default=None,
    )
    return {
        "conditions": {
            "electron_temperature_eV": _REFERENCE_TE_EV,
            "electron_density_m3": _REFERENCE_NE_M3,
            "total_argon_m3": _REFERENCE_TOTAL_ARGON_M3,
            "line_of_sight_m": _LINE_OF_SIGHT_M,
        },
        "baseline": {
            "ar_i_fraction": baseline.ar_i_fraction,
            "ar_ii_fraction": baseline.ar_ii_fraction,
            "residual_relative": baseline.residual_relative,
            "conservation_relative_error": baseline.conservation_relative_error,
        },
        "zero_onset_candidate": {
            "ar_i_fraction": zero.ar_i_fraction,
            "ar_ii_fraction": zero.ar_ii_fraction,
            "residual_relative": zero.residual_relative,
            "conservation_relative_error": zero.conservation_relative_error,
        },
        "clipped_table_candidate": {
            "ar_i_fraction": clipped.ar_i_fraction,
            "ar_ii_fraction": clipped.ar_ii_fraction,
            "residual_relative": clipped.residual_relative,
            "conservation_relative_error": clipped.conservation_relative_error,
        },
        "state_rows": state_rows,
        "line_rows": line_rows,
        "max_abs_clipped_vs_zero_line_relative_difference": max_clip_diff,
        "caveats": [
            "Candidate replaces only the 108 Ar I excitation/de-excitation processes "
            "with Puech/NGFSRDW-derived rates; ionization/TBR/RR/DR and all Ar II "
            "processes remain the aligned synthetic hypotheses.",
            "NGFSRDW rates use explicit zero_onset primary and clipped_table sensitivity; "
            "threshold policy is a modeling assumption, not a physical error bound.",
            "The six stepwise pairs absent/unsupported in NGFSRDW are excluded from the "
            "aligned 34-pair topology; their physical contribution is not claimed zero.",
            "This is an in-memory E3 counterfactual; no production admission or human "
            "scientific review is implied.",
        ],
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8", newline="\n")
        return
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                if isinstance(value, (dict, list, tuple))
                else "" if value is None
                else ("true" if value is True else "false" if value is False else value)
                for key, value in row.items()
            })


def run_audit(output_dir: Path, *, root: Path = _ROOT) -> dict[str, Any]:
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    repo = M2PublicSourceRepository.for_project_root(root)
    missing = repo.missing_paths()
    if missing:
        raise FileNotFoundError("missing M2 public source files: " + ", ".join(missing))
    loaded = repo.load_public_inputs()
    atomic = loaded.atomic_loaded.snapshot
    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    aligned_ids = _aligned_id_map(atomic, dataset)
    puech = _puech_inventory(root, atomic, aligned_ids)
    ngfsrdw = _ngfsrdw_inventory(root, atomic, aligned_ids)
    compute_payload = _compute_candidate_rates(puech, ngfsrdw, dataset)
    rate_rows = compute_payload["rows"]
    candidate_rates = compute_payload["rates"]
    comparison_rows = _rate_comparison(dataset, candidate_rates, "zero_onset")
    summary = _summarize_ratio(comparison_rows)
    ionization_rows = _ionization_comparison(puech, dataset)
    duplicate_rows = _mixing_duplicate_sensitivity(root, atomic, aligned_ids, ngfsrdw)
    candidate_zero, zero_meta = _build_candidate_dataset(dataset, candidate_rates, "zero_onset")
    candidate_clipped, clipped_meta = _build_candidate_dataset(
        dataset, candidate_rates, "clipped_table"
    )
    steady = _steady_state_impact(dataset, candidate_zero, candidate_clipped)

    # Coverage rows: 14 ground + 34 supported + 6 missing + 6 mixing = 60 pairs.
    coverage_rows = []
    puech_by_upper = {
        row["aligned_upper_id"]: row for row in puech["mapped_rows"]
    }
    for pair in sorted(puech["mapped_pairs"]):
        _, upper = pair
        row = puech_by_upper[upper]
        coverage_rows.append({
            "group": "ground_to_4s" if upper.startswith("ArI:4s") else "ground_to_4p",
            "lower_level_id": "ArI:g",
            "upper_level_id": upper,
            "status": "covered",
            "source": "LXCat Puech",
            "source_process_id": row["source_process_id"],
            "paschen_lower": "g",
            "paschen_upper": "",
            "threshold_policy": "puech_table",
            "nominal_threshold_eV": row["threshold_eV"],
            "atomic_gap_eV": row["atomic_gap_eV"],
            "threshold_minus_gap_eV": row["threshold_minus_gap_eV"],
            "first_energy_eV": row["energy_min_eV"],
            "last_energy_eV": row["energy_max_eV"],
        })
    step_supported = {
        (row["lower_level_id"], row["upper_level_id"]): row
        for row in ngfsrdw["stepwise_rows"] if row["threshold_interval_supported"]
    }
    for pair in sorted(step_supported):
        row = step_supported[pair]
        coverage_rows.append({
            "group": "stepwise_4s_to_4p",
            "lower_level_id": pair[0],
            "upper_level_id": pair[1],
            "status": "covered",
            "source": "LXCat NGFSRDW",
            "source_process_id": row["source_process_id"],
            "paschen_lower": row["lower_paschen"],
            "paschen_upper": row["upper_paschen"],
            "threshold_policy": "zero_onset/clipped_table",
            "nominal_threshold_eV": row["nominal_threshold_eV"],
            "atomic_gap_eV": row["atomic_gap_eV"],
            "threshold_minus_gap_eV": row["threshold_minus_gap_eV"],
            "first_energy_eV": row["first_energy_eV"],
            "last_energy_eV": row["last_energy_eV"],
        })
    for row in ngfsrdw["stepwise_missing_rows"]:
        coverage_rows.append({
            "group": "stepwise_4s_to_4p",
            "lower_level_id": row["lower_level_id"],
            "upper_level_id": row["upper_level_id"],
            "status": row["status"],
            "source": "LXCat NGFSRDW",
            "source_process_id": row["source_process_id"] or "",
            "paschen_lower": row["lower_paschen"] or "",
            "paschen_upper": row["upper_paschen"] or "",
            "threshold_policy": "",
            "nominal_threshold_eV": row["nominal_threshold_eV"],
            "atomic_gap_eV": row["atomic_gap_eV"],
            "threshold_minus_gap_eV": "",
            "first_energy_eV": row["first_energy_eV"],
            "last_energy_eV": "",
        })
    for row in ngfsrdw["mixing_rows"]:
        coverage_rows.append({
            "group": "mixing_4s",
            "lower_level_id": row["lower_level_id"],
            "upper_level_id": row["upper_level_id"],
            "status": "covered",
            "source": "LXCat NGFSRDW",
            "source_process_id": row["source_process_id"],
            "paschen_lower": row["lower_paschen"],
            "paschen_upper": row["upper_paschen"],
            "threshold_policy": "zero_onset/clipped_table",
            "nominal_threshold_eV": row["nominal_threshold_eV"],
            "atomic_gap_eV": row["atomic_gap_eV"],
            "threshold_minus_gap_eV": row["threshold_minus_gap_eV"],
            "first_energy_eV": row["first_energy_eV"],
            "last_energy_eV": row["last_energy_eV"],
        })
    if len(coverage_rows) != 60:
        raise ValueError(f"coverage row count expected 60; got {len(coverage_rows)}")

    duplicate_summary = None
    if duplicate_rows:
        duplicate_summary = {
            "max_relative_difference": max(
                float(row["relative_difference"]) for row in duplicate_rows
            ),
            "affected_pairs": [
                list(pair) for pair in sorted({
                    (row["lower_paschen"], row["upper_paschen"]) for row in duplicate_rows
                })
            ],
            "policies": sorted({row["threshold_policy"] for row in duplicate_rows}),
        }
    results = {
        "schema_version": "p1-ar-i-lxcat-rates/1",
        "analysis_code_sha256": file_sha256(Path(__file__)),
        "source_identity": {
            "puech_manifest": puech["manifest"],
            "puech_manifest_sha256": puech["manifest_sha256"],
            "puech_raw_sha256": puech["raw_sha256"],
            "puech_review_status": puech["review_status"],
            "puech_rights": puech["rights"],
            "stepwise_manifest": ngfsrdw["stepwise_manifest"],
            "stepwise_manifest_sha256": ngfsrdw["stepwise_manifest_sha256"],
            "stepwise_files": ngfsrdw["stepwise_files"],
            "stepwise_review_status": ngfsrdw["stepwise_review_status"],
            "stepwise_redistribution_allowed": ngfsrdw["stepwise_redistribution_allowed"],
            "stepwise_commercial_use_allowed": ngfsrdw["stepwise_commercial_use_allowed"],
            "stepwise_human_review_granted": ngfsrdw["stepwise_human_review_granted"],
            "threshold_model_physically_validated": ngfsrdw[
                "threshold_model_physically_validated"
            ],
            "mixing_manifest": ngfsrdw["mixing_manifest"],
            "mixing_manifest_sha256": ngfsrdw["mixing_manifest_sha256"],
            "mixing_files": ngfsrdw["mixing_files"],
            "mixing_review_status": ngfsrdw["mixing_review_status"],
            "mixing_redistribution_allowed": ngfsrdw["mixing_redistribution_allowed"],
            "mixing_commercial_use_allowed": ngfsrdw["mixing_commercial_use_allowed"],
            "mixing_human_review_granted": ngfsrdw["mixing_human_review_granted"],
            "mixing_duplicate_conflict_policy": ngfsrdw[
                "mixing_duplicate_conflict_policy"
            ],
            "aligned_atomic_snapshot": str(
                repo.paths.atomic_snapshot.relative_to(root)
            ).replace("\\", "/"),
            "aligned_atomic_snapshot_sha256": file_sha256(repo.paths.atomic_snapshot),
            "m2_public_fingerprint": dict(loaded.fingerprint),
        },
        "puech_audit": {
            "total_processes": puech["total_processes"],
            "process_counts": puech["process_counts"],
            "mapped_count": len(puech["mapped_rows"]),
            "unused_excitation_count": puech["unused_excitation_count"],
            "threshold_max_abs_minus_gap_eV": puech["threshold_max_abs_minus_gap_eV"],
            "mapped_rows": puech["mapped_rows"],
            "ionization_identity": puech["ionization_identity"],
        },
        "ngfsrdw_audit": {
            "stepwise_mapped_count": ngfsrdw["stepwise_mapped_count"],
            "stepwise_supported_count": ngfsrdw["stepwise_supported_count"],
            "stepwise_unsupported_count": ngfsrdw["stepwise_unsupported_count"],
            "stepwise_rows": ngfsrdw["stepwise_rows"],
            "stepwise_missing_rows": ngfsrdw["stepwise_missing_rows"],
            "mixing_rows": ngfsrdw["mixing_rows"],
            "mixing_conflicts": ngfsrdw["mixing_conflicts"],
        },
        "coverage": {
            "ground_pairs_covered": 14,
            "stepwise_pairs_covered": 34,
            "stepwise_pairs_missing": 6,
            "mixing_pairs_covered": 6,
            "total_pairs_covered": 54,
            "total_pairs_inventory": 60,
            "missing_stepwise_rows": ngfsrdw["stepwise_missing_rows"],
            "ionization_gaps": [
                "Puech has one unresolved ground-Ar total ionization process; "
                "no Ar I 4s/4p -> Ar II state-resolved ionization",
                "Current aligned model ground ionization splits Ar II g1/g2 by "
                "assumed 0.65/0.35 branches; Puech total table cannot determine that split",
            ],
            "other_gaps": [
                "No electron-impact 4s/4p -> ground quenching in local LXCat exports",
                "No 4p -> 4p or other excited-state mixing beyond six 4s mixing pairs",
                "LXCat Puech/NGFSRDW licenses remain non-redistribution/non-commercial",
            ],
        },
        "rate_summary": summary,
        "ionization_comparison_summary": {
            "rows": ionization_rows,
            "at_2eV_zero_onset": next(
                row for row in ionization_rows
                if row["threshold_policy"] == "zero_onset"
                and abs(row["electron_temperature_eV"] - _REFERENCE_TE_EV) < 1e-9
            ),
            "puech_threshold_eV": puech["ionization_identity"]["threshold_eV"],
            "nist_ionization_energy_eV": 15.7596119,
        },
        "mixing_duplicate_sensitivity_summary": duplicate_summary,
        "candidate_dataset": {
            "zero_onset": zero_meta,
            "clipped_table": clipped_meta,
            "baseline_origin": dataset.origin,
            "candidate_origin": "synthetic",
            "admitted": False,
        },
        "steady_state_impact": steady,
        "evidence_level": "E3 synthetic/theoretical counterfactual; no E4-E6 claim",
        "production_modified": False,
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "p1_ar_i_lxcat_audit.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    _write_csv(output_dir / "ar_i_coverage.csv", coverage_rows)
    _write_csv(output_dir / "ar_i_candidate_rates.csv", rate_rows)
    _write_csv(output_dir / "ar_i_rate_comparison.csv", comparison_rows)
    _write_csv(output_dir / "ar_i_ionization_comparison.csv", ionization_rows)
    _write_csv(output_dir / "ar_i_mixing_duplicate_sensitivity.csv", duplicate_rows)
    _write_csv(output_dir / "ar_i_steady_state_impact.csv", steady["state_rows"])
    _write_csv(output_dir / "ar_i_line_impact.csv", steady["line_rows"])
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New local output directory (must not exist)",
    )
    args = parser.parse_args()
    run_audit(args.output_dir)
    print(f"P1 Ar I LXCat audit written to {args.output_dir.as_posix()}")


if __name__ == "__main__":
    main()
