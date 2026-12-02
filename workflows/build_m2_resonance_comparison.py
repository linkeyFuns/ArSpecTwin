"""Add sourced 4s resonance losses to a sealed baseline and compare spectra once."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import load_atomic_snapshot, write_atomic_snapshot_yaml
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.resonance_4s import (
    add_resonance_losses,
    classify_4s_levels,
    extract_resonance_snapshot,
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
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows import build_m2_maxwellian_network as network
from workflows import build_m2_reference_spectra_checked as baseline_spectra

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "resonance-comparison.manifest.json"
FloatArray = np.ndarray[Any, np.dtype[np.float64]]


class ResonanceRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    simulation_assumption_only: Literal[True]
    escape_factors: dict[str, Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]]


def inspect(directory: Path) -> dict[str, Any]:
    """Verify saved bytes and source bindings only; no science replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    manifest = read_json(root / MANIFEST)
    if manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("comparison manifest identity mismatch")
    outputs = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat comparison inventory required")
        if path.name != MANIFEST:
            outputs[path.name] = pin(path)["sha256"]
    if manifest["directory"] != str(root) or outputs != manifest["output_hashes"]:
        raise ValueError("comparison inventory mismatch")
    for record in manifest["source_bindings"]:
        path = Path(record["path"])
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("comparison source identity mismatch")
    return manifest


def _cascade(matrix: FloatArray, roles: dict[str, str], states: tuple[str, ...]) -> FloatArray:
    """Independent ground-fed 4p -> 4s balance, including new 4s ground loss."""
    ratios = np.zeros(len(states))
    ratios[0] = 1.0
    p_indices = [j for j, state in enumerate(states) if j and state not in roles]
    for j in p_indices:
        ratios[j] = matrix[j, 0] / -matrix[j, j]
    for state in roles:
        j = states.index(state)
        ratios[j] = (matrix[j, 0] + matrix[j, p_indices] @ ratios[p_indices]) / -matrix[j, j]
    return np.asarray(ratios / ratios.sum(), dtype=np.float64)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _plot(
    root: Path,
    states: tuple[str, ...],
    roles: dict[str, str],
    cases: list[dict[str, Any]],
    before: FloatArray,
    after: FloatArray,
    pixel_nm: FloatArray,
    old_counts: FloatArray,
    new_counts: FloatArray,
    centers: FloatArray,
    ratio_factors: FloatArray,
) -> None:
    densities = sorted({c["electron_density_m3"] for c in cases})
    selected = [
        i for i, c in enumerate(cases) if c["electron_density_m3"] == densities[len(densities) // 2]
    ]
    middle = selected[len(selected) // 2]
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), layout="constrained")
    indices = [states.index(s) for s in roles]
    x = np.arange(len(indices))
    for values, label, color, offset in (
        (before, "Baseline, no resonance loss", "#34576F", -0.18),
        (after, "Added explicit escape*A", "#D17B34", 0.18),
    ):
        axes[0, 0].bar(x + offset, values[middle, indices], width=0.36, label=label, color=color)
    axes[0, 0].set(
        xticks=x,
        xticklabels=[f"4s {i + 1}\n{roles[states[j]]}" for i, j in enumerate(indices)],
        yscale="log",
        ylabel="Fraction of total Ar",
        title="4s populations at selected Te/ne",
    )
    axes[0, 0].legend(fontsize=7)
    for density in densities:
        selected_d = [i for i, c in enumerate(cases) if c["electron_density_m3"] == density]
        axes[0, 1].plot(
            [cases[i]["electron_temperature_eV"] for i in selected_d],
            [cases[i]["ground_scale_factor"] for i in selected_d],
            "o-",
            label=f"ne={density:g}",
        )
    axes[0, 1].set(
        xlabel="Te / eV",
        ylabel="New / baseline ground fraction",
        title="Ground-density and line-radiance scale change",
    )
    axes[0, 1].legend(fontsize=7)
    axes[1, 0].plot(pixel_nm, old_counts[middle], label="Baseline", color="#34576F")
    axes[1, 0].plot(
        pixel_nm, new_counts[middle], label="Added resonance loss", color="#D17B34", alpha=0.8
    )
    axes[1, 0].set(
        xlabel="Air wavelength / nm",
        ylabel="Expected counts per pixel, including dark",
        yscale="log",
        title="Same generic instrument; no random noise",
    )
    axes[1, 0].legend(fontsize=7)
    axes[1, 1].plot(centers, ratio_factors[middle], "o", markersize=4, color="#599C9A")
    axes[1, 1].axhline(1, color="#777777", linewidth=0.8)
    axes[1, 1].set(
        xlabel="Air line center / nm",
        ylabel="New / baseline line ratio",
        ylim=(1 - 1e-9, 1 + 1e-9),
        title="Ratios to fixed reference line; no stepwise feed",
    )
    axes[1, 1].ticklabel_format(axis="y", style="plain", useOffset=False)
    axes[1, 1].text(
        0.03,
        0.08,
        "Ratio invariance is specific to this restricted network",
        transform=axes[1, 1].transAxes,
        fontsize=8,
    )
    for axis in axes.flat:
        axis.grid(alpha=0.18)
    case = cases[middle]
    fig.suptitle(
        f"Ar I resonance-loss reference; Te={case['electron_temperature_eV']:g} eV, "
        f"ne={case['electron_density_m3']:g} m^-3; escape factors imposed",
        fontsize=12,
    )
    for extension in ("png", "svg"):
        fig.savefig(root / f"comparison.{extension}", dpi=170)
    plt.close(fig)


