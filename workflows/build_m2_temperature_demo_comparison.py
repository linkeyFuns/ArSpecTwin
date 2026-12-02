"""Compare five exact Te nodes at the conditions of the saved simulation demo."""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.typing import NDArray

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_simulation_demo import SimulationDemoConfig
from workflows import build_m2_ngfsrdw_comparison as tables
from workflows.run_m2_simulation_demo import build as run_demo

ROOT = Path(__file__).resolve().parents[1]
FloatArray = NDArray[np.float64]
TEMPERATURES = (1.0, 2.0, 3.0, 4.0, 5.0)


def select_frame(saved: SimulationDemoConfig, target: SimulationDemoConfig) -> int:
    """Allow reused multi-frame output only at identical effective frame conditions."""
    if len(target.exposures_s) != 1:
        raise ValueError("comparison target needs exactly one exposure")
    matches = [i for i, time in enumerate(saved.exposures_s) if time == target.exposures_s[0]]
    if len(matches) != 1:
        raise ValueError("one unambiguous matching exposure required")
    index = matches[0]
    actual = saved.model_dump(mode="json")
    actual.update(
        temperature_eV=target.temperature_eV,
        exposures_s=list(target.exposures_s),
        noise_seed=saved.noise_seed + index,
    )
    if actual != target.model_dump(mode="json"):
        raise ValueError("common physical conditions and actual frame seed must match")
    return index


def normalize_shapes(values: FloatArray, coordinate: FloatArray | None = None) -> FloatArray:
    """Unit sum for pixel signals; unit area for source density per metre. No repair."""
    values = np.asarray(values, dtype=float)
    if (
        values.ndim != 2
        or values.shape[1] < 2
        or not np.isfinite(values).all()
        or np.any(values < 0)
    ):
        raise ValueError("finite nonnegative spectra with at least two samples required")
    if coordinate is not None:
        if (
            coordinate.shape != (values.shape[1],)
            or not np.isfinite(coordinate).all()
            or np.any(np.diff(coordinate) <= 0)
        ):
            raise ValueError("finite increasing coordinates matching the spectra required")
        totals: FloatArray = np.asarray(np.trapezoid(values, coordinate, axis=1), dtype=np.float64)
    else:
        totals = values.sum(axis=1)
    if not np.isfinite(totals).all() or np.any(totals <= 0):
        raise ValueError("positive finite normalization required")
    return np.asarray(values / totals[:, None], dtype=np.float64)


def read_case(directory: Path) -> dict[str, Any]:
    """Read only completed, intact D outputs, including all pinned physical sources."""
    no_links(directory.absolute())
    manifest = read_json(directory / "demo.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed demo identity required")
    inventory = {}
    for path in directory.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat demo inventory required")
        if path.name != "demo.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"]:
        raise ValueError("demo output changed")
    for source in manifest["source_bindings"]:
        no_links(Path(source["path"]))
        if pin(Path(source["path"]))["sha256"] != source["sha256"]:
            raise ValueError("demo source changed")
    with np.load(directory / "spectra.npz", allow_pickle=False) as saved:
        arrays = {k: saved[k].copy() for k in saved.files}
    return dict(
        directory=str(directory.resolve()),
        manifest=manifest,
        arrays=arrays,
        snapshot=read_json(directory / "request.snapshot.json"),
    )


def collect_cases(cases: list[dict[str, Any]], target: SimulationDemoConfig) -> dict[str, Any]:
    configs = [SimulationDemoConfig.model_validate(c["snapshot"]["demo_config"]) for c in cases]
    if tuple(c.temperature_eV for c in configs) != TEMPERATURES:
        raise ValueError("one ordered case for each exact Te1..5 required")
    request = cases[0]["snapshot"]["spectrum_request"]
    coordinates = ("state_ids", "transition_ids", "source_wavelength_m", "pixel_centers_m")
    selected, sources, populations, lines, means, noisy, rows = [], [], [], [], [], [], []
    for case, config in zip(cases, configs, strict=True):
        if case["snapshot"]["spectrum_request"] != request:
            raise ValueError("full physical/instrument request must match across Te")
        arrays = case["arrays"]
        for key in coordinates:
            if not np.array_equal(arrays[key], cases[0]["arrays"][key]):
                raise ValueError(f"comparison coordinates differ: {key}")
        if not np.array_equal(arrays["exposures_s"], config.exposures_s):
            raise ValueError("saved exposure coordinates differ from configuration")
        index = select_frame(config, target)
        selected.append(index)
        sources.append(arrays["source_spectral_density_W_m2_sr_m"])
        populations.append(arrays["population_fraction"])
        lines.append(arrays["line_radiance_W_m2_sr"])
        mean = arrays["expected_linear_counts"][index]
        means.append(mean)
        noisy.append(arrays["noisy_ADC_counts"][index])
        rows.append(
            dict(
                temperature_eV=config.temperature_eV,
                frame_index=index,
                exposure_s=target.exposures_s[0],
                seed=config.noise_seed + index,
                ground_fraction=float(arrays["population_fraction"][0]),
                line_radiance_sum_W_m2_sr=float(arrays["line_radiance_W_m2_sr"].sum()),
                expected_peak_counts=float(mean.max()),
                nominal_saturated_pixels=int(arrays["nominal_saturated_mask"][index].sum()),
                sampled_saturated_pixels=int(arrays["noisy_saturated_mask"][index].sum()),
            )
        )
    wavelength = cases[0]["arrays"]["source_wavelength_m"]
    source = np.stack(sources)
    mean_array = np.stack(means)
    dark = request["instrument"]["dark_rate_counts_s"] * target.exposures_s[0]
    # Normalize the dark-subtracted, unclipped signal; never normalize noisy/clipped ADC.
    signal = mean_array - dark
    arrays = dict(
        temperature_eV=np.array(TEMPERATURES),
        **{key: cases[0]["arrays"][key] for key in coordinates},
        source_spectral_density_W_m2_sr_m=source,
        source_unit_area_per_m=normalize_shapes(source, wavelength),
        population_fraction=np.stack(populations),
        line_radiance_W_m2_sr=np.stack(lines),
        expected_linear_counts=mean_array,
        expected_signal_counts=signal,
        pixel_signal_unit_sum=normalize_shapes(signal),
        noisy_ADC_counts=np.stack(noisy),
        selected_frame_indices=np.array(selected),
        exposure_s=np.array(target.exposures_s[0]),
    )
    return dict(arrays=arrays, rows=rows)


