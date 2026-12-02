"""Exact reuse, explicit units and new-temperature detailed balance."""

import copy
import importlib.util
import json
import math
from pathlib import Path

import pytest
from scipy.constants import elementary_charge, m_e

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess
from arspectwin.kinetics.ngfsrdw_stepwise import map_ngfsrdw_processes
from arspectwin.kinetics.stepwise_4s4p import stepwise_pair_inventory

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
GROUND = ROOT / "reports/m2_electron_reference_20261021_v0.1.0/reference-rates.json"


pytestmark = pytest.mark.local_reports


def api():
    assert importlib.util.find_spec("arspectwin.kinetics.temperature_rate_bundle") is not None, (
        "temperature coefficient bundle is not implemented"
    )
    from arspectwin.kinetics import temperature_rate_bundle

    return temperature_rate_bundle


def fixture():
    return json.loads(GROUND.read_text(encoding="utf-8")), load_atomic_snapshot(ATOMIC).snapshot


def test_ground_fine_coefficients_are_reused_exactly_with_reverse_at_new_temperature():
    data, atomic = fixture()
    rows = api().reuse_ground_rates(data, atomic, 2.0)
    assert len(rows) == 14
    assert rows[0].excitation_m3_s == 5.597566666474169e-18
    assert rows[0].deexcitation_m3_s == pytest.approx(
        5.597566666474169e-18 / 5 * math.exp(11.54835442 / 2), rel=2e-14
    )
    assert all(r.onset_policy == "shared_ground" and r.origin == "saved_fine" for r in rows)
    assert len(api().reuse_ground_rates(data, atomic, 4.0)) == 14
    assert data == json.loads(GROUND.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("rate_unit", "cm3/s"),
        ("rate_axis", "reduced_field_Td"),
        ("reduced_field_Td", 10.0),
        ("atomic_snapshot_id", "other"),
        ("model", "BOLSIG"),
        ("EEDF_points", [2001]),
    ],
)
def test_ground_metadata_mismatch_rejected(field, value):
    data, atomic = fixture()
    data[field] = value
    with pytest.raises(ValueError):
        api().reuse_ground_rates(data, atomic, 2.0)


@pytest.mark.parametrize("change", ["missing", "duplicate", "negative", "bool"])
def test_incomplete_duplicate_and_invalid_ground_rows_rejected(change):
    data, atomic = fixture()
    rows = [r for r in data["rows"] if r["electron_temperature_eV"] == 2]
    data["rows"] = copy.deepcopy(rows)
    if change == "missing":
        data["rows"].pop()
    elif change == "duplicate":
        data["rows"].append(copy.deepcopy(data["rows"][0]))
    else:
        data["rows"][0]["rate_coefficient_m3_s"] = -1.0 if change == "negative" else True
    with pytest.raises(ValueError):
        api().reuse_ground_rates(data, atomic, 2.0)


@pytest.mark.parametrize("temperature", [True, 0.0, 9.0, float("nan")])
def test_no_implicit_temperature_interpolation(temperature):
    data, atomic = fixture()
    with pytest.raises(ValueError):
        api().reuse_ground_rates(data, atomic, temperature)


