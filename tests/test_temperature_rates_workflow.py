"""Source-bound inputs and exact-temperature artifacts; no CR population work."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_4s_mixing_20261022_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
STEP = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml"
MIX = ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml"


def api():
    assert importlib.util.find_spec("workflows.build_m2_temperature_rates") is not None, (
        "source-bound Te2/4 rate workflow is not implemented"
    )
    from workflows import build_m2_temperature_rates

    return build_m2_temperature_rates


@pytest.mark.local_reports
def test_frozen_source_inputs_have34_stepwise6_mixing_and_saved_ground_rates():
    x = api().prepare_inputs(BASE, ATOMIC, STEP, MIX)
    assert len(x["stepwise"]) == 34 and len(x["mixing"]) == 6
    assert len(x["coverage"]) == 46
    assert len(x["ground"]["rows"]) == 17 * 14
    assert x["conflicts"]
    assert x["parent"]["status"] == "completed"


@pytest.mark.local_reports
def test_source_not_bound_to_baseline_rejected(tmp_path):
    other = tmp_path / "changed-source.yaml"
    other.write_text(STEP.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bound"):
        api().prepare_inputs(BASE, ATOMIC, other, MIX)


@pytest.mark.local_reports
def test_one_temperature_artifact_and_loader_reuse_ground_without_any_cr(tmp_path):
    out = tmp_path / "rates"
    a = api()
    m = a.build(BASE, ATOMIC, STEP, MIX, out, temperatures_eV=(2.0,))
    assert m["status"] == "completed", m.get("error")
    assert m["new_rate_averages"] == 80 and m["reused_ground_coefficients"] == 14
    assert m["population_solves"] == m["source_forwards"] == m["instrument_forwards"] == 0
    saved = json.loads((out / "rates.json").read_text(encoding="utf-8"))
    assert len(saved["rate_records"]) == 94
    assert len(saved["ground_reused_rows"]) == 14
    assert len(saved["diagnostics"]) == 80
    for onset in ("zero_onset", "clipped_table"):
        selected = a.load_selection(out, ATOMIC, electron_temperature_eV=2.0, onset_policy=onset)
        assert [len(selected.ground), len(selected.stepwise), len(selected.mixing)] == [14, 34, 6]
        assert selected.ground[0].rate_coefficient_m3_s == 5.597566666474169e-18
    with pytest.raises(ValueError):
        a.load_selection(out, ATOMIC, electron_temperature_eV=4.0, onset_policy="zero_onset")
    with (out / "rate-coefficients.csv").open("a", encoding="utf-8") as stream:
        stream.write("tamper\n")
    with pytest.raises(ValueError, match="inventory"):
        a.inspect(out)


@pytest.mark.parametrize("temperatures", [(True,), (3.0,), (2.0, 2.0), (4.0, 2.0)])
def test_invalid_temperature_requests_rejected_before_output(tmp_path, temperatures):
    out = tmp_path / "invalid"
    with pytest.raises(ValueError):
        api().build(BASE, ATOMIC, STEP, MIX, out, temperatures_eV=temperatures)
    assert not out.exists()


def test_output_guards_reject_existing_and_frozen_child(tmp_path):
    out = tmp_path / "existing"
    out.mkdir()
    for destination in (out, BASE / "child"):
        with pytest.raises((ValueError, FileExistsError)):
            api().build(BASE, ATOMIC, STEP, MIX, destination, temperatures_eV=(2.0,))
