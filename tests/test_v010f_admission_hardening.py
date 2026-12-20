"""Synthetic admission hardening tests (paths, symlinks, tokens, mappings)."""

from __future__ import annotations

import dataclasses
import os
import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_admission import (
    AdmittedKinetics,
    KineticAdmissionManifest,
    KineticArtifact,
    KineticSourceAdmission,
    load_admitted_kinetics,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
    LevelMapping,
)
from arspectwin.kinetics.coupled_cr import CoupledCRSystem, build_coupled_cr_system
from arspectwin.kinetics.system import RateSystem
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _fixture(tmp_path: Path, *, mapping_e: LevelMapping | None = None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "raw").mkdir(exist_ok=True)
    (tmp_path / "processed").mkdir(exist_ok=True)
    raw = tmp_path / "raw" / "original.txt"
    raw.write_text("original synthetic fixture", encoding="utf-8")
    snapshot = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-only",
        sources=(SourceRecord(
            source_id="synthetic", source_version="1", access_date=date(2000, 1, 1),
            source_hash=file_sha256(raw), license_status=LicenseStatus.REVIEWED,
        ),),
        levels=(
            AtomicLevel(
                level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                display_name="g", source_id="synthetic",
            ),
            AtomicLevel(
                level_id="e", species="synthetic-He", energy_eV=1.0, degeneracy=3,
                display_name="e", source_id="synthetic",
            ),
        ),
        transitions=(Transition(
            transition_id="down", upper_level_id="e", lower_level_id="g",
            einstein_a_s=1.0, source_id="synthetic",
            wavelength_medium=WavelengthMedium.VACUUM, wavelength_nm=1239.841984,
        ),),
    )
    process = KineticProcess(
        process_id="up", from_level_id="g", to_level_id="e", kind="excitation",
        recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
        axis="electron_temperature_eV", grid_eV=(1.0, 3.0), density_grid_m3=(),
        values=(2.0, 4.0), source_id="synthetic",
    )
    mappings = (
        LevelMapping(
            source_id="synthetic", source_level_id="source-g", candidates=("g",),
            evidence="synthetic fixture identity", review_reference="synthetic review",
        ),
        mapping_e if mapping_e is not None else LevelMapping(
            source_id="synthetic", source_level_id="source-e", candidates=("e",),
            evidence="synthetic fixture identity", review_reference="synthetic review",
        ),
    )
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="external",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=snapshot, processes=(process,), mappings=mappings,
    )
    normalized = tmp_path / "processed" / "kinetic.json"
    normalized.write_bytes(dataset.model_dump_json().encode("utf-8"))
    entry = KineticSourceAdmission(
        source_id="synthetic", version="1", citation="original synthetic fixture",
        raw=KineticArtifact(path="raw/original.txt", sha256=file_sha256(raw)),
        authorization="approved_local_research", permission_reference="synthetic permission",
        scientific_review_reference="synthetic review",
    )
    manifest = KineticAdmissionManifest(
        schema_version="kinetic-admission/1", sources=(entry,),
        normalized=KineticArtifact(path="processed/kinetic.json", sha256=file_sha256(normalized)),
        conversion_reference="synthetic conversion",
        required_process_ids=("up",), required_radiative_ids=("down",),
    )
    receipt = tmp_path / "manifest.json"

    def admit(record: KineticAdmissionManifest = manifest) -> AdmittedKinetics:
        receipt.write_bytes(record.model_dump_json().encode("utf-8"))
        return load_admitted_kinetics(
            receipt, data_root=tmp_path, expected_manifest_sha256=file_sha256(receipt),
        )

    return dataset, manifest, admit, raw


def _with_raw_path(manifest: KineticAdmissionManifest, path: str) -> KineticAdmissionManifest:
    source = manifest.sources[0]
    raw = KineticArtifact(path=path, sha256=source.raw.sha256)
    return manifest.model_copy(update={"sources": (source.model_copy(update={"raw": raw}),)})


def _with_normalized_path(
    manifest: KineticAdmissionManifest, path: str,
) -> KineticAdmissionManifest:
    normalized = KineticArtifact(path=path, sha256=manifest.normalized.sha256)
    return manifest.model_copy(update={"normalized": normalized})


@pytest.mark.parametrize("bad_path", [
    "raw/../outside.txt",
    "raw\\original.txt",
    "raw/C:/original.txt",
    "raw/a:b.txt",
    "/raw/original.txt",
    "raw/./original.txt",
    "raw//original.txt",
    "processed/kinetic.json",
    "raw",
    "raw/\x00original.txt",
])
def test_raw_artifact_path_rejects_traversal_drive_colons_and_non_normalized(
    tmp_path: Path, bad_path: str,
) -> None:
    _, manifest, admit, _ = _fixture(tmp_path)
    with pytest.raises(ValueError, match="relative raw/ path"):
        admit(_with_raw_path(manifest, bad_path))


