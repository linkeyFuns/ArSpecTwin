"""Generate the M6 tiny software-contract artifact with deliberate synthetic failures."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from arspectwin import __version__
from arspectwin.simulate import (
    BatchForwardOutput,
    load_batch_run_config,
    run_configured_batch,
    write_batch_dataset,
)


def synthetic_forward(
    parameters: dict[str, float], rng: np.random.Generator
) -> BatchForwardOutput:
    """Toy function used only to exercise batch status and stochastic reproducibility."""

    value = parameters["synthetic_x"]
    if value > 0.85:
        raise ValueError("synthetic domain boundary: synthetic_x must not exceed 0.85")
    return BatchForwardOutput(values=np.array([value, 2.0 * value + rng.uniform(0.0, 0.01)]))


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    config_path = root / "configs" / "simulate" / "tiny_synthetic_contract_v0.1.0.yaml"
    output_directory = root / "reports" / "m6_tiny_synthetic_contract_v0.1.0"
    loaded = load_batch_run_config(config_path)
    updated_identity = loaded.config.model_copy(
        update={
            "input_identity": {
                **loaded.config.input_identity,
                "software_version": __version__,
            }
        }
    )
    bound = loaded.__class__(config=updated_identity, file_hash=loaded.file_hash, path=loaded.path)
    dataset = run_configured_batch(bound, synthetic_forward)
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
