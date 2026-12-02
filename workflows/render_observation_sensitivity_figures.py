"""Render legible saved sensitivity signatures without changing frozen numerical outputs."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_observation_sensitivity as study
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.simulate.m1_simulation_job import _canonical


def render_saved_signatures(source: Path, directory: Path) -> Path:
    source = source.resolve()
    path = source / study.MANIFEST
    payload = study._read(path)
    if payload["method"] != study.METHOD:
        raise ValueError("saved sensitivity manifest required")
    bindings = [
        *payload["source_bindings"],
        dict(path=str(path), sha256=file_sha256(path), role="saved_sensitivity_manifest"),
        dict(
            path=str(Path(__file__).resolve()),
            sha256=file_sha256(__file__),
            role="signature_figure_renderer",
        ),
    ]
    check_sources(bindings)
    for name, digest in payload["output_hashes"].items():
        if Path(name).name != name or file_sha256(source / name) != digest:
            raise ValueError("saved sensitivity output identity mismatch")
    study._protect_output(directory.absolute(), source, bindings)
    rows = [row for row in payload["records"] if row["arm"] == "joint_shapes"]
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    labels = (r"$T_{\rm exc}$", r"$N_{\rm upper}$", r"$\sigma$", "$B$", "$r$", "$b$")
    with plt.rc_context({"font.size": 11}):
        fig, axes = plt.subplots(
            1, len(rows), figsize=(16, 5.6), squeeze=False, layout="constrained"
        )
        last = None
        for axis, row in zip(axes[0], rows, strict=True):
            axis.set_title(row["profile_id"], loc="left", color="#142b49", fontsize=13)
            if row["status"] != "accepted":
                axis.text(0.1, 0.5, row["status"], transform=axis.transAxes)
                continue
            matrix = np.asarray(row["metrics"]["column_cosines"], dtype=float)
            if matrix.shape != (6, 6):
                raise ValueError("joint six-column signature matrix required")
            last = axis.imshow(matrix, cmap="RdBu_r", vmin=-1, vmax=1)
            axis.set_xticks(range(6), labels, rotation=45, ha="right")
            axis.set_yticks(range(6), labels)
            axis.set_xlabel("Support-scaled parameter direction")
        if last is not None:
            fig.colorbar(last, ax=axes.ravel().tolist(), shrink=0.74, label="Column cosine")
        fig.suptitle(
            "Weighted spectral-signature similarity (not parameter correlation)",
            color="#142b49",
            fontsize=16,
        )
        directory = directory.resolve()
        directory.mkdir(parents=True, exist_ok=False)
        figure = directory / "spectral-signature-cosines.png"
        fig.savefig(figure, dpi=150)
        plt.close(fig)
    check_sources(bindings)
    (directory / "figure.manifest.json").write_bytes(
        _canonical(
            dict(
                schema_version="1.0.0",
                method="read_only_saved_derivative_signature_figure",
                source_bindings=bindings,
                output_hashes={figure.name: file_sha256(figure)},
                new_forward_evaluation_count=0,
                new_optimizer_attempt_count=0,
                note="separate legible figure; frozen numerical report and images unchanged",
            )
        )
        + b"\n"
    )
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(render_saved_signatures(args.source, args.directory))


if __name__ == "__main__":
    main()
