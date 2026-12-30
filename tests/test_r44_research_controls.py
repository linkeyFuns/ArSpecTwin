"""Asset-free regressions for research-rate admission and ADF15 table conversion."""

import pytest
from test_r42_physical_broadening_and_state_contract import _synthetic_model

from scripts.r42_external_verification import _interp_grid
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r44_ar2_extension import excluded_collision_rates, extend_internal


def test_partial_zero_collision_is_reported_without_changing_control() -> None:
    ds = _synthetic_model().dataset
    added = {"ArI:4p"}
    mapped = {"ArI:4s": "ArI:4s"}
    changed = ds.processes[2].model_copy(update={"values": (0.0, 1e-18, 1e-18)})
    internal = ds.model_copy(update={"processes": (*ds.processes[:2], changed, *ds.processes[3:])})
    assert excluded_collision_rates(internal, mapped, added) == [{
        "process_id": "exc:4s->4p", "reason": "partial_zero", "zero_nodes_eV": [1.0],
        "source_id": "syn-src", "from": "ArI:4s", "to": "ArI:4p",
    }]
    base = ds.model_copy(update={
        "snapshot": ds.snapshot.model_copy(update={
            "levels": tuple(lv for lv in ds.snapshot.levels if lv.level_id not in added),
            "transitions": ds.snapshot.transitions[1:],
        }),
        "processes": tuple(
            p for p in ds.processes if {p.from_level_id, p.to_level_id}.isdisjoint(added)
        ),
    })
    built, omitted = extend_internal(base, ds, mapped, added, "control")
    assert omitted == 0
    assert len(built.processes) == len(base.processes) + 2
    with pytest.raises(ValueError, match="lacks positive internal kinetic links"):
        extend_internal(base, internal, mapped, added, "control")


def test_adf15_density_major_layout_and_si_units() -> None:
    def block(wavelength: str, selector: int, densities: str = "1e10 1e12") -> str:
        return (
            f"{wavelength} A 2 3 /FILMEM = om08#ar0/TYPE = EXCIT /INDM = T/ISEL = {selector}\n"
            f"{densities}\n1 2 4\n1e-10 2e-10 4e-10 1e-9 2e-9 4e-9\n"
        )

    first = block("7505.9", 1)
    second = block("8117.5", 11)
    arrays = parse_excitation_tables(first + second)
    assert _interp_grid(*arrays[1], 2, 1e18) == pytest.approx(2e-15)
    assert _interp_grid(*arrays[11], 2, 1e17) == pytest.approx(2e-16 * 10**0.5)
    with pytest.raises(ValueError, match="axes must increase"):
        parse_excitation_tables(first + block("8117.5", 11, "1e12 1e10"))
