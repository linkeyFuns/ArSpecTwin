"""Explicit sheath-edge to volume-average wall-flux conversion."""

import math
from dataclasses import dataclass

from arspectwin.kinetics.wall_recycling import WallPatchFlux


@dataclass(frozen=True)
class EdgeFluxInput:
    """Edge-to-volume density ratio and outward normal speed are external assumptions."""

    patch_id: str
    area_m2: float
    volume_mean_ion_density_m3: float
    edge_to_volume_ratio: float
    outward_edge_speed_m_s: float
    recycling_fraction: float
    neutral_branches: tuple[tuple[str, float], ...]
    source_reference: str

    def to_wall_patch(self) -> WallPatchFlux:
        values = (
            self.volume_mean_ion_density_m3,
            self.edge_to_volume_ratio,
            self.outward_edge_speed_m_s,
        )
        if any(isinstance(v, bool) or not math.isfinite(v) or v < 0 for v in values):
            raise ValueError("finite nonnegative volume density, edge ratio and speed required")
        flux = math.prod(values)
        if not math.isfinite(flux):
            raise ValueError("finite edge flux required")
        return WallPatchFlux(
            self.patch_id,
            self.area_m2,
            flux,
            self.recycling_fraction,
            self.neutral_branches,
            self.source_reference,
        )
