"""P0 Ar II NIST mapping and impact assessment (read-only candidate analysis).

This script verifies the local NIST ASD 5.12 Ar II export against its manifest,
builds an explicit quantum-number mapping for the 8 target Ar II states, audits
the mapped radiative branches, and evaluates a clearly labelled counterfactual:
the existing aligned synthetic CR dataset with only the Ar II atomic structure,
in-model NIST radiative transitions, and the same parameterized Ar II collision
formula rebuilt from NIST level energies/degeneracies. It does not modify any
production model, rate, source file, or admission status.
"""

from __future__ import annotations

import argparse
import csv
import json
from math import exp
from pathlib import Path
from typing import Any

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.manifest import resolve_source_artifact, validate_source_manifest
from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, Transition, WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    _TE_GRID,
    ATM01Assumptions,
    _deexcitation_values,
    _excitation_values,
    atm01_line_table,
    build_aligned_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.spectra.coordinates import convert_wavelength_medium

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_REL = "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"
_TARGET_QUERIES: tuple[tuple[str, str, str, str], ...] = (
    ("ArII:g1", "3s2.3p5", "2P*", "3/2"),
    ("ArII:g2", "3s2.3p5", "2P*", "1/2"),
    ("ArII:4s1", "3s2.3p4.(3P).4s", "4P", "5/2"),
    ("ArII:4s2", "3s2.3p4.(3P).4s", "2P", "1/2"),
    ("ArII:4s3", "3s2.3p4.(3P).4s", "2P", "3/2"),
    ("ArII:4p1", "3s2.3p4.(3P).4p", "2P*", "3/2"),
    ("ArII:4p2", "3s2.3p4.(3P).4p", "4P*", "5/2"),
    ("ArII:4p3", "3s2.3p4.(3P).4p", "2D*", "5/2"),
)
# (design air wavelength nm, expected upper target ID, expected lower target ID)
_DESIGN_LINES: tuple[tuple[float, str, str], ...] = (
    (476.487, "ArII:4p1", "ArII:4s2"),
    (480.602, "ArII:4p2", "ArII:4s1"),
    (487.986, "ArII:4p3", "ArII:4s3"),
)
_BRANCH_UPPERS = (
    "ArII:4s1", "ArII:4s2", "ArII:4s3",
    "ArII:4p1", "ArII:4p2", "ArII:4p3",
)
_REFERENCE_TE_EV = 2.0
_REFERENCE_NE_M3 = 1.0e17
_REFERENCE_TOTAL_ARGON_M3 = 1.0e18
_LINE_OF_SIGHT_M = 0.05
_STEADY_TE_POINTS_EV = (1.0, 1.5, 2.0, 2.5, 3.0, 4.5)


def _slug(level_id: str) -> str:
    return level_id.replace("ArII:", "")


def load_nist_ar_ii_snapshot(root: Path = _ROOT) -> tuple[AtomicSnapshot, dict[str, Any]]:
    """Verify the local manifest/raw export and parse the Ar II snapshot."""

    validated = validate_source_manifest(root / _MANIFEST_REL, data_root=root)
    manifest = validated.manifest
    raw_artifacts = [artifact for artifact in manifest.artifacts if artifact.role == "raw"]
    if len(raw_artifacts) != 1:
        raise ValueError("Ar II NIST manifest requires exactly one raw artifact")
    raw = raw_artifacts[0]
    if manifest.source_version is None or manifest.source_access_date is None:
        raise ValueError("Ar II NIST manifest requires source version and access date")
    snapshot, coverage = inspect_nist_asd_tsv(
        resolve_source_artifact(validated.data_root, raw),
        access_date=manifest.source_access_date,
        source_version=manifest.source_version,
        expected_sha256=raw.sha256,
        species="Ar II",
    )
    if snapshot is None:
        raise ValueError("Ar II NIST export produced no complete transitions")
    identity = {
        "manifest": _MANIFEST_REL,
        "manifest_sha256": manifest.file_hash,
        "raw_artifact": raw.path,
        "raw_sha256": raw.sha256,
        "review_status": manifest.review_status,
        "rights_status": manifest.rights_status,
        "source_version": manifest.source_version,
        "source_access_date": manifest.source_access_date.isoformat(),
        "levels": len(snapshot.levels),
        "transitions": len(snapshot.transitions),
        "coverage_rows": len(coverage),
        "source_id": snapshot.sources[0].source_id,
    }
    return snapshot, identity