def build(output: Path) -> dict[str, Any]:
    started = perf_counter()
    base_path = ROOT / "reports/m2_simulation_demo_20261024_v0.1.0"
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [base_path])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    base = read_case(base_path)
    config = SimulationDemoConfig.model_validate(base["snapshot"]["demo_config"])
    time = base["snapshot"]["spectrum_request"]["instrument"]["exposure_s"]
    indices = [i for i, t in enumerate(config.exposures_s) if t == time]
    if len(indices) != 1:
        raise ValueError("one saved frame at the reference exposure required")
    target = SimulationDemoConfig.model_validate(
        dict(
            config.model_dump(mode="json"),
            exposures_s=[time],
            noise_seed=config.noise_seed + indices[0],
        )
    )
    paths = [
        *(Path(b["path"]) for b in base["manifest"]["source_bindings"]),
        *base_path.iterdir(),
        Path(__file__),
        ROOT / "tests/test_temperature_demo_comparison.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        status="running",
        created_utc=now(),
        error=None,
        source_bindings=bindings,
        case_records=[],
        new_population_solves=0,
        new_full_spectrum_forwards=0,
        new_random_noise_frames=0,
        new_rate_averages=0,
    )
    atomic_json(root / "comparison.state.json", state)
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                common_frame_config=target.model_dump(mode="json"),
                temperature_eV=TEMPERATURES,
                spectrum_request=base["snapshot"]["spectrum_request"],
                reused_directory=str(base_path),
                normalization="source unit area in m; pre-ADC pixel signal unit sum without dark",
                shared_seed_is_not_independent_noise_replication=True,
            ),
        )
        (root / "configs").mkdir()
        cases = []
        for temperature in TEMPERATURES:
            if temperature == config.temperature_eV:
                case, reused = base, True
            else:
                case_config = SimulationDemoConfig.model_validate(
                    dict(target.model_dump(mode="json"), temperature_eV=temperature)
                )
                config_path = root / f"configs/Te{temperature:g}.json"
                atomic_json(config_path, case_config.model_dump(mode="json"))
                directory = root / f"cases/Te{temperature:g}"
                demo = run_demo(config_path, directory)
                if demo["status"] != "completed":
                    raise ValueError(f"Te={temperature:g} demo failed: {demo['error']}")
                case, reused = read_case(directory), False
                for key in ("population_solves", "full_spectrum_forwards", "random_noise_frames"):
                    state["new_" + key] += demo[key]
            cases.append(case)
            state["case_records"].append(
                dict(
                    temperature_eV=temperature,
                    reused=reused,
                    directory=case["directory"],
                    content_sha256=case["manifest"]["content_sha256"],
                )
            )
            atomic_json(root / "comparison.state.json", state)
        collected = collect_cases(cases, target)
        np.savez_compressed(root / "comparison.npz", **collected["arrays"])
        tables._csv(root / "summary.csv", collected["rows"])
        deliver(root, collected, target)
        for source in bindings:
            if pin(Path(source["path"]))["sha256"] != source["sha256"]:
                raise ValueError("source changed during comparison")
        state["status"] = "completed"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    atomic_json(root / "comparison.state.json", state)
    state["output_hashes"] = {
        p.relative_to(root).as_posix(): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()
    }
    state["content_sha256"] = digest(state)
    atomic_json(root / "comparison.manifest.json", state)
    return state


