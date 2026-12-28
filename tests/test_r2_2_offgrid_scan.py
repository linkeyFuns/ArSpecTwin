"""Regression for fixed-density conditions where neutrality is inapplicable."""

import pytest

from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance

FIXED_CHECKS = {
    "full_matrix_residual_ok": True,
    "nonnegative_ok": True,
    "particle_number_conservation_ok": True,
    "charge_neutrality_ok": None,
}


def test_solver_acceptance_allows_inapplicable_neutrality() -> None:
    require_solution_acceptance(FIXED_CHECKS, mode="fixed_ne")
    require_solution_acceptance({**FIXED_CHECKS, "charge_neutrality_ok": True}, mode="quasineutral")


@pytest.mark.parametrize("check", FIXED_CHECKS)
def test_solver_acceptance_rejects_missing_or_failed_checks(check: str) -> None:
    without_check = {name: value for name, value in FIXED_CHECKS.items() if name != check}
    with pytest.raises(ValueError, match=f"{check} .missing."):
        require_solution_acceptance(without_check, mode="fixed_ne")
    with pytest.raises(ValueError, match=check):
        require_solution_acceptance({**FIXED_CHECKS, check: False}, mode="fixed_ne")


def test_quasineutral_requires_affirmative_charge_check() -> None:
    with pytest.raises(ValueError, match="charge_neutrality_ok"):
        require_solution_acceptance(FIXED_CHECKS, mode="quasineutral")
