"""New node composition preserves frozen assembly; no formal physical calculations."""

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.kinetics.temperature_node import assemble_temperature_node
from arspectwin.kinetics.temperature_population_grid import assemble_temperature_network
from arspectwin.kinetics.temperature_rate_bundle import select_rate_records
from tests.test_temperature_population_grid import physical_inputs as physical_inputs

pytestmark = pytest.mark.local_reports


@pytest.mark.parametrize(
    "te,policy",
    [(2.0, "zero_onset"), (2.0, "clipped_table"), (4.0, "zero_onset"), (4.0, "clipped_table")],
)
def test_old_exact_nodes_keep_identical_matrix_and_processes(physical_inputs, te, policy):
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(rows, atomic, te, onset_policy=policy)
    betas = {t.upper_level_id: 0.1 for t in resonance.transitions}
    kwargs = dict(electron_density_m3=1e16, escape_factors=betas)
    old = assemble_temperature_network(atomic, resonance, selected, **kwargs)
    new = assemble_temperature_node(atomic, resonance, selected, **kwargs)
    np.testing.assert_array_equal(new.system.matrix_s, old.system.matrix_s)
    assert new.active_processes == old.active_processes and len(new.active_processes) == 139


@pytest.mark.parametrize("change", ["ne_zero", "ne_nan", "te_nan", "missing", "policy"])
def test_invalid_conditions_and_inventory_rejected(physical_inputs, change):
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(rows, atomic, 2.0, onset_policy="zero_onset")
    ne = 1e16
    if change == "ne_zero":
        ne = 0
    elif change == "ne_nan":
        ne = float("nan")
    elif change == "te_nan":
        selected = replace(selected, electron_temperature_eV=float("nan"))
    elif change == "missing":
        selected = replace(selected, stepwise=selected.stepwise[:-1])
    else:
        selected = replace(selected, onset_policy="invalid")
    with pytest.raises(ValueError):
        assemble_temperature_node(
            atomic,
            resonance,
            selected,
            electron_density_m3=ne,
            escape_factors={t.upper_level_id: 0.1 for t in resonance.transitions},
        )
