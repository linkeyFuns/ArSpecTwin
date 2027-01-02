"""Deterministic synthetic argon network for the browser DCMS integration test."""

import hashlib
import json
from datetime import date
from pathlib import Path

from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess, KineticSpecies
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition
from arspectwin.simulate import cr_model_registry

MODEL_ID = "synthetic_dcms_e2e"


def install_dcms_fixture(directory: Path) -> None:
    ground, resonance, upper, ion = "ArI:T01", "ArI:T03", "ArI:T07", "ArII:T01"
    levels = tuple(
        AtomicLevel(
            level_id=state,
            species=species,
            display_name=state,
            energy_eV=energy,
            degeneracy=g,
            source_id=MODEL_ID,
        )
        for state, species, energy, g in (
            (ground, "ArI", 0.0, 1),
            (resonance, "ArI", 11.62, 3),
            (upper, "ArI", 13.15, 5),
            (ion, "ArII", 15.76, 4),
        )
    )
    transitions = tuple(
        Transition(
            transition_id=f"rad:{start}->{end}",
            upper_level_id=start,
            lower_level_id=end,
            wavelength_nm=wavelength,
            wavelength_medium="vacuum",
            wavelength_kind="ritz",
            einstein_a_s=a_s,
            source_id=MODEL_ID,
        )
        for start, end, wavelength, a_s in (
            (resonance, ground, 106.7, 1.3e8),
            (upper, resonance, 811.75, 3e7),
        )
    )
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=MODEL_ID,
            levels=levels,
            transitions=transitions,
            sources=(
                SourceRecord(
                    source_id=MODEL_ID,
                    source_version="1",
                    access_date=date(2027, 1, 2),
                    source_hash=f"sha256:{'0' * 64}",
                    license_status="unknown",
                ),
            ),
        ),
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
        processes=(
            KineticProcess(
                process_id="excitation",
                kind="excitation",
                quantity="maxwellian_rate",
                from_level_id=ground,
                to_level_id=upper,
                unit="m3/s",
                axis="electron_temperature_eV",
                grid_eV=(1.0, 4.0),
                values=(1e-16, 1e-16),
                source_id=MODEL_ID,
            ),
            KineticProcess(
                process_id="ionization",
                kind="ionization",
                quantity="maxwellian_rate",
                from_level_id=ground,
                to_level_id=ion,
                unit="m3/s",
                axis="electron_temperature_eV",
                grid_eV=(1.0, 4.0),
                values=(2e-16, 2e-16),
                source_id=MODEL_ID,
            ),
        ),
    )
    dataset_file = directory / "synthetic-dcms.json"
    content = dataset.model_dump_json().encode("utf-8")
    dataset_file.write_bytes(content)
    registry = cr_model_registry.load_registry()
    registry["models"].append(
        {
            "model_id": MODEL_ID,
            "version_label": "DCMS synthetic browser fixture",
            "role": "explicit_research_candidate",
            "scientific_meaning": "Synthetic software integration fixture only",
            "dataset_path": dataset_file.as_posix(),
            "dataset_sha256": hashlib.sha256(content).hexdigest(),
            "level_count": len(levels),
            "ar1_level_count": 3,
            "supported_modes": ["fixed_ne"],
            "temperature_bounds_eV": [2.0, 2.0],
            "state_roles": {"low_state_ids": [ground, resonance, upper]},
            "evidence_status": "synthetic_software_test_only",
        }
    )
    registry_file = directory / "test-cr-registry.json"
    registry_file.write_text(json.dumps(registry), encoding="utf-8")
    cr_model_registry.DEFAULT_REGISTRY_PATH = registry_file
    _install_dcms_joint_fixture(directory, registry_file)


def _install_dcms_joint_fixture(directory: Path, registry_file: Path) -> None:
    joint_id = "synthetic_dcms_joint_e2e"
    ground, ion = "ArI:T01", "ArII:T01"
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=joint_id,
            levels=(
                AtomicLevel(
                    level_id=ground, species="ArI", display_name="g",
                    energy_eV=0.0, degeneracy=1, source_id=joint_id,
                ),
                AtomicLevel(
                    level_id=ion, species="ArII", display_name="ion",
                    energy_eV=0.0, degeneracy=1, source_id=joint_id,
                ),
            ),
            transitions=(),
            sources=(
                SourceRecord(
                    source_id=joint_id, source_version="1", access_date=date(2027, 1, 2),
                    source_hash=f"sha256:{'0' * 64}", license_status="unknown",
                ),
            ),
        ),
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
        ),
        processes=(
            KineticProcess(
                process_id="iz", kind="ionization", quantity="maxwellian_rate",
                from_level_id=ground, to_level_id=ion, unit="m3/s",
                axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.5),
                values=(1.0e-15, 2.0e-15, 8.0e-15), source_id=joint_id,
            ),
            KineticProcess(
                process_id="rr", kind="recombination", recombination_mechanism="radiative",
                quantity="maxwellian_rate", from_level_id=ion, to_level_id=ground,
                unit="m3/s", axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.5),
                values=(2.0e-15, 2.0e-15, 2.0e-15), source_id=joint_id,
            ),
        ),
    )
    dataset_file = directory / "synthetic-dcms-joint.json"
    content = dataset.model_dump_json().encode("utf-8")
    dataset_file.write_bytes(content)
    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    registry["models"].append({
        "model_id": joint_id,
        "version_label": "DCMS joint synthetic browser fixture",
        "role": "explicit_research_candidate",
        "scientific_meaning": "Synthetic software integration fixture for dcms-global/2",
        "dataset_path": dataset_file.as_posix(),
        "dataset_sha256": hashlib.sha256(content).hexdigest(),
        "level_count": 2,
        "ar1_level_count": 1,
        "supported_modes": ["dcms_global_only"],
        "temperature_bounds_eV": [1.0, 4.5],
        "state_roles": {"low_state_ids": [ground]},
        "evidence_status": "synthetic_software_test_only",
    })
    registry_file.write_text(json.dumps(registry), encoding="utf-8")
