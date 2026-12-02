import numpy as np
import pytest
from scipy.integrate import quad

from workflows.report_m2_gap_intervals import interval_probability


def test_interval_probability_matches_integrated_maxwell_density():
    lo, hi, temperature = 1.559, 1.56, 2.5
    expected, _ = quad(
        lambda energy: (
            2 / np.sqrt(np.pi) * np.sqrt(energy) / temperature**1.5 * np.exp(-energy / temperature)
        ),
        lo,
        hi,
    )
    assert interval_probability(lo, hi, temperature) == pytest.approx(expected, rel=1e-10)
    with pytest.raises(ValueError):
        interval_probability(hi, lo, temperature)
