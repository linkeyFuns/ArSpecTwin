"""CR gap analyzer: fixed priorities, alternatives, impact and controlled FAC configs."""
# ruff: noqa: E501

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import FacTaskConfig, GapItem
from .registry import default_root

AR2_GROUPS = ("g", "s", "p", "d", "s5", "p5", "d4")
AR2_CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p5",
    "s": "1s2 2s2 2p6 3s2 3p4 4s1",
    "p": "1s2 2s2 2p6 3s2 3p4 4p1",
    "d": "1s2 2s2 2p6 3s2 3p4 3d1",
    "s5": "1s2 2s2 2p6 3s2 3p4 5s1",
    "p5": "1s2 2s2 2p6 3s2 3p4 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p4 4d1",
    "ion": "1s2 2s2 2p6 3s2 3p4",
}

AR1_CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p6",
    "s": "1s2 2s2 2p6 3s2 3p5 4s1",
    "p": "1s2 2s2 2p6 3s2 3p5 4p1",
    "ion": "1s2 2s2 2p6 3s2 3p5",
}


def _default_impacts() -> dict[str, Any]:
    return {
        "recombination_dual_route_2eV": {
            "explicit_fractions": None,
            "adf11_calibrated_fractions": None,
        },
        "ar2_4d4f_flux_fraction": None,
        "ar1_4s_high_metastable_fraction_range": None,
        "ar2_487p99_candidate_ratio_488_over_481": None,
        "unresolved_transition_pairs": None,
    }


