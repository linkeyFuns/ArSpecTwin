"""Explicit coordinates for already sourced noninteger-temperature nodes."""

from typing import Literal

from pydantic import Field, model_validator

from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.temperature_node import assemble_temperature_node
from arspectwin.kinetics.temperature_rate_bundle import PairedRate, select_rate_records
from arspectwin.schemas import AtomicSnapshot, StrictModel


class NonintegerNodeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    temperature_eV: float = Field(strict=True, allow_inf_nan=False)
    electron_density_m3: float = Field(ge=1e15, le=1e17, strict=True, allow_inf_nan=False)
    beta_1s4: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    beta_1s2: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    onset_policy: Literal["zero_onset", "clipped_table"]

    @model_validator(mode="after")
    def exact_saved_temperature(self) -> "NonintegerNodeConfig":
        if self.temperature_eV not in (2.25, 2.5, 2.75):
            raise ValueError("exact saved 2.25/2.5/2.75 eV node required")
        return self


def assemble_configured_node(
    config: NonintegerNodeConfig,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    records: list[PairedRate],
    resonance_state_ids: dict[str, str],
) -> MaxwellianReferenceNetwork:
    selection = select_rate_records(
        records, atomic, config.temperature_eV, onset_policy=config.onset_policy
    )
    return assemble_temperature_node(
        atomic,
        resonance,
        selection,
        electron_density_m3=config.electron_density_m3,
        escape_factors={
            resonance_state_ids["1s4"]: config.beta_1s4,
            resonance_state_ids["1s2"]: config.beta_1s2,
        },
    )
