"""Regression for fixed-density conditions where neutrality is inapplicable."""

import pytest

from scripts.r2_2_offgrid_scan import require_solver_acceptance


def test_solver_acceptance_allows_inapplicable_neutrality() -> None:
    require_solver_acceptance({"residual_ok": True, "charge_neutrality_ok": None})
    require_solver_acceptance({"residual_ok": True, "charge_neutrality_ok": True})


@pytest.mark.parametrize("acceptance", [{}, {"residual_ok": False, "charge_neutrality_ok": None}])
def test_solver_acceptance_rejects_missing_or_failed_checks(acceptance: dict) -> None:
    with pytest.raises(ValueError, match="numerical solver acceptance failed"):
        require_solver_acceptance(acceptance)
