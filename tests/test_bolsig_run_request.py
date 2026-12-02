from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.atomic.io import LoadedAtomicSnapshot, file_sha256
from arspectwin.atomic.lxcat import (
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.cli import app
from arspectwin.kinetics import (
    BolsigRunMetadata,
    load_rate_coefficient_snapshot,
    parse_bolsig_rate_table_csv,
)
from arspectwin.kinetics.bolsig_request import (
    BolsigRunRequestConfig,
    build_bolsig_run_request,
    load_bolsig_run_request,
    load_bolsig_run_request_config,
    validate_bolsig_import_against_request,
    validate_bolsig_run_request_bundle,
    write_bolsig_run_request_bundle,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord

SYNTHETIC_LXCAT = """\
DATABASE: synthetic request test
EXCITATION
Ar -> Ar(test.4s)
1.000
PROCESS: synthetic ground to 4s
-----------------------------
1.000 0.000e+0
2.000 1.000e-20
-----------------------------
EXCITATION
Ar -> Ar(test.4p)
2.000
PROCESS: synthetic ground to 4p
-----------------------------
2.000 0.000e+0
3.000 1.000e-20
-----------------------------
"""


def _atomic() -> LoadedAtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 14),
        source_hash="sha256:" + "1" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-atomic",
        sources=(source,),
        levels=(
            AtomicLevel(
                level_id="4s",
                species="synthetic",
                display_name="synthetic 4s",
                energy_eV=1.0,
                degeneracy=3,
                source_id=source.source_id,
                configuration="test.4s",
            ),
            AtomicLevel(
                level_id="4p",
                species="synthetic",
                display_name="synthetic 4p",
                energy_eV=2.0,
                degeneracy=5,
                source_id=source.source_id,
                configuration="test.4p",
            ),
        ),
        transitions=(),
    )
    return LoadedAtomicSnapshot(
        snapshot=snapshot,
        file_hash="sha256:" + "2" * 64,
        path=Path("synthetic-atomic.yaml"),
    )


def _metadata() -> BolsigRunMetadata:
    return BolsigRunMetadata(
        schema_version="1.0.0",
        snapshot_id="synthetic-rate-snapshot",
        source_database="LXCat-like synthetic source",
        contributor_database="synthetic",
        retrieval_date=date(2026, 9, 14),
        redistribution_allowed=False,
        boltzmann_solver="BOLSIG+",
        boltzmann_solver_version="test-only",
        eedf_model="synthetic test; external execution pending",
        gas_temperature_K=300.0,
        gas_composition={"Ar": 1.0},
    )


def _config() -> BolsigRunRequestConfig:
    return BolsigRunRequestConfig(
        schema_version="1.0.0",
        request_id="synthetic-bolsig-request",
        review_status="synthetic_test_only",
        atomic_snapshot_sha256="2" * 64,
        cross_section_sha256="3" * 64,
        run_metadata_sha256="4" * 64,
        mapping_tolerance_eV=0.01,
        reduced_field_min_Td=0.1,
        reduced_field_max_Td=1000.0,
        points_per_decade=2,
        sampling_rationale="synthetic unit test only",
    )


def _request():  # type: ignore[no-untyped-def]
    return build_bolsig_run_request(
        config=_config(),
        config_file_sha256="sha256:" + "5" * 64,
        metadata=_metadata(),
        metadata_file_sha256="sha256:" + "4" * 64,
        atomic=_atomic(),
        lxcat_dataset=parse_lxcat_cross_sections(SYNTHETIC_LXCAT),
        lxcat_file_sha256="sha256:" + "3" * 64,
    )


def test_request_freezes_grid_process_order_and_unexecuted_status() -> None:
    request = _request()

    assert request.status == "prepared_not_executed"
    assert request.reduced_field_Td == pytest.approx(
        (0.1, 10**-0.5, 1.0, 10**0.5, 10.0, 10**1.5, 100.0, 10**2.5, 1000.0)
    )
    assert [process.atomic_level_id for process in request.processes] == ["4s", "4p"]
    assert request.expected_interchange_header[0] == "reduced_field_Td"
    assert request.expected_interchange_header[1:] == tuple(
        process.process_id for process in request.processes
    )
    assert request.rate_coefficients_present is False
    assert request.native_solver_input_generated is False


