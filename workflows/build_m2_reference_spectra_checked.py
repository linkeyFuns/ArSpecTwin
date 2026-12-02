"""Per-branch-checked successor of the frozen stage154 reference workflow."""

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
import yaml

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import Transition
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    PopulationSpectrumResult,
    simulate_population_spectrum,
)
from workflows import build_m2_maxwellian_network as network

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "population-spectrum.manifest.json"


def inspect(directory: Path) -> dict[str, Any]:
    """Validate saved bytes/sources without spectrum or kinetic replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    result = read_json(root / MANIFEST)
    if result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("spectrum manifest identity mismatch")
    actual = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat spectrum inventory required")
        if p.name != MANIFEST:
            actual[p.name] = pin(p)["sha256"]
    if result["directory"] != str(root) or actual != result["output_hashes"]:
        raise ValueError("spectrum inventory mismatch")
    for record in result["source_bindings"]:
        p = Path(record["path"])
        no_links(p)
        if pin(p)["sha256"] != record["sha256"]:
            raise ValueError("spectrum source identity mismatch")
    return result


def _plot(
    root: Path,
    results: list[PopulationSpectrumResult],
    cases: list[dict[str, Any]],
    transitions: tuple[Transition, ...],
    request: PopulationSpectrumRequest,
) -> None:
    densities = sorted({c["electron_density_m3"] for c in cases})
    selected = [
        i for i, c in enumerate(cases) if c["electron_density_m3"] == densities[len(densities) // 2]
    ]
    colors = ["#34576F", "#D17B34", "#599C9A"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    source_peak = max(
        float(results[i].source_spectral_density_W_m2_sr_m.max()) * 1e-9 for i in selected
    )
    count_peak = max(float(results[i].observation.expected_linear_counts.max()) for i in selected)
    for n, i in enumerate(selected):
        output = results[i]
        label = f"Te={cases[i]['electron_temperature_eV']:g} eV"
        color = colors[n % len(colors)]
        axes[0, 0].plot(
            output.source_wavelength_m * 1e9,
            output.source_spectral_density_W_m2_sr_m * 1e-9,
            color=color,
            label=label,
        )
        axes[0, 1].plot(
            output.observation.pixel_centers_m * 1e9,
            output.observation.expected_linear_counts,
            color=color,
            label=label,
        )
    axes[0, 0].set(
        xlabel=f"{request.instrument.wavelength_medium.value.capitalize()} wavelength / nm",
        ylabel="Radiance density / W m$^{-2}$ sr$^{-1}$ nm$^{-1}$",
        yscale="log",
        ylim=(max(source_peak * 1e-8, 1e-300), max(source_peak * 2, 1e-299)),
        title=f"Intrinsic source: all{len(transitions)} candidate branches",
    )
    axes[0, 1].set(
        xlabel="Detector wavelength / nm",
        ylabel="Expected counts per pixel, including dark",
        yscale="log",
        ylim=(max(count_peak * 1e-8, 1e-300), max(count_peak * 2, 1e-299)),
        title="Generic ILSF + native pixel integration, no noise draw",
    )
    for axis in axes[0]:
        axis.legend(fontsize=8)
    middle = selected[len(selected) // 2]
    output = results[middle]
    centers = np.array([t.wavelength_nm for t in transitions])
    allowed = np.flatnonzero(
        (centers >= request.instrument.wavelength_min_nm)
        & (centers <= request.instrument.wavelength_max_nm)
    )
    if allowed.size:
        choice = int(allowed[np.argmin(abs(centers[allowed] - 912.3))])
        center = centers[choice]
        source_mask = abs(output.source_wavelength_m * 1e9 - center) < 0.5
        pixel_mask = abs(output.observation.pixel_centers_m * 1e9 - center) < 0.5
        source = output.source_spectral_density_W_m2_sr_m[source_mask]
        signal = (
            output.observation.expected_linear_counts[pixel_mask]
            - request.instrument.dark_rate_counts_s * request.instrument.exposure_s
        )
        axes[1, 0].plot(
            output.source_wavelength_m[source_mask] * 1e9,
            source / max(float(source.max(initial=0)), np.finfo(float).tiny),
            label="Intrinsic, own peak=1",
        )
        axes[1, 0].plot(
            output.observation.pixel_centers_m[pixel_mask] * 1e9,
            signal / max(float(signal.max(initial=0)), np.finfo(float).tiny),
            "o-",
            markersize=3,
            label="Pixel signal, own peak=1",
        )
        axes[1, 0].set(
            xlabel="Wavelength / nm",
            ylabel="Separately peak-normalized shape",
            title=f"Line-shape view near{center:.4f} nm; not an area comparison",
        )
        axes[1, 0].legend(fontsize=7)
        if not pixel_mask.any():
            axes[1, 0].text(
                0.02, 0.05, "No pixel centers in this zoom", transform=axes[1, 0].transAxes
            )
    strongest = np.argsort(output.integrated_line_radiance_W_m2_sr)[-min(9, len(transitions)) :]
    strongest = strongest[np.argsort(centers[strongest])]
    for n, i in enumerate(selected):
        width = 0.8 / len(selected)
        axes[1, 1].bar(
            np.arange(len(strongest)) + (n - (len(selected) - 1) / 2) * width,
            results[i].integrated_line_radiance_W_m2_sr[strongest],
            width=width,
            color=colors[n % len(colors)],
            label=f"{cases[i]['electron_temperature_eV']:g} eV",
        )
    axes[1, 1].set(
        xticks=range(len(strongest)),
        xticklabels=[f"{centers[j]:.2f}" for j in strongest],
        xlabel="Selected strong branches / nm",
        ylabel="Line radiance / W m$^{-2}$ sr$^{-1}$",
        yscale="log",
        title="Analytic integrated line radiances, not peak heights",
    )
    axes[1, 1].tick_params(axis="x", rotation=45, labelsize=8)
    axes[1, 1].legend(fontsize=7)
    for axis in axes.flat:
        axis.grid(alpha=0.18)
    fig.suptitle(
        f"Restricted Maxwellian Ar reference spectra; "
        f"ne={densities[len(densities) // 2]:g} m^-3; imposed optically thin",
        fontsize=12,
    )
    for extension in ("png", "svg"):
        fig.savefig(root / f"spectra.{extension}", dpi=170)
    plt.close(fig)


def build(
    network_directory: Path, atomic_path: Path, config_path: Path, output: Path
) -> dict[str, Any]:
    started = perf_counter()
    for p in (network_directory, atomic_path, config_path, output):
        no_links(p.absolute())
    parent_dir, atomic_path, config_path, root = (
        p.resolve() for p in (network_directory, atomic_path, config_path, output)
    )
    safe_output(root, [parent_dir, atomic_path, config_path])
    if root.exists():
        raise FileExistsError(root)
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    parent = network.inspect(parent_dir)
    data = read_json(parent_dir / "network-reference.json")
    if (
        parent["status"] != "completed"
        or data["distribution_model"] != "Maxwellian"
        or data["model"] != "restricted_electron_pairs_and_4p4s_radiation_reference"
        or data["complete_physical_4s_closure"] is not False
    ):
        raise ValueError("completed restricted Maxwellian population reference required")
    request = PopulationSpectrumRequest.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    atomic = load_atomic_snapshot(atomic_path).snapshot
    matches = [r for r in parent["source_bindings"] if Path(r["path"]).resolve() == atomic_path]
    if (
        len(matches) != 1
        or matches[0]["sha256"] != pin(atomic_path)["sha256"]
        or atomic.snapshot_id != data["atomic_snapshot_id"]
    ):
        raise ValueError("atomic snapshot identity is not bound to population source")
    with np.load(parent_dir / "network-arrays.npz", allow_pickle=False) as z:
        state_ids = tuple(str(s) for s in z["state_ids"])
        fractions = np.array(z["population_fraction"], dtype=np.float64, copy=True)
        temperatures = np.array(z["electron_temperature_eV"], copy=True)
        densities = np.array(z["electron_density_m3"], copy=True)
    cases = data["cases"]
    if (
        state_ids != tuple(data["state_ids"])
        or fractions.shape != (len(cases), len(state_ids))
        or not cases
        or any(c["case_index"] != i for i, c in enumerate(cases))
        or not np.array_equal(temperatures, [c["electron_temperature_eV"] for c in cases])
        or not np.array_equal(densities, [c["electron_density_m3"] for c in cases])
    ):
        raise ValueError("saved population case/state inventory mismatch")
    grid_size = (
        int(np.ceil((request.source_max_nm - request.source_min_nm) / request.source_step_nm)) + 1
    )
    if len(cases) * grid_size > 10_000_000:
        raise ValueError("reference batch exceeds10000000 stored source samples")
    paths = [
        *(Path(r["path"]) for r in parent["source_bindings"]),
        *parent_dir.iterdir(),
        config_path,
        Path(__file__),
        WORKSPACE / "src/arspectwin/simulate/m2_population_spectrum.py",
        WORKSPACE / "src/arspectwin/simulate/m2_population_spectrum_checked.py",
        *(
            WORKSPACE / f"src/arspectwin/{name}"
            for name in (
                "spectra/lines.py",
                "instrument/general.py",
                "instrument/config.py",
                "instrument/throughput.py",
                "instrument/detector.py",
                "instrument/ilsf_accuracy.py",
            )
        ),
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        spectrum_attempts=0,
        completed_spectra=0,
        instrument_forward_calls=0,
        new_CR_solves=0,
        new_rate_averages=0,
        random_noise_draws=0,
        fits=0,
    )
    results = []
    rows = []
    line_rows = []
    try:
        atomic_json(root / "request.snapshot.json", request.model_dump(mode="json"))
        for i, case in enumerate(cases):
            manifest["spectrum_attempts"] += 1
            result = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=state_ids,
                population_fraction=fractions[i],
                request=request,
            )
            manifest["completed_spectra"] += 1
            manifest["instrument_forward_calls"] += 1
            results.append(result)
            rows.append(
                dict(
                    case_index=i,
                    electron_temperature_eV=case["electron_temperature_eV"],
                    electron_density_m3=case["electron_density_m3"],
                    **result.diagnostics,
                )
            )
            for j, t in enumerate(atomic.transitions):
                line_rows.append(
                    dict(
                        case_index=i,
                        transition_id=t.transition_id,
                        upper_level_id=t.upper_level_id,
                        lower_level_id=t.lower_level_id,
                        wavelength_nm=t.wavelength_nm,
                        wavelength_medium=t.wavelength_medium.value,
                        photon_energy_J=float(result.photon_energy_J[j]),
                        upper_population_m3=float(
                            fractions[i, state_ids.index(t.upper_level_id)]
                            * request.total_argon_density_m3
                        ),
                        line_center_in_detector_window=request.instrument.wavelength_min_nm
                        <= t.wavelength_nm
                        <= request.instrument.wavelength_max_nm,
                        integrated_line_radiance_W_m2_sr=float(
                            result.integrated_line_radiance_W_m2_sr[j]
                        ),
                    )
                )
        atomic_json(
            root / "spectrum-reference.json",
            dict(
                schema_version="1.0.0",
                model="restricted_Maxwellian_population_to_optically_thin_spectrum",
                complete_physical_4s_closure=False,
                optically_thin_imposed_not_verified=True,
                photon_energy_convention="atomic_level_difference",
                population_source_directory=str(parent_dir),
                simulation_assumption_only=True,
                instrument_calibrated=False,
                default_promoted=False,
                absolute_scale_assumed_not_measured=True,
                rights=data["rights"],
                human_review_granted=False,
                omitted_mechanisms=data["omitted_mechanisms"],
                cases=rows,
            ),
        )
        with (root / "line-radiances.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(line_rows[0]))
            writer.writeheader()
            writer.writerows(line_rows)
        with (root / "pixel-spectra.csv").open("x", encoding="utf-8", newline="") as stream:
            pixel_writer = csv.writer(stream)
            pixel_writer.writerow(
                [
                    "case_index",
                    "pixel_index",
                    "wavelength_nm",
                    "expected_linear_counts",
                    "adc_counts",
                    "saturated",
                    "bad_pixel",
                ]
            )
            for i, result in enumerate(results):
                obs = result.observation
                pixel_writer.writerows(
                    (i, j, float(w) * 1e9, float(mean), float(adc), bool(sat), bool(bad))
                    for j, (w, mean, adc, sat, bad) in enumerate(
                        zip(
                            obs.pixel_centers_m,
                            obs.expected_linear_counts,
                            obs.counts,
                            obs.saturated_mask,
                            obs.bad_pixel_mask,
                            strict=True,
                        )
                    )
                )
        np.savez_compressed(
            root / "spectra.npz",
            source_wavelength_m=results[0].source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.array(
                [r.source_spectral_density_W_m2_sr_m for r in results]
            ),
            pixel_centers_m=results[0].observation.pixel_centers_m,
            pixel_edges_m=request.instrument.to_model().pixel_edges_m,
            expected_linear_counts=np.array(
                [r.observation.expected_linear_counts for r in results]
            ),
            adc_counts=np.array([r.observation.counts for r in results]),
            saturated_mask=np.array([r.observation.saturated_mask for r in results]),
            bad_pixel_mask=np.array([r.observation.bad_pixel_mask for r in results]),
            integrated_line_radiance_W_m2_sr=np.array(
                [r.integrated_line_radiance_W_m2_sr for r in results]
            ),
            photon_energy_J=results[0].photon_energy_J,
            population_m3=fractions * request.total_argon_density_m3,
            case_index=np.arange(len(cases)),
            state_ids=np.array(state_ids),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            line_centers_m=np.array([t.wavelength_nm * 1e-9 for t in atomic.transitions]),
        )
        _plot(root, results, cases, atomic.transitions, request)
        for language in ("zh", "en"):
            note = (
                "# 受限模型参考光谱\n\n保存布居→本征谱→通用仪器像素谱。光学薄假设被施加、未验证，"
                "不是完整4s闭合或真实设备预测。绝对尺度和仪器参数均是假设；无随机抽样。\n\n"
                if language == "zh"
                else "# Restricted-model reference spectra\n\n"
                "Saved populations to intrinsic and generic-instrument spectra. "
                "Optically thin imposed, not verified; incomplete4s physics. "
                "Assumed scale/instrument, "
                "no device-accuracy claim or random noise draw.\n\n"
            )
            note += f"Cases: {len(results)}; new CR solves:0.\n\n"
            note += (
                "![Reference spectra](spectra.png)\n\n"
                "[Line areas](line-radiances.csv) / [Pixels](pixel-spectra.csv)\n"
            )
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
        "--network", type=Path, default=WORKSPACE / "reports/m2_maxwellian_network_20261021_v0.1.0"
    )
    parser.add_argument(
        "--atomic",
        type=Path,
        default=WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=WORKSPACE / "configs/simulate/ar_i_m2_population_spectrum_stage154_v0.1.0.yaml",
    )
    args = parser.parse_args()
    result = build(args.network, args.atomic, args.config, args.output)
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
