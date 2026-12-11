"""Run the versioned external Ar II population adapter using the local NIST export."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.manifest import validate_source_manifest
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate import ar_ii_population as core
from arspectwin.simulate.scene import ArIISceneInput, SceneSource, SceneSpec, execute_scene

_ROOT = Path(__file__).resolve().parents[1]
_ATOMIC_MANIFEST = _ROOT / "data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml"
_INSTRUMENT_CONFIG = _ROOT / "configs/instruments/generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml"


def load_reference_snapshot() -> AtomicSnapshot:
    verified = validate_source_manifest(_ATOMIC_MANIFEST, data_root=_ROOT)
    manifest = verified.manifest
    if (
        manifest.species != "Ar II"
        or manifest.source_access_date is None
        or manifest.source_version is None
        or len(verified.checked_paths) != 1
    ):
        raise ValueError("expected one dated and versioned Ar II source")
    return snapshot_from_nist_asd_tsv(
        verified.checked_paths[0],
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=manifest.source_access_date,
        source_version=manifest.source_version,
        expected_sha256=manifest.artifacts[0].sha256,
        species="Ar II",
    )


def run(case: Path, expected_sha256: str, output: Path, gaussian_sigma_nm: float) -> None:
    atomic = load_reference_snapshot()
    state = core.load_ar_ii_external_population(case, atomic, expected_sha256=expected_sha256)
    instrument = load_general_spectrometer_config(_INSTRUMENT_CONFIG)
    edges = instrument.model.pixel_edges_m
    grid_size = int(np.ceil((edges[-1] - edges[0]) / 0.005e-9)) + 1
    scene = SceneSpec(
        run_id=uuid4().hex[:12], wavelength_medium=instrument.model.wavelength_medium,
        transfer="optically_thin", observation="array_expected_counts",
        evidence="simulation_assumption_only",
        sources=(
            SceneSource(role="atomic_manifest", sha256=file_sha256(_ATOMIC_MANIFEST)),
            SceneSource(role="population", sha256=state.file_sha256),
            SceneSource(role="instrument", sha256=instrument.file_hash),
        ),
    )
    result = execute_scene(scene, ArIISceneInput(
        atomic=atomic, state=state, instrument=instrument.config,
        wavelength_m=np.linspace(edges[0], edges[-1], grid_size),
        gaussian_sigma_m=gaussian_sigma_nm * 1e-9,
    )).native
    output.mkdir(parents=True, exist_ok=False)
    arrays = output / "arrays.npz"
    np.savez_compressed(
        arrays,
        wavelength_m=result.intrinsic.wavelength_m,
        spectral_density_W_m2_sr_m=result.intrinsic.spectral_density_W_m2_sr_m,
        pixel_edges_m=edges,
        expected_counts=result.detector.expected_linear_counts,
        saturated_mask=result.detector.saturated_mask,
    )
    report = {
        "schema_version": "ar-ii-external-detector/1",
        "evidence": result.evidence,
        "input_sha256": state.file_sha256,
        "upstream_sha256": (
            None if state.case.source_artifact is None else state.case.source_artifact.sha256
        ),
        "atomic_manifest_sha256": file_sha256(_ATOMIC_MANIFEST),
        "atomic_snapshot_sha256": state.case.atomic_snapshot_sha256,
        "instrument_config_sha256": instrument.file_hash,
        "core_code_sha256": file_sha256(Path(core.__file__)),
        "launcher_sha256": file_sha256(Path(__file__)),
        "arrays_sha256": file_sha256(arrays),
        "wavelength_medium": result.intrinsic.wavelength_medium.value,
        "gaussian_sigma_nm": gaussian_sigma_nm,
        "case_id": state.case.case_id,
        "inventory": asdict(state.inventory),
        "transition_ids": result.intrinsic.transition_ids,
        "line_radiances_W_m2_sr": result.intrinsic.integrated_line_radiance_W_m2_sr.tolist(),
        "throughput": result.detector.spectral_throughput_audit.manifest_record(),
    }
    (output / "result.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--sha256")
    parser.add_argument("--gaussian-sigma-nm", type=float)
    parser.add_argument("--show-snapshot", action="store_true")
    args = parser.parse_args()
    if args.show_snapshot:
        snapshot = load_reference_snapshot()
        print(snapshot.snapshot_id, core.ar_ii_atomic_snapshot_sha256(snapshot))
        return
    if None in (args.case, args.output, args.sha256, args.gaussian_sigma_nm):
        parser.error("case, output, --sha256 and --gaussian-sigma-nm are required")
    run(args.case, args.sha256, args.output, args.gaussian_sigma_nm)


if __name__ == "__main__":
    main()
