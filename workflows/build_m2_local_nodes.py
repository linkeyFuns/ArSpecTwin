"""Direct two-node extension and saved Te2.5 holdout; frozen libraries stay unchanged."""

import argparse
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import Field, model_validator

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
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_te2p5_forward as previous
from workflows.build_m2_ngfsrdw_comparison import _csv
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_temperature_rates import prepare_inputs
from workflows.m2_local_nodes_output import POLICIES, write_outputs
from workflows.m2_local_nodes_recovery import load_recovery

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "local-nodes.manifest.json"
ExactFloat = Annotated[float, Field(strict=True, allow_inf_nan=False)]


class LocalNodeRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    temperatures_eV: tuple[ExactFloat, ExactFloat]
    electron_density_m3: float = Field(strict=True, allow_inf_nan=False)
    beta_1s4: float = Field(strict=True, allow_inf_nan=False)
    beta_1s2: float = Field(strict=True, allow_inf_nan=False)

    @model_validator(mode="after")
    def authorized_coordinates(self) -> "LocalNodeRequest":
        if self.temperatures_eV != (2.25, 2.75) or (
            self.electron_density_m3,
            self.beta_1s4,
            self.beta_1s2,
        ) != (1e16, 0.01, 0.1):
            raise ValueError("explicit authorized two-node fixed condition required")
        return self


