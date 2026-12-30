"""Asset-free regressions for research-rate admission and ADF15 table conversion."""

from pathlib import Path

import pytest
from test_r42_physical_broadening_and_state_contract import _synthetic_model

from arspectwin.schemas import AtomicLevel
from arspectwin.simulate.cr_model_registry import (
    get_asset_entry,
    get_model_entry,
    load_data_manifest,
    load_registry,
)
from arspectwin.simulate.cr_research import (
    DEFAULT_CR_MODEL_ID,
    MCELROY45_MODEL_ID,
    MCELROY45_TOP25_CONTROL_ID,
    default_research_model_id,
)
from scripts.r42_external_verification import _interp_grid
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r44_ar2_extension import excluded_collision_rates, extend_internal
from scripts.r45_recombination_budget import neutral_shell
from scripts.r45_truncation_replay import load_frozen_cut


@pytest.mark.parametrize(("configuration", "expected"), [
    ("3p5 n=5_6 l=p superlevel", "Rydberg_superlevel_n5_6"),
    ("3p5 n=5_6 l=s superlevel", "Rydberg_superlevel_n5_6"),
    ("3p5 n=7_10 l=d superlevel", "Rydberg_superlevel_n7_10"),
    ("3p5 n=7_10 l=p superlevel", "Rydberg_superlevel_n7_10"),
    ("3p5 n=7_10 l=s superlevel", "Rydberg_superlevel_n7_10"),
    ("3s2.3p5.(2P*<3/2>).4p", "low_excited_n_lt_6"),
    ("3p5.7s1", "Rydberg_n7"),
])
def test_neutral_shell_keeps_superlevels_out_of_lower_shells(
    configuration: str, expected: str,
) -> None:
    level = AtomicLevel(
        level_id="ArI:TEST", species="ArI", display_name="test", energy_eV=15.0,
        degeneracy=3, source_id="FAC98", configuration=configuration,
    )
    assert neutral_shell(level) == expected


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


def test_top25_is_local_sensitivity_control_without_inherited_evidence() -> None:
    registry = load_registry()
    top25 = get_model_entry(registry, MCELROY45_TOP25_CONTROL_ID)
    parent = get_model_entry(registry, MCELROY45_MODEL_ID)
    asset = get_asset_entry(load_data_manifest(), top25["asset_id"])
    assert default_research_model_id() == DEFAULT_CR_MODEL_ID
    assert top25["role"] == "sensitivity_variant"
    assert top25["state_roles"] == parent["state_roles"]
    assert top25["evidence_summary"] is None
    assert top25["research_only"] is True and top25["production_admission"] is False
    assert asset["local_only"] is True
    assert asset["dataset"]["sha256"] == top25["dataset_sha256"] != parent["dataset_sha256"]


def test_wrong_frozen_cut_is_rejected_before_parsing(tmp_path: Path) -> None:
    cutoff = tmp_path / "McElroy45_C10_dataset.json"
    cutoff.write_bytes(b"wrong cut")
    with pytest.raises(ValueError, match="frozen truncation asset digest mismatch"):
        load_frozen_cut(cutoff, "0" * 64)
