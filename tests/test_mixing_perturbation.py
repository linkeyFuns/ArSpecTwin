"""Controlled pair scaling, with synthetic rates used only as software fixtures."""

from dataclasses import replace
from itertools import combinations

import numpy as np
import pytest

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


def fixture():
    states = ("s0", "s1", "s2", "s3")
    processes = [RateProcess("ground-return", "s0", "ground", 7.0, "radiation")]
    for i, (lo, hi) in enumerate(combinations(states, 2)):
        for direction, source, target, rate in (
            ("up", lo, hi, float(i + 2)),
            ("down", hi, lo, float(3 * (i + 2))),
        ):
            processes.append(
                RateProcess(
                    f"4s-mixing-{direction}:pair-{i}",
                    source,
                    target,
                    rate,
                    f"electron_4s_mixing_{direction}",
                    "Maxwellian_4s_fine_structure_pair",
                )
            )
    return states, tuple(processes)


def scale(processes, states, selected=("4s-mixing-up:pair-0",), factor=1.25):
    from arspectwin.kinetics.mixing_perturbation import scale_4s_mixing_pairs

    return scale_4s_mixing_pairs(
        processes, four_s_state_ids=states, selected_up_process_ids=selected, factor=factor
    )


@pytest.mark.parametrize("factor", [0.8, 1.0, 1.25])
def test_pair_rates_ratio_conservation_and_untouched_records(factor):
    states, original = fixture()
    changed = scale(original, states, factor=factor)
    assert len(changed) == len(original)
    for before, after in zip(original, changed, strict=True):
        selected = before.process_id.endswith(":pair-0")
        assert (
            after == replace(before, rate_s=before.rate_s * factor) if selected else after is before
        )
    assert changed[1].rate_s / changed[2].rate_s == pytest.approx(
        original[1].rate_s / original[2].rate_s
    )
    ids = ("ground", *states)
    delta = (
        assemble_rate_matrix(ids, changed).matrix_s - assemble_rate_matrix(ids, original).matrix_s
    )
    # Pair transfers change only the corresponding 2x2 block and preserve particles.
    np.testing.assert_allclose(delta.sum(axis=0), 0, rtol=0, atol=1e-14)
    assert not np.any(delta[0]) and not np.any(delta[:, 0])
    if factor == 1:
        assert changed is original
    assert original[1].rate_s == 2.0 and original[2].rate_s == 6.0


def test_all_pairs_and_donor_incident_subset():
    states, original = fixture()
    ups = tuple(p.process_id for p in original if p.process_group == "electron_4s_mixing_up")
    changed = scale(original, states, ups, 0.8)
    assert changed[0] is original[0]
    assert all(a.rate_s == b.rate_s * 0.8 for a, b in zip(changed[1:], original[1:], strict=True))
    donor = tuple(
        p.process_id for p in original if p.process_id in ups and "s0" in (p.from_state, p.to_state)
    )
    assert len(donor) == 3
    changed = scale(original, states, donor, 1.25)
    assert sum(a is not b for a, b in zip(changed, original, strict=True)) == 6


@pytest.mark.parametrize("factor", [True, 0, -1, float("nan"), float("inf"), 1e308, 1e-324])
def test_invalid_factors_and_overflow_are_rejected(factor):
    states, original = fixture()
    with pytest.raises(ValueError):
        scale(original, states, factor=factor)


@pytest.mark.parametrize(
    "selected", [(), ("unknown",), ("4s-mixing-down:pair-0",), ("4s-mixing-up:pair-0",) * 2]
)
def test_explicit_unique_upward_selection_required(selected):
    states, original = fixture()
    with pytest.raises(ValueError):
        scale(original, states, selected)


@pytest.mark.parametrize(
    "defect", ["missing", "duplicate", "reverse", "group", "type", "zero", "states"]
)
def test_broken_pair_inventory_is_rejected_even_for_identity_factor(defect):
    states, original = fixture()
    if defect == "missing":
        original = original[:-1]
    elif defect == "duplicate":
        original = (*original, original[1])
    elif defect == "states":
        states = ("s0", "s1", "s2", "unknown")
    else:
        changes = {
            "reverse": dict(from_state="s2"),
            "group": dict(process_group="wrong"),
            "type": dict(process_type="wrong"),
            "zero": dict(rate_s=0),
        }
        original = (original[0], replace(original[1], **changes[defect]), *original[2:])
    with pytest.raises(ValueError):
        scale(original, states, factor=1.0)