def build(config: Path, output: Path, *, recovery_checkpoint: Path | None = None) -> dict[str, Any]:
    start = perf_counter()
    cfg = LocalNodeRequest.model_validate(read_json(config))
    recovered, saved_diagnostics, recovery_sources = (
        load_recovery(recovery_checkpoint, Path(__file__), cfg.model_dump(mode="json"))
        if recovery_checkpoint is not None
        else ({}, [], [])
    )
    no_links(output.absolute())
    root = output.resolve()
    query = ROOT / "reports/m2_te2p5_forward_20261025_v0.1.1"
    holdout = ROOT / "reports/m2_te2p5_holdout_20261026_v0.1.0"
    safe_output(
        root,
        [
            query,
            holdout,
            previous.BASE,
            config.resolve(),
            *[Path(r["path"]) for r in recovery_sources],
        ],
    )
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    _, qbound = checked_parent(query, "te2p5.manifest.json")
    _, bbound = checked_parent(holdout, "holdout.manifest.json")
    spec = read_json(query / "request.snapshot.json")
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    inputs = prepare_inputs(previous.BASE, Path(spec["atomic_path"]), previous.STEP, previous.MIX)
    atomic = inputs["atomic"]
    resonance = extract_resonance_snapshot(Path(spec["raw_path"]), atomic)
    ids = spec["resonance_state_ids"]
    escape = {ids["1s4"]: cfg.beta_1s4, ids["1s2"]: cfg.beta_1s2}
    bindings = merge_sources(
        [
            *qbound,
            *bbound,
            pin(config),
            pin(Path(__file__)),
            pin(ROOT / "workflows/m2_local_nodes_output.py"),
            pin(ROOT / "tests/test_local_temperature_nodes.py"),
            pin(ROOT / "workflows/m2_local_nodes_recovery.py"),
            pin(ROOT / "tests/test_local_nodes_recovery.py"),
            *recovery_sources,
        ]
    )
    parallel_check(bindings)
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        new_rate_averages=0,
        reused_ground_coefficients=0,
        reused_excited_coefficients=0,
        recovered_diagnostics=0,
        recovery_checkpoint=str(recovery_checkpoint.resolve()) if recovery_checkpoint else None,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        physical_parameter_optimizations=0,
        analytic_brightness_projections=0,
        source_review_status="unreviewed",
        rights=inputs["rights"],
        default_promoted=False,
        continuous_Te_inversion=False,
    )
    atomic_json(root / MANIFEST, m)
    atomic_json(
        root / "request.snapshot.json",
        dict(
            cfg.model_dump(mode="json"),
            onset_policies=POLICIES,
            spectrum_request=request.model_dump(mode="json"),
            atomic_path=spec["atomic_path"],
            raw_path=spec["raw_path"],
            escape_factors=escape,
            holdout_directory=str(holdout),
            ground_reference_directory=str(inputs["ground_directory"]),
        ),
    )
    try:
        rates: list[dict[str, Any]] = []
        diagnostics: list[dict[str, Any]] = []
        processes: list[dict[str, Any]] = []
        population_rows: list[dict[str, Any]] = []
        line_rows: list[dict[str, Any]] = []
        summary: list[dict[str, Any]] = []
        spectra = []
        matrices = []
        populations = []
        lines = []
        for te in cfg.temperatures_eV:
            node_diagnostics: list[dict[str, Any]] = []
            ground = reuse_ground_rates(inputs["ground"], atomic, te)
            if recovered and any(
                recovered[(te, r.onset_policy, r.process_id)] != r for r in ground
            ):
                raise ValueError("recovered ground rates differ from exact reference")
            m["reused_ground_coefficients"] += len(ground)
            node_rates = list(ground)
            for policy in POLICIES:
                for mapped in (*inputs["stepwise"], *inputs["mixing"]):
                    key = (te, policy, mapped.process.process_id)
                    if recovered and te == 2.25:
                        row = recovered[key]
                        node_rates.append(row)
                        node_diagnostics.append(
                            next(
                                d
                                for d in saved_diagnostics
                                if (d["onset_policy"], d["process_id"]) == (policy, row.process_id)
                            )
                        )
                        m["reused_excited_coefficients"] += 1
                        m["recovered_diagnostics"] += 1
                        continue
                    row, diag = average_excited_rate(mapped, atomic, te, onset_policy=policy)
                    m["new_rate_averages"] += 1
                    if recovered and row != recovered[key]:
                        raise ValueError("recomputed coefficient differs from preserved failure")
                    node_rates.append(row)
                    node_diagnostics.append(
                        {
                            **asdict(diag),
                            "temperature_eV": te,
                            "onset_policy": policy,
                            "family": row.family,
                            "process_id": row.process_id,
                        }
                    )
                atomic_json(root / MANIFEST, m)
            rates.extend(r.model_dump(mode="json") for r in node_rates)
            atomic_json(
                root / "rates.json",
                dict(
                    rate_records=rates,
                    rate_unit="m3/s",
                    distribution_model="Maxwellian",
                    rate_axis="electron_temperature_eV",
                    source_review_status="unreviewed",
                    rights=inputs["rights"],
                ),
            )
            diagnostics.extend(node_diagnostics)
            _csv(root / f"rate-diagnostics-{te:g}eV.csv", node_diagnostics)
            for policy in POLICIES:
                selected = select_rate_records(node_rates, atomic, te, onset_policy=policy)
                network = assemble_temperature_node(
                    atomic,
                    resonance,
                    selected,
                    electron_density_m3=cfg.electron_density_m3,
                    escape_factors=escape,
                )
                m["population_solves"] += 1
                solution = solve_population(network.system, PopulationConstraint(1.0))
                check = population_diagnostics(network.system, solution.population_m3)
                result = simulate_population_spectrum(
                    snapshot=atomic,
                    state_ids=network.system.state_ids,
                    population_fraction=solution.population_m3,
                    request=request,
                )
                m["full_spectrum_forwards"] += 1
                np.savez_compressed(
                    root / f"forward-{te:g}eV-{policy}.npz",
                    temperature_eV=np.array(te),
                    onset_policy=np.array(policy),
                    matrix_s=network.system.matrix_s,
                    population_fraction=solution.population_m3,
                    line_radiance_W_m2_sr=result.integrated_line_radiance_W_m2_sr,
                    source_wavelength_m=result.source_wavelength_m,
                    source_spectral_density_W_m2_sr_m=result.source_spectral_density_W_m2_sr_m,
                    pixel_centers_m=result.observation.pixel_centers_m,
                    expected_linear_counts=result.observation.expected_linear_counts,
                )
                spectra.append(result)
                matrices.append(network.system.matrix_s)
                populations.append(solution.population_m3)
                lines.append(result.integrated_line_radiance_W_m2_sr)
                processes.extend(
                    {**asdict(p), "temperature_eV": te, "onset_policy": policy}
                    for p in network.active_processes
                )
                population_rows.extend(
                    dict(
                        temperature_eV=te,
                        onset_policy=policy,
                        state_id=s,
                        population_fraction=float(f),
                    )
                    for s, f in zip(network.system.state_ids, solution.population_m3, strict=True)
                )
                line_rows.extend(
                    dict(
                        temperature_eV=te,
                        onset_policy=policy,
                        transition_id=t.transition_id,
                        wavelength_nm=t.wavelength_nm,
                        line_radiance_W_m2_sr=float(v),
                    )
                    for t, v in zip(
                        atomic.transitions, result.integrated_line_radiance_W_m2_sr, strict=True
                    )
                )
                summary.append(
                    dict(
                        temperature_eV=te,
                        onset_policy=policy,
                        **check,
                        condition_number=solution.condition_number,
                        peak_expected_counts=float(result.observation.expected_linear_counts.max()),
                        max_relative_branch_integral_error=result.diagnostics[
                            "max_relative_branch_integral_error"
                        ],
                    )
                )
                atomic_json(root / MANIFEST, m)
        for name, rows in (
            ("rate-diagnostics.csv", diagnostics),
            ("rate-coefficients.csv", rates),
            ("processes.csv", processes),
            ("population.csv", population_rows),
            ("lines.csv", line_rows),
            ("summary.csv", summary),
        ):
            _csv(root / name, rows)
        _csv(root / "coverage.csv", inputs["coverage"])
        atomic_json(
            root / "source-conflicts.json", dict(policy="keep_first", conflicts=inputs["conflicts"])
        )
        arrays: dict[str, Any] = dict(
            temperature_eV=np.array(cfg.temperatures_eV),
            onset_policies=np.array(POLICIES),
            state_ids=np.array(network.system.state_ids),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            matrix_s=np.stack(matrices).reshape(2, 2, 15, 15),
            population_fraction=np.stack(populations).reshape(2, 2, 15),
            line_radiance_W_m2_sr=np.stack(lines).reshape(2, 2, 29),
            pixel_centers_m=spectra[0].observation.pixel_centers_m,
            source_wavelength_m=spectra[0].source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.stack(
                [s.source_spectral_density_W_m2_sr_m for s in spectra]
            ).reshape(2, 2, -1),
            expected_linear_counts=np.stack(
                [s.observation.expected_linear_counts for s in spectra]
            ).reshape(2, 2, -1),
        )
        np.savez_compressed(root / "nodes.npz", **arrays)
        with np.load(holdout / "comparison.npz", allow_pickle=False) as saved:
            base = {k: saved[k] for k in saved.files}
        dark = request.instrument.exposure_s * request.instrument.dark_rate_counts_s
        rows = write_outputs(root, arrays, base, dark)
        m["analytic_brightness_projections"] = len(rows) // 2
        for lang in ("zh", "en"):
            text = (
                f"# 局部温度节点与2.5 eV留出对照\n\n本次{m['new_rate_averages']}次直接平均、"
                f"复用{m['reused_excited_coefficients']}条激发系数及积分诊断、"
                "28条基态复用、4CR/完整正演；"
                "固定ne=1e16与β=.01/.1，两政策分别计算，未插值。2.5仍不在候选集中。\n\n"
                if lang == "zh"
                else "# Local nodes and Te2.5 holdout\n\n"
                f"{m['new_rate_averages']} direct averages, "
                f"{m['reused_excited_coefficients']} recovered excited rates/diagnostics, "
                "28 exact ground reuses and four CR/full forwards at fixed ne/betas. "
                "Policies remain separate; no interpolation. Query Te2.5 stays excluded.\n\n"
            )
            text += (
                "![Direct spectra](local-nodes.png)\n\n![Holdout distances](local-holdout.png)\n\n"
            )
            text += (
                "| onset | domain | mode | first Te/eV | scale | relative L2 |\n"
                "|---|---|---|---:|---:|---:|\n"
            )
            for r in rows:
                if r["rank"] == 1:
                    text += (
                        f"|{r['onset_policy']}|{r['domain']}|{r['mode']}|{r['temperature_eV']:g}|"
                        f"{r['brightness_scale']:.9g}|{r['relative_l2']:.9g}|\n"
                    )
            text += (
                "\n保留34/40逐级、unreviewed、外给β和闭合边界；只扩展固定条件小库。"
                "分数不是概率/置信区间，离散首位不等于恢复2.5；未更新1080库或在线模型。\n"
                if lang == "zh"
                else "\nRetain 34/40 stepwise coverage, unreviewed sources, "
                "external betas and closure gaps. Scores are not probabilities/confidence "
                "intervals. First sampled Te is not recovery of2.5; the1080library and online "
                "models were not updated.\n"
            )
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(bindings)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            forward_summary=summary,
            holdout_score_rows=len(rows),
            holdout_summary=[r for r in rows if r["rank"] == 1],
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST},
        )
        m["content_sha256"] = digest(m)
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--recovery-checkpoint", type=Path)
    args = parser.parse_args()
    result = build(args.config, args.output, recovery_checkpoint=args.recovery_checkpoint)
    print(
        canonical(
            {
                k: result[k]
                for k in (
                    "status",
                    "duration_s",
                    "new_rate_averages",
                    "population_solves",
                    "full_spectrum_forwards",
                    "holdout_summary",
                )
            }
        ).decode()
    )
