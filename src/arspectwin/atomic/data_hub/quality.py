"""Independent quality gate for atomic data assets."""
# ruff: noqa: E501

from __future__ import annotations

import math
from typing import Any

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
        missing = [f.path for f in asset.files if not f.exists]
        checks.append(
            _check(
                "asset_integrity_and_traceability",
                len(existing) == len(asset.files) and bool(asset.files),
                "error",
                f"existing={len(existing)}/{len(asset.files)}; missing={missing}",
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
        if missing or summary.adapter == "unavailable":
            state = "discovered"
            grade = "missing"
        elif summary.adapter == "error" or not required_pass:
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
