"""Read-only supplementary native-path figure; frozen numerical outputs stay unchanged."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_queue as queue
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.simulate.m1_simulation_job import _canonical


def render(source: Path, directory: Path) -> Path:
    source = source.resolve()
    payload, bindings = queue._saved_paths(source)
    bindings.append(
        dict(
            path=str(Path(__file__).resolve()),
            sha256=file_sha256(__file__),
            role="read_only_native_path_figure_renderer",
        )
    )
    sensitivity._protect_output(directory.absolute(), source, bindings)
    profiles = list(dict.fromkeys(r["profile_id"] for r in payload["records"]))
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    colors = dict(joint_shapes="#2563eb", fixed_shapes="#8b5cf6")
    with (
        np.load(source / "weak-direction-paths.npz", allow_pickle=False) as saved,
        plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}),
    ):
        fig, axes = plt.subplots(
            len(profiles),
            2,
            figsize=(13.6, 3.1 * len(profiles)),
            squeeze=False,
            layout="constrained",
        )
        for index, profile in enumerate(profiles):
            for row in (r for r in payload["records"] if r["profile_id"] == profile):
                good = [p for p in row["points"] if p["metrics"] is not None]
                x = [p["support_step"] for p in good]
                axes[index, 0].plot(
                    x,
                    [p["metrics"]["data_chi_square_change"] for p in good],
                    "o-",
                    color=colors[row["arm"]],
                    label=row["arm"] + " actual",
                )
                axes[index, 0].plot(
                    x,
                    [p["metrics"]["linear_residual_chi_square_change"] for p in good],
                    "--",
                    color=colors[row["arm"]],
                    label=row["arm"] + " tangent",
                )
                if row["arm"] != "joint_shapes":
                    continue
                step = payload["config"]["display_support_step"]
                di = payload["config"]["support_steps"].index(step)
                point = row["points"][di]
                right = axes[index, 1]
                right.set_title(f"{profile} / joint, t={step:g}", loc="left", color="#142b49")
                if point["metrics"] is None:
                    right.text(0.05, 0.5, point["status"], transform=right.transAxes)
                else:
                    prefix = row["array_prefix"]
                    edges = saved[prefix.split("_")[0] + "_pixel_edges_m"] * 1e9
                    right.stairs(
                        saved[prefix + "_weighted_changes"][di],
                        edges,
                        color=colors["joint_shapes"],
                        label="actual native change",
                    )
                    right.stairs(
                        saved[prefix + "_linear_weighted_changes"][di],
                        edges,
                        color="#64748b",
                        linestyle="--",
                        label="local tangent",
                    )
                    right.set_xlim(650, 950)
            axes[index, 0].set_title(profile + " / objective change", loc="left", color="#142b49")
            axes[index, 0].set_ylabel(r"$\Delta\chi^2$ (saved weights)")
            axes[index, 0].set_xlabel("Signed support-coordinate step t")
            axes[index, 1].set_ylabel(r"$\Delta$ prediction / saved sigma")
            axes[index, 1].set_xlabel("Air wavelength / nm (native pixels)")
            for axis in axes[index]:
                axis.grid(alpha=0.15)
                axis.legend(fontsize=8)
        fig.suptitle(
            "Saved-fit finite compensation: objectives and native spectral changes",
            color="#142b49",
            fontsize=15,
        )
        fig.supxlabel(
            "Fixed paths, bounds and weights; no optimization or confidence intervals.", fontsize=9
        )
        directory = directory.resolve()
        directory.mkdir(parents=True, exist_ok=False)
        figure = directory / "native-objectives-and-spectral-changes.png"
        fig.savefig(figure, dpi=150)
        plt.close(fig)
    check_sources(bindings)
    manifest: dict[str, Any] = dict(
        schema_version="1.0.0",
        method="read_only_native_finite_path_supplementary_figure",
        source_bindings=bindings,
        output_hashes={figure.name: file_sha256(figure)},
        new_forward_evaluation_count=0,
        new_optimizer_attempt_count=0,
        note="display-only layout; source numerical files and frozen images unchanged",
    )
    (directory / "figure.manifest.json").write_bytes(_canonical(manifest) + b"\n")
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(render(args.source, args.directory))


if __name__ == "__main__":
    main()
