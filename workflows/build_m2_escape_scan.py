"""Independent resonance-beta scan and physics-only nontrivial line-ratio screening."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.resonance_reweight import reweight_resonance_escape
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    solve_population,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from arspectwin.spectra.ratio_robustness import evaluate_ratio, representative_branches
from workflows import build_m2_4s_mixing as prior
from workflows import build_m2_ngfsrdw_comparison as table_io

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "escape-scan.manifest.json"
Beta = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]


class EscapeScanRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    simulation_assumption_only: Literal[True]
    beta_1s4: tuple[Beta, ...]
    beta_1s2: tuple[Beta, ...]
    min_endpoint_ratio_change: float = Field(strict=True, gt=0, allow_inf_nan=False)
    max_nuisance_ratio_factor: float = Field(strict=True, ge=1, allow_inf_nan=False)
    screening_is_engineering_policy_not_physical_accuracy: Literal[True]

    @model_validator(mode="after")
    def ordered(self) -> EscapeScanRequest:
        for axis in (self.beta_1s4, self.beta_1s2):
            if len(axis) < 2 or tuple(sorted(set(axis))) != axis or axis[-1] != 1.0:
                raise ValueError("ordered unique beta axes with at least2values and beta1 required")
        return self


def inspect(directory: Path) -> dict[str, Any]:
    """Verify saved bytes/source identities only; no scan replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    m = read_json(root / MANIFEST)
    if m["content_sha256"] != digest({k: v for k, v in m.items() if k != "content_sha256"}):
        raise ValueError("escape manifest identity mismatch")
    outputs = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat output inventory required")
        if path.name != MANIFEST:
            outputs[path.name] = pin(path)["sha256"]
    if m["directory"] != str(root) or outputs != m["output_hashes"]:
        raise ValueError("escape scan inventory mismatch")
    for r in m["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("escape source identity mismatch")
    return m


def _plot(
    root: Path,
    z: dict[str, Any],
    ranking: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    transitions: dict[str, int],
) -> None:
    chosen = min(
        range(len(cases)),
        key=lambda i: (
            abs(cases[i]["electron_temperature_eV"] - 3),
            abs(np.log10(cases[i]["electron_density_m3"]) - 16),
        ),
    )
    axis4 = z["beta_1s4"]
    axis2 = z["beta_1s2"]
    labels4 = ["0*" if b == 0 else f"{b:g}" for b in axis4]
    labels2 = ["0*" if b == 0 else f"{b:g}" for b in axis2]
    wavelengths = z["line_centers_m"] * 1e9
    numerator = int(np.argmin(abs(wavelengths - 750.39)))
    denominator = int(np.argmin(abs(wavelengths - 811.53)))
    lines = z["line_radiance_W_m2_sr"]
    ratios = lines[..., numerator] / lines[..., denominator]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    meta = (
        z["population_fraction"][0, chosen, :, :, 1] + z["population_fraction"][0, chosen, :, :, 3]
    )
    im = axes[0, 0].imshow(np.log10(meta), origin="lower", aspect="auto", cmap="Blues")
    axes[0, 0].set(
        xticks=np.arange(len(axis2)),
        xticklabels=labels2,
        yticks=np.arange(len(axis4)),
        yticklabels=labels4,
        xlabel="beta(1s2)",
        ylabel="beta(1s4)",
        title="log10 metastable fraction;Te3eV/ne1e16;zero onset",
    )
    fig.colorbar(im, ax=axes[0, 0], label="log10(1s5+1s3 fraction)")
    im = axes[0, 1].imshow(ratios[0, chosen], origin="lower", aspect="auto", cmap="viridis")
    axes[0, 1].set(
        xticks=np.arange(len(axis2)),
        xticklabels=labels2,
        yticks=np.arange(len(axis4)),
        yticklabels=labels4,
        xlabel="beta(1s2)",
        ylabel="beta(1s4)",
        title="750.39/811.53nm integrated-radiance ratio",
    )
    fig.colorbar(im, ax=axes[0, 1], label="Line ratio")
    candidates = [r for r in ranking if r["domain"] == "positive_beta_only"][:10]
    x = [r["min_temperature_log_span"] for r in candidates]
    y = [np.log(r["worst_nuisance_ratio_factor"]) for r in candidates]
    axes[1, 0].scatter(x, y, c=["#599C9A" if r["eligible"] else "#D17B34" for r in candidates])
    for j, (a, b) in enumerate(zip(x, y, strict=True)):
        axes[1, 0].annotate(str(j + 1), (a, b), fontsize=7)
    axes[1, 0].axhline(np.log(z["max_nuisance_ratio_factor"]), color="#777777", ls="--", lw=0.8)
    axes[1, 0].axvline(np.log1p(z["min_endpoint_ratio_change"]), color="#777777", ls=":", lw=0.8)
    axes[1, 0].set(
        xlabel="Minimum |log R(5eV)/R(1eV)|",
        ylabel="Worst log(max/min) at fixed Te",
        title="Top10 nontrivial pairs;green passes all screens",
    )
    if candidates:
        best = candidates[0]
        n = transitions[best["numerator_transition_id"]]
        d = transitions[best["denominator_transition_id"]]
        for k, label in enumerate(z["onset_policies"]):
            med = []
            lo = []
            hi = []
            for temp in z["temperature_eV"]:
                ids = [i for i, c in enumerate(cases) if c["electron_temperature_eV"] == temp]
                values = (lines[k, ids, ..., n] / lines[k, ids, ..., d])[:, np.asarray(axis4) > 0][
                    :, :, np.asarray(axis2) > 0
                ]
                lo.append(values.min())
                hi.append(values.max())
                med.append(np.median(values))
            color = ("#34576F", "#D17B34")[k]
            axes[1, 1].fill_between(z["temperature_eV"], lo, hi, alpha=0.15, color=color)
            axes[1, 1].plot(z["temperature_eV"], med, "o-", label=label, color=color)
        axes[1, 1].set(
            xlabel="Te / eV",
            ylabel="Integrated-radiance ratio",
            title=f"Rank1:{best['numerator_nm']:.2f}/{best['denominator_nm']:.2f}nm;"
            f"eligible={best['eligible']}",
        )
        axes[1, 1].legend(fontsize=7)
    fig.suptitle(
        "Independent resonance escape assumptions and ratio screening;0*=mathematical boundary",
        fontsize=12,
    )
    fig.savefig(root / "escape-map.png", dpi=180)
    fig.savefig(root / "escape-map.svg")
    plt.close(fig)


def build(
    baseline_directory: Path, atomic_path: Path, raw_path: Path, config_path: Path, output: Path
) -> dict[str, Any]:
    started = perf_counter()
    for p in (baseline_directory, atomic_path, raw_path, config_path, output):
        no_links(p.absolute())
    baseline, atomic_path, raw_path, config_path, root = (
        p.resolve() for p in (baseline_directory, atomic_path, raw_path, config_path, output)
    )
    safe_output(root, [baseline, atomic_path, raw_path, config_path])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    request = EscapeScanRequest.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    atomic = load_atomic_snapshot(atomic_path).snapshot
    resonance = extract_resonance_snapshot(raw_path, atomic)
    parent = prior.inspect(baseline)
    metadata = read_json(baseline / "mixing-reference.json")
    if parent["status"] != "completed" or metadata["mixing_pairs"] != 6:
        raise ValueError("completed six-pair mixing baseline required")
    if not any(
        Path(r["path"]).resolve() == atomic_path and r["sha256"] == pin(atomic_path)["sha256"]
        for r in parent["source_bindings"]
    ):
        raise ValueError("atomic source identity not bound to baseline")
    if set(metadata["escape_factors"].values()) != {1.0}:
        raise ValueError("beta1 saved reference required for exact reuse")
    rlevels = sorted(
        (level for level in resonance.levels if level.energy_eV > 0),
        key=lambda level: level.energy_eV,
    )
    if len(rlevels) != 2 or not np.allclose(
        [level.energy_eV for level in rlevels], [11.62359272, 11.82807116], rtol=0, atol=1e-7
    ):
        raise ValueError("explicit1s4/1s2 resonance identity mismatch")
    r4, r2 = (level.level_id for level in rlevels)
    with np.load(baseline / "spectra.npz", allow_pickle=False) as saved:
        old = {
            k: saved[k].copy()
            for k in (
                "state_ids",
                "case_index",
                "onset_policies",
                "matrix_s",
                "population_fraction",
                "integrated_line_radiance_W_m2_sr",
                "transition_ids",
                "line_centers_m",
            )
        }
    states = tuple(str(s) for s in old["state_ids"])
    policies = tuple(str(p) for p in old["onset_policies"])
    indices = tuple(int(i) for i in old["case_index"])
    if (
        states != ("ar-i-ground", *(level.level_id for level in atomic.levels))
        or policies != ("zero_onset", "clipped_table")
        or indices != tuple(range(9))
        or tuple(old["transition_ids"]) != tuple(t.transition_id for t in atomic.transitions)
    ):
        raise ValueError("saved state/case/policy/branch order mismatch")
    cases = {(c["onset_policy"], c["case_index"]): c for c in metadata["cases"]}
    if len(cases) != 18 or set(cases) != {(p, i) for p in policies for i in indices}:
        raise ValueError("complete saved case metadata required")
    conditions = [cases[policies[0], i] for i in indices]
    for i in indices:
        if any(
            cases[policies[0], i][key] != cases[policies[1], i][key]
            for key in ("electron_temperature_eV", "electron_density_m3")
        ):
            raise ValueError("saved onset arms have different conditions")
    temperatures = tuple(sorted({float(c["electron_temperature_eV"]) for c in conditions}))
    densities = tuple(sorted({float(c["electron_density_m3"]) for c in conditions}))
    grid = {
        (float(c["electron_temperature_eV"]), float(c["electron_density_m3"])): i
        for i, c in enumerate(conditions)
    }
    if (
        len(temperatures) < 3
        or len(grid) != len(temperatures) * len(densities)
        or len(grid) != len(indices)
    ):
        raise ValueError("complete temperature/density grid required for ratio screening")
    spectrum_request = PopulationSpectrumRequest.model_validate(
        read_json(baseline / "request.snapshot.json")["spectrum_request"]
    )
    proc_rows = table_io._rows(baseline / "processes.csv")
    bases = {}
    for k, policy in enumerate(policies):
        for i in indices:
            active = tuple(
                RateProcess(
                    r["process_id"],
                    r["from_state"],
                    r["to_state"] or None,
                    float(r["rate_s"]),
                    r["process_group"],
                    r["process_type"],
                )
                for r in proc_rows
                if r["onset_policy"] == policy and int(r["case_index"]) == i
            )
            if len(active) != 139:
                raise ValueError("139 saved processes per case required")
            base = MaxwellianReferenceNetwork(
                RateSystem(states, old["matrix_s"][k, i], np.zeros(len(states))), active, (), ()
            )
            # Verify sourced beta*A and process/matrix identity even for reused reference points.
            reweight_resonance_escape(
                base,
                atomic,
                resonance,
                baseline_escape_factors=metadata["escape_factors"],
                escape_factors=metadata["escape_factors"],
            )
            bases[k, i] = base
    reps = representative_branches(
        atomic,
        wavelength_min_nm=spectrum_request.instrument.wavelength_min_nm,
        wavelength_max_nm=spectrum_request.instrument.wavelength_max_nm,
    )
    if len(reps) < 2:
        raise ValueError("at least two distinct in-band upper levels required")
    paths = [
        atomic_path,
        raw_path,
        config_path,
        *baseline.iterdir(),
        *(Path(r["path"]) for r in parent["source_bindings"]),
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/resonance_reweight.py",
        WORKSPACE / "src/arspectwin/spectra/ratio_robustness.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        reused_baselines=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
        fits=0,
        random_noise_draws=0,
        max_population_relative_residual=0.0,
        max_relative_column_conservation=0.0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                request=request.model_dump(mode="json"),
                baseline_directory=str(baseline),
                resonance_state_ids={"1s4": r4, "1s2": r2},
                primary_duplicate_policy="keep_first",
                zero_beta_is_mathematical_boundary=True,
            ),
        )
        shape = (2, len(indices), len(request.beta_1s4), len(request.beta_1s2))
        pops = np.zeros((*shape, len(states)))
        matrices = np.zeros((*shape, len(states), len(states)))
        areas = np.zeros((*shape, len(atomic.transitions)))
        reused = np.zeros(shape, dtype=bool)
        scan_rows = []
        for k, policy in enumerate(policies):
            for i in indices:
                for a, b4 in enumerate(request.beta_1s4):
                    for b, b2 in enumerate(request.beta_1s2):
                        net = reweight_resonance_escape(
                            bases[k, i],
                            atomic,
                            resonance,
                            baseline_escape_factors=metadata["escape_factors"],
                            escape_factors={r4: b4, r2: b2},
                        )
                        matrix = net.system.matrix_s
                        if b4 == b2 == 1.0:
                            pop = old["population_fraction"][k, i]
                            line = old["integrated_line_radiance_W_m2_sr"][k, i]
                            reused[k, i, a, b] = True
                            manifest["reused_baselines"] += 1
                            residual = float(cases[policy, i]["population_relative_residual"])
                        else:
                            manifest["population_solves"] += 1
                            sol = solve_population(net.system, PopulationConstraint(1.0))
                            pop = sol.population_m3
                            line = prior._areas(atomic, states, pop, spectrum_request)
                            residual = sol.relative_residual
                        conservation = float(
                            np.max(abs(matrix.sum(axis=0))) / np.max(np.sum(abs(matrix), axis=0))
                        )
                        if (
                            residual > 1e-10
                            or conservation > 1e-14
                            or abs(pop.sum() - 1) > 1e-10
                            or np.any(pop < 0)
                            or not np.all(np.isfinite(line))
                            or np.any(line <= 0)
                        ):
                            raise ValueError(
                                "escape scan population/conservation/line invariant failed"
                            )
                        manifest["max_population_relative_residual"] = max(
                            manifest["max_population_relative_residual"], residual
                        )
                        manifest["max_relative_column_conservation"] = max(
                            manifest["max_relative_column_conservation"], conservation
                        )
                        pops[k, i, a, b] = pop
                        matrices[k, i, a, b] = matrix
                        areas[k, i, a, b] = line
                        scan_rows.append(
                            dict(
                                onset_policy=policy,
                                case_index=i,
                                electron_temperature_eV=conditions[i]["electron_temperature_eV"],
                                electron_density_m3=conditions[i]["electron_density_m3"],
                                beta_1s4=b4,
                                beta_1s2=b2,
                                reused_baseline=bool(reused[k, i, a, b]),
                                ground_fraction=float(pop[0]),
                                metastable_sum=float(pop[[1, 3]].sum()),
                                line_sum_W_m2_sr=float(line.sum()),
                                population_relative_residual=residual,
                                relative_column_conservation=conservation,
                            )
                        )
        transition_indices = {t.transition_id: j for j, t in enumerate(atomic.transitions)}
        upper_ids = tuple(t.upper_level_id for t in atomic.transitions)
        prior_reps = [
            dict(
                upper_level_id=t.upper_level_id,
                transition_id=t.transition_id,
                wavelength_nm=t.wavelength_nm,
                einstein_a_s=t.einstein_a_s,
            )
            for t in reps
        ]
        table_io._csv(root / "representative-lines.csv", prior_reps)
        arranged = np.stack(
            [
                np.stack([areas[:, grid[temp, density]] for temp in temperatures], axis=0)
                for density in densities
            ],
            axis=0,
        )
        # Arranged axes:density,temperature,onset,beta4,beta2,line.
        ranking = []
        for domain in ("positive_beta_only", "including_zero_boundary"):
            mask4 = (
                np.asarray(request.beta_1s4) > 0
                if domain == "positive_beta_only"
                else np.ones(len(request.beta_1s4), dtype=bool)
            )
            mask2 = (
                np.asarray(request.beta_1s2) > 0
                if domain == "positive_beta_only"
                else np.ones(len(request.beta_1s2), dtype=bool)
            )
            subset = arranged[:, :, :, mask4, :, :][:, :, :, :, mask2, :]
            sample_grid = subset.reshape(
                len(densities), len(temperatures), -1, len(atomic.transitions)
            )
            for n, d in combinations(reps, 2):
                score = evaluate_ratio(
                    sample_grid,
                    temperature_eV=temperatures,
                    upper_state_ids=upper_ids,
                    numerator_index=transition_indices[n.transition_id],
                    denominator_index=transition_indices[d.transition_id],
                    min_endpoint_ratio_change=request.min_endpoint_ratio_change,
                    max_nuisance_ratio_factor=request.max_nuisance_ratio_factor,
                )
                ranking.append(
                    dict(
                        domain=domain,
                        numerator_transition_id=n.transition_id,
                        denominator_transition_id=d.transition_id,
                        numerator_nm=n.wavelength_nm,
                        denominator_nm=d.wavelength_nm,
                        **asdict(score),
                    )
                )
        ranking.sort(
            key=lambda r: (
                r["domain"],
                not r["eligible"],
                float("inf") if r["confounding_score"] is None else r["confounding_score"],
                -r["min_temperature_log_span"],
            )
        )
        for domain in ("positive_beta_only", "including_zero_boundary"):
            for rank, r in enumerate((r for r in ranking if r["domain"] == domain), 1):
                r["rank"] = rank
        table_io._csv(root / "ratio-screening.csv", ranking)
        table_io._csv(root / "scan-cases.csv", scan_rows)
        z = dict(
            state_ids=np.array(states),
            onset_policies=np.array(policies),
            case_index=np.array(indices),
            temperature_eV=np.array(temperatures),
            electron_density_m3=np.array(densities),
            case_temperature_eV=np.array([c["electron_temperature_eV"] for c in conditions]),
            case_electron_density_m3=np.array([c["electron_density_m3"] for c in conditions]),
            beta_1s4=np.array(request.beta_1s4),
            beta_1s2=np.array(request.beta_1s2),
            population_fraction=pops,
            matrix_s=matrices,
            line_radiance_W_m2_sr=areas,
            reused_baseline=reused,
            transition_ids=old["transition_ids"],
            line_centers_m=old["line_centers_m"],
        )
        np.savez_compressed(root / "scan.npz", **z)
        summary = dict(
            schema_version="1.0.0",
            model="conditional_independent_resonance_escape_scan",
            parameter_combinations=int(np.prod(shape)),
            population_solves=manifest["population_solves"],
            reused_baselines=manifest["reused_baselines"],
            new_rate_averages=0,
            source_forwards=0,
            instrument_forwards=0,
            candidate_upper_pairs=len(reps) * (len(reps) - 1) // 2,
            representative_upper_states=len(reps),
            eligible_counts={
                domain: sum(r["eligible"] for r in ranking if r["domain"] == domain)
                for domain in ("positive_beta_only", "including_zero_boundary")
            },
            engineering_screen=request.model_dump(mode="json"),
            joint_nuisance_axes=["beta1s4", "beta1s2", "onset", "electron_density"],
            monotonicity_only_at_sampled_temperatures=True,
            noise_or_calibration_not_evaluated=True,
            radiation_transport_solved=False,
            zero_beta_mathematical_boundary=True,
            human_review_granted=False,
            default_promoted=False,
            complete_physical_4s_closure=False,
            optical_thin_red_nir_observation_imposed_not_verified=True,
            source_review_status="unreviewed",
            primary_duplicate_policy="keep_first",
            rights=metadata["rights"],
        )
        atomic_json(root / "escape-reference.json", summary)
        _plot(
            root,
            {
                **z,
                "max_nuisance_ratio_factor": request.max_nuisance_ratio_factor,
                "min_endpoint_ratio_change": request.min_endpoint_ratio_change,
            },
            ranking,
            conditions,
            transition_indices,
        )
        for lang in ("zh", "en"):
            text = (
                "# 共振逃逸与线比稳健性扫描\n\n两个独立β轴；零值只是数学边界。"
                "同上能级分支比不作为温度诊断；筛选阈值为工程策略，不代表精度。\n\n"
                if lang == "zh"
                else "# Resonance escape and ratio robustness\n\nIndependent beta axes;"
                "zero is a mathematical boundary. Same-upper branching ratios are excluded. "
                "Screening limits are engineering policy,not accuracy.\n\n"
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as f:
                f.write(
                    text + "![Map](escape-map.png)\n\n[Ratio screening](ratio-screening.csv) / "
                    "[Case grid](scan-cases.csv)\n"
                )
        manifest["status"] = "completed"
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for r in bindings:
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            manifest.update(status="failed", error=dict(type="SourceChanged", message=r["path"]))
    manifest["duration_s"] = perf_counter() - started
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.is_file()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    return inspect(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    m = build(
        WORKSPACE / "reports/m2_4s_mixing_20261022_v0.1.0",
        WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        WORKSPACE / "data/raw/nist_asd_ArI_nist_export_20260911.txt",
        WORKSPACE / "configs/models/ar_i_escape_scan_stage159_v0.1.0.yaml",
        args.output,
    )
    print(
        json.dumps(
            {k: m[k] for k in ("status", "duration_s", "directory", "error")}, ensure_ascii=False
        )
    )
    if m["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
