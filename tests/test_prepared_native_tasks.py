"""Budget bookkeeping tests with structural stubs, not physical data."""

import pytest

from workflows import run_prepared_native_tasks as runner


def test_observed_execution_counts_are_not_preparation_counts():
    rows = [
        dict(
            state=dict(
                new_cpu_propagation_count=10,
                optimizer_attempt_count=6,
                new_noise_draw_count=0,
                cpu_count_complete=True,
            ),
            optimizer_count_complete=True,
        )
    ] * 3
    assert runner.totals(rows) == dict(
        cpu_propagations=30, optimizer_attempts=18, noise_draws=0, counts_complete=True
    )


@pytest.mark.parametrize("field", ["cpu_propagations", "optimizer_attempts", "noise_draws"])
def test_budget_overrun_is_explicit(field):
    value = dict(cpu_propagations=30, optimizer_attempts=18, noise_draws=0, counts_complete=True)
    value[field] += 1
    assert not runner.within_budget(
        value, dict(cpu_propagations=30, optimizer_attempts=18, noise_draws=0)
    )


def test_unknown_partial_work_cannot_authorize_more_calculation():
    result = runner.totals(
        [
            dict(
                state=dict(
                    new_cpu_propagation_count=0,
                    optimizer_attempt_count=0,
                    new_noise_draw_count=0,
                    cpu_count_complete=False,
                ),
                optimizer_count_complete=False,
            )
        ]
    )
    assert not result["counts_complete"]
    assert not runner.within_budget(
        result, dict(cpu_propagations=30, optimizer_attempts=18, noise_draws=0)
    )
