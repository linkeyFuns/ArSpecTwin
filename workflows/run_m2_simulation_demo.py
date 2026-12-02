"""Run one configured CR/source/instrument simulation without modifying historical outputs."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.instrument.affine_response_lines import CPU_GOLDEN_RELATIVE_L2_TOLERANCE
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from arspectwin.simulate.m2_simulation_demo import SimulationDemoConfig, solve_demo_population
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows.build_m2_adjacent_pixel_preview import noisy_frame
from workflows.build_m2_parameter_profiles import inspect_parent

ROOT = Path(__file__).resolve().parents[1]


def build(config_path: Path, output: Path) -> dict[str, Any]:
    started = perf_counter()
    no_links(config_path.absolute())
    config = SimulationDemoConfig.model_validate(read_json(config_path))
    input_identity = pin(config_path)
    parent = ROOT / "reports/m2_continuous_refinement_20261023_v0.1.0"
    spec_path = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0/request.snapshot.json"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [parent, spec_path.parent, config_path.resolve()])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    pm = inspect_parent(parent)
    spec = read_json(spec_path)
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    model = request.instrument.to_model()
    if model.nonlinearity_curvature != 0:
        raise ValueError("this demo exposure scaling requires the existing linear detector")
    atomic = load_atomic_snapshot(spec["atomic_path"]).snapshot
    with np.load(parent / "compiled-models.npz", allow_pickle=False) as saved:
        compiled = {k: saved[k].copy() for k in saved.files}
    matches = np.flatnonzero(
        (compiled["model_Te_eV"] == config.temperature_eV)
        & (compiled["model_policies"] == config.onset_policy)
    )
    if matches.size != 1:
        raise ValueError("one exact Te/policy kernel required; no temperature interpolation")
    paths = [
        *(Path(b["path"]) for b in pm["source_bindings"]),
        *parent.iterdir(),
        Path(__file__),
        ROOT / "src/arspectwin/simulate/m2_simulation_demo.py",
        ROOT / "tests/test_simulation_demo.py",
        Path(inspect_parent.__code__.co_filename),
        Path(noisy_frame.__code__.co_filename),
        spec_path,
        Path(spec["atomic_path"]),
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        input_config=input_identity,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        new_rate_averages=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                demo_config=config.model_dump(mode="json"),
                spectrum_request=request.model_dump(mode="json"),
                parent_content_sha256=pm["content_sha256"],
                input_config_identity=input_identity,
                input_config_is_snapshot_not_live_dependency=True,
                seed_formula="noise_seed + exposure_index",
                zero_beta_is_mathematical_boundary=True,
            ),
        )
        states = tuple(str(s) for s in compiled["state_ids"])
        population = solve_demo_population(config, states, compiled["matrices_s"][int(matches[0])])
        state["population_solves"] += 1
        result = simulate_population_spectrum(
            snapshot=atomic,
            state_ids=states,
            population_fraction=population.population_fraction,
            request=request,
        )
        state["full_spectrum_forwards"] += 1
        full_rate = (
            result.observation.expected_linear_counts / model.exposure_s - model.dark_rate_counts_s
        )
        basis_rate = population.population_fraction @ compiled["state_pixel_rate"]
        relative = float(np.linalg.norm(full_rate - basis_rate) / np.linalg.norm(full_rate))
        if relative > CPU_GOLDEN_RELATIVE_L2_TOLERANCE:
            raise ValueError("full instrument/basis mismatch exceeds existing CPU tolerance")
        expected = np.stack(
            [
                result.observation.expected_linear_counts * (t / model.exposure_s)
                for t in config.exposures_s
            ]
        )
        noisy, noisy_saturated, frames = [], [], []
        for i, (time, mean) in enumerate(zip(config.exposures_s, expected, strict=True)):
            counts, saturated = noisy_frame(
                mean, replace(model, exposure_s=time), config.noise_seed + i
            )
            state["random_noise_frames"] += 1
            noisy.append(counts)
            noisy_saturated.append(saturated)
            frames.append(
                dict(
                    frame_index=i,
                    exposure_s=time,
                    seed=config.noise_seed + i,
                    expected_peak_counts=float(mean.max()),
                    noisy_peak_counts=float(counts.max()),
                    nominal_saturated_pixels=int(np.sum(mean >= model.full_well_counts)),
                    sampled_saturated_pixels=int(saturated.sum()),
                )
            )
        np.savez_compressed(
            root / "spectra.npz",
            state_ids=np.array(states),
            rate_matrix_s=population.matrix_s,
            population_fraction=population.population_fraction,
            source_wavelength_m=result.source_wavelength_m,
            source_spectral_density_W_m2_sr_m=result.source_spectral_density_W_m2_sr_m,
            pixel_centers_m=result.observation.pixel_centers_m,
            exposures_s=np.array(config.exposures_s),
            expected_linear_counts=expected,
            noisy_ADC_counts=np.stack(noisy),
            nominal_saturated_mask=expected >= model.full_well_counts,
            noisy_saturated_mask=np.stack(noisy_saturated),
            line_radiance_W_m2_sr=result.integrated_line_radiance_W_m2_sr,
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
        )
        tables._csv(
            root / "population.csv",
            [
                dict(state_id=s, fraction=float(p))
                for s, p in zip(states, population.population_fraction, strict=True)
            ],
        )
        tables._csv(
            root / "lines.csv",
            [
                dict(
                    transition_id=t.transition_id,
                    wavelength_nm=t.wavelength_nm,
                    wavelength_medium=t.wavelength_medium.value,
                    upper_state=t.upper_level_id,
                    lower_state=t.lower_level_id,
                    radiance_W_m2_sr=float(value),
                )
                for t, value in zip(
                    atomic.transitions, result.integrated_line_radiance_W_m2_sr, strict=True
                )
            ],
        )
        tables._csv(root / "frames.csv", frames)
        diagnostics = dict(
            **population.diagnostics, **result.diagnostics, full_vs_compiled_relative_L2=relative
        )
        atomic_json(root / "diagnostics.json", diagnostics)
        deliver(root, config, frames)
        for source in bindings:
            if pin(Path(source["path"]))["sha256"] != source["sha256"]:
                raise ValueError("source changed during simulation")
        if pin(config_path)["sha256"] != input_identity["sha256"]:
            raise ValueError("input configuration changed during simulation")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    state["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir()}
    state["content_sha256"] = digest(state)
    atomic_json(root / "demo.manifest.json", state)
    return state


def deliver(root: Path, config: SimulationDemoConfig, frames: list[dict[str, Any]]) -> None:
    """Plot saved arrays without recomputing CR, intrinsic profiles or detector response."""
    with np.load(root / "spectra.npz", allow_pickle=False) as saved:
        arrays = {k: saved[k] for k in saved.files}
    request = read_json(root / "request.snapshot.json")["spectrum_request"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True)
    axes[0, 0].plot(
        arrays["source_wavelength_m"] * 1e9,
        arrays["source_spectral_density_W_m2_sr_m"] * 1e-9,
        lw=0.8,
    )
    axes[0, 0].set(
        xlabel="Air wavelength / nm",
        ylabel="Radiance / (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)",
        title="(a) Intrinsic Voigt profiles; all 29 branches",
    )
    lines = tables._rows(root / "lines.csv")
    axes[0, 1].stem(
        [float(row["wavelength_nm"]) for row in lines], arrays["line_radiance_W_m2_sr"], basefmt=" "
    )
    axes[0, 1].axvspan(650, 1100, color="tab:blue", alpha=0.08, label="Detector band")
    axes[0, 1].set(
        xlabel="Air wavelength / nm",
        ylabel="Integrated radiance / (W m$^{-2}$ sr$^{-1}$)",
        title="(b) Line integrals (includes out-of-band branches)",
    )
    axes[0, 1].legend()
    for ax, index in zip(axes[1], (0, len(frames) - 1), strict=True):
        x = arrays["pixel_centers_m"] * 1e9
        ax.plot(x, arrays["noisy_ADC_counts"][index], lw=0.6, alpha=0.7, label="Seeded noisy ADC")
        ax.plot(x, arrays["expected_linear_counts"][index], lw=0.8, label="Unclipped mean")
        ax.set(
            xlabel="Air wavelength / nm",
            ylabel="Counts / pixel",
            title=f"Detector: {config.exposures_s[index]:g} s; seed {config.noise_seed + index}",
        )
        ax.legend()
    for ax in axes.flat:
        ax.grid(alpha=0.2)
    fig.suptitle(
        f"M2 Ar I simulation | Te={config.temperature_eV:g} eV; "
        f"ne={config.electron_density_m3:.2e} m$^{{-3}}$; "
        f"beta(1s4,1s2)=({config.beta_1s4:g},{config.beta_1s2:g})"
    )
    fig.savefig(root / "simulation.png", dpi=180)
    fig.savefig(root / "simulation.svg")
    plt.close(fig)
    diagnostics = read_json(root / "diagnostics.json")
    frame_table = "\n".join(
        f"| {r['frame_index']} | {r['exposure_s']:g} | {r['seed']} | "
        f"{r['expected_peak_counts']:.6g} | {r['noisy_peak_counts']:.6g} | "
        f"{r['nominal_saturated_pixels']} / {r['sampled_saturated_pixels']} |"
        for r in frames
    )
    for lang in ("zh", "en"):
        zh = lang == "zh"
        title = "可配置正演演示" if zh else "Configurable forward demonstration"
        intro = (
            "本次运行完成一次15态CR求解和一次29支线完整源谱/仪器正演。"
            "曝光帧复用同一稳定源的线性期望率，并各自生成固定种子的散粒/读出噪声、饱和及ADC。"
            if zh
            else "One 15-state CR solve and one full 29-branch source/instrument forward were run. "
            "Exposure frames reuse the same stationary linear mean rate, with separately seeded "
            "shot/read noise, saturation and ADC quantization."
        )
        caution = (
            "这是已有约化氩模型的模拟结果。β为指定逃逸因子，不是辐射输运解；"
            "零β仅为数学边界。仪器参数为假设；650–1100 nm不是全部OES谱线清单。"
            "不代表实验校准、全局反演最优、置信区间或实测精度。"
            if zh
            else "This is the existing reduced argon model. "
            "Beta values are specified escape factors, "
            "not a radiation-transfer solution; zero beta is a mathematical boundary. "
            "Instrument parameters are assumptions; "
            "650–1100 nm is not a complete OES line inventory. "
            "No experimental calibration, global inverse optimum, confidence interval "
            "or measured accuracy is claimed."
        )
        text = (
            f"# {title}\n\n{intro}\n\n"
            f"![Simulation](simulation.png)\n\n"
            f"Te={config.temperature_eV:g} eV; ne={config.electron_density_m3:.8g} m^-3; "
            f"beta_1s4={config.beta_1s4:g}; beta_1s2={config.beta_1s2:g}; "
            f"onset_policy={config.onset_policy}.\n\n"
            "| Frame | Exposure / s | Seed | Mean peak | ADC peak | "
            "Nominal / sampled saturated pixels |\n"
            f"|---|---|---|---|---|---|\n{frame_table}\n\n"
            f"Full vs compiled relative L2: {diagnostics['full_vs_compiled_relative_L2']:.9g}.\n\n"
            f"nAr={request['total_argon_density_m3']:.8g} m^-3; "
            f"LOS={request['line_of_sight_m']:g} m.\n\n"
            f"{caution}\n\n"
            "[Configuration and instrument snapshot](request.snapshot.json) · "
            "[State fractions](population.csv) · [Line integrals](lines.csv) · "
            "[Exposure frames](frames.csv) · [Diagnostics](diagnostics.json) · "
            "[All arrays (NPZ)](spectra.npz) · [Vector plot](simulation.svg) · "
            "[Provenance manifest](demo.manifest.json)\n"
        )
        (root / f"results.{lang}.md").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    state = build(args.config, args.output)
    print(
        {
            k: state[k]
            for k in (
                "status",
                "duration_s",
                "population_solves",
                "full_spectrum_forwards",
                "random_noise_frames",
                "error",
            )
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
