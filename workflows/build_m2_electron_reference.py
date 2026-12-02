"""One-shot Maxwellian reference averages; never a BOLSIG/E-N rate snapshot."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import scipy
import yaml

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import (
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics.electron_average import average_excitation_rate, maxwellian_reference
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "electron-average.manifest.json"
TEMPERATURES = tuple(float(t) for t in np.linspace(1, 5, 17))


def inspect(directory: Path) -> dict[str, Any]:
    """Check saved bytes and source identities without calculating rates again."""
    no_links(directory.absolute())
    root = directory.resolve()
    result = read_json(root / MANIFEST)
    if result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("reference manifest identity mismatch")
    actual = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat reference inventory required")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if result["directory"] != str(root) or actual != result["output_hashes"]:
        raise ValueError("reference inventory mismatch")
    for record in result["source_bindings"]:
        path = Path(record["path"])
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("reference source identity mismatch")
    return result


def build(
    raw: Path,
    atomic: Path,
    source_manifest: Path,
    output: Path,
    *,
    temperatures_eV: tuple[float, ...] = TEMPERATURES,
) -> dict[str, Any]:
    """Map local excitation data, compute two PDF grids, save only to a fresh directory."""
    started = perf_counter()
    for path in (raw, atomic, source_manifest, output):
        no_links(path.absolute())
    raw, atomic, source_manifest, root = (
        path.resolve() for path in (raw, atomic, source_manifest, output)
    )
    safe_output(root, [raw, atomic, source_manifest])
    if root.exists():
        raise FileExistsError(root)
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("output inside a frozen result directory is forbidden")
    temperatures = np.asarray(temperatures_eV, dtype=np.float64)
    if (
        temperatures.ndim != 1
        or temperatures.size == 0
        or not np.all(np.isfinite(temperatures))
        or np.any(temperatures <= 0)
        or np.any(np.diff(temperatures) <= 0)
    ):
        raise ValueError("positive finite increasing electron temperatures required")
    paths = [
        raw,
        atomic,
        source_manifest,
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/electron_average.py",
        WORKSPACE / "src/arspectwin/atomic/lxcat.py",
        WORKSPACE / "src/arspectwin/atomic/io.py",
        WORKSPACE / "src/arspectwin/schemas.py",
    ]
    bindings = [pin(path) for path in paths]
    metadata = yaml.safe_load(source_manifest.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("source manifest must be a mapping")
    if metadata["raw_artifact"]["sha256"] != pin(raw)["sha256"].removeprefix("sha256:"):
        raise ValueError("cross-section raw identity mismatch")
    dataset = parse_lxcat_cross_sections(raw.read_text(encoding="utf-8"))
    declared_name = str(metadata["source"]["database"])
    if dataset.database_name.removesuffix(" database") != declared_name.removesuffix(" database"):
        raise ValueError("contributor database identity mismatch")
    snapshot = load_atomic_snapshot(atomic).snapshot
    mapped = map_ground_excitation_to_atomic_levels(dataset, snapshot, tolerance_eV=0.01)
    if not mapped:
        raise ValueError("at least one uniquely mapped ground-excitation process required")
    rows: list[dict[str, Any]] = []
    distributions = []
    max_grid_change = 0.0
    for temperature in temperatures:
        coarse = maxwellian_reference(
            float(temperature), max_energy_eV=40 * temperature, points=2001
        )
        fine = maxwellian_reference(float(temperature), max_energy_eV=40 * temperature, points=4001)
        distributions.append(fine)
        for process in mapped:
            a = average_excitation_rate(process, coarse)
            b = average_excitation_rate(process, fine)
            if b.rate_coefficient_m3_s <= 0:
                raise ValueError("underflowed or zero reference rate; no log-table fabrication")
            change = abs(a.rate_coefficient_m3_s / b.rate_coefficient_m3_s - 1)
            max_grid_change = max(max_grid_change, change)
            rows.append(
                dict(
                    process_id=process.process_id,
                    atomic_level_id=process.atomic_level_id,
                    process_group=process.process_group,
                    threshold_eV=process.threshold_eV,
                    electron_temperature_eV=float(temperature),
                    rate_coefficient_m3_s=b.rate_coefficient_m3_s,
                    coarse_rate_coefficient_m3_s=a.rate_coefficient_m3_s,
                    relative_grid_change=change,
                    represented_probability=b.represented_probability,
                    uncovered_probability=b.uncovered_probability,
                    integration_min_eV=b.integration_min_eV,
                    integration_max_eV=b.integration_max_eV,
                )
            )
    result = dict(
        schema_version="1.0.0",
        model="assumed_Maxwellian_reference_not_BOLSIG",
        rate_axis="electron_temperature_eV",
        rate_unit="m3/s",
        reduced_field_Td=None,
        energy_pdf_unit="1/eV",
        cross_section_unit="m2",
        EEDF_points=[2001, 4001],
        EEDF_upper_bound_over_temperature=40,
        normalization_tolerance=1e-6,
        max_uncovered_probability=1e-6,
        tail_rate_error_bounded=False,
        sigma_interpolation="piecewise_linear; zero below threshold; no high-energy extrapolation",
        atomic_snapshot_id=snapshot.snapshot_id,
        mapping_tolerance_eV=0.01,
        source_database=dataset.database_name,
        retrieval_date=str(metadata["source"]["retrieval_date"]),
        rights=metadata["rights"],
        original_review_status=metadata["review_status"],
        human_review_granted=False,
        promoted_to_default=False,
        CR_population_solved=False,
        software_versions=dict(numpy=np.__version__, scipy=scipy.__version__),
        maximum_relative_grid_change=max_grid_change,
        processes=[
            dict(
                process_id=p.process_id,
                atomic_level_id=p.atomic_level_id,
                process_group=p.process_group,
                threshold_eV=p.threshold_eV,
                tabulation_min_eV=p.energy_eV[0],
                tabulation_max_eV=p.energy_eV[-1],
                samples=len(p.energy_eV),
            )
            for p in mapped
        ],
        rows=rows,
    )
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            raise ValueError("source changed while calculating reference")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        rate_averages=len(rows) * 2,
        CR_solves=0,
        fits=0,
        model="assumed_Maxwellian_reference_not_BOLSIG",
        promoted_to_default=False,
    )
    try:
        atomic_json(root / "reference-rates.json", result)
        with (root / "rate-coefficients.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        np.savez_compressed(
            root / "energy-distributions.npz",
            temperature_eV=temperatures,
            energy_eV=np.array([d.energy_eV for d in distributions]),
            probability_per_eV=np.array([d.probability_per_eV for d in distributions]),
            omitted_probability=np.array([d.omitted_probability for d in distributions]),
        )
        fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
        for axis, group, title in (
            (axes[0, 0], "electron_ground_to_4s", "Ground-to-4s excitation"),
            (axes[0, 1], "electron_ground_to_4p", "Ground-to-4p excitation"),
        ):
            for process in mapped:
                if process.process_group != group:
                    continue
                values = [
                    r["rate_coefficient_m3_s"]
                    for r in rows
                    if r["process_id"] == process.process_id
                ]
                axis.semilogy(temperatures, values, label=f"threshold {process.threshold_eV:g} eV")
            axis.set(
                xlabel="Assumed electron temperature / eV",
                ylabel="Rate coefficient / m$^3$ s$^{-1}$",
                title=title,
            )
            if axis.lines:
                axis.legend(fontsize=7, ncols=2)
        for index in sorted({0, len(distributions) // 2, len(distributions) - 1}):
            d = distributions[index]
            axes[1, 0].plot(d.energy_eV, d.probability_per_eV, label=f"{temperatures[index]:g} eV")
        axes[1, 0].set(
            xlim=(0, 35),
            xlabel="Electron energy / eV",
            ylabel="Energy PDF / eV$^{-1}$",
            title="Assumed Maxwellian PDFs (not EEPFs)",
        )
        axes[1, 0].legend()
        axes[1, 1].plot(
            temperatures,
            [
                max(r["relative_grid_change"] for r in rows if r["electron_temperature_eV"] == t)
                for t in temperatures
            ],
            marker="o",
            markersize=3,
            color="#34576F",
        )
        axes[1, 1].set(
            xlabel="Assumed electron temperature / eV",
            ylabel="Max |k(2001)/k(4001)-1|",
            title="Grid comparison, not physical uncertainty",
        )
        for axis in axes.flat:
            axis.grid(alpha=0.2)
        fig.suptitle(
            "Puech Ar cross sections: Maxwellian reference averages, no CR solve", fontsize=13
        )
        for extension in ("png", "svg"):
            fig.savefig(root / f"rate-reference.{extension}", dpi=170)
        plt.close(fig)
        for language in ("zh", "en"):
            note = (
                "# Maxwellian参考速率\n\n真实截面、假设分布；不是BOLSIG+输出、E/N速率或CR布居。"
                "不外推截面、不自动归一化，尾部概率不是速率误差上界。\n\n"
                if language == "zh"
                else "# Maxwellian reference rates\n\n"
                "Real cross sections with assumed PDFs; not BOLSIG+, "
                "E/N rates or CR populations. No sigma extrapolation or PDF renormalization. "
                "Tail probability is not a rate-error bound.\n\n"
            )
            note += (
                f"Processes: {len(mapped)}; temperatures: {len(temperatures)}; "
                f"averages: {2 * len(rows)}.\n\n"
            )
            note += "![Reference rates and numerical diagnostics](rate-reference.png)\n\n"
            note += "[Rates](rate-coefficients.csv) / [Metadata](reference-rates.json)\n"
            with (root / f"results.{language}.md").open("x", encoding="utf-8") as stream:
                stream.write(note)
        manifest.update(status="completed")
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            manifest.update(
                status="failed", error=dict(type="SourceIdentityChanged", message=record["path"])
            )
    manifest["duration_s"] = perf_counter() - started
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.is_file()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    return inspect(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--raw", type=Path, default=WORKSPACE / "data/raw/lxcat_puech_ar_complete_20260911.txt"
    )
    parser.add_argument(
        "--atomic",
        type=Path,
        default=WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
    )
    parser.add_argument(
        "--source-manifest",
        type=Path,
        default=WORKSPACE / "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
    )
    args = parser.parse_args()
    result = build(args.raw, args.atomic, args.source_manifest, args.output)
    print(
        json.dumps(
            {k: result[k] for k in ("status", "directory", "duration_s", "error")},
            ensure_ascii=False,
        )
    )
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
