"""Lab 13 (Ch 13): G2 pre-registered evaluation plan and human/machine separation gate."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import ValidationError

from arspectwin.gates.m2_g2 import (
    AcceptanceDirection,
    G2EvaluationPlan,
    G2TrendMetric,
    TrendStatistic,
)


def main() -> int:
    valid_metric = G2TrendMetric(
        metric_id="m2_line_ratio_rank",
        observed_quantity="811_to_750_ratio",
        unit="dimensionless",
        statistic=TrendStatistic.SPEARMAN_CORRELATION,
        acceptance_direction=AcceptanceDirection.MINIMUM,
        acceptance_threshold=0.85,
        scientific_rationale="Monotonic trend check across discharge current sweep.",
    )

    # 1. Direction mismatch must be rejected (Spearman requires MINIMUM, not MAXIMUM)
    direction_rejected = False
    try:
        G2TrendMetric(
            metric_id="bad_dir",
            observed_quantity="811_to_750_ratio",
            unit="dimensionless",
            statistic=TrendStatistic.SPEARMAN_CORRELATION,
            acceptance_direction=AcceptanceDirection.MAXIMUM,
            acceptance_threshold=0.85,
            scientific_rationale="Invalid direction test.",
        )
    except ValidationError:
        direction_rejected = True

    # 2. Approved plan without reviewer/timestamp must be rejected
    unsigned_approved_rejected = False
    try:
        G2EvaluationPlan(
            schema_version="1.0.0",
            plan_id="g2-demo-unsigned",
            review_status="approved",
            reviewer=None,
            reviewed_at=None,
            frozen_before_evaluation=True,
            metrics=(valid_metric,),
            required_ablation_ids=("ablation_beta",),
            failure_action="block_release_and_investigate",
        )
    except ValidationError:
        unsigned_approved_rejected = True

    # 3. Properly signed & frozen pre-registered plan passes schema validation
    signed_plan = G2EvaluationPlan(
        schema_version="1.0.0",
        plan_id="g2-demo-signed",
        review_status="approved",
        reviewer="human_plasma_physicist",
        reviewed_at=datetime(2026, 12, 7, 12, 0, tzinfo=UTC),
        frozen_before_evaluation=True,
        metrics=(valid_metric,),
        required_ablation_ids=("ablation_beta",),
        failure_action="block_release_and_investigate",
    )

    print("[Lab 13] G2 Pre-Registration & Human-Signed Review Gate")
    print(f"  Statistic/direction mismatch rejected: {direction_rejected}")
    print(f"  Unsigned 'approved' plan rejected:     {unsigned_approved_rejected}")
    print(
        f"  Signed frozen plan accepted:           "
        f"plan_id={signed_plan.plan_id}, reviewer={signed_plan.reviewer}"
    )

    assert direction_rejected is True
    assert unsigned_approved_rejected is True
    assert signed_plan.frozen_before_evaluation is True
    print("Lab 13 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
