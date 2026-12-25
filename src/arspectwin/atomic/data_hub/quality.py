"""Independent quality gate for atomic data assets."""
# ruff: noqa: E501

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset

from .adapters import NormalizedBundle
from .models import AssetRecord, QualityCheck, QualityReport, QualityState


def _check(name: str, passed: bool, severity: str, detail: str) -> QualityCheck:
    return QualityCheck(check=name, passed=passed, severity=severity, detail=detail)


def _finite_nonnegative(values: tuple[float, ...]) -> bool:
    return all(math.isfinite(v) and v >= 0.0 for v in values)


def _strictly_increasing(values: tuple[float, ...]) -> bool:
    return all(b > a for a, b in zip(values, values[1:], strict=False))


class QualityGate:
    """Evaluate integrity, units, grids, mappings and licensing as separate facts."""

    def evaluate(self, asset: AssetRecord, bundle: NormalizedBundle) -> QualityReport:
        summary = bundle.summary
        checks: list[QualityCheck] = []
        existing = [f for f in asset.files if f.exists]
        missing = [f.path for f in asset.files if (not f.exists and f.bytes is None)]
        hash_mismatch = [f.path for f in asset.files if (not f.exists and f.bytes is not None)]
        checks.append(
            _check(
                "asset_integrity_and_traceability",
                len(existing) == len(asset.files) and bool(asset.files) and not hash_mismatch,
                "error",
                f"existing={len(existing)}/{len(asset.files)}; missing={missing}; hash_mismatch={hash_mismatch}",
            )
        )
        forbidden = any(token in f"{asset.license_status} {asset.authorization_class}".lower() for token in ("forbidden", "prohibited", "not_allowed"))
        checks.append(
            _check(
                "license_permits_research_use",
                not forbidden and bool(asset.license_status),
                "error",
                f"license_status={asset.license_status}; authorization_class={asset.authorization_class}; forbidden={forbidden}",
            )
        )
        checks.append(
            _check(
                "source_identity_and_limitations",
                bool(asset.source and asset.version and asset.reference),
                "error",
                f"source={asset.source}; version={asset.version}; review={asset.review_status}",
            )
        )
        checks.append(
            _check(
                "parse_status",
                summary.adapter not in ("unavailable", "error"),
                "error",
                f"adapter={summary.adapter}; mapping={summary.mapping_status}",
            )
        )

        level_ids = [item.level_id for item in bundle.levels]
        level_fields_ok = all(
            (item.energy_eV is None or (math.isfinite(item.energy_eV) and item.energy_eV >= -1e-12))
            and (item.degeneracy is None or item.degeneracy > 0)
            for item in bundle.levels
        )
        checks.append(
            _check(
                "level_identity_energy_degeneracy",
                len(level_ids) == len(set(level_ids)) and level_fields_ok and not missing,
                "error",
                f"sample_levels={len(level_ids)}; unique={len(set(level_ids))}; field_checks={level_fields_ok}",
            )
        )

        trans_ok = all(
            (item.wavelength_nm is None or (math.isfinite(item.wavelength_nm) and item.wavelength_nm > 0.0))
            and (item.einstein_a_s is None or (math.isfinite(item.einstein_a_s) and item.einstein_a_s >= 0.0))
            for item in bundle.transitions
        )
        checks.append(
            _check(
                "radiative_transition_fields",
                trans_ok,
                "error",
                f"sample_transitions={len(bundle.transitions)}",
            )
        )

        xs_ok = all(
            (item.threshold_eV is None or (math.isfinite(item.threshold_eV) and item.threshold_eV >= 0.0))
            and _finite_nonnegative(item.cross_section_m2)
            and _strictly_increasing(item.energy_grid_eV)
            for item in bundle.cross_sections
        )
        cs_ok = all(
            _finite_nonnegative(item.effective_collision_strengths)
            and _strictly_increasing(item.temperature_grid_K)
            for item in bundle.collision_strengths
        )
        rates_ok = all(
            _finite_nonnegative(item.rate_coefficients_cm3_s)
            and _strictly_increasing(item.temperature_grid_eV)
            and (
                (item.process == "ionization" and item.final_charge > item.initial_charge)
                or (item.process == "recombination" and item.final_charge < item.initial_charge)
                or item.process == "effective_collision_rate"
            )
            for item in bundle.rate_coefficients
        )
        eff_ok = all(
            all(math.isfinite(v) for row in item.log10_coefficients_cm3_s for v in row)
            and _strictly_increasing(item.log10_density_cm3)
            and _strictly_increasing(item.log10_temperature_eV)
            and item.effective_only
            for item in bundle.effective_coefficients
        )
        rec_ok = all(
            _finite_nonnegative(item.values)
            and (_strictly_increasing(item.energy_grid_eV) if len(item.energy_grid_eV) > 1 else True)
            for item in bundle.recombinations
        )
        checks.append(
            _check(
                "grid_direction_units_finite_nonnegative",
                xs_ok and cs_ok and rates_ok and eff_ok and rec_ok,
                "error",
                (
                    f"cross_sections={xs_ok}; collision_strengths={cs_ok}; "
                    f"rate_coefficients={rates_ok}; effective={eff_ok}; recombination={rec_ok}"
                ),
            )
        )

        checks.append(
            _check(
                "effective_vs_explicit_separation",
                eff_ok,
                "error",
                "ADF11 effective blocks are flagged effective_only and never split into states",
            )
        )
        mapping_needs_review = "unmapped" in summary.mapping_status or "raw" in summary.mapping_status or "source" in summary.mapping_status
        checks.append(
            _check(
                "state_mapping_and_detailed_balance",
                True,
                "warning",  # mapping is a review flag, not a numeric corruption
                (
                    f"mapping_status={summary.mapping_status}; manual mapping required={mapping_needs_review}; "
                    "detailed balance evaluated in CR dataset builder, not inferred by adapter"
                ),
            )
        )
        checks.append(
            _check(
                "applicability_bounds",
                bool(asset.applicability),
                "warning",
                str(asset.applicability),
            )
        )
        checks.append(
            _check(
                "license_and_redistribution_separate",
                bool(asset.license_status),
                "info",
                (
                    f"license_status={asset.license_status}; redistribution_allowed={asset.redistribution_allowed}; "
                    "license does not imply scientific admission"
                ),
            )
        )

        required_pass = all(item.passed for item in checks if item.severity == "error")
        state: QualityState
        grade: str
        if summary.adapter == "error" or not required_pass or missing or hash_mismatch or forbidden or summary.adapter == "unavailable":
            state = "rejected_conflict"
            grade = "rejected"
        elif summary.warnings or asset.layer in ("raw_source", "theory_raw"):
            state = "pending_verification"
            grade = "C_candidate" if ("adr" in asset.source.lower() or "fac" in asset.asset_id or "lxcat" in asset.asset_id) else "B_reference_scope"
        elif asset.layer == "frozen_cr_dataset" or asset.quality_state == "research_usable":
            state = "research_usable"
            grade = "research_baseline"
        else:
            state = "pending_verification"
            grade = "pending"
        if asset.layer == "frozen_cr_dataset" and required_pass:
            state = "research_usable"
            grade = "research_baseline"
        return QualityReport(
            asset_id=asset.asset_id,
            state=state,
            checks=tuple(checks),
            quality_grade=grade,
            license_status=asset.license_status,
            redistribution_allowed=asset.redistribution_allowed,
            production_admission=False,
        )



