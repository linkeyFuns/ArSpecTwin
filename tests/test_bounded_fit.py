from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer.bounded_fit import (
    BoundedFitSpec,
    BoundedParameter,
    fit_bounded_experimental,
    fit_bounded_wls,
    fit_bounded_wls_multistart,
)
from arspectwin.infer.calibration_covariance_snapshot import (
    StaticFullCalibrationCovarianceProvider,
)
from arspectwin.infer.multistart import OptimizationAttemptStatus


def _spec(*, max_evaluations: int = 100, first: float = 0.0, extra: bool = False) -> BoundedFitSpec:
    return BoundedFitSpec(
        parameters=(
            BoundedParameter(name="a", lower=-5.0, upper=5.0, initial=first),
            BoundedParameter(name="b", lower=-5.0, upper=5.0, initial=0.0),
        ),
        additional_initial_points=((1.0, 0.0),) if extra else (),
        max_evaluations=max_evaluations,
    )


class _DynamicProvider:
    approved_for_scientific_use = True


class _UnapprovedProvider:
    approved_for_scientific_use = False


class _Adapter:
    def __init__(
        self,
        *,
        debug: bool = True,
        count_variance: bool = True,
        provider: object | None = None,
        data_approved: bool = True,
    ) -> None:
        self.software_debug_only = debug
        self.calls = 0
        likelihood = SimpleNamespace(
            count_variance_counts2=np.array([1.0, 1.0]) if count_variance else None,
            count_variance_provider_id="synthetic-count-variance" if count_variance else None,
            calibration_covariance_provider=provider,
            data_and_instrument_approved_for_scientific_use=data_approved,
        )
        self.recorder = SimpleNamespace(context=SimpleNamespace(likelihood=likelihood))

    def objective(self, parameters: np.ndarray) -> float:
        self.calls += 1
        return float(np.sum((parameters - np.array([1.5, -0.5])) ** 2))


def test_bounded_wls_recovers_linear_parameters() -> None:
    def model(parameters: np.ndarray) -> np.ndarray:
        a, b = parameters
        return np.array([2.0 * a - b + 1.0, 1.5 * a + 0.5 * b])

    true_parameters = np.array([1.5, -0.5])
    observation = model(true_parameters)
    result = fit_bounded_wls(
        observation,
        np.array([0.05, 0.05]),
        model,
        _spec(),
    )
    assert result.status == "fitted"
    np.testing.assert_allclose(result.parameters, true_parameters, rtol=1e-8, atol=1e-8)
    assert result.evaluations <= 100
    assert len(result.attempts) == 1


def test_bounded_wls_budget_exhaustion_is_blocked() -> None:
    def model(parameters: np.ndarray) -> np.ndarray:
        a, b = parameters
        return np.array([a + b, a - b])

    result = fit_bounded_wls(
        np.array([2.0, 3.0]),
        np.array([0.1, 0.1]),
        model,
        _spec(max_evaluations=1),
    )
    assert result.status == "blocked"
    assert result.reason_code == "fit_budget_exhausted"
    assert result.parameters is None


def test_multistart_retains_failed_attempts() -> None:
    def model(parameters: np.ndarray) -> np.ndarray:
        if parameters[0] < -4.0:
            raise ValueError("synthetic failed start")
        return np.array(
            [
                2.0 * parameters[0] - parameters[1] + 1.0,
                2.0 * parameters[0] - parameters[1] + 0.2,
            ]
        )

    result = fit_bounded_wls_multistart(
        np.array([4.5, 3.7]),
        np.array([0.05, 0.05]),
        model,
        _spec(first=-4.5, extra=True),
    )
    assert result.status == "fitted"
    assert len(result.attempts) == 2
    assert result.attempts[0].status == "exception"
    assert result.attempts[0].error_type == "ValueError"
    assert result.attempts[1].status == "success"
    assert result.raw_result is not None
    assert result.raw_result.attempts[0].status is OptimizationAttemptStatus.EXCEPTION


def test_experimental_debug_fit_runs_with_dynamic_provider() -> None:
    adapter = _Adapter(provider=_DynamicProvider())
    result = fit_bounded_experimental(adapter, _spec())
    assert result.status == "fitted"
    np.testing.assert_allclose(result.parameters, [1.5, -0.5], rtol=1e-5, atol=1e-5)
    assert adapter.calls > 0


@pytest.mark.parametrize(
    "adapter,reason",
    [
        (
            _Adapter(debug=False, provider=_DynamicProvider()),
            "scientific_authorization_unavailable",
        ),
        (
            _Adapter(count_variance=False, provider=_DynamicProvider()),
            "count_variance_provider_missing",
        ),
        (_Adapter(provider=None), "calibration_covariance_provider_missing"),
        (_Adapter(provider=_UnapprovedProvider()), "calibration_covariance_not_approved"),
        (
            _Adapter(provider=object.__new__(StaticFullCalibrationCovarianceProvider)),
            "static_covariance_for_continuous_fit",
        ),
        (
            _Adapter(provider=_DynamicProvider(), data_approved=False),
            "data_or_instrument_not_approved",
        ),
    ],
)
def test_experimental_gates_block_without_solution(adapter: _Adapter, reason: str) -> None:
    result = fit_bounded_experimental(adapter, _spec())
    assert result.status == "blocked"
    assert result.reason_code == reason
    assert result.parameters is None
    assert result.objective is None
    assert adapter.calls == 0


def test_experimental_budget_exhaustion_is_blocked() -> None:
    adapter = _Adapter(provider=_DynamicProvider())
    result = fit_bounded_experimental(adapter, _spec(max_evaluations=1))
    assert result.status == "blocked"
    assert result.reason_code == "fit_budget_exhausted"
    assert result.parameters is None


def test_invalid_bounded_spec_is_rejected() -> None:
    with pytest.raises(ValueError, match="lower bound"):
        BoundedParameter(name="a", lower=1.0, upper=1.0, initial=1.0)
    with pytest.raises(ValueError, match="initial value"):
        BoundedParameter(name="a", lower=0.0, upper=1.0, initial=2.0)
    with pytest.raises(ValueError, match="parameter count"):
        BoundedFitSpec(
            parameters=(BoundedParameter(name="a", lower=0.0, upper=1.0, initial=0.5),),
            additional_initial_points=((0.5, 0.5),),
            max_evaluations=10,
        )
