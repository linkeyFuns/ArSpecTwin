"""Real-data L1 closure checks; restricted LXCat bytes stay local and uncommitted."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from arspectwin.atomic import file_sha256, load_atomic_snapshot
from arspectwin.atomic.lxcat import parse_lxcat_cross_sections
from arspectwin.kinetics.mixing_4s import map_4s_mixing, read_mixing_export
from arspectwin.kinetics.ngfsrdw_stepwise import map_ngfsrdw_processes
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.temperature_node import assemble_temperature_node_with_coverage
from arspectwin.kinetics.temperature_rate_bundle import (
    average_excited_rate,
    reuse_ground_rates,
    select_rate_records,
)

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
GROUND = ROOT / "reports/m2_electron_reference_20261021_v0.1.0/reference-rates.json"
NIST_RAW = ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt"
STEPWISE_MANIFEST = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml"
MIXING_MANIFEST = ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml"

pytestmark = [pytest.mark.local_reports, pytest.mark.local_raw_data]


def _load_manifest(path: Path) -> dict:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert payload["database"] == "NGFSRDW database"
    assert payload["review_status"] == "unreviewed"
    for key in (
        "human_review_granted",
        "redistribution_allowed",
        "commercial_use_allowed",
        "threshold_model_physically_validated",
    ):
        assert payload[key] is False
    for record in payload["files"]:
        raw = ROOT / record["path"]
        assert file_sha256(raw) == record["sha256"]
    return payload


def _mapped_processes(atomic, manifest_path: Path, *, mixing: bool):
    payload = _load_manifest(manifest_path)
    processes = []
    for record in payload["files"]:
        text = (ROOT / record["path"]).read_text(encoding="utf-8")
        if mixing:
            dataset = read_mixing_export(text, duplicate_policy="keep_first").dataset
        else:
            dataset = parse_lxcat_cross_sections(text)
        assert len(dataset.processes) == len(record["selected_process_ids"])
        processes.extend(dataset.processes)
    mapped = (
        map_4s_mixing(tuple(processes), atomic)
        if mixing
        else map_ngfsrdw_processes(tuple(processes), atomic)
    )
    supported = tuple(item for item in mapped if item.threshold_interval_supported)
    assert len(supported) == (6 if mixing else 34)
    return supported


@pytest.fixture(scope="module")
def physical_inputs():
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    resonance = extract_resonance_snapshot(NIST_RAW, atomic)
    stepwise = _mapped_processes(atomic, STEPWISE_MANIFEST, mixing=False)
    mixing = _mapped_processes(atomic, MIXING_MANIFEST, mixing=True)
    ground = json.loads(GROUND.read_text(encoding="utf-8"))
    rows = []
    for temperature in (2.0, 4.0):
        rows.extend(reuse_ground_rates(ground, atomic, temperature))
    for onset_policy in ("zero_onset", "clipped_table"):
        for temperature in (2.0, 4.0):
            for mapped in (*stepwise, *mixing):
                row, _ = average_excited_rate(
                    mapped, atomic, temperature, onset_policy=onset_policy
                )
                rows.append(row)
    return atomic, resonance, rows


@pytest.mark.parametrize("onset_policy", ["zero_onset", "clipped_table"])
def test_real_ngfsrdw_bundle_assembles_139_process_node(
    physical_inputs, onset_policy: str
) -> None:
    atomic, resonance, rows = physical_inputs
    selected = select_rate_records(
        rows, atomic, 2.0, onset_policy=onset_policy, coverage_mode="strict"
    )
    assert (len(selected.ground), len(selected.stepwise), len(selected.mixing)) == (
        14,
        34,
        6,
    )
    assert selected.missing_pairs == ()
    assembly = assemble_temperature_node_with_coverage(
        atomic,
        resonance,
        selected,
        electron_density_m3=1e16,
        escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
    )
    network = assembly.network
    assert len(network.active_processes) == 139
    assert not network.disabled_processes
    assert assembly.coverage_mode == "strict"
    assert assembly.missing_pairs == ()
    matrix = network.system.matrix_s
    scale = max(1.0, float(np.max(np.abs(matrix))))
    np.testing.assert_allclose(matrix.sum(axis=0), 0.0, rtol=0.0, atol=1e-12 * scale)
