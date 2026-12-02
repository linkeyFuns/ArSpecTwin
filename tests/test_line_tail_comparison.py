"""Subnormal-only exception does not become a general negative-count tolerance."""

import numpy as np
import pytest

from arspectwin.instrument.line_tail_comparison import compare_line_signals


def test_subnormal_retained_without_clipping() -> None:
    cpu = np.array([0.0, 10.0, 100.0])
    analytic = np.array([-1.3e-311, 10.0, 100.0])
    before = analytic.copy()
    assert compare_line_signals(cpu, analytic) == (0.0, 0.0)
    np.testing.assert_array_equal(before, analytic)
    assert analytic[0] < 0


@pytest.mark.parametrize("negative", [-1e-290, -1e-12, -1.0])
def test_reject_material_or_normal_negative(negative: float) -> None:
    with pytest.raises(ValueError):
        compare_line_signals([0, 10, 100], [negative, 10, 100])


def test_retain_original_peak_error() -> None:
    l2, maximum = compare_line_signals([0, 10, 100], [-1e-311, 11, 99])
    assert l2 == pytest.approx(np.sqrt(2 / 10100))
    assert maximum == pytest.approx(0.1)


@pytest.mark.parametrize("cpu,analytic", [([0, 0], [0, 0]), ([-1e-311, 10], [0, 10]),
                                        ([0, 10], [0, np.nan]), ([10], [10, 10])])
def test_reject_bad_reference(cpu, analytic) -> None:
    with pytest.raises(ValueError):
        compare_line_signals(cpu, analytic)