def select_target_levels(
    snapshot: AtomicSnapshot,
) -> tuple[dict[str, AtomicLevel], list[dict[str, Any]]]:
    """Select each target level by exact configuration/term/J; require one match."""

    mapped: dict[str, AtomicLevel] = {}
    rows: list[dict[str, Any]] = []
    for target_id, configuration, term, j_value in _TARGET_QUERIES:
        matches = [
            level for level in snapshot.levels
            if level.species == "Ar II"
            and level.configuration == configuration
            and level.term == term
            and level.j_value == j_value
        ]
        if len(matches) != 1:
            raise ValueError(
                f"target {target_id} expected exactly one NIST match for "
                f"{configuration} {term} J={j_value}; found {len(matches)}"
            )
        level = matches[0]
        mapped[target_id] = level
        rows.append({
            "target_level_id": target_id,
            "nist_level_id": level.level_id,
            "configuration": configuration,
            "term": term,
            "j_value": j_value,
            "energy_eV": level.energy_eV,
            "degeneracy": level.degeneracy,
            "exact_match_count": len(matches),
            "selection_rule": "exact configuration + term + J (no nearest-energy fallback)",
        })
    if mapped["ArII:g1"].energy_eV != 0.0:
        raise ValueError("ArII:g1 must be the NIST ground state at 0 eV")
    return mapped, rows


def _transition_pair_map(
    snapshot: AtomicSnapshot,
    target_map: dict[str, AtomicLevel],
) -> dict[tuple[str, str], Transition]:
    nist_to_target = {level.level_id: target for target, level in target_map.items()}
    pairs: dict[tuple[str, str], Transition] = {}
    for transition in snapshot.transitions:
        upper = nist_to_target.get(transition.upper_level_id)
        lower = nist_to_target.get(transition.lower_level_id)
        if upper is None or lower is None:
            continue
        key = (upper, lower)
        if key in pairs:
            raise ValueError(f"duplicate NIST transition for target pair {key}")
        pairs[key] = transition
    return pairs