def test_import_contract_rejects_grid_and_column_drift() -> None:
    request = _request()
    atomic = _atomic()
    dataset = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    mappings = map_ground_excitation_to_atomic_levels(
        dataset, atomic.snapshot, tolerance_eV=request.mapping_tolerance_eV
    )
    header = ",".join(request.expected_interchange_header)
    rows = [f"{field!r},1e-18,2e-18" for field in request.reduced_field_Td]
    parsed = parse_bolsig_rate_table_csv(header + "\n" + "\n".join(rows) + "\n")
    bound = dict(
        metadata=_metadata(),
        metadata_file_sha256=request.run_metadata_file_sha256,
        atomic=atomic,
        lxcat_dataset=dataset,
        lxcat_file_sha256=request.cross_section_file_sha256,
        mapped_processes=mappings,
    )
    validate_bolsig_import_against_request(request, parsed, **bound)

    wrong_grid = parse_bolsig_rate_table_csv(
        header + "\n" + "\n".join(["0.11,1e-18,2e-18", *rows[1:]]) + "\n"
    )
    with pytest.raises(ValueError, match="reduced-field grid"):
        validate_bolsig_import_against_request(request, wrong_grid, **bound)

    reversed_header = ",".join((header.split(",")[0], *reversed(header.split(",")[1:])))
    wrong_columns = parse_bolsig_rate_table_csv(
        reversed_header + "\n" + "\n".join(rows) + "\n"
    )
    with pytest.raises(ValueError, match="process column order"):
        validate_bolsig_import_against_request(request, wrong_columns, **bound)

    with pytest.raises(ValueError, match="run metadata file hash"):
        validate_bolsig_import_against_request(
            request, parsed, **{**bound, "metadata_file_sha256": "sha256:" + "9" * 64}
        )

    with pytest.raises(ValueError, match="atomic snapshot file hash"):
        validate_bolsig_import_against_request(
            request,
            parsed,
            **{**bound, "atomic": atomic.__class__(
                snapshot=atomic.snapshot,
                file_hash="sha256:" + "9" * 64,
                path=atomic.path,
            )},
        )

    with pytest.raises(ValueError, match="mapped processes"):
        validate_bolsig_import_against_request(
            request, parsed, **{**bound, "mapped_processes": tuple(reversed(mappings))}
        )


def test_request_contains_no_cross_section_or_rate_arrays() -> None:
    payload = _request().model_dump_json()

    assert "cross_section_m2" not in payload
    assert "rate_coefficient_m3_s" not in payload
    assert "threshold_eV" in payload


def test_request_config_rejects_nondecade_span_and_unreviewed_grid_shape() -> None:
    with pytest.raises(ValidationError, match="whole number of sampling intervals"):
        BolsigRunRequestConfig.model_validate(
            {**_config().model_dump(), "reduced_field_max_Td": 900.0}
        )

    with pytest.raises(ValidationError, match="maximum must exceed minimum"):
        BolsigRunRequestConfig.model_validate(
            {**_config().model_dump(), "reduced_field_max_Td": 0.01}
        )


def test_request_rejects_any_bound_input_hash_drift() -> None:
    with pytest.raises(ValueError, match="cross-section file hash"):
        build_bolsig_run_request(
            config=_config(),
            config_file_sha256="sha256:" + "5" * 64,
            metadata=_metadata(),
            metadata_file_sha256="sha256:" + "4" * 64,
            atomic=_atomic(),
            lxcat_dataset=parse_lxcat_cross_sections(SYNTHETIC_LXCAT),
            lxcat_file_sha256="sha256:" + "9" * 64,
        )


def test_bundle_writer_and_validator_are_non_overwriting_and_exact(tmp_path: Path) -> None:
    destination = tmp_path / "bundle"
    written = write_bolsig_run_request_bundle(_request(), destination)

    assert written == destination
    assert (destination / "request.json").exists()
    assert (destination / "reduced_field_grid.csv").read_text(encoding="utf-8").startswith(
        "reduced_field_Td\n"
    )
    assert (destination / "process_map.csv").read_text(encoding="utf-8").startswith(
        "column_index,process_id,atomic_level_id,process_group,threshold_eV,lxcat_target\n"
    )
    header = (destination / "interchange_header.csv").read_text(encoding="utf-8")
    assert header == ",".join(_request().expected_interchange_header) + "\n"

    validated = validate_bolsig_run_request_bundle(destination)
    assert validated.request.status == "prepared_not_executed"
    assert validated.file_count == 5
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_bolsig_run_request_bundle(_request(), destination)


def test_bundle_validator_detects_modified_derived_file(tmp_path: Path) -> None:
    destination = write_bolsig_run_request_bundle(_request(), tmp_path / "bundle")
    (destination / "interchange_header.csv").write_text("changed\n", encoding="utf-8")

    with pytest.raises(ValueError, match="interchange_header.csv"):
        validate_bolsig_run_request_bundle(destination)


def test_request_loader_detects_content_hash_tampering(tmp_path: Path) -> None:
    destination = write_bolsig_run_request_bundle(_request(), tmp_path / "bundle")
    request_path = destination / "request.json"
    text = request_path.read_text(encoding="utf-8")
    request_path.write_text(text.replace("prepared_not_executed", "changed"), encoding="utf-8")

    with pytest.raises(ValueError, match="content hash"):
        load_bolsig_run_request(request_path)


