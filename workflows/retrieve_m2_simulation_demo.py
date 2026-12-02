"""Retrieve a saved simulation with existing templates, using observed counts only."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.infer.m2_demo_observations import (
    OBSERVATION_FIELDS,
    extract_observed_frames,
    require_matching_spectrum_contract,
)
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_simulation_jobs import verified_demo
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "reports/m2_full_pixel_library_20261023_v0.1.0"
APERTURES = ROOT / "reports/m2_multiexposure_retrieval_20261023_v0.1.0/retrieval-inputs.npz"


def checked_library(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    no_links(root)
    path = root / "full-library.manifest.json"
    value = read_json(path)
    if value.get("status") != "completed" or value.get("content_sha256") != digest(
        {k: v for k, v in value.items() if k != "content_sha256"}
    ):
        raise ValueError("completed intact candidate library required")
    inventory = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat candidate library required")
        if p != path:
            inventory[p.name] = pin(p)["sha256"]
    if inventory != value["output_hashes"]:
        raise ValueError("candidate library inventory changed")
    sources = merge_sources(
        [pin(path), *value["source_bindings"], *(pin(p) for p in root.iterdir())]
    )
    parallel_check(sources)
    return value, sources


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def retrieve(
    job: Path, output: Path, library: Path = LIBRARY, apertures: Path = APERTURES
) -> dict[str, Any]:
    start = perf_counter()
    for path in (job, output, library, apertures):
        no_links(path.absolute())
    job, root, library, apertures = (p.resolve() for p in (job, output, library, apertures))
    safe_output(root, [job, library, apertures.parent])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output must not be inside frozen artifacts")
    demo = verified_demo(job)
    lm, sources = checked_library(library)
    if not any(r["path"] == str(apertures) for r in sources):
        raise ValueError("line apertures must be bound by the candidate library")
    observed_request = PopulationSpectrumRequest.model_validate(
        read_json(job / "request.snapshot.json")["spectrum_request"]
    )
    library_request = PopulationSpectrumRequest.model_validate(
        read_json(library / "request.snapshot.json")["spectrum_request"]
    )
    require_matching_spectrum_contract(
        observed_request.model_dump(mode="json"), library_request.model_dump(mode="json")
    )
    model = library_request.instrument.to_model()
    with np.load(library / "pixel-library.npz", allow_pickle=False) as saved:
        ids = tuple(str(v) for v in saved["candidate_ids"])
        pixels = saved["pixel_centers_m"].copy()
        rates = saved["source_rate_counts_s"].copy()
    with np.load(job / "spectra.npz", allow_pickle=False) as saved:
        frames = extract_observed_frames(
            {key: saved[key] for key in OBSERVATION_FIELDS}, model, pixels
        )
    with np.load(apertures, allow_pickle=False) as saved:
        if not np.array_equal(saved["pixel_centers_m"], pixels):
            raise ValueError("aperture and library coordinates differ")
        aperture = saved["ten_line_mask"].copy()
    with (library / "library.csv").open(encoding="utf-8", newline="") as stream:
        labels = list(csv.DictReader(stream))
    if tuple(r["candidate_id"] for r in labels) != ids:
        raise ValueError("candidate labels and rate rows differ")
    sources = merge_sources(
        [
            *sources,
            *demo["source_bindings"],
            *(pin(p) for p in job.iterdir()),
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/infer/m2_demo_observations.py"),
            pin(ROOT / "src/arspectwin/infer/m2_multiexposure_library.py"),
        ]
    )
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(status="running", created_utc=now(), error=None)
    atomic_json(root / "retrieval.state.json", state)
    try:
        result = rank_multiexposure_counts(
            frames.observed_counts,
            frames.exposures_s,
            rates,
            ids,
            model,
            aperture,
            valid_mask=frames.valid_mask,
        )
        by_id = {r["candidate_id"]: r for r in labels}
        ranked = [dict(by_id[fit.candidate_id], **asdict(fit)) for fit in result.candidates]
        temperatures: list[dict[str, Any]] = []
        for row in ranked:
            if not any(r["temperature_eV"] == row["temperature_eV"] for r in temperatures):
                temperatures.append(dict(row))
        for index, row in enumerate(temperatures, 1):
            row["temperature_rank"] = index
        best = result.candidates[0]
        rate = rates[ids.index(best.candidate_id)]
        times = frames.exposures_s[:, None]
        signal = times * rate[None, :] * best.brightness_scale
        dark = times * model.dark_rate_counts_s
        predicted = signal + dark
        usable = np.stack([detector_count_fit_mask(v, model) for v in frames.observed_counts])
        usable &= frames.valid_mask & aperture[None, :]
        sigma = detector_count_standard_deviation_counts(frames.observed_counts.ravel(), model)
        sigma = sigma.reshape(frames.observed_counts.shape)
        residual = (frames.observed_counts - dark) - signal
        reconstructed_sse = float(np.sum(residual[usable] ** 2 / sigma[usable] ** 2))
        if reconstructed_sse != best.weighted_sse:
            raise ValueError("saved residual does not reconstruct the original ranking score")
        write_csv(root / "candidate-rankings.csv", ranked)
        write_csv(root / "temperature-rankings.csv", temperatures)
        np.savez_compressed(
            root / "retrieval.npz",
            observed_counts=frames.observed_counts,
            exposures_s=frames.exposures_s,
            pixel_centers_m=pixels,
            predicted_counts=predicted,
            residual_counts=residual,
            observed_sigma_counts=sigma,
            usable_mask=usable,
            aperture_mask=aperture,
        )
        parameters = dict(
            selected_candidate=ranked[0],
            usable_measurements=result.usable_measurements,
            unique_usable_pixels=result.unique_usable_pixels,
            reconstructed_sse=reconstructed_sse,
            units=dict(temperature_eV="eV", density_m3="m^-3", beta_1s4="1", beta_1s2="1"),
        )
        atomic_json(root / "parameters.json", parameters)
        fig, axes = plt.subplots(
            len(frames.exposures_s),
            2,
            figsize=(11, 3.2 * len(frames.exposures_s)),
            squeeze=False,
            layout="constrained",
        )
        for i, time in enumerate(frames.exposures_s):
            axes[i, 0].plot(pixels * 1e9, frames.observed_counts[i], lw=0.65, label="Observed ADC")
            axes[i, 0].plot(pixels * 1e9, predicted[i], lw=0.8, label="Selected template fit")
            axes[i, 0].set(title=f"Exposure {time:g} s", ylabel="Counts / pixel")
            axes[i, 0].legend(fontsize=8)
            axes[i, 1].plot(
                pixels * 1e9, np.where(usable[i], residual[i] / sigma[i], np.nan), lw=0.7
            )
            axes[i, 1].set(title="Used ten-line windows only", ylabel="(Observed - fit) / sigma")
            for ax in axes[i]:
                ax.set_xlabel("Air wavelength / nm")
        for extension in ("png", "svg"):
            fig.savefig(root / f"retrieval.{extension}", dpi=160)
        plt.close(fig)
        # Truth is read only after all scores and fitted arrays have been finalized.
        reference = demo["input_config"]
        summary = dict(
            status="completed",
            source_job=str(job),
            candidate_library=str(library),
            job_content_sha256=demo["content_sha256"],
            library_content_sha256=lm["content_sha256"],
            observation_fields=list(OBSERVATION_FIELDS),
            observed_only_weights=True,
            selected=ranked[0],
            temperature_ranking=temperatures,
            synthetic_reference_after_ranking=reference,
            usable_measurements=result.usable_measurements,
            unique_usable_pixels=result.unique_usable_pixels,
            retrieval_calls=1,
            candidate_fits=len(ids),
            population_solves=0,
            new_full_forwards=0,
            random_noise_frames=0,
            new_rate_averages=0,
            duration_s=perf_counter() - start,
        )
        atomic_json(root / "summary.json", summary)
        for lang in ("zh", "en"):
            title = (
                "保存模拟任务的多曝光检索"
                if lang == "zh"
                else "Multi-exposure retrieval of a saved simulation"
            )
            note = (
                "仅使用ADC、曝光和像素坐标；掩码/权重由观测与合法仪器信息确定。"
                "真值仅在排序完成后核对。有限库每Te最低SSE不是概率，局部相似模板和自由亮度可补偿ne/β；"
                "所选格点参数不保证唯一或实验精度。库含数学零β边界。\n\n"
                if lang == "zh"
                else "Only ADC/exposures/pixel coordinates enter retrieval; "
                "masks/weights use observations "
                "and instrument information. Truth is inspected after ranking only. Per-Te minimum "
                "finite-library SSE is not probability; template/brightness compensation limits "
                "unique ne/beta recovery. No experimental precision claim. Zero-beta candidates "
                "are mathematical boundaries.\n\n"
            )
            lines = [
                "# " + title,
                "",
                note,
                f"Selected: {best.candidate_id}; Te={ranked[0]['temperature_eV']} eV; "
                f"SSE={best.weighted_sse:.9g}; measurements={result.usable_measurements}.",
                "",
                "| Te/eV | best candidate | weighted SSE | brightness |",
                "|---:|---|---:|---:|",
            ]
            lines += [
                f"| {r['temperature_eV']} | {r['candidate_id']} | {r['weighted_sse']:.9g} | "
                f"{r['brightness_scale']:.7g} |"
                for r in temperatures
            ]
            lines += [
                "",
                "![Observed and fitted counts](retrieval.png)",
                "",
                "[Parameters](parameters.json) · [Summary](summary.json) · "
                "[All candidates](candidate-rankings.csv) · [Arrays](retrieval.npz)",
            ]
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
                stream.write("\n".join(lines) + "\n")
        parallel_check(sources)
        value = dict(
            summary,
            source_bindings=sources,
            output_hashes={
                p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != "retrieval.state.json"
            },
        )
        value["content_sha256"] = digest(value)
        atomic_json(root / "retrieval.manifest.json", value)
        state.update(status="completed", content_sha256=value["content_sha256"])
        return value
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        atomic_json(root / "retrieval.state.json", state)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--library", type=Path, default=LIBRARY)
    parser.add_argument("--apertures", type=Path, default=APERTURES)
    args = parser.parse_args()
    result = retrieve(args.job, args.output, args.library, args.apertures)
    print(
        canonical(
            {
                k: result[k]
                for k in (
                    "status",
                    "selected",
                    "usable_measurements",
                    "candidate_fits",
                    "population_solves",
                    "new_full_forwards",
                )
            }
        ).decode(),
        flush=True,
    )


if __name__ == "__main__":
    main()
