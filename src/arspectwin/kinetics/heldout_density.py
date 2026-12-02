"""Reassemble fixed-Te reference rates at a new electron density; never interpolate populations."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.system import assemble_rate_matrix

ELECTRON_TYPES = frozenset(
    {
        "Maxwellian_reference_excitation",
        "Maxwellian_detailed_balance",
        "Maxwellian_stepwise_pair",
        "Maxwellian_4s_fine_structure_pair",
    }
)
RADIATIVE_TYPES = {
    "radiative_4p_to_4s": "spontaneous_emission",
    "4s_resonance_ground_radiation": "explicit_escape_factor_times_atomic_A",
}


def rescale_electron_density(
    base: MaxwellianReferenceNetwork,
    reference_density_m3: float,
    electron_density_m3: float,
) -> MaxwellianReferenceNetwork:
    """Keep fixed-Te coefficients and radiation; change only declared ne*k rates.

    Source-bound caller supplies a fixed-temperature network. Unknown process
    classes, open systems and inconsistent saved matrices are rejected. This does
    not re-average an EEDF, change Te, vary gas density, or provide physical closure.
    """
    if (
        not np.isfinite([reference_density_m3, electron_density_m3]).all()
        or reference_density_m3 <= 0
        or electron_density_m3 <= 0
        or base.disabled_processes
        or np.any(base.system.source_m3_s != 0)
        or not np.array_equal(
            base.system.matrix_s,
            assemble_rate_matrix(base.system.state_ids, base.active_processes).matrix_s,
        )
    ):
        raise ValueError("positive densities and a consistent closed active network required")
    active = []
    for process in base.active_processes:
        if process.process_group.startswith("electron_") and process.process_type in ELECTRON_TYPES:
            rate = process.rate_s * (electron_density_m3 / reference_density_m3)
        elif RADIATIVE_TYPES.get(process.process_group) == process.process_type:
            rate = process.rate_s
        else:
            raise ValueError("unknown density scaling for process " + process.process_id)
        active.append(replace(process, rate_s=rate))
    return MaxwellianReferenceNetwork(
        assemble_rate_matrix(base.system.state_ids, tuple(active)),
        tuple(active),
        (),
        base.collision_pairs,
    )
