from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.portable import (
    backup_run,
    restore_run,
    validate_portable_receipt,
)
from arspectwin.run import (
    RunBlockedError,
    SyntheticRunConfig,
    _build_spectrum,
    execute_synthetic_run,
    validate_run_artifact,
    validate_run_spec,
)
from arspectwin.spectra import SpectralDensityUnit
from arspectwin.spectra.coordinates import integrate_spectral_density


def _write_inputs(root: Path, *, reports: bool = True) -> tuple[Path, Path, Path]:
    reports_root = root / "reports"
    if reports:
        reports_root.mkdir()
    config = root / "synthetic.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "synthetic_test_only": True,
                "sample_count": 201,
                "scan_center_count": 5,
                "trigger_count": 2,
                "repeat_count": 2,
                "time_bin_count": 3,
            }
        ),
        encoding="utf-8",
    )
    from arspectwin.atomic.io import file_sha256

    spec = root / "run.json"
    spec.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "config": str(config),
                "output": str(root / "output"),
                "reports_root": str(reports_root),
                "expected_sha256": file_sha256(config),
            }
        ),
        encoding="utf-8",
    )
    return spec, config, reports_root


def test_synthetic_run_spectrum_uses_explicit_v2_grid_and_computed_audit() -> None:
    config = SyntheticRunConfig(synthetic_test_only=True)
    spectrum = _build_spectrum(config)

    expected_wavelength = np.linspace(
        config.wavelength_min_m, config.wavelength_max_m, config.sample_count
    )
    expected_density = np.exp(
        -0.5 * ((expected_wavelength - config.line_center_m) / config.line_sigma_m) ** 2
    )
    expected_density /= config.line_sigma_m * np.sqrt(2.0 * np.pi)
    np.testing.assert_array_equal(spectrum.wavelength_m, expected_wavelength)
    np.testing.assert_array_equal(spectrum.spectral_density, expected_density)

    assert spectrum.grid.spectral_density_unit is SpectralDensityUnit.PER_METRE
    assert spectrum.source_wavelength_medium is spectrum.grid.wavelength_medium
    assert spectrum.conservation.conserved
    assert spectrum.conservation.relative_tolerance > 0.0
    assert spectrum.conservation.source_integral == pytest.approx(
        integrate_spectral_density(spectrum.wavelength_m, spectrum.spectral_density), rel=1e-14
    )
    assert spectrum.conservation.target_integral == pytest.approx(
        integrate_spectral_density(
            spectrum.density_coordinate, spectrum.spectral_density
        ),
        rel=1e-14,
    )
    assert spectrum.conservation.integral_relative_error == 0.0
    assert spectrum.conservation.roundtrip_max_relative_error == 0.0


def _seal_json(payload: dict[str, object]) -> bytes:
    body = {key: value for key, value in payload.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return json.dumps(
        {**body, "content_sha256": "sha256:" + hashlib.sha256(encoded).hexdigest()}
    ).encode()


def _rebind_payloads(
    payloads: dict[str, bytes], receipt_changes: dict[str, object] | None = None
) -> dict[str, bytes]:
    rebound = dict(payloads)
    manifest = json.loads(rebound["manifest.json"])
    manifest["artifacts"] = [
        {
            "path": name,
            "bytes": len(payload),
            "sha256": "sha256:" + hashlib.sha256(payload).hexdigest(),
        }
        for name, payload in sorted(rebound.items())
        if name not in {"manifest.json", "receipt.json"}
    ]
    rebound["manifest.json"] = json.dumps(manifest).encode()
    receipt = json.loads(rebound["receipt.json"])
    receipt.update(
        manifest_sha256="sha256:" + hashlib.sha256(rebound["manifest.json"]).hexdigest(),
        input_snapshot_sha256=(
            "sha256:" + hashlib.sha256(rebound["run.input.json"]).hexdigest()
            if "run.input.json" in rebound
            else receipt.get("input_snapshot_sha256")
        ),
        artifact_count=len(manifest["artifacts"]),
    )
    receipt.update(receipt_changes or {})
    rebound["receipt.json"] = _seal_json(receipt)
    return rebound


def _write_payloads(root: Path, payloads: dict[str, bytes]) -> None:
    root.mkdir()
    for name, payload in payloads.items():
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)


