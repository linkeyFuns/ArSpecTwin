import numpy as np

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from workflows.analyze_m2_excited_balance import process_fluxes


def test_process_ledger_reconstructs_matrix_balance():
    ids = ("a", "b", "c")
    processes = (
        RateProcess("ab", "a", "b", 2),
        RateProcess("bc", "b", "c", 3),
        RateProcess("loss", "c", None, 4),
    )
    populations = np.array([5.0, 7.0, 11.0])
    fluxes = process_fluxes(ids, processes, populations)
    reconstructed = np.array(
        [sum(value for key, value in fluxes.items() if key[0] == state) for state in ids]
    )
    np.testing.assert_allclose(
        reconstructed, assemble_rate_matrix(ids, processes).matrix_s @ populations
    )
    assert fluxes[("a", "ab", "unspecified", "a", "b")] == -10
    assert fluxes[("b", "ab", "unspecified", "a", "b")] == 10
