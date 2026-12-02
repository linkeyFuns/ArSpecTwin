"""Finite collision/radiation reference assembly, not a complete Ar discharge model."""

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

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    MaxwellianCollisionPair,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.system import PopulationConstraint, solve_population
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows import build_m2_electron_reference as reference

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "maxwellian-network.manifest.json"


def inspect(directory: Path) -> dict[str, Any]:
    """Check saved inventories without rerunning reference populations."""
    no_links(directory.absolute())
    root = directory.resolve()
    result = read_json(root / MANIFEST)
    if result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("network manifest content identity mismatch")
    actual = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat network inventory required")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if result["directory"] != str(root) or actual != result["output_hashes"]:
        raise ValueError("network inventory mismatch")
    for record in result["source_bindings"]:
        path = Path(record["path"])
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("network source identity mismatch")
    return result


def _cascade_fraction(
    atomic: AtomicSnapshot,
    pairs: tuple[MaxwellianCollisionPair, ...],
    density: float,
) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Independent star/cascade balance, not a second call to the matrix solver."""
    ratios: dict[str, float] = {}
    by_id = {pair.level_id: pair for pair in pairs}
    for level in atomic.levels:
        if ".4p" not in (level.configuration or ""):
            continue
        pair = by_id[level.level_id]
        loss = sum(t.einstein_a_s for t in atomic.transitions if t.upper_level_id == level.level_id)
        ratios[level.level_id] = (
            density * pair.excitation_rate_m3_s / (density * pair.deexcitation_rate_m3_s + loss)
        )
    for level in atomic.levels:
        if ".4s" not in (level.configuration or ""):
            continue
        pair = by_id[level.level_id]
        feed = sum(
            t.einstein_a_s * ratios[t.upper_level_id]
            for t in atomic.transitions
            if t.lower_level_id == level.level_id
        )
        ratios[level.level_id] = (density * pair.excitation_rate_m3_s + feed) / (
            density * pair.deexcitation_rate_m3_s
        )
    values = np.array([1.0, *(ratios[level.level_id] for level in atomic.levels)])
    return np.asarray(values / values.sum(), dtype=np.float64)


def build(
    rate_directory: Path,
    atomic_path: Path,
    output: Path,
    *,
    temperatures_eV: tuple[float, ...] = (1.0, 3.0, 5.0),
    densities_m3: tuple[float, ...] = (1e15, 1e16, 1e17),
) -> dict[str, Any]:
    """Reuse sealed rates at exact temperatures; save a bounded reference experiment."""
    started = perf_counter()
    for path in (rate_directory, atomic_path, output):
        no_links(path.absolute())
    rates, atomic_path, root = (p.resolve() for p in (rate_directory, atomic_path, output))
    safe_output(root, [rates, atomic_path])
    if root.exists():
        raise FileExistsError(root)
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("output inside frozen results is forbidden")
    for name, grid in (("temperature", temperatures_eV), ("density", densities_m3)):
        array = np.asarray(grid, dtype=np.float64)
        if (
            array.ndim != 1
            or array.size == 0
            or not np.all(np.isfinite(array))
            or np.any(array <= 0)
            or np.any(np.diff(array) <= 0)
        ):
            raise ValueError(f"positive finite increasing {name} grid required")
    parent = reference.inspect(rates)
    data = read_json(rates / "reference-rates.json")
    if (
        parent["status"] != "completed"
        or data["model"] != "assumed_Maxwellian_reference_not_BOLSIG"
        or data["rate_axis"] != "electron_temperature_eV"
        or data["rate_unit"] != "m3/s"
        or data["reduced_field_Td"] is not None
    ):
        raise ValueError("completed Maxwellian reference rates required, not E/N rates")
    matches = [r for r in parent["source_bindings"] if Path(r["path"]).resolve() == atomic_path]
    if len(matches) != 1 or matches[0]["sha256"] != pin(atomic_path)["sha256"]:
        raise ValueError("atomic identity is not bound to the selected reference rates")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    if atomic.snapshot_id != data["atomic_snapshot_id"]:
        raise ValueError("atomic snapshot ID mismatch")
    paths = [
        *(Path(r["path"]) for r in parent["source_bindings"]),
        *rates.iterdir(),
        atomic_path,
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/maxwellian_network.py",
        WORKSPACE / "src/arspectwin/kinetics/system.py",
        WORKSPACE / "src/arspectwin/kinetics/radiative.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    roles = [
        "ground",
        *("4s" if ".4s" in (level.configuration or "") else "4p" for level in atomic.levels),
    ]
    cases: list[dict[str, Any]] = []
    process_rows: list[dict[str, Any]] = []
    pair_rows: list[dict[str, Any]] = []
    population_rows: list[dict[str, Any]] = []
    matrices, off_matrices, collision_matrices = [], [], []
    populations, collisions, cascade_fractions, boltzmann_fractions = [], [], [], []
    for temperature in temperatures_eV:
        selected = [row for row in data["rows"] if row["electron_temperature_eV"] == temperature]
        if not selected:
            raise ValueError("requested temperature absent; no implicit interpolation")
        coefficients = tuple(
            GroundExcitationCoefficient(
                r["process_id"], r["atomic_level_id"], r["threshold_eV"], r["rate_coefficient_m3_s"]
            )
            for r in selected
        )
        for density in densities_m3:
            kwargs: dict[str, Any] = dict(
                electron_temperature_eV=temperature,
                electron_density_m3=density,
                ground_state_id="ar-i-ground",
                ground_degeneracy=1,
                distribution_model="Maxwellian",
            )
            full = assemble_maxwellian_network(
                atomic, coefficients, **kwargs, include_deexcitation=True, include_radiation=True
            )
            off = assemble_maxwellian_network(
                atomic, coefficients, **kwargs, include_deexcitation=False, include_radiation=True
            )
            collision = assemble_maxwellian_network(
                atomic, coefficients, **kwargs, include_deexcitation=True, include_radiation=False
            )
            constraint = PopulationConstraint(total_density_m3=1.0)
            solution = solve_population(full.system, constraint)
            collision_solution = solve_population(collision.system, constraint)
            boltzmann = np.array(
                [
                    1.0,
                    *(
                        level.degeneracy * np.exp(-level.energy_eV / temperature)
                        for level in atomic.levels
                    ),
                ]
            )
            boltzmann /= boltzmann.sum()
            cascade = _cascade_fraction(atomic, full.collision_pairs, density)
            b_error = float(np.max(np.abs(collision_solution.population_m3 / boltzmann - 1)))
            c_error = float(np.max(np.abs(solution.population_m3 / cascade - 1)))
            conservation = float(
                np.max(np.abs(full.system.matrix_s.sum(axis=0)))
                / np.max(np.sum(np.abs(full.system.matrix_s), axis=0))
            )
            if b_error > 1e-8 or c_error > 1e-8 or conservation > 1e-12:
                raise ValueError("reference population or atom-conservation check failed")
            index = len(cases)
            off_rank = int(np.linalg.matrix_rank(off.system.matrix_s))
            cases.append(
                dict(
                    case_index=index,
                    electron_temperature_eV=temperature,
                    electron_density_m3=density,
                    active_processes=len(full.active_processes),
                    pure_collision_boltzmann_max_relative_error=b_error,
                    cascade_max_relative_error=c_error,
                    relative_column_conservation=conservation,
                    full_matrix_rank=int(np.linalg.matrix_rank(full.system.matrix_s)),
                    no_deexcitation_matrix_rank=off_rank,
                    no_deexcitation_unique=off_rank == len(full.system.state_ids) - 1,
                    population_relative_residual=solution.relative_residual,
                    population_condition_number=solution.condition_number,
                )
            )
            matrices.append(full.system.matrix_s)
            off_matrices.append(off.system.matrix_s)
            collision_matrices.append(collision.system.matrix_s)
            populations.append(solution.population_m3)
            collisions.append(collision_solution.population_m3)
            cascade_fractions.append(cascade)
            boltzmann_fractions.append(boltzmann)
            process_rows.extend(dict(case_index=index, **asdict(p)) for p in full.active_processes)
            pair_rows.extend(dict(case_index=index, **asdict(p)) for p in full.collision_pairs)
            population_rows.extend(
                dict(case_index=index, state_id=state, role=role, population_fraction=float(value))
                for state, role, value in zip(
                    full.system.state_ids, roles, solution.population_m3, strict=True
                )
            )
    result = dict(
        schema_version="1.0.0",
        distribution_model="Maxwellian",
        model="restricted_electron_pairs_and_4p4s_radiation_reference",
        gap_convention="atomic_energy_relative_to_ground_zero",
        ground_degeneracy=1,
        atomic_snapshot_id=atomic.snapshot_id,
        state_ids=list(full.system.state_ids),
        matrix_convention="dn/dt=M@n; columns are source states; rate unit s^-1",
        population_kind="fractions; solver total-density basis1 m^-3, not device density",
        threshold_policy="retain original excitation integrals; record nominal threshold offsets",
        mapping_tolerance_eV=0.01,
        reverse_coefficients_inferred_not_measured=True,
        complete_physical_4s_closure=False,
        spectrum_generated=False,
        default_promoted=False,
        omitted_mechanisms=[
            "4s resonance radiation",
            "radiation trapping",
            "wall loss and quenching",
            "4s-to-4p stepwise excitation",
            "ionization/recombination",
        ],
        independent_closure_interfaces=(
            "existing effective4s snapshot and additional RateProcess inputs unchanged"
        ),
        rights=data["rights"],
        human_review_granted=False,
        cases=cases,
    )
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            raise ValueError("source changed while constructing network")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        cases=len(cases),
        matrix_assemblies=3 * len(cases),
        reference_population_solves=2 * len(cases),
        new_cross_section_averages=0,
        complete_physical_4s_closure=False,
        spectra_generated=0,
        fits=0,
    )
    try:
        atomic_json(root / "network-reference.json", result)
        for name, rows in (
            ("processes.csv", process_rows),
            ("collision-pairs.csv", pair_rows),
            ("populations.csv", population_rows),
        ):
            with (root / name).open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        np.savez_compressed(
            root / "network-arrays.npz",
            state_ids=np.array(full.system.state_ids),
            matrix_s=np.array(matrices),
            no_deexcitation_matrix_s=np.array(off_matrices),
            collision_only_matrix_s=np.array(collision_matrices),
            population_fraction=np.array(populations),
            collision_only_population_fraction=np.array(collisions),
            cascade_fraction=np.array(cascade_fractions),
            boltzmann_fraction=np.array(boltzmann_fractions),
            electron_temperature_eV=np.array([c["electron_temperature_eV"] for c in cases]),
            electron_density_m3=np.array([c["electron_density_m3"] for c in cases]),
        )
        middle = len(cases) // 2
        fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
        matrix = matrices[middle]
        transformed = np.sign(matrix) * np.log10(1 + np.abs(matrix))
        image = axes[0, 0].imshow(
            transformed,
            cmap="RdBu_r",
            vmin=-np.abs(transformed).max(),
            vmax=np.abs(transformed).max(),
        )
        labels = ["g", *(f"{role}{i}" for i, role in enumerate(roles[1:], start=1))]
        axes[0, 0].set(
            xticks=range(len(labels)),
            xticklabels=labels,
            yticks=range(len(labels)),
            yticklabels=labels,
            xlabel="From-state column",
            ylabel="To-state row",
            title="Reference rate matrix: signed log10(1+|M| / s^-1)",
        )
        axes[0, 0].tick_params(labelsize=7)
        fig.colorbar(image, ax=axes[0, 0], shrink=0.8)
        for role, color in (("ground", "#34576F"), ("4s", "#D17B34"), ("4p", "#599C9A")):
            mask = np.array([r == role for r in roles])
            if not mask.any():
                continue
            indices = [
                i
                for i, case in enumerate(cases)
                if case["electron_density_m3"] == densities_m3[len(densities_m3) // 2]
            ]
            axes[0, 1].semilogy(
                [cases[i]["electron_temperature_eV"] for i in indices],
                [populations[i][mask].sum() for i in indices],
                marker="o",
                color=color,
                label=role,
            )
        axes[0, 1].set(
            xlabel="Assumed electron temperature / eV",
            ylabel="Population fraction",
            title="Restricted-model fractions, not device prediction",
        )
        axes[0, 1].legend()
        axes[1, 0].bar(
            ["Pairs + radiation", "Reverse off", "Pairs only"],
            [
                np.linalg.matrix_rank(m[middle])
                for m in (matrices, off_matrices, collision_matrices)
            ],
            color=["#34576F", "#D17B34", "#599C9A"],
        )
        axes[1, 0].axhline(
            len(labels) - 1,
            color="black",
            ls="--",
            lw=1,
            label="N-1 for unique normalized steady state",
        )
        axes[1, 0].set(ylabel="Matrix rank", title="Reverse-process ablation")
        axes[1, 0].legend(fontsize=7)
        chosen_pairs = [r for r in pair_rows if r["case_index"] == middle]
        axes[1, 1].bar(
            range(len(chosen_pairs)),
            [r["deexcitation_rate_m3_s"] / r["excitation_rate_m3_s"] for r in chosen_pairs],
            color="#34576F",
        )
        axes[1, 1].set(
            xlabel="Excited level index (pair table order)",
            ylabel="Inferred k_down / k_up",
            title=f"Maxwellian balance, Te={cases[middle]['electron_temperature_eV']:g} eV",
        )
        fig.suptitle(
            "Restricted Ar reference: explicit inverse collisions; incomplete4s physics",
            fontsize=13,
        )
        for extension in ("png", "svg"):
            fig.savefig(root / f"network-reference.{extension}", dpi=170)
        plt.close(fig)
        for language in ("zh", "en"):
            note = (
                "# Maxwellian过程网络参考\n\n已接入激发、详细平衡反激发和4p→4s辐射。"
                "仅有限过程参考，不含完整4s闭合，不是实际等离子体预测，未生成光谱。\n\n"
                if language == "zh"
                else "# Maxwellian process-network reference\n\n"
                "Excitation, inferred inverse collisions and4p-to-4s radiation only. "
                "Not complete4s closure, a device prediction or a spectrum.\n\n"
            )
            note += f"Cases: {len(cases)}; population solves: {2 * len(cases)}.\n\n"
            note += "![Network and reference limits](network-reference.png)\n\n"
            note += (
                "[Processes](processes.csv) / [Pairs](collision-pairs.csv) / "
                "[Fractions](populations.csv)\n"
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
        "--rates", type=Path, default=WORKSPACE / "reports/m2_electron_reference_20261021_v0.1.0"
    )
    parser.add_argument(
        "--atomic",
        type=Path,
        default=WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
    )
    args = parser.parse_args()
    result = build(args.rates, args.atomic, args.output)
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