def _write_archive(root: Path, payloads: dict[str, bytes]) -> tuple[Path, Path]:
    archive = root / "run.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, payload in payloads.items():
            bundle.writestr(name, payload)
    receipt = json.loads(payloads["receipt.json"])
    sidecar = archive.with_name(archive.name + ".receipt.json")
    sidecar.write_bytes(
        _seal_json(
            {
                "status": "completed",
                "synthetic_test_only": True,
                "scientific_validation_performed": False,
                "archive_sha256": "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest(),
                "manifest_sha256": "sha256:"
                + hashlib.sha256(payloads["manifest.json"]).hexdigest(),
                "run_receipt_sha256": "sha256:"
                + hashlib.sha256(payloads["receipt.json"]).hexdigest(),
                "artifact_count": receipt["artifact_count"],
            }
        )
    )
    return archive, sidecar


def _assert_all_validators_reject(tmp_path: Path, payloads: dict[str, bytes], match: str) -> None:
    directory = tmp_path / "rejected"
    _write_payloads(directory, payloads)
    with pytest.raises(RunBlockedError, match=match):
        validate_run_artifact(directory)
    archive, sidecar = _write_archive(tmp_path, payloads)
    with pytest.raises(RunBlockedError, match=match):
        validate_portable_receipt(sidecar, archive)
    with pytest.raises(RunBlockedError, match=match):
        restore_run(archive, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()
    assert not list(tmp_path.glob("restored.partial-*"))


@pytest.mark.parametrize(
    ("receipt_changes", "match"),
    [
        ({"input_snapshot_sha256": "sha256:" + "0" * 64}, "input snapshot hash"),
        ({"artifact_count": 99}, "artifact count"),
        ({"config_sha256": "sha256:" + "0" * 64}, "config identity"),
    ],
)
def test_rebound_internal_receipt_identity_is_rejected_everywhere(
    tmp_path: Path, receipt_changes: dict[str, object], match: str
) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    output = tmp_path / "output"
    payloads = {path.name: path.read_bytes() for path in output.iterdir()}
    payloads = _rebind_payloads(payloads, receipt_changes)
    _assert_all_validators_reject(tmp_path, payloads, match)


@pytest.mark.parametrize("missing", ["run.input.json", "result.json", "result.npz"])
def test_completed_run_requires_all_control_and_result_files(tmp_path: Path, missing: str) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    output = tmp_path / "output"
    payloads = {path.name: path.read_bytes() for path in output.iterdir() if path.name != missing}
    _assert_all_validators_reject(tmp_path, _rebind_payloads(payloads), "required")


def _completed_payloads(tmp_path: Path) -> dict[str, bytes]:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    return {path.name: path.read_bytes() for path in (tmp_path / "output").iterdir()}


def _rewrite_npz(payloads: dict[str, bytes], mutate) -> bytes:
    from io import BytesIO

    with np.load(BytesIO(payloads["result.npz"]), allow_pickle=False) as arrays:
        values = {name: arrays[name] for name in arrays.files}
    mutate(values)
    stream = BytesIO()
    np.savez_compressed(stream, allow_pickle=False, **values)
    return stream.getvalue()


@pytest.mark.parametrize(
    ("case", "match"),
    [
        ("unreadable", "cannot read result arrays"),
        ("names", "array names"),
        ("dtypes", "array dtypes"),
        ("scan_shape", "scan shape"),
        ("actual_shape", "array shape"),
        ("nonfinite", "finite"),
        ("missing_array", "array names"),
        ("config_axis", "shape"),
    ],
)
def test_invalid_result_npz_is_rejected_everywhere(tmp_path: Path, case: str, match: str) -> None:
    payloads = _completed_payloads(tmp_path)
    if case == "unreadable":
        payloads["result.npz"] = b"not an npz"
    elif case in {"names", "dtypes", "scan_shape"}:
        result = json.loads(payloads["result.json"])
        if case == "names":
            result["array_names"] = result["array_names"][:-1]
        elif case == "dtypes":
            result["array_dtypes"]["scan_counts"] = "float64"
        else:
            result["scan_shape"] = [1, 1, 1, 1]
        payloads["result.json"] = json.dumps(result).encode()
    elif case == "nonfinite":

        def make_nonfinite(values):
            values["emergent_spectral_radiance"][0] = np.nan

        payloads["result.npz"] = _rewrite_npz(payloads, make_nonfinite)
    elif case == "missing_array":
        payloads["result.npz"] = _rewrite_npz(payloads, lambda values: values.pop("counts"))
    elif case == "actual_shape":
        payloads["result.npz"] = _rewrite_npz(
            payloads, lambda values: values.__setitem__("scan_counts", values["scan_counts"][:-1])
        )
    else:
        from arspectwin.atomic.io import normalize_sha256

        snapshot = json.loads(payloads["run.input.json"])
        snapshot["config"]["scan_center_count"] = 4
        config_bytes = json.dumps(snapshot["config"]).encode()
        snapshot["config_bytes_utf8"] = config_bytes.decode()
        snapshot["config_sha256"] = "sha256:" + hashlib.sha256(config_bytes).hexdigest()
        payloads["run.input.json"] = json.dumps(snapshot).encode()
        payloads = _rebind_payloads(
            payloads,
            {"config_sha256": normalize_sha256(snapshot["config_sha256"])},
        )
    _assert_all_validators_reject(tmp_path, _rebind_payloads(payloads), match)


def _tamper_npz_and_redeclare(payloads: dict[str, bytes], mutate) -> dict[str, bytes]:
    """Rewrite result.npz and keep result.json array declarations in sync.

    This mirrors the adversarial case where a tamperer updates the self-declared names/shapes/
    dtypes so they no longer disagree with the mutated arrays, then rebinds identity. The
    validator must still reject on the underlying acquisition contract, not just on a
    declaration/array mismatch.
    """

    from io import BytesIO

    with np.load(BytesIO(payloads["result.npz"]), allow_pickle=False) as arrays:
        values = {name: arrays[name] for name in arrays.files}
    mutate(values)
    stream = BytesIO()
    np.savez_compressed(stream, allow_pickle=False, **values)
    rebound = dict(payloads)
    rebound["result.npz"] = stream.getvalue()
    result = json.loads(rebound["result.json"])
    result["array_names"] = sorted(values)
    result["array_shapes"] = {name: list(value.shape) for name, value in values.items()}
    result["array_dtypes"] = {name: str(value.dtype) for name, value in values.items()}
    rebound["result.json"] = json.dumps(result).encode()
    return rebound


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (
            lambda values: values.__setitem__(
                "scan_accumulated_counts", values["scan_accumulated_counts"] + 1.0
            ),
            "accumulated scan counts",
        ),
        (
            lambda values: values.__setitem__(
                "scan_accumulated_counts", values["scan_counts"].mean(axis=0)
            ),
            "accumulated scan counts",
        ),
        (
            lambda values: values.__setitem__(
                "scan_time_bins_s", values["scan_time_bins_s"] + 123.0
            ),
            "time-bin axis",
        ),
        (
            lambda values: values.__setitem__(
                "scan_trigger_times_s", values["scan_trigger_times_s"] + 123.0
            ),
            "trigger axis",
        ),
        (
            lambda values: values.__setitem__(
                "scan_counts", values["scan_counts"].astype(np.float64) + 0.5
            ),
            "non-negative integers",
        ),
        (
            lambda values: values.__setitem__("counts", values["counts"][None, :]),
            "1-D",
        ),
        (
            lambda values: values.__setitem__(
                "scan_expected_counts", -np.abs(values["scan_expected_counts"])
            ),
            "non-negative",
        ),
    ],
)
def test_acquisition_contract_is_enforced_despite_redeclaration(
    tmp_path: Path, mutate, match: str
) -> None:
    payloads = _completed_payloads(tmp_path)
    payloads = _tamper_npz_and_redeclare(payloads, mutate)
    _assert_all_validators_reject(tmp_path, _rebind_payloads(payloads), match)