class GapAnalyzer:
    """Build the fixed-priority Ar I/Ar II gap matrix and controlled recomputation tasks."""

    def __init__(self, root: Path | None = None, impacts: dict[str, Any] | None = None) -> None:
        self.root = default_root(root)
        self.impacts = {**_default_impacts(), **(impacts or {})}

    def build_matrix(self) -> tuple[GapItem, ...]:
        impacts = self.impacts
        recomb = impacts.get("recombination_dual_route_2eV", {})
        items = (
            GapItem(
                gap_id="GAP-P0-RECOMB-AR2-AR1",
                priority="P0",
                area="Ar II -> Ar I low-charge recombination (RR/DR/cascade)",
                description="State-resolved RR/DR/cascade is missing; ATM-01 C-grade effective hypothesis is ~41x ADF11 ACD stage1 and changes Ar I/II/III fractions by an order of magnitude.",
                current_status="OPEN_BLOCKER",
                missing_or_conflict="No state-resolved low-charge Ar II->Ar I RR/DR/cascade dataset; ADF11 effective coefficients cannot be decomposed into state processes.",
                alternatives=(
                    "FAC RRTable non-resonant RR pilot (supported API, candidate-level only)",
                    "ADF11 ACD stage1/2 effective dual-track comparison (not state-resolved)",
                    "NIFS Milne RR total-channel proxy (spin/degeneracy approximation)",
                    "Seek licensed/open ADF08/ADF09/state-resolved theoretical data",
                ),
                recomputation_allowed=True,
                fac_calc_type="rr",
                impact_metrics={
                    "dual_route": recomb,
                    "note": "impact on populations, fractions, absolute radiance and line ratios recorded by ComparisonRunner",
                },
                recommended_action="Execute controlled FAC RR pilot into Ar I ground+4s, compare against ADF11/NIFS, keep DR/cascade gap open and do not fabricate rates.",
                evidence=("AKD-40", "AKD-41", "AKD-47..56 unified closure report"),
            ),
            GapItem(
                gap_id="GAP-P0-AR2-4D4F-IONIZATION",
                priority="P0",
                area="Ar II 4D/4F excited-state ionization",
                description="Ar II 4D/4F dominates Ar II ionization flux (~82.4% at 2 eV reference) and FAC vs ADF07 differs by ~40% at 2 eV with temperature-shape differences of several times.",
                current_status="PARTIAL_OPEN",
                missing_or_conflict="FAC absolute unit/state-mapping validation and independent theory shape/scale not approved; other Ar II excited states remain profile C.",
                alternatives=(
                    "Re-run controlled FAC excitation/ionization task and parse/verify units and mapping",
                    "Compare FAC 4D/4F ratio with ADF07 szd97 curves",
                    "Independent theory (e.g. convergent close-coupling) not yet available",
                ),
                recomputation_allowed=True,
                fac_calc_type="excitation_ionization",
                impact_metrics={
                    "ar2_4d4f_flux_fraction": impacts.get("ar2_4d4f_flux_fraction"),
                    "fac_to_adf07_ratio_2eV_range": impacts.get("fac_to_adf07_ratio_2eV_range"),
                    "fac_shape_ratio_range_1_4p5eV": impacts.get("fac_shape_ratio_range_1_4p5eV"),
                },
                recommended_action="Run controlled Ar II FAC excitation/ionization task, verify columns/units/state mapping against NIST/ADF07, ingest as research candidate and compare CR scenario.",
                evidence=("AKD-42", "AKD-43", "AKD-49"),
            ),
            GapItem(
                gap_id="GAP-P0-AR1-4S4P-IONIZATION",
                priority="P0",
                area="Ar I 4s/4p excitation-state ionization",
                description="FAC-calibrated Ar I 4s rate is 66-146x profile C; at high metastable populations contribution can reach 5.7%-85.9% of Ar I ionization.",
                current_status="PARTIAL_OPEN",
                missing_or_conflict="Absolute Ar I 4s/4p ionization units not independently approved; metastable transport/quenching not modeled.",
                alternatives=(
                    "Generate controlled FAC Ar I excited-state excitation/ionization config",
                    "Use ADF07 ground ionization only as anchor with explicit C-grade flag",
                    "Acquire independent absolute cross-section measurements/theory",
                ),
                recomputation_allowed=True,
                fac_calc_type="excitation_ionization",
                impact_metrics={
                    "high_metastable_fraction_range": impacts.get("ar1_4s_high_metastable_fraction_range"),
                    "fac_vs_profile_C_ratio": impacts.get("ar1_4s_fac_vs_profile_C_ratio"),
                },
                recommended_action="Generate FAC Ar I 4s/4p task config; do not replace baseline without independent validation; record high-metastable sensitivity.",
                evidence=("AKD-39", "AKD-49"),
            ),
            GapItem(
                gap_id="GAP-P1-AR2-487P99",
                priority="P1",
                area="Ar II 4p 2D*/2P* levels, transitions and collision channels for 487.99 nm",
                description="487.99 nm air (488.1226 nm vacuum) requires occasional 4p 2D*5/2 candidate ArII:T34; ADF04 duplicate index35/index49 identity requires manual approval.",
                current_status="PARTIAL_PENDING_MANUAL_APPROVAL",
                missing_or_conflict="Manual approval of T34 identity, 0.565 eV energy gap and complete collision/A/mapping data; not written into 53-state baseline.",
                alternatives=(
                    "E1 evidence arbitration selected ADF index35 (A=8.79e7 vs NIST 8.23e7) and rejected index49",
                    "54-state scenario-only demonstration",
                    "FAC excitation/structure task for Ar II 4p configuration",
                ),
                recomputation_allowed=True,
                fac_calc_type="excitation_ionization",
                impact_metrics={
                    "candidate_ratio_488p12_over_480p74": impacts.get("ar2_487p99_candidate_ratio_488_over_481"),
                    "candidate_radiance_W_m2_sr": impacts.get("ar2_488p12_radiance_W_m2_sr"),
                },
                recommended_action="Keep T34 as research candidate pending human approval; generate FAC Ar II 4p config for collision cross-check; do not silently merge into baseline.",
                evidence=("AKD-44", "AKD-50"),
            ),
            GapItem(
                gap_id="GAP-P1-NO-A-MAPPING-CONFLICTS",
                priority="P1",
                area="NIST transitions without A and source energy-order mapping conflicts",
                description="40 NIST pairs without A and 40 ADF/NIST energy-order conflicts remain explicit missing/conflict items; never zero-filled or silently remapped.",
                current_status="OPEN_EXPLICIT_MISSING",
                missing_or_conflict="Source A values missing and ADF/NIST mapping order conflicts require per-line manual arbitration.",
                alternatives=(
                    "Manual line-by-line adjudication of NIST/ADF identities",
                    "FAC radiative/structure calculation as theoretical candidate (A values require independent validation)",
                    "Keep missing/conflict items out of baseline",
                ),
                recomputation_allowed=True,
                fac_calc_type="structure",
                impact_metrics={
                    "transition_pairs": impacts.get("unresolved_transition_pairs"),
                    "affected_visible_lines_note": "candidate identities are listed in AKD-50 audit",
                },
                recommended_action="Preserve explicit missing/conflict records in catalog/dataset manifest; do not allocate rates by nearest-energy guessing.",
                evidence=("AKD-17", "AKD-24", "AKD-32", "AKD-50"),
            ),
        )
        return items

    def generate_fac_configs(self) -> dict[str, FacTaskConfig]:
        """Create controlled FAC tasks for supported gaps; unsupported DR is recorded separately."""
        temps = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
        configs: dict[str, FacTaskConfig] = {
            "adh_gap_ar2_4d4f_ci": FacTaskConfig(
                task_id="adh_gap_ar2_4d4f_ci",
                calc_type="excitation_ionization",
                species="ar2",
                configs=AR2_CONFIGS,
                lower_groups=AR2_GROUPS,
                upper_groups=("ion",),
                temperatures_eV=temps,
                output_prefix="adh_ar2_ci",
                mode="local_wsl",
                notes=("P0 Ar II 4D/4F ionization gap; controlled pfac CITable/MaxwellRate template",),
            ),
            "adh_gap_ar1_4s4p_ci": FacTaskConfig(
                task_id="adh_gap_ar1_4s4p_ci",
                calc_type="excitation_ionization",
                species="ar1",
                configs=AR1_CONFIGS,
                lower_groups=("g", "s", "p"),
                upper_groups=("ion",),
                temperatures_eV=temps,
                output_prefix="adh_ar1_ci",
                mode="local_wsl",
                notes=("P0 Ar I 4s/4p ionization gap; controlled pfac template",),
            ),
            "adh_gap_ar2_rr_ar1": FacTaskConfig(
                task_id="adh_gap_ar2_rr_ar1",
                calc_type="rr",
                species="ar2",
                configs={
                    "rn_ground": "1s2 2s2 2p6 3s2 3p6",
                    "rn_4s": "1s2 2s2 2p6 3s2 3p5 4s1",
                    "ar2_ground": "1s2 2s2 2p6 3s2 3p5",
                },
                lower_groups=("rn_ground", "rn_4s"),
                upper_groups=("ar2_ground",),
                temperatures_eV=temps,
                output_prefix="adh_ar2_rr",
                mode="local_wsl",
                notes=(
                    "P0 Ar II->Ar I RR pilot only; DR/cascade unsupported by current FAC runtime (no DRTable)",
                    "tests temperature grid in eV used only for Maxwellian averaging of printed RR cross sections",
                ),
            ),
        }
        return configs

    def unsupported_capabilities(self) -> list[dict[str, Any]]:
        return [
            {
                "gap_id": "GAP-P0-RECOMB-AR2-AR1",
                "capability": "dielectronic recombination (DR) and full cascade",
                "supported": False,
                "reason": "FAC/pfac runtime exposes RRTable (RR/photoionization) but no DRTable; multi-step DR/cascade requires additional code/config and independent validation",
                "no_fake_output": True,
            },
            {
                "gap_id": "GAP-P1-NO-A-MAPPING-CONFLICTS",
                "capability": "automatic radiative A evidence resolution for missing lines",
                "supported": False,
                "reason": "missing A and source mapping conflicts require manual adjudication; not fabricated by gap analyzer",
                "no_fake_output": True,
            },
        ]
