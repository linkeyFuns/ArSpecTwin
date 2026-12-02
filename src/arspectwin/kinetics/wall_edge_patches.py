"""Area-resolved edge assumptions sharing one volume-mean ion density."""

from arspectwin.kinetics.system import RateProcess
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_recycling import frozen_wall_processes


def edge_patch_processes(
    state_ids: tuple[str, ...],
    *,
    ion_state_id: str,
    volume_m3: float,
    edges: tuple[EdgeFluxInput, ...],
) -> tuple[RateProcess, ...]:
    """Build one wall ledger from patches sharing the exact same reference density."""
    if not edges:
        raise ValueError("at least one edge patch is required")
    density = edges[0].volume_mean_ion_density_m3
    if any(edge.volume_mean_ion_density_m3 != density for edge in edges[1:]):
        raise ValueError("all patches must share the same volume-mean reference density")
    return frozen_wall_processes(
        state_ids,
        ion_state_id=ion_state_id,
        reference_ion_density_m3=density,
        volume_m3=volume_m3,
        patches=tuple(edge.to_wall_patch() for edge in edges),
    )
