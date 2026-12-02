"""Generate the provenance-bound M1 debug batch through the generic spectrometer."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate import (
    M1BatchContext,
    load_batch_run_config,
    make_m1_batch_forward,
    run_configured_batch,
    validate_m1_batch_input_identity,
    write_batch_dataset,
)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="configs/simulate/ar_i_m1_debug_assumption_v0.1.0.yaml",
        help="Batch configuration path, relative to the repository root unless absolute.",
    )
    parser.add_argument(
        "--output-directory",
        default="reports/m6_ar_i_m1_debug_assumption_v0.1.0",
        help="Artifact directory, relative to the repository root unless absolute.",
    )
    return parser.parse_args()


def _repo_path(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def main() -> None:
    arguments = _arguments()
    root = Path(__file__).resolve().parents[1]
    atomic_path = (
        root / "data" / "processed" / "ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
    )
    selection_path = root / "configs" / "models" / "ar_i_m0_line_selection_v0.1.0.yaml"
    instrument_path = root / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
    batch_path = _repo_path(root, str(arguments.config))
    output_directory = _repo_path(root, str(arguments.output_directory))

    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    instrument = load_general_spectrometer_config(instrument_path)
    context = M1BatchContext(
        atomic_snapshot=atomic.snapshot,
        transitions=match_line_selection(atomic.snapshot, selection),
        instrument=instrument.model,
        source_wavelength_m=np.linspace(200e-9, 1100e-9, 45_001),
        atomic_snapshot_file_sha256=atomic.file_hash,
        line_selection_id=selection.selection_id,
        line_selection_file_sha256=file_sha256(selection_path),
        instrument_config_sha256=instrument.file_hash,
        intrinsic_lorentz_hwhm_m=0.0,
        stochastic_detector=True,
    )
    loaded_batch = load_batch_run_config(batch_path)
    validate_m1_batch_input_identity(context, loaded_batch.config.input_identity)
    dataset = run_configured_batch(loaded_batch, make_m1_batch_forward(context))
    written = write_batch_dataset(dataset, output_directory)
    status_counts = {
        status: sum(record.status.value == status for record in dataset.records)
        for status in ("success", "qc_failed", "model_failed")
    }
    print(written.data_card_path)
    print(written.manifest_path)
    print(written.arrays_path)
    print(f"content sha256: {dataset.content_sha256}")
    print(f"status counts: {status_counts}")


if __name__ == "__main__":
    main()