@pytest.mark.parametrize("onset", ["zero_onset", "clipped_table"])
def test_new_stepwise_average_matches_closed_form_finite_linear_cross_section(onset):
    _, atomic = fixture()
    # sigma=S(E-gap), integration only up to100eV, analytic polynomial primitive.
    gap = 12.90701530 - 11.54835442
    scale, high, temp = 1e-20, 100.0, 4.0
    p = LXCatCrossSectionProcess(
        "synthetic-linear",
        LXCatCollisionType.EXCITATION,
        "Ar(3p5 4s J=2 1s5) -> Ar(3p5 4p J=1 2p10)",
        gap,
        (0.0, gap, high),
        (0.0, 0.0, scale * (high - gap)),
        {"COLUMNS": "Energy (eV) | Cross section (m2)"},
    )
    mapped = map_ngfsrdw_processes((p,), atomic)[0]
    row, diagnostics = api().average_excited_rate(mapped, atomic, temp, onset_policy=onset)

    def primitive(e):
        return math.exp(-e / temp) * (
            temp * e * e + 2 * temp * temp * e + 2 * temp**3 - gap * (temp * e + temp * temp)
        )

    expected = (
        2
        / math.sqrt(math.pi)
        * math.sqrt(2 * elementary_charge / m_e)
        / temp**1.5
        * scale
        * (primitive(gap) - primitive(high))
    )
    assert row.excitation_m3_s == pytest.approx(expected, rel=2e-13)
    assert row.deexcitation_m3_s == pytest.approx(
        expected * 5 / 3 * math.exp(gap / temp), rel=2e-13
    )
    assert row.family == "stepwise" and row.origin == "direct_average"
    assert diagnostics.integration_max_eV == 100.0
    assert not diagnostics.tail_rate_error_bounded


def selection_fixture():
    data, atomic = fixture()
    a = api()
    rows = list(a.reuse_ground_rates(data, atomic, 2.0))
    levels = {level.level_id: level for level in atomic.levels}
    fours = [level for level in atomic.levels if ".4s" in (level.configuration or "")]
    pairs = {
        "stepwise": list(stepwise_pair_inventory(atomic))[:34],
        "mixing": [
            (lo.level_id, hi.level_id)
            for lo in fours
            for hi in fours
            if lo.energy_eV < hi.energy_eV
        ],
    }
    for family, inventory in pairs.items():
        for i, (lower, upper) in enumerate(inventory):
            lo, hi = levels[lower], levels[upper]
            gap = hi.energy_eV - lo.energy_eV
            rows.append(
                a.PairedRate(
                    family=family,
                    process_id=f"{family}-{i}",
                    lower_level_id=lower,
                    upper_level_id=upper,
                    electron_temperature_eV=2.0,
                    onset_policy="zero_onset",
                    atomic_gap_eV=gap,
                    nominal_threshold_eV=gap,
                    lower_degeneracy=lo.degeneracy,
                    upper_degeneracy=hi.degeneracy,
                    excitation_m3_s=1e-14,
                    deexcitation_m3_s=1e-14 * lo.degeneracy / hi.degeneracy * math.exp(gap / 2),
                    origin="direct_average",
                )
            )
    return rows, atomic


def test_selection_returns_existing_typed_assembly_inputs_without_density_scaling():
    rows, atomic = selection_fixture()
    selected = api().select_rate_records(rows, atomic, 2.0, onset_policy="zero_onset")
    assert len(selected.ground) == 14 and len(selected.stepwise) == 34 and len(selected.mixing) == 6
    assert selected.ground[0].rate_coefficient_m3_s == 5.597566666474169e-18
    assert selected.stepwise[0].rate_coefficient_m3_s == 1e-14
    assert selected.electron_temperature_eV == 2.0 and selected.onset_policy == "zero_onset"


@pytest.mark.parametrize("change", ["duplicate", "missing", "reverse", "weight", "origin"])
def test_selection_rejects_inconsistent_pairs_and_reverse_metadata(change):
    rows, atomic = selection_fixture()
    if change == "duplicate":
        rows.append(rows[-1])
    elif change == "missing":
        rows.pop()
    else:
        updates = {
            "reverse": {"deexcitation_m3_s": 1e-5},
            "weight": {"upper_degeneracy": 99},
            "origin": {"origin": "saved_fine"},
        }[change]
        rows[-1] = rows[-1].model_copy(update=updates)
    with pytest.raises(ValueError):
        api().select_rate_records(rows, atomic, 2.0, onset_policy="zero_onset")
    with pytest.raises(ValueError):
        api().select_rate_records(rows, atomic, 2.0, onset_policy="clipped_table")