def build(
    baseline_directory: Path,
    atomic_path: Path,
    raw_path: Path,
    config_path: Path,
    output: Path,
    *,
    case_indices: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    started = perf_counter()
    for path in (baseline_directory, atomic_path, raw_path, config_path, output):
        no_links(path.absolute())
    baseline, atomic_path, raw_path, config_path, root = (
        p.resolve() for p in (baseline_directory, atomic_path, raw_path, config_path, output)
    )
    safe_output(root, [baseline, atomic_path, raw_path, config_path])
    if root.exists():
        raise FileExistsError(root)
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    parent = baseline_spectra.inspect(baseline)
    metadata = read_json(baseline / "spectrum-reference.json")
    if parent["status"] != "completed" or metadata["complete_physical_4s_closure"] is not False:
        raise ValueError("completed restricted reference baseline required")
    network_root = Path(metadata["population_source_directory"])
    network_parent = network.inspect(network_root)
    network_data = read_json(network_root / "network-reference.json")
    if (
        network_parent["status"] != "completed"
        or network_data["distribution_model"] != "Maxwellian"
    ):
        raise ValueError("completed Maxwellian network required")
    matches = [r for r in parent["source_bindings"] if Path(r["path"]).resolve() == atomic_path]
    if len(matches) != 1 or matches[0]["sha256"] != pin(atomic_path)["sha256"]:
        raise ValueError("atomic identity is not bound to baseline")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    if atomic.snapshot_id != network_data["atomic_snapshot_id"]:
        raise ValueError("atomic snapshot identity mismatch")
    resonance = extract_resonance_snapshot(raw_path, atomic)
    roles = classify_4s_levels(atomic)
    request = ResonanceRequest.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    spectrum_request = PopulationSpectrumRequest.model_validate(
        read_json(baseline / "request.snapshot.json")
    )
    cases = metadata["cases"]
    selected = tuple(range(len(cases))) if case_indices is None else case_indices
    if (
        not selected
        or any(type(i) is not int or not 0 <= i < len(cases) for i in selected)
        or tuple(sorted(set(selected))) != selected
    ):
        raise ValueError("nonempty ordered unique valid case indices required")
    with np.load(network_root / "network-arrays.npz", allow_pickle=False) as arrays:
        states = tuple(str(x) for x in arrays["state_ids"])
        old_populations = arrays["population_fraction"].copy()
        old_matrices = arrays["matrix_s"].copy()
        temperatures = arrays["electron_temperature_eV"].copy()
        densities = arrays["electron_density_m3"].copy()
    with np.load(baseline / "spectra.npz", allow_pickle=False) as arrays:
        old_lines = arrays["integrated_line_radiance_W_m2_sr"].copy()
        old_counts = arrays["expected_linear_counts"].copy()
        centers = arrays["line_centers_m"].copy() * 1e9
        pixel_nm = arrays["pixel_centers_m"].copy() * 1e9
        if (
            states != tuple(str(x) for x in arrays["state_ids"])
            or not np.array_equal(
                arrays["population_m3"], old_populations * spectrum_request.total_argon_density_m3
            )
            or tuple(str(x) for x in arrays["transition_ids"])
            != tuple(t.transition_id for t in atomic.transitions)
        ):
            raise ValueError("baseline/network state, branch or population mismatch")
    if (
        len(cases) != len(network_data["cases"])
        or old_lines.shape != (len(cases), len(atomic.transitions))
        or any(
            c["case_index"] != i
            or c["electron_temperature_eV"] != temperatures[i]
            or c["electron_density_m3"] != densities[i]
            for i, c in enumerate(cases)
        )
    ):
        raise ValueError("baseline/network case inventory mismatch")
    with (network_root / "processes.csv").open(encoding="utf-8", newline="") as stream:
        processes = list(csv.DictReader(stream))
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
            for r in processes
            if int(r["case_index"]) == i
        )
        base = MaxwellianReferenceNetwork(
            RateSystem(states, old_matrices[i], np.zeros(len(states))), active, (), ()
        )
        # Validate escape factors/state/source contracts before creating an output directory.
        bases[i] = add_resonance_losses(
            base,
            atomic,
            resonance,
            ground_state_id=spectrum_request.ground_state_id,
            escape_factors=request.escape_factors,
        )
    paths = [
        *(Path(r["path"]) for r in parent["source_bindings"]),
        *baseline.iterdir(),
        *network_root.iterdir(),
        raw_path,
        config_path,
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/resonance_4s.py",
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
        source_forwards=0,
        instrument_forwards=0,
        baseline_solves=0,
        new_rate_averages=0,
        fits=0,
        random_noise_draws=0,
    )
    rows: list[dict[str, Any]] = []
    population_rows: list[dict[str, Any]] = []
    line_rows: list[dict[str, Any]] = []
    process_rows: list[dict[str, Any]] = []
    results = []
    populations = []
    ratio_factors = []
    analytic = []
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                loss_request=request.model_dump(mode="json"),
                spectrum_request=spectrum_request.model_dump(mode="json"),
                baseline_case_indices=selected,
            ),
        )
        write_atomic_snapshot_yaml(resonance, root / "resonance-atomic.yaml")
        reference_line = int(np.argmin(abs(centers - 811.53)))
        for i in selected:
            full = bases[i]
            manifest["population_solves"] += 1
            solution = solve_population(full.system, PopulationConstraint(1.0))
            pop = solution.population_m3
            independent = _cascade(full.system.matrix_s, roles, states)
            error = float(np.max(abs(pop / independent - 1)))
            if error > 1e-8:
                raise ValueError("independent resonance cascade balance mismatch")
            populations.append(pop)
            analytic.append(independent)
            manifest["source_forwards"] += 1
            result = simulate_population_spectrum(
                snapshot=atomic, state_ids=states, population_fraction=pop, request=spectrum_request
            )
            manifest["instrument_forwards"] += 1
            results.append(result)
            lines = result.integrated_line_radiance_W_m2_sr
            if np.any(old_lines[i] <= 0) or lines[reference_line] <= 0:
                raise ValueError("positive baseline/reference line areas required for ratios")
            factor = (lines / lines[reference_line]) / (old_lines[i] / old_lines[i, reference_line])
            ratio_factors.append(factor)
            ground_gain = float(pop[0] / old_populations[i, 0])
            ratio_error = float(np.max(abs(factor - 1)))
            scale_error = float(np.max(abs(lines / old_lines[i] / ground_gain - 1)))
            if ratio_error > 1e-8 or scale_error > 1e-8:
                raise ValueError("ground-fed-only line-scale invariant failed")
            conservation = float(
                np.max(abs(full.system.matrix_s.sum(axis=0)))
                / np.max(np.sum(abs(full.system.matrix_s), axis=0))
            )
            rows.append(
                dict(
                    case_index=i,
                    electron_temperature_eV=float(temperatures[i]),
                    electron_density_m3=float(densities[i]),
                    active_processes=len(full.active_processes),
                    matrix_rank=int(np.linalg.matrix_rank(full.system.matrix_s)),
                    cascade_max_relative_error=error,
                    relative_column_conservation=conservation,
                    population_relative_residual=solution.relative_residual,
                    ground_scale_factor=ground_gain,
                    line_ratio_max_relative_change=ratio_error,
                    max_branch_rescale_relative_error=scale_error,
                    **result.diagnostics,
                )
            )
            for j, state in enumerate(states):
                population_rows.append(
                    dict(
                        case_index=i,
                        state_id=state,
                        role=roles.get(state, "ground" if j == 0 else "4p"),
                        baseline_fraction=float(old_populations[i, j]),
                        population_fraction=float(pop[j]),
                    )
                )
            for j, t in enumerate(atomic.transitions):
                line_rows.append(
                    dict(
                        case_index=i,
                        transition_id=t.transition_id,
                        wavelength_nm=t.wavelength_nm,
                        baseline_line_radiance_W_m2_sr=float(old_lines[i, j]),
                        line_radiance_W_m2_sr=float(lines[j]),
                        line_scale_factor=float(lines[j] / old_lines[i, j]),
                        line_ratio_factor=float(factor[j]),
                    )
                )
            process_rows.extend(dict(case_index=i, **asdict(p)) for p in full.active_processes)
        atomic_json(
            root / "comparison.json",
            dict(
                schema_version="1.0.0",
                model="restricted_Maxwellian_plus_4s_resonance_escape",
                baseline_directory=str(baseline),
                network_directory=str(network_root),
                atomic_snapshot_id=atomic.snapshot_id,
                state_roles=roles,
                escape_factors=request.escape_factors,
                simulation_assumption_only=True,
                complete_physical_4s_closure=False,
                optically_thin_observation_imposed_not_verified=True,
                escape_factors_assumed_not_transport_solution=True,
                absolute_scale_assumed_not_measured=True,
                instrument_calibrated=False,
                default_promoted=False,
                human_review_granted=False,
                rights=metadata["rights"],
                reference_transition_id=atomic.transitions[reference_line].transition_id,
                omitted_mechanisms=[
                    "radiation transport/trapping solution",
                    "wall loss and quenching",
                    "4s-to-4p stepwise excitation",
                    "ionization/recombination",
                ],
                cases=rows,
            ),
        )
        _write_csv(root / "populations.csv", population_rows)
        _write_csv(root / "line-radiances.csv", line_rows)
        _write_csv(root / "processes.csv", process_rows)
        np.savez_compressed(
            root / "spectra.npz",
            state_ids=np.array(states),
            case_index=np.array(selected),
            population_fraction=np.array(populations),
            baseline_population_fraction=old_populations[list(selected)],
            analytic_fraction=np.array(analytic),
            matrix_s=np.array([bases[i].system.matrix_s for i in selected]),
            baseline_matrix_s=old_matrices[list(selected)],
            source_wavelength_m=results[0].source_wavelength_m,
            source_spectral_density_W_m2_sr_m=np.array(
                [r.source_spectral_density_W_m2_sr_m for r in results]
            ),
            pixel_centers_m=results[0].observation.pixel_centers_m,
            expected_linear_counts=np.array(
                [r.observation.expected_linear_counts for r in results]
            ),
            baseline_expected_linear_counts=old_counts[list(selected)],
            adc_counts=np.array([r.observation.counts for r in results]),
            saturated_mask=np.array([r.observation.saturated_mask for r in results]),
            integrated_line_radiance_W_m2_sr=np.array(
                [r.integrated_line_radiance_W_m2_sr for r in results]
            ),
            baseline_line_radiance_W_m2_sr=old_lines[list(selected)],
            line_ratio_factors=np.array(ratio_factors),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            line_centers_m=centers * 1e-9,
        )
        _plot(
            root,
            states,
            roles,
            rows,
            old_populations[list(selected)],
            np.array(populations),
            pixel_nm,
            old_counts[list(selected)],
            np.array([r.observation.expected_linear_counts for r in results]),
            centers,
            np.array(ratio_factors),
        )
        for lang in ("zh", "en"):
            note = (
                "# 4s共振辐射损失对照\n\n加入两条独立来源的共振态→基态过程，逃逸因子显式假设。"
                "不是完整4s闭合或辐射输运解；本网络没有逐级激发，线强改变但线比保持。\n\n"
                if lang == "zh"
                else "# 4s resonance-loss comparison\n\n"
                "Two sourced ground-return losses with explicit assumed escape factors. "
                "Not complete4s closure or solved radiation transport. "
                "Without stepwise feed, line ratios remain invariant.\n\n"
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
                stream.write(
                    note
                    + f"Cases: {len(rows)}; baseline solves:0.\n\n![Comparison](comparison.png)\n\n"
                    "[Populations](populations.csv) / [Line comparison](line-radiances.csv)\n"
                )
        manifest["status"] = "completed"
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            manifest.update(
                status="failed", error=dict(type="SourceChanged", message=record["path"])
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
        "--baseline", type=Path, default=WORKSPACE / "reports/m2_population_spectra_20261021_v0.2.0"
    )
    parser.add_argument(
        "--atomic",
        type=Path,
        default=WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
    )
    parser.add_argument(
        "--raw", type=Path, default=WORKSPACE / "data/raw/nist_asd_ArI_nist_export_20260911.txt"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=WORKSPACE / "configs/models/ar_i_4s_resonance_stage155_v0.1.0.yaml",
    )
    args = parser.parse_args()
    result = build(args.baseline, args.atomic, args.raw, args.config, args.output)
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