def test_validate_run_spec_checks_identity_without_execution(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    result = validate_run_spec(spec)
    assert result["status"] == "valid"
    assert result["output_exists"] is False
    assert not (tmp_path / "output").exists()


def test_missing_reports_root_is_blocked(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path, reports=False)
    result = validate_run_spec(spec)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "reports_root_missing"
    with pytest.raises(RunBlockedError, match="reports_root_missing"):
        execute_synthetic_run(spec)
    assert not (tmp_path / "output").exists()


def test_config_hash_mismatch_is_blocked(tmp_path: Path) -> None:
    spec, config, _ = _write_inputs(tmp_path)
    config.write_text(config.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    result = validate_run_spec(spec)
    assert result["reason_code"] == "run_config_hash_mismatch"


def test_synthetic_run_produces_hash_bound_artifacts(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    result = execute_synthetic_run(spec)
    assert result["status"] == "valid"
    assert result["synthetic_test_only"] is True
    output = tmp_path / "output"
    receipt = json.loads((output / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "completed"
    assert receipt["scientific_validation_performed"] is False
    with np.load(output / "result.npz", allow_pickle=False) as arrays:
        assert arrays["scan_counts"].shape == (2, 2, 3, 5)
        assert arrays["scan_accumulated_counts"].shape == (2, 3, 5)
        assert float(np.sum(arrays["scan_accumulated_counts"])) > 0.0
        assert np.all(np.isfinite(arrays["emergent_spectral_radiance"]))
    assert validate_run_artifact(output)["artifact_count"] == 3


def test_hash_accepts_normalized_hex_form(tmp_path: Path) -> None:
    from arspectwin.atomic.io import file_sha256

    spec_path, config, _ = _write_inputs(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["expected_sha256"] = file_sha256(config).removeprefix("sha256:").upper()
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    assert validate_run_spec(spec_path)["status"] == "valid"
    assert execute_synthetic_run(spec_path)["status"] == "valid"


def test_accumulated_axis_is_trigger_not_repeat(tmp_path: Path) -> None:
    spec, config, _ = _write_inputs(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["repeat_count"] = 3
    payload["trigger_count"] = 2
    config.write_text(json.dumps(payload), encoding="utf-8")
    spec_payload = json.loads(spec.read_text(encoding="utf-8"))
    from arspectwin.atomic.io import file_sha256

    spec_payload["expected_sha256"] = file_sha256(config)
    spec.write_text(json.dumps(spec_payload), encoding="utf-8")
    result = execute_synthetic_run(spec)
    assert result["status"] == "valid"
    with np.load(tmp_path / "output" / "result.npz", allow_pickle=False) as arrays:
        assert arrays["scan_counts"].shape == (3, 2, 3, 5)
        assert arrays["scan_accumulated_counts"].shape == (2, 3, 5)
    assert validate_run_artifact(tmp_path / "output")["status"] == "valid"


def test_execution_uses_the_hash_bound_byte_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import arspectwin.run as run_module

    spec, config, _ = _write_inputs(tmp_path)
    original = config.read_bytes()
    parser = run_module._read_json_bytes
    calls = 0

    def mutate_after_bound_read(raw: bytes, source: object) -> dict[str, object]:
        nonlocal calls
        calls += 1
        if calls == 2:
            config.write_bytes(original + b"\n")
        return parser(raw, source)

    monkeypatch.setattr(run_module, "_read_json_bytes", mutate_after_bound_read)
    assert execute_synthetic_run(spec)["status"] == "valid"
    snapshot = json.loads((tmp_path / "output" / "run.input.json").read_text(encoding="utf-8"))
    assert snapshot["config"]["sample_count"] == 201
    assert snapshot["config_sha256"] == "sha256:" + hashlib.sha256(original).hexdigest()


def test_nested_control_filename_is_not_hidden(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    nested = tmp_path / "output" / "nested"
    nested.mkdir()
    (nested / "receipt.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RunBlockedError, match="inventory"):
        validate_run_artifact(tmp_path / "output")


def test_non_synthetic_config_is_rejected(tmp_path: Path) -> None:
    from arspectwin.atomic.io import file_sha256

    spec_path, config, _ = _write_inputs(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["synthetic_test_only"] = False
    config.write_text(json.dumps(payload), encoding="utf-8")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["expected_sha256"] = file_sha256(config)
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="synthetic_config_invalid"):
        execute_synthetic_run(spec_path)
    assert not (tmp_path / "output").exists()


def test_failed_execution_retains_blocked_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, _, _ = _write_inputs(tmp_path)

    def fail(_: object) -> object:
        raise ValueError("synthetic failure")

    monkeypatch.setattr("arspectwin.run._build_spectrum", fail)
    with pytest.raises(RunBlockedError, match="synthetic failure"):
        execute_synthetic_run(spec)
    receipt = json.loads((tmp_path / "output" / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "blocked"
    assert receipt["reason_code"] == "synthetic_run_failed"


def test_existing_output_is_never_overwritten(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(RunBlockedError, match="run_output_exists"):
        execute_synthetic_run(spec)
    assert marker.read_text(encoding="utf-8") == "keep"


def test_tampered_receipt_is_rejected(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    receipt = tmp_path / "output" / "receipt.json"
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    payload["artifact_count"] += 1
    receipt.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="receipt content hash"):
        validate_run_artifact(tmp_path / "output")


def test_config_identity_cannot_be_forged_by_matching_declarations(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    output = tmp_path / "output"
    input_path = output / "run.input.json"
    manifest_path = output / "manifest.json"
    receipt_path = output / "receipt.json"
    input_snapshot = json.loads(input_path.read_text(encoding="utf-8"))
    input_snapshot.pop("config_sha256")
    input_snapshot.pop("config_bytes_utf8")
    input_path.write_text(json.dumps(input_snapshot), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for record in manifest["artifacts"]:
        if record["path"] == "run.input.json":
            record["bytes"] = input_path.stat().st_size
            record["sha256"] = "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt.pop("config_sha256")
    receipt["input_snapshot_sha256"] = (
        "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
    )
    receipt["manifest_sha256"] = "sha256:" + hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    receipt["content_sha256"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="bound config bytes"):
        validate_run_artifact(output)


def test_bound_config_bytes_must_match_synthetic_snapshot(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    output = tmp_path / "output"
    input_path = output / "run.input.json"
    manifest_path = output / "manifest.json"
    receipt_path = output / "receipt.json"
    snapshot = json.loads(input_path.read_text(encoding="utf-8"))
    raw = json.dumps({**snapshot["config"], "synthetic_test_only": False}).encode("utf-8")
    snapshot["config_bytes_utf8"] = raw.decode("utf-8")
    snapshot["config_sha256"] = "sha256:" + hashlib.sha256(raw).hexdigest()
    input_path.write_text(json.dumps(snapshot), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for record in manifest["artifacts"]:
        if record["path"] == "run.input.json":
            record["bytes"] = input_path.stat().st_size
            record["sha256"] = "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["config_sha256"] = snapshot["config_sha256"]
    receipt["input_snapshot_sha256"] = (
        "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
    )
    receipt["manifest_sha256"] = "sha256:" + hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    receipt["content_sha256"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="bound config bytes differ"):
        validate_run_artifact(output)


def test_tampered_array_is_rejected(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    with np.load(tmp_path / "output" / "result.npz", allow_pickle=False) as arrays:
        values = {name: arrays[name] for name in arrays.files}
    values["optical_depth"] = np.zeros_like(values["optical_depth"])
    np.savez_compressed(tmp_path / "output" / "result.npz", **values)
    with pytest.raises(RunBlockedError, match="inventory"):
        validate_run_artifact(tmp_path / "output")


def test_portable_round_trip_preserves_identity(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup = backup_run(tmp_path / "output", archive)
    assert backup["status"] == "completed"
    sidecar = Path(backup["receipt"])
    assert validate_portable_receipt(sidecar, archive)["status"] == "valid"
    restored = tmp_path / "restored"
    result = restore_run(archive, restored)
    assert result["automatic_resume"] is False
    assert result["manifest_sha256"] == backup["manifest_sha256"]
    assert validate_run_artifact(restored)["receipt_sha256"] == backup["run_receipt_sha256"]


def test_backup_inside_source_run_is_rejected(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    with pytest.raises(RunBlockedError, match="outside the source run"):
        backup_run(tmp_path / "output", tmp_path / "output" / "run.zip")
    assert validate_run_artifact(tmp_path / "output")["status"] == "valid"


def test_portable_sidecar_cannot_claim_scientific_validation(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup = backup_run(tmp_path / "output", archive)
    sidecar = Path(backup["receipt"])
    receipt = json.loads(sidecar.read_text(encoding="utf-8"))
    receipt["scientific_validation_performed"] = True
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    receipt["content_sha256"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
    sidecar.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="scientific validation"):
        validate_portable_receipt(sidecar, archive)


def test_portable_sidecar_binds_archived_run_receipt(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup = backup_run(tmp_path / "output", archive)
    sidecar = Path(backup["receipt"])
    receipt = json.loads(sidecar.read_text(encoding="utf-8"))
    receipt["run_receipt_sha256"] = "sha256:" + "0" * 64
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    receipt["content_sha256"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
    sidecar.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(RunBlockedError, match="run receipt identity"):
        validate_portable_receipt(sidecar, archive)


def test_archive_semantics_are_checked_before_staging(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup_run(tmp_path / "output", archive)
    with zipfile.ZipFile(archive) as source:
        payloads = {name: source.read(name) for name in source.namelist()}
    result = json.loads(payloads["result.json"].decode("utf-8"))
    result["scientific_validation_performed"] = True
    payloads["result.json"] = json.dumps(result).encode("utf-8")
    manifest = json.loads(payloads["manifest.json"].decode("utf-8"))
    for record in manifest["artifacts"]:
        if record["path"] == "result.json":
            record["bytes"] = len(payloads["result.json"])
            record["sha256"] = "sha256:" + hashlib.sha256(payloads["result.json"]).hexdigest()
    payloads["manifest.json"] = json.dumps(manifest).encode("utf-8")
    receipt = json.loads(payloads["receipt.json"].decode("utf-8"))
    receipt["manifest_sha256"] = "sha256:" + hashlib.sha256(payloads["manifest.json"]).hexdigest()
    body = {key: value for key, value in receipt.items() if key != "content_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    receipt["content_sha256"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
    payloads["receipt.json"] = json.dumps(receipt).encode("utf-8")
    malicious = tmp_path / "semantic.zip"
    with zipfile.ZipFile(malicious, "w") as target:
        for name, payload in payloads.items():
            target.writestr(name, payload)
    with pytest.raises(RunBlockedError, match="invalid synthetic semantics"):
        restore_run(malicious, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()
    assert not list(tmp_path.glob("restored.partial-*"))


def test_tampered_archive_is_rejected_before_restore(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup_run(tmp_path / "output", archive)
    with zipfile.ZipFile(archive, "a") as bundle:
        bundle.writestr("unlisted.txt", "tampered")
    with pytest.raises(RunBlockedError, match="unlisted"):
        restore_run(archive, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_archive_path_traversal_is_rejected(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    execute_synthetic_run(spec)
    archive = tmp_path / "run.zip"
    backup_run(tmp_path / "output", archive)
    malicious = tmp_path / "malicious.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(malicious, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr("../escape.txt", "bad")
    with pytest.raises(RunBlockedError, match="unsafe archive path"):
        restore_run(malicious, tmp_path / "restored")
    assert not (tmp_path / "escape.txt").exists()


def test_cli_validate_and_synthetic(tmp_path: Path) -> None:
    spec, _, _ = _write_inputs(tmp_path)
    runner = CliRunner()
    validated = runner.invoke(app, ["run", "validate", str(spec)])
    assert validated.exit_code == 0, validated.output
    assert json.loads(validated.stdout)["status"] == "valid"
    executed = runner.invoke(app, ["run", "synthetic", str(spec)])
    assert executed.exit_code == 0, executed.output
    assert json.loads(executed.stdout)["status"] == "valid"


def test_cli_help_exposes_run_commands() -> None:
    result = CliRunner().invoke(app, ["run", "--help"])
    assert result.exit_code == 0
    assert "validate" in result.stdout
    assert "synthetic" in result.stdout
    assert "backup" in result.stdout
    assert "restore" in result.stdout
