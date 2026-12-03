"""Source-bound inputs and exact-temperature artifacts; no CR population work."""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_electron_reference_20261021_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
STEP = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml"
MIX = ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml"


def api():
    assert importlib.util.find_spec("workflows.build_m2_temperature_rates") is not None, (
        "source-bound Te2/4 rate workflow is not implemented"
    )
    from workflows import build_m2_temperature_rates

    return build_m2_temperature_rates


@pytest.fixture(scope="module")
def ground_baseline(tmp_path_factory):
    from workflows import build_m2_electron_reference

    output = tmp_path_factory.mktemp("d1-ground-reference") / "reference"
    result = build_m2_electron_reference.build(
        ROOT / "data/raw/lxcat_puech_ar_complete_20260911.txt",
        ATOMIC,
        ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
        output,
    )
    assert result["status"] == "completed", result.get("error")
    return output


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_frozen_source_inputs_have34_stepwise6_mixing_and_saved_ground_rates(ground_baseline):
    x = api().prepare_inputs(ground_baseline, ATOMIC, STEP, MIX)
    assert len(x["stepwise"]) == 34 and len(x["mixing"]) == 6
    assert len(x["coverage"]) == 46
    assert len(x["ground"]["rows"]) == 17 * 14
    assert x["conflicts"]
    assert x["parent"]["status"] == "completed"


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_source_manifest_hash_mismatch_rejected(tmp_path, ground_baseline):
    other = tmp_path / "changed-source.yaml"
    payload = yaml.safe_load(STEP.read_text(encoding="utf-8"))
    payload["files"][0]["sha256"] = "sha256:" + "0" * 64
    other.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="raw source hash mismatch"):
        api().prepare_inputs(ground_baseline, ATOMIC, other, MIX)


def test_missing_ground_reference_is_explicitly_blocked(tmp_path):
    missing = tmp_path / "missing-ground-reference"
    with pytest.raises(api().BlockedInputError) as captured:
        api().prepare_inputs(missing, ATOMIC, STEP, MIX)
    assert captured.value.reason_code == "ground_reference_missing"
    result = api().build(
        missing, ATOMIC, STEP, MIX, tmp_path / "blocked-output", temperatures_eV=(2.0,)
    )
    assert result["status"] == "blocked"
    assert result["reason_code"] == "ground_reference_missing"
    assert not (tmp_path / "blocked-output").exists()


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_one_temperature_artifact_and_loader_reuse_ground_without_any_cr(
    tmp_path, ground_baseline
):
    out = tmp_path / "rates"
    a = api()
    m = a.build(ground_baseline, ATOMIC, STEP, MIX, out, temperatures_eV=(2.0,))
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


@pytest.fixture
def synthetic_raw_inputs(tmp_path, monkeypatch):
    from workflows import build_m2_temperature_rates as workflow

    baseline = tmp_path / "ground"
    baseline.mkdir()
    ground_file = baseline / "reference-rates.json"
    ground_file.write_text("{}", encoding="utf-8")
    atomic = tmp_path / "atomic.yaml"
    step = tmp_path / "stepwise.yaml"
    mixing = tmp_path / "mixing.yaml"
    raw = tmp_path / "synthetic-cross-section.txt"
    for path in (atomic, step, mixing, raw):
        path.write_text("synthetic-only", encoding="utf-8")
    inputs = {
        "parent": {"source_bindings": [workflow.pin(ground_file)]},
        "atomic": type("Atomic", (), {"snapshot_id": "synthetic"})(),
        "ground": {"rights": {}, "original_review_status": "unreviewed", "rows": []},
        "ground_directory": baseline,
        "raw_paths": [raw],
        "conflicts": [],
        "coverage": [],
        "stepwise": (),
        "mixing": (),
        "rights": {},
        "process_sources": [{"raw_path": str(raw), "raw_sha256": workflow.pin(raw)["sha256"]}],
    }
    monkeypatch.setattr(workflow, "prepare_inputs", lambda *args: inputs)
    monkeypatch.setattr(workflow, "reuse_ground_rates", lambda *args: ())
    monkeypatch.setattr(workflow, "select_rate_records", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        workflow.table_io, "_csv", lambda path, rows: path.write_text("synthetic\n")
    )
    return workflow, baseline, atomic, step, mixing, raw


def test_raw_source_binding_detects_drift_in_inspect_and_load(
    tmp_path, synthetic_raw_inputs
):
    workflow, baseline, atomic, step, mixing, raw = synthetic_raw_inputs
    out = tmp_path / "rates"
    result = workflow.build(baseline, atomic, step, mixing, out, temperatures_eV=(2.0,))
    assert result["status"] == "completed", result.get("error")
    bindings = {item["path"]: item["sha256"] for item in result["source_bindings"]}
    assert bindings[str(raw.resolve())] == workflow.pin(raw)["sha256"]
    assert workflow.inspect(out)["status"] == "completed"

    raw.write_text("changed-after-run", encoding="utf-8")
    with pytest.raises(ValueError, match="rate source identity mismatch"):
        workflow.inspect(out)
    with pytest.raises(ValueError, match="rate source identity mismatch"):
        workflow.load_selection(
            out, atomic, electron_temperature_eV=2.0, onset_policy="zero_onset"
        )


def test_build_fails_when_raw_source_drifts_during_computation(
    tmp_path, synthetic_raw_inputs, monkeypatch
):
    workflow, baseline, atomic, step, mixing, raw = synthetic_raw_inputs

    def write_csv_and_change_raw(path, rows):
        path.write_text("synthetic\n")
        raw.write_text("changed-during-build", encoding="utf-8")

    monkeypatch.setattr(workflow.table_io, "_csv", write_csv_and_change_raw)
    result = workflow.build(
        baseline, atomic, step, mixing, tmp_path / "rates", temperatures_eV=(2.0,)
    )
    assert result["status"] == "failed"
    assert result["error"]["type"] == "SourceChanged"
    assert result["error"]["message"] == str(raw.resolve())
