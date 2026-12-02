"""Explicit research stage gates that cannot silently promote scientific claims."""

from arspectwin.gates.m2_g2 import (
    G2EvaluationPlan,
    G2TrendMetric,
    GateInputRequirement,
    M2G2ReadinessConfig,
    M2G2ReadinessReport,
    SemanticValidator,
    audit_m2_g2_readiness,
    load_m2_g2_readiness_config,
    write_m2_g2_readiness_report,
)

__all__ = [
    "G2EvaluationPlan",
    "G2TrendMetric",
    "GateInputRequirement",
    "M2G2ReadinessConfig",
    "M2G2ReadinessReport",
    "SemanticValidator",
    "audit_m2_g2_readiness",
    "load_m2_g2_readiness_config",
    "write_m2_g2_readiness_report",
]