def deliver(root: Path, collected: dict[str, Any], target: SimulationDemoConfig) -> None:
    arrays, rows = collected["arrays"], collected["rows"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True)
    colors = plt.get_cmap("viridis")(np.linspace(0.05, 0.85, 5))
    for i, temperature in enumerate(TEMPERATURES):
        source = arrays["source_spectral_density_W_m2_sr_m"][i] * 1e-9
        x = arrays["source_wavelength_m"] * 1e9
        pixels = arrays["pixel_centers_m"] * 1e9
        label = f"{temperature:g} eV"
        axes[0, 0].semilogy(
            x, np.ma.masked_less_equal(source, 0), color=colors[i], lw=0.8, label=label
        )
        axes[0, 1].plot(x, arrays["source_unit_area_per_m"][i] * 1e-9, color=colors[i], lw=0.8)
        axes[1, 0].semilogy(pixels, arrays["expected_linear_counts"][i], color=colors[i], lw=0.8)
        axes[1, 1].plot(pixels, arrays["pixel_signal_unit_sum"][i], color=colors[i], lw=0.8)
    titles = (
        "(a) Absolute intrinsic spectra (log scale)",
        "(b) Unit-area intrinsic shape",
        "(c) Pixel means including dark (log scale)",
        "(d) Unit-sum pixel signal (dark removed)",
    )
    units = (
        "Radiance / (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)",
        "Normalized density / nm$^{-1}$",
        "Expected counts / pixel",
        "Fraction of total pixel signal",
    )
    for ax, title, unit in zip(axes.flat, titles, units, strict=True):
        ax.set(xlabel="Air wavelength / nm", ylabel=unit, title=title)
        ax.grid(alpha=0.2)
    axes[0, 0].set_ylim(bottom=min(r["line_radiance_sum_W_m2_sr"] for r in rows) * 1e-6)
    axes[0, 0].legend(ncol=3)
    fig.suptitle(
        f"Fixed ne={target.electron_density_m3:.2e} m$^{{-3}}$; "
        f"beta=({target.beta_1s4:g},{target.beta_1s2:g}); "
        f"{target.onset_policy}; exposure={target.exposures_s[0]:g} s"
    )
    fig.savefig(root / "temperature-spectra.png", dpi=180)
    fig.savefig(root / "temperature-spectra.svg")
    plt.close(fig)
    table = "\n".join(
        f"| {r['temperature_eV']:g} | {r['line_radiance_sum_W_m2_sr']:.8g} | "
        f"{r['expected_peak_counts']:.8g} | {r['nominal_saturated_pixels']} |"
        for r in rows
    )
    for language in ("zh", "en"):
        zh = language == "zh"
        title = "固定ne/β的温度光谱对比" if zh else "Temperature spectra at fixed ne and beta"
        method = (
            "仅Te变化，其余物理及仪器条件一致。复用已完成3 eV的0.1 s帧，"
            "1/2/4/5 eV各执行一次原D入口完整正演；无Te插值或新速率平均。"
            "左列保留绝对强度，右列去掉整体幅度：源谱按640–1200 nm面积归一化，"
            "像素信号按650–1100 nm去暗计数后总和归一化，均使用未截断期望而非ADC。"
            if zh
            else "Only Te changes. Reuse the saved 3 eV, 0.1 s frame; "
            "run the original D entry once "
            "each at 1/2/4/5 eV, with no Te interpolation or rate averaging. "
            "Left panels retain amplitude; right panels normalize source area over 640–1200 nm "
            "and dark-subtracted pixel signal sum "
            "over 650–1100 nm. Use unclipped means, never normalize ADC."
        )
        limit = (
            "所有源谱29支线保留；绝对源谱用对数轴，零值不绘制，极低尾部仅显示受限范围，"
            "原始数组不裁切。像素均值包含暗计数，含噪ADC及饱和掩码保存在各工况中。"
            "统一实际种子仅用于可复现演示，不是独立噪声重复试验。谱形变化不是反演精度或唯一性证据。"
            if zh
            else "All 29 source branches remain. "
            "Absolute-source log plots omit zeros and limit tiny "
            "tails for display only; arrays remain intact. "
            "Means include dark; per-case ADC/masks are saved. "
            "A common actual seed supports reproducibility, not independent noise replication. "
            "Shape differences do not establish inverse accuracy or uniqueness."
        )
        (root / f"results.{language}.md").write_text(
            f"# {title}\n\n{method}\n\n![Spectra](temperature-spectra.png)\n\n"
            "| Te / eV | Sum of 29 radiances / (W m^-2 sr^-1) | "
            "Mean peak / counts | Nominal saturation |\n"
            f"|---|---|---|---|\n{table}\n\n{limit}\n\n"
            "[Arrays](comparison.npz) · [Summary](summary.csv) · "
            "[Parameters](request.snapshot.json) · "
            "[Provenance and case locations](comparison.manifest.json) · "
            "[SVG](temperature-spectra.svg)\n",
            encoding="utf-8",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    state = build(parser.parse_args().output)
    print(
        {
            k: state[k]
            for k in (
                "status",
                "duration_s",
                "new_population_solves",
                "new_full_spectrum_forwards",
                "new_random_noise_frames",
                "error",
            )
        }
    )
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
