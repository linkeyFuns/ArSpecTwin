from dataclasses import replace

import pytest

from arspectwin.kinetics.system import RateProcess
from workflows.build_m2_single_pair_intervention import PAIR, select_pair


def test_selects_exact_directed_pair_among_other_transfers():
    up = RateProcess("up", *PAIR, 2, "electron_4s_mixing_up")
    other = RateProcess("other", PAIR[1], PAIR[0], 3, "electron_4s_mixing_down")
    assert select_pair((other, up)) == "up"


@pytest.mark.parametrize("defect", ["missing", "reverse", "duplicate", "group"])
def test_ambiguous_or_unregistered_pair_rejected(defect):
    up = RateProcess("up", *PAIR, 2, "electron_4s_mixing_up")
    cases = {
        "missing": (),
        "reverse": (replace(up, from_state=PAIR[1], to_state=PAIR[0]),),
        "duplicate": (up, replace(up, process_id="duplicate")),
        "group": (replace(up, process_group="radiation"),),
    }
    with pytest.raises(ValueError, match="exact single"):
        select_pair(cases[defect])
