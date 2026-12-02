"""Connect explicit edge assumptions to the existing frozen wall processes."""

from arspectwin.kinetics.system import RateProcess
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_recycling import frozen_wall_processes


def edge_wall_processes(
    state_ids: tuple[str, ...],
    *,
    ion_state_id: str,
    volume_m3: float,
    edge: EdgeFluxInput,
) -> tuple[RateProcess, ...]:
    """Use one reference density for the edge flux and its linearized rate.

    This remains a frozen edge-to-volume ratio and velocity approximation; it
    is not a self-consistent transport or sheath calculation. Zero reference
    density cannot define the existing flux/density linearization.
    """
    patch = edge.to_wall_patch()
    return frozen_wall_processes(
        state_ids,
        ion_state_id=ion_state_id,
        reference_ion_density_m3=edge.volume_mean_ion_density_m3,
        volume_m3=volume_m3,
        patches=(patch,),
    )
