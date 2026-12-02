"""Run one configured CR/forward using exact saved noninteger-node coefficients."""

import argparse
import csv
from dataclasses import asdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.system import PopulationConstraint, solve_population
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.kinetics.temperature_rate_bundle import PairedRate
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from arspectwin.simulate.noninteger_node import NonintegerNodeConfig, assemble_configured_node


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(config_path: Path, output: Path) -> dict[str, Any]:
    config = NonintegerNodeConfig.model_validate(read_json(config_path))
    nodes = SavedTemperatureNodes()
    key = "center" if config.temperature_eV == 2.5 else "neighbors"
    directory = nodes.artifacts[key + "--manifest.json"].parent
    spec = read_json(directory / "request.snapshot.json")
    ids = read_json(nodes.artifacts["center--request.snapshot.json"])["resonance_state_ids"]
    atomic = load_atomic_snapshot(spec["atomic_path"]).snapshot
    resonance = extract_resonance_snapshot(Path(spec["raw_path"]), atomic)
    records = [
        PairedRate.model_validate(r) for r in read_json(directory / "rates.json")["rate_records"]
    ]
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    sources = merge_sources(
        [
            *nodes.sources,
            pin(config_path),
            pin(Path(__file__)),
            pin(Path(__file__).resolve().parents[1] / "src/arspectwin/simulate/noninteger_node.py"),
        ]
    )
    root = output.resolve()
    safe_output(root, list({p.parent for p in nodes.artifacts.values()}) + [config_path.resolve()])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        coordinates=config.model_dump(mode="json"),
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        source_review_status="unreviewed",
        human_review_granted=False,
        default_promoted=False,
        rights=read_json(directory / "rates.json")["rights"],
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                config=config.model_dump(mode="json"),
                parent=pin(nodes.artifacts[key + "--manifest.json"]),
                spectrum_request=spec["spectrum_request"],
                resonance_state_ids=ids,
            ),
        )
        network = assemble_configured_node(config, atomic, resonance, records, ids)
        solution = solve_population(network.system, PopulationConstraint(1.0))
        manifest["population_solves"] = 1
        result = simulate_population_spectrum(
            snapshot=atomic,
            state_ids=network.system.state_ids,
            population_fraction=solution.population_m3,
            request=request,
        )
        manifest["full_spectrum_forwards"] = 1
        write_rows(root / "processes.csv", [asdict(p) for p in network.active_processes])
        write_rows(
            root / "population.csv",
            [
                dict(state_id=s, population_fraction=float(f))
                for s, f in zip(network.system.state_ids, solution.population_m3, strict=True)
            ],
        )
        write_rows(
            root / "lines.csv",
            [
                dict(
                    transition_id=t.transition_id,
                    wavelength_nm=t.wavelength_nm,
                    radiance_W_m2_sr=float(v),
                )
                for t, v in zip(
                    atomic.transitions, result.integrated_line_radiance_W_m2_sr, strict=True
                )
            ],
        )
        np.savez_compressed(
            root / "spectra.npz",
            allow_pickle=False,
            matrix_s=network.system.matrix_s,
            population_fraction=solution.population_m3,
            state_ids=np.array(network.system.state_ids),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            line_radiance_W_m2_sr=result.integrated_line_radiance_W_m2_sr,
            source_wavelength_m=result.source_wavelength_m,
            source_spectral_density_W_m2_sr_m=result.source_spectral_density_W_m2_sr_m,
            pixel_centers_m=result.observation.pixel_centers_m,
            expected_linear_counts=result.observation.expected_linear_counts,
        )
        baseline = nodes.view(str(config.temperature_eV), config.onset_policy)
        diagnostics = dict(
            population_diagnostics(network.system, solution.population_m3),
            peak_expected_counts=float(np.max(result.observation.expected_linear_counts)),
            baseline_peak_expected_counts=max(baseline["counts"]),
            processes=len(network.active_processes),
            max_relative_branch_integral_error=result.diagnostics[
                "max_relative_branch_integral_error"
            ],
        )
        atomic_json(root / "diagnostics.json", diagnostics)
        fig, ax = plt.subplots(figsize=(11, 4.5), layout="constrained")
        ax.plot(
            baseline["wavelength_nm"],
            baseline["counts"],
            label="Saved ne=1e16, beta=(0.01,0.1)",
            lw=0.8,
        )
        ax.plot(
            result.observation.pixel_centers_m * 1e9,
            result.observation.expected_linear_counts,
            label=f"Configured ne={config.electron_density_m3:g}, "
            f"beta=({config.beta_1s4:g},{config.beta_1s2:g})",
            lw=0.8,
        )
        ax.set(
            title=f"Te={config.temperature_eV:g} eV / {config.onset_policy}",
            xlabel="Air wavelength / nm",
            ylabel="Expected counts / pixel",
            xlim=(650, 1100),
        )
        ax.legend(fontsize=8)
        for ext in ("png", "svg"):
            fig.savefig(root / f"simulation.{ext}", dpi=170)
        plt.close(fig)
        for lang, text in (
            ("zh", "复用精确温度速率，单条件CR与通用仪器正演；未重新平均截面。"),
            (
                "en",
                "Exact saved rates; one configured CR and generic-instrument forward; "
                "no averaging.",
            ),
        ):
            (root / f"results.{lang}.md").write_text(
                f"# Configured noninteger node\n\n{text}\n\n"
                f"```json\n{config.model_dump_json(indent=2)}\n```\n\n![Spectrum](simulation.png)\n",
                encoding="utf-8",
            )
        parallel_check(sources)
        manifest.update(
            status="completed",
            diagnostics=diagnostics,
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "configured-node.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run(args.config, args.output)
    print(result["status"], result["population_solves"], result["full_spectrum_forwards"])


if __name__ == "__main__":
    main()