def build_mapping_audit(
    snapshot: AtomicSnapshot,
    dataset: AtomicKineticDataset,
    target_map: dict[str, AtomicLevel],
    level_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build level, transition, design-line, and branch audits."""

    baseline_levels = {level.level_id: level for level in dataset.snapshot.levels}
    for row in level_rows:
        old = baseline_levels[row["target_level_id"]]
        row["baseline_energy_eV"] = old.energy_eV
        row["baseline_degeneracy"] = old.degeneracy
        row["baseline_display_name"] = old.display_name
        row["energy_shift_eV"] = row["energy_eV"] - old.energy_eV
        row["degeneracy_changed"] = old.degeneracy != row["degeneracy"]

    nist_to_target = {level.level_id: target for target, level in target_map.items()}
    target_nist_ids = set(nist_to_target)
    pairs = _transition_pair_map(snapshot, target_map)

    internal_rows: list[dict[str, Any]] = []
    for (upper, lower), transition in sorted(pairs.items()):
        internal_rows.append({
            "upper_target_id": upper,
            "lower_target_id": lower,
            "upper_nist_level_id": transition.upper_level_id,
            "lower_nist_level_id": transition.lower_level_id,
            "nist_transition_id": transition.transition_id,
            "wavelength_nm": transition.wavelength_nm,
            "wavelength_medium": transition.wavelength_medium.value,
            "wavelength_kind": transition.wavelength_kind.value,
            "observed_wavelength_nm": transition.observed_wavelength_nm,
            "ritz_wavelength_nm": transition.ritz_wavelength_nm,
            "einstein_a_s": transition.einstein_a_s,
            "einstein_a_accuracy_code": transition.einstein_a_accuracy_code,
            "transition_probability_reference": transition.transition_probability_reference,
            "line_reference": transition.line_reference,
        })

    design_rows: list[dict[str, Any]] = []
    for design_air_nm, expected_upper, expected_lower in _DESIGN_LINES:
        candidates: list[tuple[float, str, str, Transition, float]] = []
        for (upper, lower), transition in pairs.items():
            if transition.wavelength_medium is not WavelengthMedium.VACUUM:
                raise ValueError("NIST Ar II full-vacuum export contains a non-vacuum line")
            if not 185.0 <= transition.wavelength_nm <= 1700.0:
                continue
            air_m = convert_wavelength_medium(
                transition.wavelength_nm * 1e-9,
                source=WavelengthMedium.VACUUM,
                target=WavelengthMedium.AIR,
            )
            air_nm = float(air_m) * 1e9
            candidates.append((abs(air_nm - design_air_nm), upper, lower, transition, air_nm))
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        best = candidates[0]
        if best[0] > 0.002:
            raise ValueError(
                f"no NIST target internal line within 0.002 nm of design {design_air_nm} nm"
            )
        _, upper, lower, transition, air_nm = best
        if (upper, lower) != (expected_upper, expected_lower):
            raise ValueError(
                f"design {design_air_nm} nm mapped to {(upper, lower)}, "
                f"expected {(expected_upper, expected_lower)}"
            )
        design_rows.append({
            "design_air_wavelength_nm": design_air_nm,
            "nist_air_wavelength_nm": air_nm,
            "air_wavelength_offset_nm": air_nm - design_air_nm,
            "nist_vacuum_wavelength_nm": transition.wavelength_nm,
            "nist_transition_id": transition.transition_id,
            "upper_target_id": upper,
            "lower_target_id": lower,
            "upper_nist_level_id": transition.upper_level_id,
            "lower_nist_level_id": transition.lower_level_id,
            "einstein_a_s": transition.einstein_a_s,
            "einstein_a_accuracy_code": transition.einstein_a_accuracy_code,
            "transition_probability_reference": transition.transition_probability_reference,
            "line_reference": transition.line_reference,
        })

    baseline_ar_ii_transitions = [
        transition for transition in dataset.snapshot.transitions
        if transition.transition_id.startswith("ArII:")
    ]
    model_comparison: list[dict[str, Any]] = []
    for old in baseline_ar_ii_transitions:
        found = pairs.get((old.upper_level_id, old.lower_level_id))
        model_comparison.append({
            "baseline_transition_id": old.transition_id,
            "upper_target_id": old.upper_level_id,
            "lower_target_id": old.lower_level_id,
            "baseline_wavelength_nm": old.wavelength_nm,
            "baseline_einstein_a_s": old.einstein_a_s,
            "baseline_reference": old.line_reference,
            "nist_same_pair_present": found is not None,
            "nist_transition_id": None if found is None else found.transition_id,
            "nist_wavelength_nm": None if found is None else found.wavelength_nm,
            "nist_einstein_a_s": None if found is None else found.einstein_a_s,
            "nist_a_ratio": None if found is None else found.einstein_a_s / old.einstein_a_s,
            "classification": (
                "pair_absent_in_local_nist_snapshot" if found is None
                else "pair_present_but_wavelength_or_A_changed"
                if (
                    abs(found.wavelength_nm - old.wavelength_nm) / old.wavelength_nm > 1e-4
                    or abs(found.einstein_a_s - old.einstein_a_s) / old.einstein_a_s > 1e-4
                )
                else "pair_present"
            ),
        })

    branch_rows: list[dict[str, Any]] = []
    branch_summary: list[dict[str, Any]] = []
    for upper_target in _BRANCH_UPPERS:
        upper_nist = target_map[upper_target]
        all_branches = [
            transition for transition in snapshot.transitions
            if transition.upper_level_id == upper_nist.level_id
        ]
        total_a = float(sum(t.einstein_a_s for t in all_branches))
        internal_a = float(sum(
            t.einstein_a_s for t in all_branches
            if t.lower_level_id in target_nist_ids
        ))
        external_a = total_a - internal_a
        baseline_branches = [
            transition for transition in baseline_ar_ii_transitions
            if transition.upper_level_id == upper_target
        ]
        baseline_total_a = float(sum(t.einstein_a_s for t in baseline_branches))
        for transition in sorted(all_branches, key=lambda t: (-t.einstein_a_s, t.wavelength_nm)):
            lower = transition.lower_level_id
            branch_rows.append({
                "upper_target_id": upper_target,
                "upper_nist_level_id": upper_nist.level_id,
                "lower_nist_level_id": lower,
                "lower_target_id": nist_to_target.get(lower),
                "in_target_8state_set": lower in target_nist_ids,
                "wavelength_nm": transition.wavelength_nm,
                "wavelength_medium": transition.wavelength_medium.value,
                "einstein_a_s": transition.einstein_a_s,
                "einstein_a_accuracy_code": transition.einstein_a_accuracy_code,
                "transition_probability_reference": transition.transition_probability_reference,
                "line_reference": transition.line_reference,
            })
        branch_summary.append({
            "upper_target_id": upper_target,
            "upper_nist_level_id": upper_nist.level_id,
            "nist_branch_count": len(all_branches),
            "nist_total_a_s": total_a,
            "nist_in_target_a_s": internal_a,
            "nist_external_a_s": external_a,
            "nist_in_target_branch_fraction": None if total_a == 0.0 else internal_a / total_a,
            "nist_external_branch_fraction": None if total_a == 0.0 else external_a / total_a,
            "nist_radiative_lifetime_s": None if total_a == 0.0 else 1.0 / total_a,
            "baseline_reference_branch_count": len(baseline_branches),
            "baseline_total_a_s": baseline_total_a,
            "baseline_to_nist_total_a_ratio": (
                None if total_a == 0.0 else baseline_total_a / total_a
            ),
            "note": (
                "no complete listed NIST transition in local snapshot; "
                "not treated as zero physical A"
                if not all_branches
                else "total A covers only complete listed local NIST transitions"
            ),
        })

    return {
        "level_rows": level_rows,
        "nist_internal_transitions": internal_rows,
        "design_lines": design_rows,
        "baseline_transition_comparison": model_comparison,
        "branch_rows": branch_rows,
        "branch_summary": branch_summary,
    }


def build_candidate_dataset(
    dataset: AtomicKineticDataset,
    snapshot: AtomicSnapshot,
    target_map: dict[str, AtomicLevel],
    assumptions: ATM01Assumptions | None = None,
) -> AtomicKineticDataset:
    """Build an in-memory candidate dataset; the production dataset is untouched."""

    params = (assumptions or ATM01Assumptions()).validated()
    nist_ar2_source = snapshot.sources[0]
    new_levels: list[AtomicLevel] = []
    for level in dataset.snapshot.levels:
        if level.level_id in target_map:
            mapped = target_map[level.level_id]
            new_levels.append(AtomicLevel(
                level_id=level.level_id,
                species="ArII",
                display_name=(
                    f"{mapped.configuration} {mapped.term} J={mapped.j_value}"
                ),
                energy_eV=mapped.energy_eV,
                degeneracy=mapped.degeneracy,
                source_id=nist_ar2_source.source_id,
                configuration=mapped.configuration,
                term=mapped.term,
                j_value=mapped.j_value,
            ))
        else:
            new_levels.append(level)

    nist_to_target = {level.level_id: target for target, level in target_map.items()}
    new_transitions: list[Transition] = [
        transition for transition in dataset.snapshot.transitions
        if not transition.transition_id.startswith("ArII:")
    ]
    for transition in snapshot.transitions:
        upper = nist_to_target.get(transition.upper_level_id)
        lower = nist_to_target.get(transition.lower_level_id)
        if upper is None or lower is None:
            continue
        new_transitions.append(Transition(
            transition_id=f"p0-nist:{_slug(upper)}->{_slug(lower)}",
            upper_level_id=upper,
            lower_level_id=lower,
            wavelength_nm=transition.wavelength_nm,
            wavelength_medium=transition.wavelength_medium,
            wavelength_kind=transition.wavelength_kind,
            observed_wavelength_nm=transition.observed_wavelength_nm,
            ritz_wavelength_nm=transition.ritz_wavelength_nm,
            einstein_a_s=transition.einstein_a_s,
            einstein_a_accuracy_code=transition.einstein_a_accuracy_code,
            relative_intensity=transition.relative_intensity,
            relative_intensity_note=transition.relative_intensity_note,
            transition_probability_reference=transition.transition_probability_reference,
            line_reference=transition.line_reference,
            source_id=nist_ar2_source.source_id,
        ))

    sources = list(dataset.snapshot.sources)
    if nist_ar2_source.source_id not in {source.source_id for source in sources}:
        sources.append(nist_ar2_source)
    new_snapshot = AtomicSnapshot(
        schema_version=dataset.snapshot.schema_version,
        snapshot_id="p0-ar-ii-nist-mapping-candidate-v0.1.0",
        sources=tuple(sources),
        levels=tuple(new_levels),
        transitions=tuple(new_transitions),
    )

    new_energy = {level.level_id: level.energy_eV for level in new_levels}
    new_degeneracy = {level.level_id: level.degeneracy for level in new_levels}
    t_ref = params.electron_temperature_reference_eV
    new_processes = []
    for process in dataset.processes:
        if process.process_id.startswith(("exc:II:", "deexc:II:")):
            delta = new_energy[process.to_level_id] - new_energy[process.from_level_id]
            if process.kind == "excitation":
                values = _excitation_values(
                    delta, params.ar2_collision_k0, params.ar2_collision_scale, t_ref,
                )
            else:
                values = _deexcitation_values(
                    delta,
                    new_degeneracy[process.to_level_id],
                    new_degeneracy[process.from_level_id],
                    params.ar2_collision_k0,
                    params.ar2_collision_scale,
                    t_ref,
                )
            new_processes.append(
                process.model_copy(update={"values": tuple(float(value) for value in values)})
            )
        else:
            new_processes.append(process)

    payload = dataset.model_dump() | {
        "snapshot": new_snapshot.model_dump(),
        "processes": [process.model_dump() for process in new_processes],
    }
    return AtomicKineticDataset.model_validate(payload)


def compute_rate_impact(
    dataset: AtomicKineticDataset,
    candidate: AtomicKineticDataset,
) -> dict[str, Any]:
    baseline_levels = {level.level_id: level for level in dataset.snapshot.levels}
    candidate_levels = {level.level_id: level for level in candidate.snapshot.levels}
    baseline_processes = {process.process_id: process for process in dataset.processes}
    rows: list[dict[str, Any]] = []
    applicable_indices = [
        index for index, te in enumerate(_TE_GRID)
        if 1.0 <= float(te) <= 4.5
    ]
    te_ref_index = min(
        range(len(_TE_GRID)), key=lambda index: abs(float(_TE_GRID[index]) - _REFERENCE_TE_EV)
    )
    for process in candidate.processes:
        if not process.process_id.startswith(("exc:II:", "deexc:II:")):
            continue
        old = baseline_processes[process.process_id]
        old_delta = (
            baseline_levels[old.to_level_id].energy_eV
            - baseline_levels[old.from_level_id].energy_eV
        )
        new_delta = (
            candidate_levels[process.to_level_id].energy_eV
            - candidate_levels[process.from_level_id].energy_eV
        )
        ratios = [
            float(process.values[index]) / float(old.values[index])
            for index in applicable_indices
            if float(old.values[index]) > 0.0
        ]
        rows.append({
            "process_id": process.process_id,
            "kind": process.kind,
            "from_level_id": process.from_level_id,
            "to_level_id": process.to_level_id,
            "baseline_delta_eV": old_delta,
            "nist_delta_eV": new_delta,
            "threshold_shift_eV": new_delta - old_delta,
            "baseline_rate_at_2eV": float(old.values[te_ref_index]),
            "nist_candidate_rate_at_2eV": float(process.values[te_ref_index]),
            "rate_ratio_at_2eV": (
                None if float(old.values[te_ref_index]) == 0.0
                else float(process.values[te_ref_index]) / float(old.values[te_ref_index])
            ),
            "min_rate_ratio_gt_0": min(ratios) if ratios else None,
            "max_rate_ratio_gt_0": max(ratios) if ratios else None,
            "ratio_te_grid_eV": [float(te) for te in _TE_GRID],
            "ratio_values": [float(new) / float(old) for old, new in zip(
                old.values, process.values, strict=True,
            )],
        })
    g2_old = baseline_levels["ArII:g2"].energy_eV
    g2_new = candidate_levels["ArII:g2"].energy_eV
    g2_shift = g2_new - g2_old
    max_ground_shift_fraction = max(
        abs(1.0 - exp(-g2_shift / float(_TE_GRID[index])))
        for index in applicable_indices
    )
    return {
        "ar2_collision_process_rows": rows,
        "ar2_collision_pair_count": len(rows) // 2,
        "ground_doublet": {
            "baseline_g2_energy_eV": g2_old,
            "nist_g2_energy_eV": g2_new,
            "g2_energy_shift_eV": g2_shift,
            "max_relative_ionization_threshold_factor_change_ge_1eV":
                max_ground_shift_fraction,
            "note": (
                "g1/g2 degeneracies are unchanged; Ar I -> Ar II(g2) threshold shift "
                "is negligible at the tested Te range; TBR threshold factors cancel "
                "in the existing detailed-balance construction; RR/DR targets are Ar I states."
            ),
        },
    }


def compute_steady_state_impact(
    dataset: AtomicKineticDataset,
    candidate: AtomicKineticDataset,
    mapping_audit: dict[str, Any],
) -> dict[str, Any]:
    baseline = solve_atm01_steady(
        dataset,
        electron_temperature_eV=_REFERENCE_TE_EV,
        electron_density_m3=_REFERENCE_NE_M3,
        total_argon_m3=_REFERENCE_TOTAL_ARGON_M3,
    )
    nist_candidate = solve_atm01_steady(
        candidate,
        electron_temperature_eV=_REFERENCE_TE_EV,
        electron_density_m3=_REFERENCE_NE_M3,
        total_argon_m3=_REFERENCE_TOTAL_ARGON_M3,
    )
    base_pop = dict(zip(baseline.state_ids, baseline.population_m3, strict=True))
    cand_pop = dict(zip(nist_candidate.state_ids, nist_candidate.population_m3, strict=True))
    state_rows = []
    for state_id in baseline.state_ids:
        old = float(base_pop[state_id])
        new = float(cand_pop[state_id])
        state_rows.append({
            "state_id": state_id,
            "baseline_population_m3": old,
            "nist_candidate_population_m3": new,
            "candidate_over_baseline": None if old == 0.0 else new / old,
        })
    baseline_lines = atm01_line_table(
        dataset, baseline.state_ids, baseline.population_m3, line_of_sight_m=_LINE_OF_SIGHT_M,
    )
    candidate_lines = atm01_line_table(
        candidate, nist_candidate.state_ids, nist_candidate.population_m3,
        line_of_sight_m=_LINE_OF_SIGHT_M,
    )
    cand_lines_by_id = {row["transition_id"]: row for row in candidate_lines}
    design_line_impact = []
    for design in mapping_audit["design_lines"]:
        baseline_row = next(
            row for row in baseline_lines
            if row["species"] == "ArII" and row["upper_level_id"] == design["upper_target_id"]
        )
        candidate_transition_id = (
            f"p0-nist:{_slug(design['upper_target_id'])}->{_slug(design['lower_target_id'])}"
        )
        candidate_row = cand_lines_by_id[candidate_transition_id]
        baseline_radiance = float(baseline_row["integrated_line_radiance_W_m2_sr"])
        candidate_radiance = float(candidate_row["integrated_line_radiance_W_m2_sr"])
        design_line_impact.append({
            "design_air_wavelength_nm": design["design_air_wavelength_nm"],
            "baseline_transition_id": baseline_row["transition_id"],
            "baseline_wavelength_nm": baseline_row["wavelength_nm"],
            "baseline_einstein_a_s": baseline_row["einstein_a_s"],
            "baseline_radiance_W_m2_sr": baseline_radiance,
            "candidate_transition_id": candidate_transition_id,
            "candidate_wavelength_nm": candidate_row["wavelength_nm"],
            "candidate_einstein_a_s": candidate_row["einstein_a_s"],
            "candidate_upper_population_m3": candidate_row["upper_population_m3"],
            "candidate_radiance_W_m2_sr": candidate_radiance,
            "candidate_over_baseline_radiance": (
                None if baseline_radiance == 0.0 else candidate_radiance / baseline_radiance
            ),
            "fixed_population_atomic_factor": (
                (float(candidate_row["einstein_a_s"]) / float(baseline_row["einstein_a_s"]))
                * (float(baseline_row["wavelength_nm"]) / float(candidate_row["wavelength_nm"]))
            ),
        })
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
            "mean_charge": baseline.mean_charge,
            "quasineutral_electron_density_m3": baseline.quasineutral_electron_density_m3,
            "residual_relative": baseline.residual_relative,
            "conservation_relative_error": baseline.conservation_relative_error,
        },
        "nist_candidate": {
            "ar_i_fraction": nist_candidate.ar_i_fraction,
            "ar_ii_fraction": nist_candidate.ar_ii_fraction,
            "mean_charge": nist_candidate.mean_charge,
            "quasineutral_electron_density_m3": nist_candidate.quasineutral_electron_density_m3,
            "residual_relative": nist_candidate.residual_relative,
            "conservation_relative_error": nist_candidate.conservation_relative_error,
        },
        "state_rows": state_rows,
        "baseline_ar_ii_lines": [
            row for row in baseline_lines if row["species"] == "ArII"
        ],
        "candidate_ar_ii_lines": [
            row for row in candidate_lines if row["species"] == "ArII"
        ],
        "design_line_impact": design_line_impact,
        "caveats": [
            "Candidate keeps the existing synthetic Ar II collision topology/k0 functional "
            "form and omits NIST radiative branches to levels outside the 8-state set; it is "
            "a structure-sensitivity counterfactual, not an admitted or validated model.",
            "NIST local snapshot lists no complete radiative transition from ArII:4s1 "
            "(4P5/2) to the ground doublet; treating it as metastable causes accumulation in "
            "this closed 23-state model, which lacks Ar II metastable transport/wall/quenching "
            "losses and full branch accounting.",
            "External 4p branches (to 3d/other 4s levels) are not represented in the 23-state "
            "candidate; in-model branch fractions are reported separately in branching summary.",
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
            serialized = {
                key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                if isinstance(value, (dict, list, tuple)) else (
                    "" if value is None else (
                        "true" if value is True else "false" if value is False else value
                    )
                )
                for key, value in row.items()
            }
            writer.writerow(serialized)


def run_audit(output_dir: Path, *, root: Path = _ROOT) -> dict[str, Any]:
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    snapshot, source_identity = load_nist_ar_ii_snapshot(root)
    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    target_map, level_rows = select_target_levels(snapshot)
    mapping_audit = build_mapping_audit(snapshot, dataset, target_map, level_rows)
    candidate = build_candidate_dataset(dataset, snapshot, target_map)
    rate_impact = compute_rate_impact(dataset, candidate)
    steady_impact = compute_steady_state_impact(dataset, candidate, mapping_audit)
    results = {
        "schema_version": "p0-ar-ii-nist-mapping-impact/1",
        "analysis_code_sha256": file_sha256(Path(__file__)),
        "source_identity": source_identity,
        "baseline_dataset": {
            "model_version": "atm01-aligned-assumptions/2.0.0",
            "levels": len(dataset.snapshot.levels),
            "transitions": len(dataset.snapshot.transitions),
            "processes": len(dataset.processes),
            "snapshot_id": dataset.snapshot.snapshot_id,
            "origin": dataset.origin,
        },
        "nist_candidate_dataset": {
            "levels": len(candidate.snapshot.levels),
            "transitions": len(candidate.snapshot.transitions),
            "processes": len(candidate.processes),
            "snapshot_id": candidate.snapshot.snapshot_id,
            "origin": candidate.origin,
            "status": "in_memory_counterfactual_not_admitted",
        },
        "mapping_audit": mapping_audit,
        "rate_impact": rate_impact,
        "steady_state_impact": steady_impact,
        "evidence_level": "E3 synthetic/theoretical counterfactual; no E4-E6 claim",
        "production_modified": False,
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "p0_ar_ii_mapping_impact.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    _write_csv(output_dir / "ar_ii_level_mapping.csv", mapping_audit["level_rows"])
    _write_csv(
        output_dir / "ar_ii_transition_mapping.csv",
        mapping_audit["nist_internal_transitions"],
    )
    _write_csv(output_dir / "ar_ii_design_lines.csv", mapping_audit["design_lines"])
    _write_csv(output_dir / "ar_ii_baseline_transition_comparison.csv",
               mapping_audit["baseline_transition_comparison"])
    _write_csv(output_dir / "ar_ii_branch_rows.csv", mapping_audit["branch_rows"])
    _write_csv(output_dir / "ar_ii_branch_summary.csv", mapping_audit["branch_summary"])
    _write_csv(output_dir / "ar_ii_rate_impact.csv",
               rate_impact["ar2_collision_process_rows"])
    _write_csv(output_dir / "ar_ii_steady_state_impact.csv", steady_impact["state_rows"])
    _write_csv(output_dir / "ar_ii_design_line_impact.csv", steady_impact["design_line_impact"])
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
    print(f"P0 Ar II NIST mapping audit written to {args.output_dir.as_posix()}")


if __name__ == "__main__":
    main()
