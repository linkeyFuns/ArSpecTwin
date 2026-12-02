"""Direct sourced Te2.5 Maxwellian forward, two existing onset policies, no fitting."""

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.system import PopulationConstraint, solve_population
from arspectwin.kinetics.temperature_node import assemble_temperature_node
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.kinetics.temperature_rate_bundle import (
    average_excited_rate,
    reuse_ground_rates,
    select_rate_records,
)
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_ngfsrdw_comparison as table_io
from workflows import build_m2_temperature_populations as population_io
from workflows import build_m2_temperature_rates as rate_io

ROOT = Path(__file__).resolve().parents[1]
POP = ROOT / "reports/m2_temperature_populations_20261022_v0.1.0"
RATES = ROOT / "reports/m2_temperature_rates_20261022_v0.1.0"
BASE = ROOT / "reports/m2_4s_mixing_20261022_v0.1.0"
STEP = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml"
MIX = ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml"
MANIFEST = "te2p5.manifest.json"


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [POP, RATES, BASE, STEP, MIX])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output outside frozen artifacts required")
    pm = population_io.inspect(POP)
    rm = rate_io.inspect(RATES)
    spec = read_json(POP / "request.snapshot.json")
    atomic_path, raw_path = Path(spec["atomic_path"]), Path(spec["raw_path"])
    for path in (atomic_path, raw_path, STEP, MIX):
        rate_io._bound(path, pm)
        rate_io._bound(path, rm)
    x = rate_io.prepare_inputs(BASE, atomic_path, STEP, MIX)
    atomic = x["atomic"]
    resonance = extract_resonance_snapshot(raw_path, atomic)
    ids = spec["resonance_state_ids"]
    escape = {ids["1s4"]: 0.01, ids["1s2"]: 0.1}
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    ground = reuse_ground_rates(x["ground"], atomic, 2.5)
    bindings = merge_sources(
        [
            *pm["source_bindings"],
            *rm["source_bindings"],
            *x["parent"]["source_bindings"],
            *(
                pin(p)
                for directory in (POP, RATES, BASE, x["ground_directory"])
                for p in directory.iterdir()
            ),
            pin(atomic_path),
            pin(raw_path),
            pin(STEP),
            pin(MIX),
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/kinetics/temperature_node.py"),
        ]
    )
    parallel_check(bindings)
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        temperature_eV=2.5,
        electron_density_m3=1e16,
        beta_1s4=0.01,
        beta_1s2=0.1,
        reused_ground_coefficients=len(ground),
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        fits=0,
        source_review_status="unreviewed",
        human_review_granted=False,
        threshold_model_physically_validated=False,
        default_promoted=False,
        continuous_Te_inversion=False,
        radiation_transport_solved=False,
        complete_physical_4s_closure=False,
        rights=x["rights"],
    )
    atomic_json(root / MANIFEST, m)
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                temperature_eV=2.5,
                electron_density_m3=1e16,
                escape_factors=escape,
                resonance_state_ids=ids,
                spectrum_request=request.model_dump(mode="json"),
                atomic_path=str(atomic_path),
                raw_path=str(raw_path),
                ground_reference_directory=str(x["ground_directory"]),
                onset_policies=["zero_onset", "clipped_table"],
                duplicate_policy="keep_first",
                ground_rate_policy="exact_saved_fine_no_interpolation",
                source_review_status="unreviewed",
            ),
        )
        rows = list(ground)
        diagnostics = []
        for policy in table_io.POLICIES:
            for mapped in (*x["stepwise"], *x["mixing"]):
                row, diagnostic = average_excited_rate(mapped, atomic, 2.5, onset_policy=policy)
                m["new_rate_averages"] += 1
                rows.append(row)
                diagnostics.append(
                    dict(
                        family=row.family,
                        process_id=row.process_id,
                        **asdict(diagnostic),
                    )
                )
        table_io._csv(root / "rate-coefficients.csv", [r.model_dump(mode="json") for r in rows])
        table_io._csv(root / "rate-diagnostics.csv", diagnostics)
        table_io._csv(root / "coverage.csv", x["coverage"])
        atomic_json(
            root / "source-conflicts.json",
            dict(policy="keep_first", conflicts=x["conflicts"], raw_bytes_modified=False),
        )
        atomic_json(
            root / "rates.json",
            dict(
                rate_axis="electron_temperature_eV",
                rate_unit="m3/s",
                distribution_model="Maxwellian",
                rate_records=[r.model_dump(mode="json") for r in rows],
                ground_reused_rows=[
                    r for r in x["ground"]["rows"] if r["electron_temperature_eV"] == 2.5
                ],
                source_review_status="unreviewed",
                rights=x["rights"],
            ),
        )
        spectra, populations, matrices, line_values = [], [], [], []
        processes, population_rows, line_rows, summary = [], [], [], []
        states: tuple[str, ...] = ()
        for policy in table_io.POLICIES:
            selection = select_rate_records(rows, atomic, 2.5, onset_policy=policy)
            network = assemble_temperature_node(
                atomic, resonance, selection, electron_density_m3=1e16, escape_factors=escape
            )
            m["population_solves"] += 1
            solution = solve_population(network.system, PopulationConstraint(1.0))
            diag = population_diagnostics(network.system, solution.population_m3)
            result = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=network.system.state_ids,
                population_fraction=solution.population_m3,
                request=request,
            )
            m["full_spectrum_forwards"] += 1
            states = network.system.state_ids
            spectra.append(result)
            populations.append(solution.population_m3)
            matrices.append(network.system.matrix_s)
            line_values.append(result.integrated_line_radiance_W_m2_sr)
            processes += [dict(onset_policy=policy, **asdict(p)) for p in network.active_processes]
            population_rows += [
                dict(onset_policy=policy, state_id=s, population_fraction=float(f))
                for s, f in zip(states, solution.population_m3, strict=True)
            ]
            line_rows += [
                dict(
                    onset_policy=policy,
                    transition_id=t.transition_id,
                    wavelength_nm=t.wavelength_nm,
                    line_radiance_W_m2_sr=float(area),
                )
                for t, area in zip(
                    atomic.transitions, result.integrated_line_radiance_W_m2_sr, strict=True
                )
            ]
            summary.append(
                dict(
                    onset_policy=policy,
                    temperature_eV=2.5,
                    processes=len(network.active_processes),
                    condition_number=solution.condition_number,
                    **diag,
                    max_relative_branch_integral_error=result.diagnostics[
                        "max_relative_branch_integral_error"
                    ],
                    peak_expected_counts=float(np.max(result.observation.expected_linear_counts)),
                )
            )
        table_io._csv(root / "processes.csv", processes)
        table_io._csv(root / "population.csv", population_rows)
        table_io._csv(root / "lines.csv", line_rows)
        table_io._csv(root / "summary.csv", summary)
        np.savez_compressed(
            root / "spectra.npz",
            onset_policies=np.array(table_io.POLICIES),
            state_ids=np.array(states),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            matrix_s=np.stack(matrices),
            population_fraction=np.stack(populations),
            line_radiance_W_m2_sr=np.stack(line_values),
            source_wavelength_m=spectra[0].source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.stack(
                [r.source_spectral_density_W_m2_sr_m for r in spectra]
            ),
            pixel_centers_m=spectra[0].observation.pixel_centers_m,
            expected_linear_counts=np.stack(
                [r.observation.expected_linear_counts for r in spectra]
            ),
        )
        fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
        for i, policy in enumerate(table_io.POLICIES):
            r = spectra[i]
            axes[0, 0].plot(
                r.source_wavelength_m * 1e9,
                r.source_spectral_density_W_m2_sr_m * 1e-9,
                label=policy,
                lw=0.8,
            )
            axes[0, 1].plot(
                r.observation.pixel_centers_m * 1e9,
                r.observation.expected_linear_counts,
                label=policy,
                lw=0.8,
            )
            axes[1, 0].plot(
                [t.wavelength_nm for t in atomic.transitions],
                line_values[i] / np.sum(line_values[i]),
                "o",
                ms=3,
                label=policy,
            )
            axes[1, 1].plot(np.arange(len(states)), populations[i], "o-", ms=3, label=policy)
        axes[0, 0].set(
            title="Te = 2.5 eV: intrinsic source",
            xlabel="Air wavelength / nm",
            ylabel="W m^-2 sr^-1 nm^-1",
            xlim=(640, 1200),
        )
        axes[0, 1].set(
            title="Detector mean, exposure 0.1 s",
            xlabel="Air wavelength / nm",
            ylabel="Counts / pixel",
        )
        axes[1, 0].set(
            title="All 29 branch radiance fractions",
            xlabel="Air wavelength / nm",
            ylabel="Line fraction",
        )
        axes[1, 1].set(
            title="Steady fractions, saved state order",
            xlabel="State index",
            ylabel="Fraction",
            yscale="log",
        )
        for ax in axes.flat:
            ax.legend(fontsize=8)
        for ext in ("png", "svg"):
            fig.savefig(root / f"te2p5.{ext}", dpi=160)
        plt.close(fig)
        for lang in ("zh", "en"):
            title = (
                "Te2.5 eV直接条件正演" if lang == "zh" else "Direct Te2.5 eV conditional forward"
            )
            note = (
                "14条基态精确复用；80次逐级/混合平均；两政策各139过程、一次CR及完整传播。"
                "保留34/40逐级、指定β、Maxwellian及unreviewed声明；无连续Te反演或精度提升结论。"
                "此图为0.1s期望，不含新随机噪声。"
                if lang == "zh"
                else "14 exact ground reuses,80 excited averages,two139-process CR/full forwards."
                "Retain34/40stepwise,specified betas,Maxwellian/unreviewed assumptions."
                "No continuousTe inversion/accuracy claim;0.1s means,no new noise."
            )
            text = [
                "# " + title,
                "",
                note,
                "",
                "![Two onset-policy spectra](te2p5.png)",
                "",
                "| onset | peak counts | relative CR residual |",
                "|---|---:|---:|",
            ]
            text += [
                f"| {s['onset_policy']} | {s['peak_expected_counts']:.8g} | "
                f"{s['population_relative_residual']:.8g} |"
                for s in summary
            ]
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
                stream.write("\n".join(text) + "\n")
        parallel_check(bindings)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            summary=summary,
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST},
        )
        m["content_sha256"] = digest(m)
        return m
    except Exception as error:
        m.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - start,
        )
        raise
    finally:
        atomic_json(root / MANIFEST, m)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.output)
    print(
        canonical(
            {
                key: result[key]
                for key in (
                    "status",
                    "duration_s",
                    "new_rate_averages",
                    "reused_ground_coefficients",
                    "population_solves",
                    "full_spectrum_forwards",
                )
            }
        ).decode(),
        flush=True,
    )


if __name__ == "__main__":
    main()