def test_config_loader_retains_file_hash_and_cli_validates_bundle(tmp_path: Path) -> None:
    config_path = tmp_path / "request.yaml"
    config_path.write_text(
        yaml.safe_dump(_config().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded = load_bolsig_run_request_config(config_path)
    assert loaded.config.request_id == "synthetic-bolsig-request"
    assert loaded.file_hash.startswith("sha256:")

    destination = write_bolsig_run_request_bundle(_request(), tmp_path / "bundle")
    result = CliRunner().invoke(
        app,
        ["data", "validate-bolsig-request", str(destination)],
    )

    assert result.exit_code == 0, result.output
    assert "status: prepared_not_executed" in result.output
    assert "rate coefficients present: false" in result.output


def test_cli_import_requires_frozen_request_and_retains_its_hashes(tmp_path: Path) -> None:
    atomic_path = tmp_path / "atomic.yaml"
    atomic_path.write_text(
        yaml.safe_dump(_atomic().snapshot.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    lxcat_path = tmp_path / "lxcat.txt"
    lxcat_path.write_text(SYNTHETIC_LXCAT, encoding="utf-8")
    metadata_path = tmp_path / "metadata.yaml"
    metadata_path.write_text(
        yaml.safe_dump(_metadata().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    config = _config().model_copy(update={
        "atomic_snapshot_sha256": file_sha256(atomic_path).removeprefix("sha256:"),
        "cross_section_sha256": file_sha256(lxcat_path).removeprefix("sha256:"),
        "run_metadata_sha256": file_sha256(metadata_path).removeprefix("sha256:"),
    })
    config_path = tmp_path / "request-config.yaml"
    config_path.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    bundle = tmp_path / "request-bundle"
    prepared = CliRunner().invoke(app, [
        "data", "prepare-bolsig-request", str(config_path), str(metadata_path),
        str(lxcat_path), str(atomic_path), str(bundle),
    ])
    assert prepared.exit_code == 0, prepared.output
    request = validate_bolsig_run_request_bundle(bundle).request
    topology_path = tmp_path / "topology.yaml"
    topology_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "model_id": "synthetic-import-topology",
        "review_status": "test_only",
        "atomic_snapshot_id": request.atomic_snapshot_id,
        "atomic_snapshot_sha256": file_sha256(atomic_path).removeprefix("sha256:"),
        "states": [
            {"state_id": "ar-i-ground", "role": "ground_reservoir"},
            {"state_id": "4s", "role": "4s", "atomic_level_id": "4s"},
            {"state_id": "4p", "role": "4p", "atomic_level_id": "4p"},
        ],
        "process_controls": [
            {"process_group": "electron_ground_to_4s", "enabled_by_default": True},
            {"process_group": "electron_ground_to_4p", "enabled_by_default": True},
        ],
    }, sort_keys=False), encoding="utf-8")
    rate_path = tmp_path / "rates.csv"
    header = ",".join(request.expected_interchange_header)
    rows = [f"{field!r},1e-18,2e-18" for field in request.reduced_field_Td]
    rate_path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    solver_input_path = tmp_path / "synthetic-solver-input.txt"
    solver_input_path.write_text(
        "synthetic test-only input; no solver execution\n", encoding="utf-8"
    )
    output_path = tmp_path / "imported-rates.yaml"
    args = [
        "data", "import-bolsig-table", str(rate_path), str(metadata_path),
        str(lxcat_path), str(atomic_path), str(solver_input_path), str(output_path),
        "--topology", str(topology_path), "--request-bundle", str(bundle),
    ]
    imported = CliRunner().invoke(app, args)
    assert imported.exit_code == 0, imported.output
    snapshot = load_rate_coefficient_snapshot(output_path)
    assert snapshot.run_request_content_sha256 == request.content_sha256
    assert snapshot.topology_file_sha256 == file_sha256(topology_path).removeprefix("sha256:")
    assert {process.from_state for process in snapshot.processes} == {"ar-i-ground"}
    original_snapshot = output_path.read_bytes()
    repeated = CliRunner().invoke(app, args)
    assert repeated.exit_code == 1
    assert "refusing to overwrite" in repeated.output
    assert output_path.read_bytes() == original_snapshot

    wrong_path = tmp_path / "wrong-grid.csv"
    wrong_path.write_text(
        header + "\n" + "\n".join(["0.11,1e-18,2e-18", *rows[1:]]) + "\n",
        encoding="utf-8",
    )
    blocked = CliRunner().invoke(app, [
        *args[:2], str(wrong_path), *args[3:7], str(tmp_path / "blocked.yaml"), *args[8:],
    ])
    assert blocked.exit_code == 1
    assert "reduced-field grid" in blocked.output
    assert not (tmp_path / "blocked.yaml").exists()
