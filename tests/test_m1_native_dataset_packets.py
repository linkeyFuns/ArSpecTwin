"""Adapter contracts with nonphysical count arrays, not atomic/experimental data."""

import json

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.infer import m1_native_dataset_packets as adapter
from arspectwin.infer import m1_observation_inputs as packets


def fixture(tmp_path, monkeypatch):
    root = tmp_path / "dataset"
    (root / "domains").mkdir(parents=True)
    edges = np.linspace(650e-9, 950e-9, 9)
    spectra = np.arange(24, dtype=np.float64).reshape(3, 8)
    sigma = np.ones_like(spectra)
    sigma[1, 3] = 0  # Must remain an active invalid weight, not be cleaned away.
    spectra[2] = np.nan
    np.savez(
        root / "domains/test.npz",
        pixel_centers_m=(edges[1:] + edges[:-1]) / 2,
        pixel_edges_m=edges,
        spectra_counts=spectra,
        sigma_counts=sigma,
        usable_mask=np.ones_like(spectra, dtype=bool),
        exposure_s=np.full(3, 0.1),
        sample_indices=np.arange(3),
        targets_SI=np.zeros((3, 6)),  # Poisoned fields: adapter may not load them.
        cpu_expected_counts=np.zeros_like(spectra),
    )
    rows = [
        dict(
            sample_index=i,
            domain_row_index=i,
            profile_id="test",
            case_id=f"case-{i}",
            source_physical_group=f"group-{i}",
            noise_mode="shot_read",
            status="failed" if i == 2 else "sampled",
            case_status="failed" if i == 2 else "ready",
            job_status="failed" if i == 2 else "completed",
            error_message="injected fixture failure" if i == 2 else None,
        )
        for i in range(3)
    ]
    payload = dict(
        method=native.METHOD,
        source_binding="verified_file_bound",
        source_bindings=[],
        domains=[
            dict(
                profile_id="test",
                array_file="domains/test.npz",
                instrument=dict(wavelength_medium="air"),
            )
        ],
        sample_records=rows,
        output_hashes={"domains/test.npz": file_sha256(root / "domains/test.npz")},
    )
    (root / native.MANIFEST).write_text(json.dumps(payload), encoding="utf-8")
    (root / native.STATE).write_text("{}", encoding="utf-8")
    partitions = tmp_path / "partitions.json"
    partitions.write_text(
        json.dumps(
            dict(
                rows=[
                    {
                        k: r[k]
                        for k in ("sample_index", "profile_id", "case_id", "source_physical_group")
                    }
                    | dict(split="validation")
                    for r in rows
                ]
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(native, "inspect_instrument_dataset", lambda _: dict(status="completed"))
    return root, partitions


def test_only_native_observation_keys_loaded_and_raw_invalid_weight_preserved(
    tmp_path, monkeypatch
):
    root, partitions = fixture(tmp_path, monkeypatch)
    original = np.lib.npyio.NpzFile.__getitem__
    accessed = []

    def guard(self, key):
        if "sample_indices" in self.files:
            assert key in adapter.NATIVE_KEYS, f"truth/expected field accessed: {key}"
            accessed.append(key)
        return original(self, key)

    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", guard)
    destination = tmp_path / "packet"
    adapter.export_native_observation(
        root,
        partitions,
        destination,
        packet_id="fixture",
        profile_id="test",
        case_id="case-1",
        expected_group="group-1",
        expected_split="validation",
    )
    # Packet loader has a different allowlist, so remove guard before reading it.
    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", original)
    packet = packets.load_observation_packet(destination)
    assert set(accessed) == set(adapter.NATIVE_KEYS)
    assert set(packet.arrays) == set(packets.ARRAY_KEYS)
    assert packet.arrays["sigma_counts"][0, 3] == 0
    assert packet.arrays["usable_mask"][0, 3]
    assert packet.manifest.records[0].source_split == "validation"
    assert packet.manifest.records[0].status == "ready"


def test_failed_selection_is_kept_as_blocked_slot_with_nan(tmp_path, monkeypatch):
    root, partitions = fixture(tmp_path, monkeypatch)
    destination = tmp_path / "packet"
    adapter.export_native_observation(
        root,
        partitions,
        destination,
        packet_id="fixture",
        profile_id="test",
        case_id="case-2",
        expected_group="group-2",
        expected_split="validation",
    )
    packet = packets.load_observation_packet(destination)
    assert packet.manifest.records[0].status == "blocked"
    assert "injected fixture failure" in packet.manifest.records[0].error_message
    assert np.isnan(packet.arrays["observed_counts"]).all()


@pytest.mark.parametrize("kind", ["group", "split", "hash", "duplicate", "row", "escape"])
def test_misalignment_or_tamper_rejected_before_packet_write(tmp_path, monkeypatch, kind):
    root, partitions = fixture(tmp_path, monkeypatch)
    manifest = root / native.MANIFEST
    payload = json.loads(manifest.read_bytes())
    kwargs = dict(expected_group="group-1", expected_split="validation")
    if kind in {"group", "split"}:
        kwargs["expected_" + kind] = "wrong"
    if kind == "hash":
        payload["output_hashes"]["domains/test.npz"] = "sha256:" + "0" * 64
    if kind == "duplicate":
        payload["sample_records"].append(payload["sample_records"][1])
    if kind == "row":
        payload["sample_records"][1]["domain_row_index"] = 0
    if kind == "escape":
        payload["domains"][0]["array_file"] = "../outside.npz"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    destination = tmp_path / "packet"
    with pytest.raises(ValueError):
        adapter.export_native_observation(
            root,
            partitions,
            destination,
            packet_id="fixture",
            profile_id="test",
            case_id="case-1",
            **kwargs,
        )
    assert not destination.exists()


def test_refuses_packet_inside_frozen_dataset(tmp_path, monkeypatch):
    root, partitions = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="input directories"):
        adapter.export_native_observation(
            root,
            partitions,
            root / "packet",
            packet_id="fixture",
            profile_id="test",
            case_id="case-0",
            expected_group="group-0",
            expected_split="validation",
        )
