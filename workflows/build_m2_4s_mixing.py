"""Sourced4s mixing, paired channel ablation and explicit duplicate-row sensitivity."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from functools import partial
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from numpy.typing import NDArray
from scipy.constants import elementary_charge

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCrossSectionProcess
from arspectwin.kinetics.maxwellian_network import (
    MaxwellianCollisionPair,
    MaxwellianReferenceNetwork,
)
from arspectwin.kinetics.mixing_4s import (
    MixingCoefficient,
    add_4s_mixing_pairs,
    map_4s_mixing,
    read_mixing_export,
)
from arspectwin.kinetics.ngfsrdw_stepwise import average_ngfsrdw_maxwellian
from arspectwin.kinetics.system import (
    PopulationConstraint,
    PopulationSolution,
    RateProcess,
    RateSystem,
    solve_population,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_ngfsrdw_comparison as prior

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "4s-mixing.manifest.json"
FloatArray = NDArray[np.float64]


def inspect(directory: Path) -> dict[str, Any]:
    """Read-only byte/source verification; no scientific replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    m = read_json(root / MANIFEST)
    if m["content_sha256"] != digest({k: v for k, v in m.items() if k != "content_sha256"}):
        raise ValueError("mixing manifest identity mismatch")
    outputs = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat output inventory required")
        if path.name != MANIFEST:
            outputs[path.name] = pin(path)["sha256"]
    if m["directory"] != str(root) or outputs != m["output_hashes"]:
        raise ValueError("mixing output inventory mismatch")
    for r in m["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("mixing source identity mismatch")
    return m


def _areas(
    atomic: AtomicSnapshot,
    states: tuple[str, ...],
    pop: FloatArray,
    request: PopulationSpectrumRequest,
) -> FloatArray:
    """Optically-thin integrated areas only; no spectral broadening or detector work."""
    levels = {level.level_id: level for level in atomic.levels}
    lookup = dict(zip(states, pop, strict=True))
    result = np.array(
        [
            lookup[t.upper_level_id]
            * t.einstein_a_s
            * (levels[t.upper_level_id].energy_eV - levels[t.lower_level_id].energy_eV)
            * elementary_charge
            for t in atomic.transitions
        ]
    )
    result *= request.total_argon_density_m3 * request.line_of_sight_m / (4 * np.pi)
    if not np.all(np.isfinite(result)) or np.any(result <= 0):
        raise ValueError("positive line areas required")
    return np.asarray(result, dtype=np.float64)


def _solve(network: MaxwellianReferenceNetwork, m: dict[str, Any], kind: str) -> PopulationSolution:
    m["population_solves"] += 1
    m[kind] += 1
    sol = solve_population(network.system, PopulationConstraint(1.0))
    matrix = network.system.matrix_s
    conservation = float(np.max(abs(matrix.sum(axis=0))) / np.max(np.sum(abs(matrix), axis=0)))
    if (
        conservation > 1e-14
        or sol.relative_residual > 1e-10
        or abs(sol.population_m3.sum() - 1) > 1e-10
        or np.any(sol.population_m3 < 0)
    ):
        raise ValueError("mixing population/conservation invariant failed")
    m["max_relative_column_conservation"] = max(m["max_relative_column_conservation"], conservation)
    m["max_population_relative_residual"] = max(
        m["max_population_relative_residual"], sol.relative_residual
    )
    return sol


def _figure(
    root: Path, z: dict[str, Any], cases: list[dict[str, Any]], pair_labels: list[str]
) -> None:
    selected = min(
        range(len(cases)),
        key=lambda j: (
            abs(cases[j]["electron_temperature_eV"] - 3),
            abs(np.log10(cases[j]["electron_density_m3"]) - 16),
        ),
    )
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    x = np.arange(4)
    for values, label, color, offset in (
        (z["baseline_population_fraction"][0], "No mixing:zero onset", "#34576F", -0.24),
        (z["population_fraction"][0], "Mixing:zero onset", "#D17B34", 0),
        (z["population_fraction"][1], "Mixing:clipped table", "#599C9A", 0.24),
    ):
        axes[0, 0].bar(x + offset, values[selected, 1:5], width=0.23, label=label, color=color)
    axes[0, 0].set(
        xticks=x,
        xticklabels=["1s5(J=2)", "1s4(J=1)", "1s3(J=0)", "1s2(J=1)"],
        yscale="log",
        ylabel="Fraction of total Ar",
        title="4s populations",
    )
    axes[0, 0].legend(fontsize=7)
    for k, policy in enumerate(z["onset_policies"]):
        axes[0, 1].plot(
            z["line_centers_m"] * 1e9,
            z["line_ratio_factors"][k, selected],
            "o",
            ms=4,
            label=policy,
            color=("#D17B34", "#599C9A")[k],
        )
    axes[0, 1].axhline(1, color="#777777", lw=0.8)
    axes[0, 1].set(
        xlabel="Air wavelength / nm",
        ylabel="New / no-mixing line ratio",
        title="Same-onset baselines; reference811.53nm",
    )
    axes[0, 1].legend(fontsize=7)
    nm = z["pixel_centers_m"] * 1e9
    axes[1, 0].plot(
        nm, z["baseline_expected_linear_counts"][0, selected], label="No mixing", color="#34576F"
    )
    axes[1, 0].plot(
        nm,
        z["expected_linear_counts"][0, selected],
        label="Mixing:zero onset",
        color="#D17B34",
        alpha=0.8,
    )
    axes[1, 0].set(
        xlabel="Air wavelength / nm",
        ylabel="Expected counts per pixel",
        yscale="log",
        title="Same generic instrument; no random noise",
    )
    axes[1, 0].legend(fontsize=7)
    effect = 100 * np.max(abs(z["ablation_line_ratio_factors"][0] - 1), axis=-1).T
    heat = axes[1, 1].imshow(effect, aspect="auto", cmap="Blues", vmin=0)
    axes[1, 1].set(
        yticks=np.arange(6),
        yticklabels=pair_labels,
        xticks=np.arange(len(cases)),
        xticklabels=[str(c["case_index"]) for c in cases],
        xlabel="Saved case index",
        title="Paired-channel removal:largest line-ratio change",
    )
    fig.colorbar(heat, ax=axes[1, 1], label="% relative to full mixing;zero onset")
    c = cases[selected]
    fig.suptitle(
        f"Sourced4s mixing — selected Te={c['electron_temperature_eV']:g}eV, "
        f"ne={c['electron_density_m3']:g}m⁻³;conditional reference",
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
    """Two onset arms, six pair removals, and keep-last sensitivity; saved baselines only."""
    started = perf_counter()
    for p in (baseline_directory, atomic_path, source_manifest, output):
        no_links(p.absolute())
    baseline, atomic_path, source_manifest, root = (
        p.resolve() for p in (baseline_directory, atomic_path, source_manifest, output)
    )
    safe_output(root, [baseline, atomic_path, source_manifest])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    source = yaml.safe_load(source_manifest.read_text(encoding="utf-8"))
    if (
        source["schema_version"] != "1.0.0"
        or source["database"] != "NGFSRDW database"
        or source["review_status"] != "unreviewed"
        or source["human_review_granted"] is not False
        or source["redistribution_allowed"] is not False
        or source["commercial_use_allowed"] is not False
        or source["threshold_model_physically_validated"] is not False
    ):
        raise ValueError("explicit restricted/unreviewed mixing source manifest required")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    mapped: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    raw_paths = []
    for duplicate in ("keep_first", "keep_last"):
        processes: list[LXCatCrossSectionProcess] = []
        for r in source["files"]:
            path = (WORKSPACE / r["path"]).resolve()
            no_links(path)
            if pin(path)["sha256"] != r["sha256"]:
                raise ValueError("raw source identity mismatch")
            loaded_export = read_mixing_export(
                path.read_text(encoding="utf-8"), duplicate_policy=duplicate
            )
            if loaded_export.dataset.database_name != source["database"] or len(
                loaded_export.dataset.processes
            ) != len(r["selected_process_ids"]):
                raise ValueError("mixing database/process inventory mismatch")
            processes.extend(loaded_export.dataset.processes)
            if duplicate == "keep_first":
                raw_paths.append(path)
                conflicts.extend(dict(raw_path=str(path), **c) for c in loaded_export.conflicts)
        mapped[duplicate] = map_4s_mixing(tuple(processes), atomic)
        if len(mapped[duplicate]) != 6 or not all(
            m.threshold_interval_supported for m in mapped[duplicate]
        ):
            raise ValueError("this reference requires all six represented4s pairs")
    if [
        (m.process.process_id, m.lower_level_id, m.upper_level_id) for m in mapped["keep_first"]
    ] != [(m.process.process_id, m.lower_level_id, m.upper_level_id) for m in mapped["keep_last"]]:
        raise ValueError("duplicate-policy state/process identity mismatch")
    parent = prior.inspect(baseline)
    metadata = read_json(baseline / "comparison.json")
    if parent["status"] != "completed" or metadata["integrated_pairs"] != 34:
        raise ValueError("completed34-pair stepwise reference required")
    if not any(
        Path(r["path"]).resolve() == atomic_path and r["sha256"] == pin(atomic_path)["sha256"]
        for r in parent["source_bindings"]
    ):
        raise ValueError("atomic identity not bound to baseline")
    with np.load(baseline / "spectra.npz", allow_pickle=False) as saved:
        old = {key: saved[key].copy() for key in saved.files}
    states = tuple(str(s) for s in old["state_ids"])
    policies = tuple(str(p) for p in old["onset_policies"])
    all_indices = tuple(int(i) for i in old["case_index"])
    if (
        states != ("ar-i-ground", *(level.level_id for level in atomic.levels))
        or policies != ("zero_onset", "clipped_table")
        or all_indices != tuple(range(9))
        or tuple(old["transition_ids"]) != tuple(t.transition_id for t in atomic.transitions)
    ):
        raise ValueError("baseline state/branch/policy/case order mismatch")
    selected = all_indices if case_indices is None else case_indices
    if (
        not selected
        or any(type(i) is not int or i not in all_indices for i in selected)
        or tuple(sorted(set(selected))) != selected
    ):
        raise ValueError("ordered unique valid cases required")
    by_case = {(c["onset_policy"], c["case_index"]): c for c in metadata["cases"]}
    if len(by_case) != 18 or set(by_case) != {(p, i) for p in policies for i in all_indices}:
        raise ValueError("baseline case metadata mismatch")
    for i in all_indices:
        if any(
            by_case[policies[0], i][key] != by_case[policies[1], i][key]
            for key in ("electron_temperature_eV", "electron_density_m3")
        ):
            raise ValueError("onset arms have different conditions")
    request = PopulationSpectrumRequest.model_validate(
        read_json(baseline / "request.snapshot.json")["spectrum_request"]
    )
    pair_paths = [
        Path(r["path"])
        for r in parent["source_bindings"]
        if Path(r["path"]).name == "collision-pairs.csv"
    ]
    if len(pair_paths) != 1:
        raise ValueError("unique saved ground-pair source required")
    ground_rows = prior._rows(pair_paths[0])
    process_rows = prior._rows(baseline / "processes.csv")
    bases = {}
    for k, policy in enumerate(policies):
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
                for r in process_rows
                if r["onset_policy"] == policy and int(r["case_index"]) == i
            )
            gp = tuple(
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
                for r in ground_rows
                if int(r["case_index"]) == i
            )
            if len(active) != 127 or len(gp) != 14:
                raise ValueError("saved process/ground-pair inventory mismatch")
            bases[policy, i] = MaxwellianReferenceNetwork(
                RateSystem(states, old["matrix_s"][k, i], np.zeros(len(states))), active, (), gp
            )
    paths = [
        source_manifest,
        atomic_path,
        *raw_paths,
        *baseline.iterdir(),
        *(Path(r["path"]) for r in parent["source_bindings"]),
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/mixing_4s.py",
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
        full_solves=0,
        ablation_solves=0,
        duplicate_solves=0,
        spectra_generated=0,
        baseline_solves=0,
        fits=0,
        random_noise_draws=0,
        max_relative_column_conservation=0.0,
        max_population_relative_residual=0.0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                case_indices=selected,
                onset_policies=policies,
                source=source,
                primary_duplicate_policy="keep_first",
                sensitivity_duplicate_policy="keep_last",
                simulation_assumption_only=True,
                source_review_status="unreviewed",
                spectrum_request=request.model_dump(mode="json"),
            ),
        )
        atomic_json(
            root / "source-conflicts.json",
            dict(
                conflicts=conflicts,
                raw_files_modified=False,
                default_reader_policy="reject",
                primary_policy="keep_first",
                sensitivity_policy="keep_last",
            ),
        )
        mapped_first = mapped["keep_first"]
        pair_labels = [f"{m.lower_paschen}->{m.upper_paschen}" for m in mapped_first]
        prior._csv(
            root / "mixing-pairs.csv",
            [
                dict(
                    process_id=m.process.process_id,
                    lower_level_id=m.lower_level_id,
                    upper_level_id=m.upper_level_id,
                    lower_paschen=m.lower_paschen,
                    upper_paschen=m.upper_paschen,
                    nominal_threshold_eV=m.process.threshold_eV,
                    atomic_gap_eV=m.atomic_gap_eV,
                    threshold_minus_atomic_gap_eV=m.threshold_minus_atomic_gap_eV,
                    first_energy_eV=m.process.energy_eV[0],
                    last_energy_eV=m.process.energy_eV[-1],
                )
                for m in mapped_first
            ],
        )
        temperatures = sorted(
            {float(by_case[policies[0], i]["electron_temperature_eV"]) for i in selected}
        )
        coefficients: dict[tuple[str, str, float], tuple[MixingCoefficient, ...]] = {}
        rate_rows = []
        for duplicate in ("keep_first", "keep_last"):
            for policy in prior.POLICIES:
                for temperature in temperatures:
                    generated_records = []
                    for m in mapped[duplicate]:
                        rate = average_ngfsrdw_maxwellian(
                            m.process, temperature, onset_policy=policy
                        )
                        manifest["new_rate_averages"] += 1
                        record = MixingCoefficient(
                            m.process.process_id,
                            m.lower_level_id,
                            m.upper_level_id,
                            m.atomic_gap_eV,
                            rate.rate_coefficient_m3_s,
                        )
                        generated_records.append(record)
                        rate_rows.append(
                            dict(
                                duplicate_policy=duplicate,
                                electron_temperature_eV=temperature,
                                **asdict(record),
                                **{
                                    k: v
                                    for k, v in asdict(rate).items()
                                    if k != "rate_coefficient_m3_s"
                                },
                            )
                        )
                    coefficients[duplicate, policy, temperature] = tuple(generated_records)
        prior._csv(root / "rates.csv", rate_rows)
        data: dict[str, Any] = {
            key: []
            for key in (
                "pops",
                "matrices",
                "sources",
                "expected",
                "adc",
                "saturation",
                "areas",
                "factors",
                "ablation_pops",
                "ablation_matrices",
                "ablation_areas",
                "ablation_factors",
                "duplicate_pops",
                "duplicate_areas",
            )
        }
        case_rows: list[dict[str, Any]] = []
        population_rows: list[dict[str, Any]] = []
        line_rows: list[dict[str, Any]] = []
        active_rows: list[dict[str, Any]] = []
        collision_rows: list[dict[str, Any]] = []
        ablation_rows: list[dict[str, Any]] = []
        duplicate_rows: list[dict[str, Any]] = []
        ref = tuple(str(t) for t in old["transition_ids"]).index(
            metadata["reference_transition_id"]
        )
        meta_indices = [1, 3]
        for k, policy in enumerate(policies):
            block: dict[str, Any] = {key: [] for key in data}
            for i in selected:
                c = by_case[policy, i]
                temperature = float(c["electron_temperature_eV"])
                density = float(c["electron_density_m3"])
                records = coefficients["keep_first", policy, temperature]

                attach = partial(
                    add_4s_mixing_pairs,
                    bases[policy, i],
                    atomic,
                    electron_temperature_eV=temperature,
                    electron_density_m3=density,
                    distribution_model="Maxwellian",
                    include_excitation=True,
                    include_deexcitation=True,
                )
                full = attach(records, coverage_mode="complete_4s_pairs")
                sol = _solve(full.network, manifest, "full_solves")
                pop = sol.population_m3
                areas = _areas(atomic, states, pop, request)
                manifest["spectra_generated"] += 1
                spectrum = simulate_population_spectrum(
                    snapshot=atomic, state_ids=states, population_fraction=pop, request=request
                )
                if not np.allclose(
                    spectrum.integrated_line_radiance_W_m2_sr, areas, rtol=1e-13, atol=0
                ):
                    raise ValueError("lightweight area and checked-spectrum adapter disagree")
                base_areas = old["integrated_line_radiance_W_m2_sr"][k, i]
                ratio = (areas / areas[ref]) / (base_areas / base_areas[ref])
                for key, value in dict(
                    pops=pop,
                    matrices=full.network.system.matrix_s,
                    sources=spectrum.source_spectral_density_W_m2_sr_m,
                    expected=spectrum.observation.expected_linear_counts,
                    adc=spectrum.observation.counts,
                    saturation=spectrum.observation.saturated_mask,
                    areas=areas,
                    factors=ratio,
                ).items():
                    block[key].append(value)
                case_rows.append(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        electron_temperature_eV=temperature,
                        electron_density_m3=density,
                        active_processes=len(full.network.active_processes),
                        matrix_rank=int(np.linalg.matrix_rank(full.network.system.matrix_s)),
                        ground_fraction=float(pop[0]),
                        metastable_sum=float(pop[meta_indices].sum()),
                        baseline_metastable_sum=float(
                            old["population_fraction"][k, i, meta_indices].sum()
                        ),
                        line_ratio_min_factor=float(ratio.min()),
                        line_ratio_max_factor=float(ratio.max()),
                        population_relative_residual=sol.relative_residual,
                        **spectrum.diagnostics,
                    )
                )
                population_rows.extend(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        state_id=s,
                        baseline_fraction=float(old["population_fraction"][k, i, j]),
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
                        baseline_radiance_W_m2_sr=float(base_areas[j]),
                        radiance_W_m2_sr=float(areas[j]),
                        line_ratio_factor=float(ratio[j]),
                    )
                    for j, t in enumerate(atomic.transitions)
                )
                active_rows.extend(
                    dict(onset_policy=policy, case_index=i, **asdict(p))
                    for p in full.network.active_processes
                )
                collision_rows.extend(
                    dict(onset_policy=policy, case_index=i, **asdict(p))
                    for p in full.collision_pairs
                )
                alt = attach(
                    coefficients["keep_last", policy, temperature],
                    coverage_mode="complete_4s_pairs",
                )
                alt_pop = _solve(alt.network, manifest, "duplicate_solves").population_m3
                alt_areas = _areas(atomic, states, alt_pop, request)
                block["duplicate_pops"].append(alt_pop)
                block["duplicate_areas"].append(alt_areas)
                duplicate_rows.append(
                    dict(
                        onset_policy=policy,
                        case_index=i,
                        max_line_area_relative_difference=float(np.max(abs(alt_areas / areas - 1))),
                        metastable_sum_relative_difference=float(
                            alt_pop[meta_indices].sum() / pop[meta_indices].sum() - 1
                        ),
                    )
                )
                aps = []
                ams = []
                aas = []
                afs = []
                for j, removed in enumerate(records):
                    reduced = attach(
                        tuple(r for r in records if r.process_id != removed.process_id),
                        coverage_mode="declared_subset",
                    )
                    rp = _solve(reduced.network, manifest, "ablation_solves").population_m3
                    ra = _areas(atomic, states, rp, request)
                    rf = (ra / ra[ref]) / (areas / areas[ref])
                    aps.append(rp)
                    ams.append(reduced.network.system.matrix_s)
                    aas.append(ra)
                    afs.append(rf)
                    ablation_rows.append(
                        dict(
                            onset_policy=policy,
                            case_index=i,
                            removed_process_id=removed.process_id,
                            removed_pair=pair_labels[j],
                            active_processes=len(reduced.network.active_processes),
                            max_line_ratio_relative_change=float(np.max(abs(rf - 1))),
                            max_line_area_relative_change=float(np.max(abs(ra / areas - 1))),
                            metastable_sum_relative_change=float(
                                rp[meta_indices].sum() / pop[meta_indices].sum() - 1
                            ),
                        )
                    )
                for key, value in dict(
                    ablation_pops=aps,
                    ablation_matrices=ams,
                    ablation_areas=aas,
                    ablation_factors=afs,
                ).items():
                    block[key].append(value)
            for key in data:
                data[key].append(block[key])
        z = dict(
            state_ids=np.array(states),
            case_index=np.array(selected),
            onset_policies=np.array(policies),
            population_fraction=np.array(data["pops"]),
            baseline_population_fraction=old["population_fraction"][:, list(selected)],
            matrix_s=np.array(data["matrices"]),
            baseline_matrix_s=old["matrix_s"][:, list(selected)],
            source_wavelength_m=spectrum.source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.array(data["sources"]),
            pixel_centers_m=spectrum.observation.pixel_centers_m,
            expected_linear_counts=np.array(data["expected"]),
            baseline_expected_linear_counts=old["expected_linear_counts"][:, list(selected)],
            adc_counts=np.array(data["adc"]),
            saturated_mask=np.array(data["saturation"]),
            integrated_line_radiance_W_m2_sr=np.array(data["areas"]),
            baseline_line_radiance_W_m2_sr=old["integrated_line_radiance_W_m2_sr"][
                :, list(selected)
            ],
            line_ratio_factors=np.array(data["factors"]),
            transition_ids=old["transition_ids"],
            line_centers_m=old["line_centers_m"],
            mixing_process_ids=np.array([m.process.process_id for m in mapped_first]),
            mixing_pair_labels=np.array(pair_labels),
            ablation_population_fraction=np.array(data["ablation_pops"]),
            ablation_matrix_s=np.array(data["ablation_matrices"]),
            ablation_line_radiance_W_m2_sr=np.array(data["ablation_areas"]),
            ablation_line_ratio_factors=np.array(data["ablation_factors"]),
            duplicate_last_population_fraction=np.array(data["duplicate_pops"]),
            duplicate_last_line_radiance_W_m2_sr=np.array(data["duplicate_areas"]),
        )
        np.savez_compressed(root / "spectra.npz", **z)
        for name, rows in [
            ("populations", population_rows),
            ("line-radiances", line_rows),
            ("processes", active_rows),
            ("collision-pairs", collision_rows),
            ("ablations", ablation_rows),
            ("duplicate-sensitivity", duplicate_rows),
        ]:
            prior._csv(root / f"{name}.csv", rows)
        summary = dict(
            schema_version="1.0.0",
            model="conditional_sourced_4s_mixing",
            mixing_pairs=6,
            complete_six_4s_pair_inventory=True,
            complete_physical_4s_closure=False,
            primary_duplicate_policy="keep_first",
            duplicate_conflicts=len(conflicts),
            simulation_assumption_only=True,
            human_review_granted=False,
            default_promoted=False,
            source_review_status="unreviewed",
            threshold_model_physically_validated=False,
            baseline_solves=0,
            full_solves=manifest["full_solves"],
            ablation_solves=manifest["ablation_solves"],
            duplicate_solves=manifest["duplicate_solves"],
            spectra_generated=manifest["spectra_generated"],
            source_forwards=manifest["spectra_generated"],
            instrument_forwards=manifest["spectra_generated"],
            additional_population_solutions_use_integrated_lines_only=True,
            reference_transition_id=metadata["reference_transition_id"],
            escape_factors=metadata["escape_factors"],
            escape_factors_assumed_not_transport_solution=True,
            optically_thin_observation_imposed_not_verified=True,
            instrument_calibrated=False,
            absolute_scale_assumed_not_measured=True,
            rights=metadata["rights"],
            ablation_not_additive_importance_or_uncertainty=True,
            max_duplicate_line_area_relative_difference=max(
                r["max_line_area_relative_difference"] for r in duplicate_rows
            ),
            cases=case_rows,
            omitted_mechanisms=[
                "six unresolved4s4p pairs",
                "4p electron mixing",
                "ionization/recombination",
                "wall/heavy-particle quenching",
                "radiation transport",
            ],
        )
        atomic_json(root / "mixing-reference.json", summary)
        _figure(root, z, [by_case[policies[0], i] for i in selected], pair_labels)
        for lang in ("zh", "en"):
            text = (
                "# 有来源的4s电子混合与通道消融\n\n6组正逆过程接入上一轮保存网络。"
                "两种阈值模型及重复行选择均显式保留；不是完整闭合或物理精度认证。\n\n"
                if lang == "zh"
                else "# Sourced4s mixing and paired-channel ablation\n\n"
                "Six excitation/inverse pairs added to saved networks;"
                "explicit onset/duplicate choices. "
                "Not complete closure or physical-accuracy certification.\n\n"
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as f:
                f.write(
                    text + "![Comparison](comparison.png)\n\n[Pair ablations](ablations.csv) / "
                    "[Rates](rates.csv) / [Source conflicts](source-conflicts.json)\n"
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
        WORKSPACE / "reports/m2_ngfsrdw_comparison_20261022_v0.1.0",
        WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        WORKSPACE / "data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml",
        args.output,
    )
    print(
        json.dumps(
            {k: result[k] for k in ("status", "duration_s", "directory", "error")},
            ensure_ascii=False,
        )
    )
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
