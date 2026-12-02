"""Run an explicit, unreviewed NGFSRDW onset-policy reference comparison once."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCrossSectionProcess, parse_lxcat_cross_sections
from arspectwin.kinetics.maxwellian_network import (
    MaxwellianCollisionPair,
    MaxwellianReferenceNetwork,
)
from arspectwin.kinetics.ngfsrdw_stepwise import (
    OnsetPolicy,
    average_ngfsrdw_maxwellian,
    map_ngfsrdw_processes,
)
from arspectwin.kinetics.stepwise_4s4p import stepwise_pair_inventory
from arspectwin.kinetics.stepwise_input import (
    attach_stepwise_selection,
    load_stepwise_rate_selection,
)
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    solve_population,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_maxwellian_network as old_network
from workflows import build_m2_resonance_comparison as old_comparison

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "ngfsrdw-comparison.manifest.json"
POLICIES: tuple[OnsetPolicy, ...] = ("zero_onset", "clipped_table")


def inspect(directory: Path) -> dict[str, Any]:
    """Check saved bytes/source bindings, never re-solve or re-integrate."""
    no_links(directory.absolute())
    root = directory.resolve()
    manifest = read_json(root / MANIFEST)
    if manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("comparison manifest identity mismatch")
    outputs = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat output inventory required")
        if p.name != MANIFEST:
            outputs[p.name] = pin(p)["sha256"]
    if manifest["directory"] != str(root) or outputs != manifest["output_hashes"]:
        raise ValueError("comparison inventory mismatch")
    for r in manifest["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("comparison source identity mismatch")
    return manifest


def _csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _figure(root: Path, arrays: dict[str, Any], cases: list[dict[str, Any]]) -> None:
    """Four panels with fixed typography/palette; only saved comparison values."""
    middle = min(
        range(len(cases)),
        key=lambda j: (
            abs(cases[j]["electron_temperature_eV"] - 3),
            abs(np.log10(cases[j]["electron_density_m3"]) - 16),
        ),
    )
    labels = ["1s5 (J=2)", "1s4 (J=1)", "1s3 (J=0)", "1s2 (J=1)"]
    x = np.arange(4)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    for values, name, color, offset in (
        (arrays["baseline_population_fraction"], "No stepwise feed", "#34576F", -0.24),
        (arrays["population_fraction"][0], "Zero-onset model", "#D17B34", 0.0),
        (arrays["population_fraction"][1], "Clipped-table model", "#599C9A", 0.24),
    ):
        axes[0, 0].bar(x + offset, values[middle, 1:5], width=0.23, label=name, color=color)
    axes[0, 0].set(
        xticks=x,
        xticklabels=labels,
        yscale="log",
        ylabel="Fraction of total Ar",
        title="4s populations; selected Te/ne",
    )
    axes[0, 0].legend(fontsize=7)
    centers = arrays["line_centers_m"] * 1e9
    for k, policy in enumerate(POLICIES):
        axes[0, 1].plot(
            centers,
            arrays["line_ratio_factors"][k, middle],
            "o",
            ms=4,
            label=policy,
            color=("#D17B34", "#599C9A")[k],
        )
    axes[0, 1].axhline(1, lw=0.8, color="#777777")
    axes[0, 1].set(
        xlabel="Air line center / nm",
        ylabel="Line-ratio / no-stepwise ratio",
        title="Ratios to fixed811.53nm reference",
    )
    axes[0, 1].legend(fontsize=7)
    nm = arrays["pixel_centers_m"] * 1e9
    axes[1, 0].plot(
        nm, arrays["baseline_expected_linear_counts"][middle], label="No stepwise", color="#34576F"
    )
    for k, policy in enumerate(POLICIES):
        axes[1, 0].plot(
            nm,
            arrays["expected_linear_counts"][k, middle],
            label=policy,
            alpha=0.8,
            color=("#D17B34", "#599C9A")[k],
        )
    axes[1, 0].set(
        xlabel="Air wavelength / nm",
        ylabel="Expected counts per pixel",
        yscale="log",
        title="Same generic instrument; no random noise",
    )
    axes[1, 0].legend(fontsize=7)
    difference = arrays["integrated_line_radiance_W_m2_sr"][1]
    difference = np.max(
        abs(difference / arrays["integrated_line_radiance_W_m2_sr"][0] - 1), axis=-1
    )
    axes[1, 1].plot(np.arange(len(cases)), 100 * difference, "o-", color="#34576F")
    axes[1, 1].set(
        xlabel="Selected case position",
        ylabel="Largest line-area difference / %",
        title="Onset-model sensitivity; NOT physical uncertainty",
    )
    selected = cases[middle]
    fig.suptitle(
        "NGFSRDW34-pair conditional reference — "
        f"selected Te={selected['electron_temperature_eV']:g}eV, "
        f"ne={selected['electron_density_m3']:g}m⁻³",
        fontsize=12,
    )
    fig.savefig(root / "comparison.png", dpi=180)
    fig.savefig(root / "comparison.svg")
    plt.close(fig)


def build(
    baseline_directory: Path,
    atomic_path: Path,
    source_manifest: Path,
    output: Path,
    *,
    case_indices: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    """Explicit reference path; intentionally retains unreviewed source labels."""
    started = perf_counter()
    for p in (baseline_directory, atomic_path, source_manifest, output):
        no_links(p.absolute())
    baseline, atomic_path, source_manifest, root = (
        p.resolve() for p in (baseline_directory, atomic_path, source_manifest, output)
    )
    safe_output(root, [baseline, atomic_path, source_manifest])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen result forbidden")
    source = yaml.safe_load(source_manifest.read_text(encoding="utf-8"))
    if (
        source["schema_version"] != "1.0.0"
        or source["database"] != "NGFSRDW database"
        or source["review_status"] != "unreviewed"
        or source["redistribution_allowed"] is not False
        or source["commercial_use_allowed"] is not False
        or source["human_review_granted"] is not False
        or source["threshold_model_physically_validated"] is not False
    ):
        raise ValueError("explicit restricted/unreviewed NGFSRDW source manifest required")
    raw_paths = []
    processes: list[LXCatCrossSectionProcess] = []
    for record in source["files"]:
        path = (WORKSPACE / record["path"]).resolve()
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("raw source identity mismatch")
        raw_paths.append(path)
        dataset = parse_lxcat_cross_sections(path.read_text(encoding="utf-8"))
        if dataset.database_name != source["database"]:
            raise ValueError("wrong source database")
        if len(dataset.processes) != len(record["selected_process_ids"]):
            raise ValueError("selected/downloaded process count mismatch")
        processes.extend(dataset.processes)
    atomic = load_atomic_snapshot(atomic_path).snapshot
    mapped = map_ngfsrdw_processes(tuple(processes), atomic)
    supported = tuple(m for m in mapped if m.threshold_interval_supported)
    if not supported:
        raise ValueError("no supported threshold intervals")
    parent = old_comparison.inspect(baseline)
    metadata = read_json(baseline / "comparison.json")
    if parent["status"] != "completed" or metadata["complete_physical_4s_closure"] is not False:
        raise ValueError("completed restricted baseline required")
    if not any(
        Path(r["path"]).resolve() == atomic_path and r["sha256"] == pin(atomic_path)["sha256"]
        for r in parent["source_bindings"]
    ):
        raise ValueError("atomic identity not bound to baseline")
    network_root = Path(metadata["network_directory"])
    network_parent = old_network.inspect(network_root)
    if network_parent["status"] != "completed":
        raise ValueError("completed ground collision-pair source required")
    cases = metadata["cases"]
    selected = tuple(range(len(cases))) if case_indices is None else case_indices
    if (
        not selected
        or any(type(i) is not int or not 0 <= i < len(cases) for i in selected)
        or tuple(sorted(set(selected))) != selected
    ):
        raise ValueError("nonempty ordered unique valid case indices required")
    request = PopulationSpectrumRequest.model_validate(
        read_json(baseline / "request.snapshot.json")["spectrum_request"]
    )
    with np.load(baseline / "spectra.npz", allow_pickle=False) as z:
        old = {k: z[k].copy() for k in z.files}
    states = tuple(str(s) for s in old["state_ids"])
    if (
        states != (request.ground_state_id, *(level.level_id for level in atomic.levels))
        or tuple(old["transition_ids"]) != tuple(t.transition_id for t in atomic.transitions)
        or tuple(old["case_index"]) != tuple(range(len(cases)))
    ):
        raise ValueError("baseline state/branch/case order mismatch")
    active_rows = _rows(baseline / "processes.csv")
    pair_rows = _rows(network_root / "collision-pairs.csv")
    bases = {}
    for i in selected:
        active = tuple(
            RateProcess(
                r["process_id"],
                r["from_state"],
                r["to_state"] or None,
                float(r["rate_s"]),
                r["process_group"],
                r["process_type"],
            )
            for r in active_rows
            if int(r["case_index"]) == i
        )
        pairs = tuple(
            MaxwellianCollisionPair(
                r["source_process_id"],
                r["level_id"],
                float(r["atomic_gap_eV"]),
                float(r["nominal_threshold_eV"]),
                float(r["threshold_minus_atomic_gap_eV"]),
                int(r["lower_degeneracy"]),
                int(r["upper_degeneracy"]),
                float(r["excitation_rate_m3_s"]),
                float(r["deexcitation_rate_m3_s"]),
            )
            for r in pair_rows
            if int(r["case_index"]) == i
        )
        if len(active) != 59 or len(pairs) != 14:
            raise ValueError("baseline process/pair inventory mismatch")
        bases[i] = MaxwellianReferenceNetwork(
            RateSystem(states, old["matrix_s"][i], np.zeros(len(states))),
            active,
            (),
            pairs,
        )
    paths = [
        source_manifest,
        atomic_path,
        *raw_paths,
        *baseline.iterdir(),
        *network_root.iterdir(),
        *(Path(r["path"]) for r in parent["source_bindings"]),
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/ngfsrdw_stepwise.py",
        WORKSPACE / "src/arspectwin/kinetics/stepwise_input.py",
        WORKSPACE / "src/arspectwin/kinetics/stepwise_4s4p.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        new_rate_averages=0,
        population_solves=0,
        spectra_generated=0,
        baseline_solves=0,
        fits=0,
        random_noise_draws=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                case_indices=selected,
                policies=POLICIES,
                source=source,
                spectrum_request=request.model_dump(mode="json"),
                require_source_review=False,
                explicit_unreviewed_conditional_reference=True,
            ),
        )
        by_pair = {(m.lower_level_id, m.upper_level_id): m for m in mapped}
        coverage = []
        for lower, upper in stepwise_pair_inventory(atomic):
            m = by_pair.get((lower, upper))
            coverage.append(
                dict(
                    lower_level_id=lower,
                    upper_level_id=upper,
                    status="absent_from_export"
                    if m is None
                    else "integrated"
                    if m.threshold_interval_supported
                    else "missing_threshold_interval",
                    lower_paschen="" if m is None else m.lower_paschen,
                    upper_paschen="" if m is None else m.upper_paschen,
                    process_id="" if m is None else m.process.process_id,
                    nominal_threshold_eV="" if m is None else m.process.threshold_eV,
                    atomic_gap_eV="" if m is None else m.atomic_gap_eV,
                    threshold_minus_atomic_gap_eV=""
                    if m is None
                    else m.threshold_minus_atomic_gap_eV,
                    first_energy_eV="" if m is None else m.process.energy_eV[0],
                    last_energy_eV="" if m is None else m.process.energy_eV[-1],
                )
            )
        _csv(root / "coverage.csv", coverage)
        temperatures = sorted({float(cases[i]["electron_temperature_eV"]) for i in selected})
        rate_diagnostics = []
        for policy in POLICIES:
            rate_rows = []
            for temperature in temperatures:
                for m in supported:
                    result = average_ngfsrdw_maxwellian(m.process, temperature, onset_policy=policy)
                    manifest["new_rate_averages"] += 1
                    rate_rows.append(
                        dict(
                            process_id=m.process.process_id,
                            lower_level_id=m.lower_level_id,
                            upper_level_id=m.upper_level_id,
                            electron_temperature_eV=temperature,
                            atomic_gap_eV=m.atomic_gap_eV,
                            rate_coefficient_m3_s=result.rate_coefficient_m3_s,
                        )
                    )
                    rate_diagnostics.append(
                        dict(
                            process_id=m.process.process_id,
                            electron_temperature_eV=temperature,
                            **asdict(result),
                        )
                    )
            csv_path = root / f"rates-{policy}.csv"
            _csv(csv_path, rate_rows)
            rate_manifest = dict(
                schema_version="1.0.0",
                atomic_sha256=pin(atomic_path)["sha256"],
                coefficient_sha256=pin(csv_path)["sha256"],
                distribution_model="Maxwellian",
                temperature_axis="electron_temperature_eV",
                rate_unit="m3/s",
                coverage_mode="declared_subset",
                provenance=dict(
                    source_reference=(
                        "NGFSRDW/LXCat; Srivastava2006 and Gangwar2012; see source manifest"
                    ),
                    data_kind="source_supported",
                    review_status="unreviewed",
                    derivation=f"Direct Maxwellian average; explicit onset_policy={policy}; "
                    "no high-energy extrapolation; threshold model not physically validated",
                    redistribution_allowed=False,
                ),
            )
            with (root / f"rates-{policy}.manifest.yaml").open("x", encoding="utf-8") as f:
                yaml.safe_dump(rate_manifest, f, sort_keys=False)
        _csv(root / "rate-diagnostics.csv", rate_diagnostics)
        populations: list[Any] = []
        matrices: list[Any] = []
        sources: list[Any] = []
        expected: list[Any] = []
        adc: list[Any] = []
        saturation: list[Any] = []
        areas: list[Any] = []
        factors: list[Any] = []
        case_rows: list[dict[str, Any]] = []
        population_rows: list[dict[str, Any]] = []
        line_rows: list[dict[str, Any]] = []
        process_rows: list[dict[str, Any]] = []
        reference = tuple(str(t) for t in old["transition_ids"]).index(
            metadata["reference_transition_id"]
        )
        for policy in POLICIES:
            pp, mm, ss, ee, aa, zz, ll, ff = ([] for _ in range(8))
            for i in selected:
                c = cases[i]
                selection = load_stepwise_rate_selection(
                    root / f"rates-{policy}.csv",
                    root / f"rates-{policy}.manifest.yaml",
                    atomic_path,
                    electron_temperature_eV=float(c["electron_temperature_eV"]),
                    require_source_review=False,
                )
                full = attach_stepwise_selection(
                    bases[i],
                    selection,
                    electron_density_m3=float(c["electron_density_m3"]),
                    include_excitation=True,
                    include_deexcitation=True,
                    require_source_review=False,
                )
                manifest["population_solves"] += 1
                sol = solve_population(full.network.system, PopulationConstraint(1.0))
                pop = sol.population_m3
                matrix = full.network.system.matrix_s
                conservation = float(
                    np.max(abs(matrix.sum(axis=0))) / np.max(np.sum(abs(matrix), axis=0))
                )
                if (
                    conservation > 1e-14
                    or sol.relative_residual > 1e-10
                    or abs(pop.sum() - 1) > 1e-10
                ):
                    raise ValueError("population/conservation invariant failed")
                manifest["spectra_generated"] += 1
                spectrum = simulate_population_spectrum(
                    snapshot=atomic,
                    state_ids=states,
                    population_fraction=pop,
                    request=request,
                )
                lines = spectrum.integrated_line_radiance_W_m2_sr
                old_lines = old["integrated_line_radiance_W_m2_sr"][i]
                if np.any(lines <= 0) or np.any(old_lines <= 0):
                    raise ValueError("positive line radiances required for ratios")
                ratio = (lines / lines[reference]) / (old_lines / old_lines[reference])
                pp.append(pop)
                mm.append(matrix)
                ss.append(spectrum.source_spectral_density_W_m2_sr_m)
                ee.append(spectrum.observation.expected_linear_counts)
                aa.append(spectrum.observation.counts)
                zz.append(spectrum.observation.saturated_mask)
                ll.append(lines)
                ff.append(ratio)
                case_rows.append(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        electron_temperature_eV=c["electron_temperature_eV"],
                        electron_density_m3=c["electron_density_m3"],
                        active_processes=len(full.network.active_processes),
                        matrix_rank=int(np.linalg.matrix_rank(matrix)),
                        population_relative_residual=sol.relative_residual,
                        relative_column_conservation=conservation,
                        ground_fraction=float(pop[0]),
                        line_ratio_min_factor=float(ratio.min()),
                        line_ratio_max_factor=float(ratio.max()),
                        **spectrum.diagnostics,
                    )
                )
                population_rows.extend(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        state_id=s,
                        baseline_fraction=float(old["population_fraction"][i, j]),
                        fraction=float(pop[j]),
                    )
                    for j, s in enumerate(states)
                )
                line_rows.extend(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        transition_id=t.transition_id,
                        wavelength_nm=t.wavelength_nm,
                        baseline_radiance_W_m2_sr=float(old_lines[j]),
                        radiance_W_m2_sr=float(lines[j]),
                        line_ratio_factor=float(ratio[j]),
                    )
                    for j, t in enumerate(atomic.transitions)
                )
                process_rows.extend(
                    dict(onset_policy=policy, case_index=i, **asdict(p))
                    for p in full.network.active_processes
                )
            for target, values in zip(
                (populations, matrices, sources, expected, adc, saturation, areas, factors),
                (pp, mm, ss, ee, aa, zz, ll, ff),
                strict=True,
            ):
                target.append(values)
        arrays = dict(
            state_ids=np.array(states),
            case_index=np.array(selected),
            onset_policies=np.array(POLICIES),
            population_fraction=np.array(populations),
            baseline_population_fraction=old["population_fraction"][list(selected)],
            matrix_s=np.array(matrices),
            baseline_matrix_s=old["matrix_s"][list(selected)],
            source_wavelength_m=spectrum.source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.array(sources),
            pixel_centers_m=spectrum.observation.pixel_centers_m,
            expected_linear_counts=np.array(expected),
            baseline_expected_linear_counts=old["expected_linear_counts"][list(selected)],
            adc_counts=np.array(adc),
            saturated_mask=np.array(saturation),
            integrated_line_radiance_W_m2_sr=np.array(areas),
            baseline_line_radiance_W_m2_sr=old["integrated_line_radiance_W_m2_sr"][list(selected)],
            line_ratio_factors=np.array(factors),
            transition_ids=old["transition_ids"],
            line_centers_m=old["line_centers_m"],
        )
        np.savez_compressed(root / "spectra.npz", **arrays)
        for name, rows in (
            ("populations", population_rows),
            ("line-radiances", line_rows),
            ("processes", process_rows),
        ):
            _csv(root / f"{name}.csv", rows)
        summary = dict(
            schema_version="1.0.0",
            model="conditional_NGFSRDW34_pair_reference",
            simulation_assumption_only=True,
            mapped_cross_sections=len(mapped),
            integrated_pairs=len(supported),
            missing_pairs=40 - len(supported),
            unlisted_pairs=40 - len(mapped),
            excluded_missing_threshold_interval=len(mapped) - len(supported),
            actual_population_solves=manifest["population_solves"],
            baseline_population_solves=0,
            actual_spectra_generated=manifest["spectra_generated"],
            new_rate_averages=manifest["new_rate_averages"],
            fits=0,
            random_noise_draws=0,
            human_review_granted=False,
            default_promoted=False,
            complete_physical_4s_closure=False,
            threshold_model_physically_validated=False,
            onset_model_difference_is_not_uncertainty_bound=True,
            optically_thin_observation_imposed_not_verified=True,
            instrument_calibrated=False,
            absolute_scale_assumed_not_measured=True,
            escape_factors=metadata["escape_factors"],
            escape_factors_assumed_not_transport_solution=True,
            rights=dict(
                redistribution_allowed=False,
                commercial_use_allowed=False,
                policy_url=source["policy_url"],
            ),
            reference_transition_id=metadata["reference_transition_id"],
            cases=case_rows,
            omitted_mechanisms=[
                "six unresolved4s4p pairs",
                "4s/4p fine-structure mixing",
                "ionization/recombination",
                "wall loss/quenching",
                "radiation transport",
            ],
        )
        atomic_json(root / "comparison.json", summary)
        _figure(root, arrays, [cases[i] for i in selected])
        for lang in ("zh", "en"):
            text = (
                "# NGFSRDW逐级激发条件模拟\n\n真实来源39条，接入34条；比较两种明确的阈值处理。"
                "不是阈值物理验证、完整放电模型或实验精度。历史基准不重算。\n\n"
                if lang == "zh"
                else "# NGFSRDW conditional stepwise reference\n\n"
                "39 sourced tables;34 supported pairs integrated under two explicit onset models. "
                "Not validated threshold physics, a complete discharge or measured accuracy. "
                "No baseline re-solution.\n\n"
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as f:
                f.write(
                    text + "![Comparison](comparison.png)\n\n[Coverage](coverage.csv) / "
                    "[Rates](rate-diagnostics.csv) / [Line comparison](line-radiances.csv)\n"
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
    result = build(
        WORKSPACE / "reports/m2_resonance_comparison_20261021_v0.1.0",
        WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        WORKSPACE / "data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml",
        args.output,
    )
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