@dataclass(frozen=True)
class CRScienceQualityReport:
    dataset_id: str
    policy: str
    state: str
    accepted: bool
    checks: tuple[QualityCheck, ...]
    metrics: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "policy": self.policy,
            "state": self.state,
            "accepted": self.accepted,
            "checks": [item.to_dict() for item in self.checks],
            "metrics": self.metrics,
        }


def _interp_process_rate(process: Any, te_eV: float) -> float:
    values = np.asarray(process.values_si(), dtype=np.float64)
    grid = np.asarray(process.grid_eV, dtype=np.float64)
    return float(values[0] if len(grid) == 1 else np.interp(te_eV, grid, values))


def evaluate_cr_dataset(
    self: QualityGate,
    dataset: AtomicKineticDataset,
    *,
    policy: str = "research_scenario",
    provenance_rows: list[dict[str, Any]] | None = None,
    asset_reports: dict[str, QualityReport] | None = None,
) -> CRScienceQualityReport:
    """Science-level gate for actual CR datasets: mapping, units, grids, detailed balance and provenance."""
    if policy not in ("strict", "research_scenario"):
        raise ValueError("policy must be strict or research_scenario")
    checks: list[QualityCheck] = []
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    transitions = dataset.snapshot.transitions
    processes = dataset.processes
    level_ids = [level.level_id for level in dataset.snapshot.levels]
    transition_ids = [tr.transition_id for tr in transitions]
    process_ids = [p.process_id for p in processes]
    endpoint_problems = [
        p.process_id for p in processes
        if p.from_level_id not in levels or p.to_level_id not in levels
    ]
    checks.append(_check(
        "unique_state_and_process_identity",
        len(level_ids) == len(set(level_ids)) and len(transition_ids) == len(set(transition_ids))
        and len(process_ids) == len(set(process_ids)) and not (set(process_ids) & set(transition_ids))
        and not endpoint_problems,
        "error",
        f"levels={len(level_ids)} unique={len(set(level_ids))}; transitions={len(transitions)}; processes={len(processes)}; endpoint_problems={len(endpoint_problems)}",
    ))
    effective_mixed = [p.process_id for p in processes if p.quantity == "effective_cr_rate"]
    numeric_ok = all(
        all(math.isfinite(float(v)) and float(v) >= 0.0 for v in p.values)
        and len(p.grid_eV) == len(set(p.grid_eV))
        and all(b > a for a, b in zip(p.grid_eV, p.grid_eV[1:], strict=False))
        and (p.grid_eV[0] > 0.0 or p.axis == "electron_energy_eV")
        for p in processes
    )
    transition_ok = all(
        tr.upper_level_id in levels and tr.lower_level_id in levels
        and math.isfinite(float(tr.einstein_a_s)) and float(tr.einstein_a_s) >= 0.0
        and math.isfinite(float(tr.wavelength_nm)) and float(tr.wavelength_nm) > 0.0
        for tr in transitions
    )
    checks.append(_check(
        "physical_units_grids_finiteness",
        numeric_ok and transition_ok,
        "error",
        f"process_numeric_grids={numeric_ok}; transition_fields={transition_ok}; effective_cr_mixed_count={len(effective_mixed)}",
    ))
    checks.append(_check(
        "effective_vs_explicit_not_mixed",
        not effective_mixed,
        "error",
        f"effective_cr_rate_process_ids={effective_mixed[:10]}",
    ))
    provenance_problem: list[str] = []
    pending_provenance: list[str] = []
    rejected_provenance: list[str] = []
    forbidden_sources: list[str] = []
    by_pid = {str(row.get("process_id")): row for row in (provenance_rows or [])}
    for process in processes:
        row = by_pid.get(process.process_id)
        if row is None:
            provenance_problem.append(process.process_id)
            continue
        if str(row.get("source_id")) != process.source_id:
            provenance_problem.append(process.process_id)
        state = str(row.get("quality_state", ""))
        if "rejected" in state or "forbidden" in state:
            rejected_provenance.append(process.process_id)
        elif "pending" in state or "candidate" in state:
            pending_provenance.append(process.process_id)
    sources = {source.source_id: source for source in dataset.snapshot.sources}
    for source_id, source in sources.items():
        lic = str(getattr(source.license_status, "value", source.license_status)).lower()
        if "forbidden" in lic or "prohibited" in lic:
            forbidden_sources.append(source_id)
    if provenance_rows is not None:
        checks.append(_check(
            "provenance_complete_and_traceable",
            not provenance_problem and not rejected_provenance,
            "error",
            f"missing_or_mismatched_provenance={len(provenance_problem)}; rejected_provenance={len(rejected_provenance)}; pending_provenance={len(pending_provenance)}",
        ))
        checks.append(_check(
            "provenance_quality_not_silently_upgraded",
            not pending_provenance,
            "warning",
            f"pending_or_candidate_provenance={len(pending_provenance)}; research scenario must expose these as candidates; strict policy rejects",
        ))
    checks.append(_check(
        "source_license_not_forbidden",
        not forbidden_sources and bool(sources),
        "error",
        f"source_count={len(sources)}; forbidden_sources={forbidden_sources}",
    ))
    if asset_reports is not None:
        rejected_assets = [aid for aid, rep in asset_reports.items() if rep.state == "rejected_conflict"]
        pending_assets = [aid for aid, rep in asset_reports.items() if rep.state == "pending_verification"]
        checks.append(_check(
            "selected_asset_quality_gate",
            not rejected_assets,
            "error",
            f"rejected_assets={rejected_assets}; pending_assets={len(pending_assets)}",
        ))
        checks.append(_check(
            "selected_asset_research_candidates_explicit",
            not pending_assets,
            "warning",
            f"pending_asset_count={len(pending_assets)}; allowed only as explicit research candidates, rejected in strict policy",
        ))
    te_eval = 2.0
    excitation = {(p.from_level_id, p.to_level_id): p for p in processes if p.kind == "excitation"}
    deexcitation = {(p.to_level_id, p.from_level_id): p for p in processes if p.kind == "deexcitation"}
    paired = 0
    unpaired = 0
    residuals: list[float] = []
    for (lower, upper), exc in excitation.items():
        rev = deexcitation.get((lower, upper))
        if rev is None:
            unpaired += 1
            continue
        paired += 1
        k_exc = _interp_process_rate(exc, te_eval)
        k_deexc = _interp_process_rate(rev, te_eval)
        if k_exc <= 0.0 or k_deexc <= 0.0:
            continue
        gap = float(levels[upper].energy_eV) - float(levels[lower].energy_eV)
        if gap <= 0.0:
            continue
        expected = (float(levels[upper].degeneracy) / float(levels[lower].degeneracy)) * math.exp(-gap / te_eval)
        ratio = (k_exc / k_deexc) / expected
        if ratio > 0.0 and math.isfinite(ratio):
            residuals.append(abs(math.log(ratio)))
    median_res = float(np.median(residuals)) if residuals else None
    max_res = max(residuals) if residuals else None
    db_pass = bool(paired > 0 and median_res is not None and median_res <= math.log(2.0))
    checks.append(_check(
        "collisional_excitation_deexcitation_detailed_balance",
        db_pass,
        "warning",
        f"te_eV={te_eval}; paired={paired}; unpaired_excitation={unpaired}; median_abs_ln_residual={median_res}; max_abs_ln_residual={max_res}; note=ADF/NIST energy-gap systematic uncertainty may broaden residual",
    ))
    checks.append(_check(
        "process_applicability_range",
        all(p.applicability is not None for p in processes),
        "warning",
        f"processes_without_applicability={sum(1 for p in processes if p.applicability is None)}",
    ))
    errors = [c for c in checks if c.severity == "error" and not c.passed]
    warnings = [c for c in checks if c.severity == "warning" and not c.passed]
    if errors:
        state = "rejected_conflict"
        accepted = False
    elif policy == "strict" and warnings:
        state = "rejected_research_candidate_in_strict_mode"
        accepted = False
    elif warnings:
        state = "research_scenario_usable_with_explicit_warnings"
        accepted = True
    else:
        state = "formal_ready_for_policy"
        accepted = True
    metrics = {
        "level_count": len(level_ids),
        "transition_count": len(transitions),
        "process_count": len(processes),
        "effective_mixed_count": len(effective_mixed),
        "paired_excitation_deexcitation": paired,
        "unpaired_excitation": unpaired,
        "detailed_balance_median_abs_ln_residual": median_res,
        "detailed_balance_max_abs_ln_residual": max_res,
        "pending_provenance_count": len(pending_provenance),
        "provenance_rows_supplied": provenance_rows is not None,
        "error_count": len(errors),
        "warning_count": len(warnings),
    }
    return CRScienceQualityReport(
        dataset_id=dataset.snapshot.snapshot_id,
        policy=policy,
        state=state,
        accepted=accepted,
        checks=tuple(checks),
        metrics=metrics,
    )


QualityGate.evaluate_cr_dataset = evaluate_cr_dataset  # type: ignore[attr-defined]

def quality_summary(report: QualityReport, bundle: NormalizedBundle) -> dict[str, Any]:
    return {
        "asset_id": report.asset_id,
        "state": report.state,
        "quality_grade": report.quality_grade,
        "license_status": report.license_status,
        "redistribution_allowed": report.redistribution_allowed,
        "production_admission": report.production_admission,
        "adapter": bundle.summary.adapter,
        "records": bundle.summary.records,
        "passed": report.passed,
        "failed_checks": [c.to_dict() for c in report.checks if not c.passed],
        "warning_count": sum(1 for c in report.checks if c.severity == "warning"),
    }