@pytest.mark.parametrize("bad_path", [
    "processed/C:/kinetic.json",
    "processed/a:b.json",
    "../kinetic.json",
])
def test_processed_artifact_path_rejects_drive_and_colons(
    tmp_path: Path, bad_path: str,
) -> None:
    _, manifest, admit, _ = _fixture(tmp_path)
    with pytest.raises(ValueError, match="relative processed/ path"):
        admit(_with_normalized_path(manifest, bad_path))


def test_artifact_path_rejects_symbolic_links(tmp_path: Path) -> None:
    _, manifest, admit, _ = _fixture(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_file = outside / "original.txt"
    outside_file.write_text("outside synthetic fixture", encoding="utf-8")
    link_file = tmp_path / "raw" / "linked.txt"
    link_dir = tmp_path / "raw" / "linked-dir"
    try:
        link_file.symlink_to(outside_file)
        link_dir.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic link creation is unavailable on this host")

    source = manifest.sources[0]
    file_manifest = manifest.model_copy(update={"sources": (source.model_copy(update={
        "raw": KineticArtifact(path="raw/linked.txt", sha256=file_sha256(outside_file)),
    }),)})
    with pytest.raises(ValueError, match="symbolic links"):
        admit(file_manifest)
    dir_manifest = manifest.model_copy(update={"sources": (source.model_copy(update={
        "raw": KineticArtifact(
            path="raw/linked-dir/original.txt", sha256=file_sha256(outside_file),
        ),
    }),)})
    with pytest.raises(ValueError, match="symbolic links"):
        admit(dir_manifest)


def test_direct_construction_cannot_bypass_admission_or_builder(tmp_path: Path) -> None:
    _, manifest, admit, _ = _fixture(tmp_path)
    admitted = admit(manifest)
    with pytest.raises(ValueError, match="must come from load_admitted_kinetics"):
        AdmittedKinetics(
            dataset=admitted.dataset, manifest_sha256="sha256:" + "0" * 64,
            process_ids=admitted.process_ids, radiative_ids=admitted.radiative_ids,
        )
    with pytest.raises(ValueError, match="must come from load_admitted_kinetics"):
        dataclasses.replace(admitted, manifest_sha256="sha256:" + "1" * 64)
    system = build_coupled_cr_system(
        admitted, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=1.0,
    )
    assert system.admission_sha256 == admitted.manifest_sha256
    with pytest.raises(ValueError, match="must come from build_coupled_cr_system"):
        CoupledCRSystem(
            system=RateSystem(("g",), np.zeros((1, 1)), np.zeros(1)),
            element_by_state=("He",), charge_by_state=(0,), boundary="closed",
            origin="synthetic", state_basis_sha256="0" * 64, admission_sha256=None,
        )
    with pytest.raises(ValueError, match="must come from build_coupled_cr_system"):
        dataclasses.replace(system, origin="external")


def test_windows_directory_junction_is_rejected(tmp_path: Path) -> None:
    if os.name != "nt" or not hasattr(Path, "is_junction"):
        pytest.skip("Windows directory junction test only")
    _, manifest, _, _ = _fixture(tmp_path)
    outside = tmp_path / "outside_raw"
    outside.mkdir()
    outside_file = outside / "original.txt"
    outside_file.write_text("outside synthetic fixture", encoding="utf-8")
    root = tmp_path / "junction_root"
    root.mkdir()
    (root / "processed").mkdir()
    (root / "processed" / "kinetic.json").write_bytes(
        (tmp_path / "processed" / "kinetic.json").read_bytes()
    )
    link = root / "raw"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
        capture_output=True, check=False,
    )
    if result.returncode != 0 or not link.is_junction():
        pytest.skip("directory junction creation is unavailable on this host")
    source = manifest.sources[0]
    record = manifest.model_copy(update={"sources": (source.model_copy(update={
        "raw": KineticArtifact(path="raw/original.txt", sha256=file_sha256(outside_file)),
    }),)})
    receipt = root / "manifest.json"
    receipt.write_bytes(record.model_dump_json().encode("utf-8"))
    with pytest.raises(ValueError, match="symbolic links or junctions"):
        load_admitted_kinetics(
            receipt, data_root=root, expected_manifest_sha256=file_sha256(receipt),
        )


def test_ambiguous_or_missing_mapping_is_rejected_by_admission(tmp_path: Path) -> None:
    ambiguous = LevelMapping(
        source_id="synthetic", source_level_id="source-e", candidates=("g", "e"),
        evidence="synthetic conflicting identity",
    )
    _, manifest, admit, _ = _fixture(tmp_path / "ambiguous", mapping_e=ambiguous)
    with pytest.raises(ValueError, match="lacks approved level mappings"):
        admit(manifest)
    unreviewed = LevelMapping(
        source_id="synthetic", source_level_id="source-e", candidates=("e",),
        evidence="synthetic fixture identity",
    )
    _, manifest, admit, _ = _fixture(tmp_path / "unreviewed", mapping_e=unreviewed)
    with pytest.raises(ValueError, match="lacks approved level mappings"):
        admit(manifest)
