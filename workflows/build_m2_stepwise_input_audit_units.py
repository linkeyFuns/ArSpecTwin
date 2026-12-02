"""Unit-correct successor of the frozen stage156 source-inventory workflow."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import yaml

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCollisionType, parse_lxcat_cross_sections
from arspectwin.kinetics.stepwise_4s4p import stepwise_pair_inventory
from arspectwin.kinetics.stepwise_input import CSV_COLUMNS, StepwiseRateManifest
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "stepwise-input.manifest.json"


def inspect(directory: Path) -> dict[str, Any]:
    """Check inventory and bound input bytes without replaying any calculation."""
    no_links(directory.absolute())
    root = directory.resolve()
    result = read_json(root / MANIFEST)
    if result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("audit manifest identity mismatch")
    outputs = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat audit inventory required")
        if path.name != MANIFEST:
            outputs[path.name] = pin(path)["sha256"]
    if outputs != result["output_hashes"] or result["directory"] != str(root):
        raise ValueError("audit inventory mismatch")
    for record in result["source_bindings"]:
        path = Path(record["path"])
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("audit source identity mismatch")
    return result


def build(
    raw_path: Path, metadata_path: Path, atomic_path: Path, candidates_path: Path, output: Path
) -> dict[str, Any]:
    started = perf_counter()
    for path in (raw_path, metadata_path, atomic_path, candidates_path, output):
        no_links(path.absolute())
    raw_path, metadata_path, atomic_path, candidates_path, root = (
        p.resolve() for p in (raw_path, metadata_path, atomic_path, candidates_path, output)
    )
    safe_output(root, [raw_path, metadata_path, atomic_path, candidates_path])
    if root.exists():
        raise FileExistsError(root)
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("audit output inside frozen results forbidden")
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    if pin(raw_path)["sha256"] != "sha256:" + metadata["raw_artifact"]["sha256"]:
        raise ValueError("raw source identity mismatch")
    dataset = parse_lxcat_cross_sections(raw_path.read_text(encoding="utf-8"))
    if (
        dataset.database_name.removesuffix(" database").casefold()
        != metadata["source"]["database"].casefold()
    ):
        raise ValueError("source database label mismatch")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    inventory = stepwise_pair_inventory(atomic)
    levels = {level.level_id: level for level in atomic.levels}
    candidates = yaml.safe_load(candidates_path.read_text(encoding="utf-8"))
    if candidates.get("numeric_data_imported") is not False or not isinstance(
        candidates.get("candidates"), list
    ):
        raise ValueError("literature-only candidate inventory required; not reviewed rate input")
    local = []
    for process in dataset.processes:
        initial = process.target.split("->", 1)[0].strip()
        local.append(
            dict(
                process_id=process.process_id,
                collision_type=process.collision_type.value,
                target=process.target,
                initial_state_literal=initial,
                initial_state_class="ground_Ar" if initial == "Ar" else "unmapped",
                threshold_eV=(
                    process.threshold_eV
                    if process.collision_type
                    not in {LXCatCollisionType.ELASTIC, LXCatCollisionType.EFFECTIVE}
                    else None
                ),
                electron_to_atom_mass_ratio=(
                    process.threshold_eV
                    if process.collision_type
                    in {LXCatCollisionType.ELASTIC, LXCatCollisionType.EFFECTIVE}
                    else None
                ),
                samples=len(process.energy_eV),
            )
        )
    ground_excitation = sum(
        p.collision_type == LXCatCollisionType.EXCITATION
        and p.target.split("->", 1)[0].strip() == "Ar"
        for p in dataset.processes
    )
    unmapped = sum(
        p.collision_type == LXCatCollisionType.EXCITATION
        and p.target.split("->", 1)[0].strip() != "Ar"
        for p in dataset.processes
    )
    paths = [
        raw_path,
        metadata_path,
        atomic_path,
        candidates_path,
        Path(__file__),
        *(
            WORKSPACE / f"src/arspectwin/{p}"
            for p in (
                "kinetics/stepwise_4s4p.py",
                "kinetics/stepwise_input.py",
                "kinetics/maxwellian_network.py",
                "kinetics/system.py",
                "atomic/lxcat.py",
                "atomic/io.py",
                "schemas.py",
            )
        ),
    ]
    bindings = list({str(p): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        new_rate_averages=0,
        spectra_generated=0,
        fits=0,
        random_noise_draws=0,
        imported_stepwise_coefficients=0,
    )
    try:
        result = dict(
            schema_version="1.0.0",
            atomic_snapshot_id=atomic.snapshot_id,
            local_processes=len(dataset.processes),
            local_ground_excitation_processes=ground_excitation,
            local_unmapped_initial_excitation_processes=unmapped,
            possible_stepwise_pairs=len(inventory),
            local_verified_stepwise_pairs=0,
            stepwise_interface_ready=True,
            stepwise_physics_ready=False,
            default_promoted=False,
            human_review_granted=False,
            classifier=(
                "Only exact literal Ar is automatically classified as ground; "
                "other targets remain unmapped."
            ),
            scope=(
                "Local bound source audit, not an assertion of global data availability "
                "or zero physical cross sections."
            ),
            unknown_rates_not_zero=True,
            template_is_not_runnable=True,
            source_candidates=candidates,
            rights=metadata["rights"],
        )
        atomic_json(root / "source-audit.json", result)
        atomic_json(root / "rate-manifest.schema.json", StepwiseRateManifest.model_json_schema())
        with (root / "source-candidates.snapshot.yaml").open("x", encoding="utf-8") as stream:
            yaml.safe_dump(candidates, stream, allow_unicode=True, sort_keys=False)
        with (root / "rate-template.csv").open("x", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerow(CSV_COLUMNS)
        with (root / "local-processes.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(local[0]))
            writer.writeheader()
            writer.writerows(local)
        pair_rows = []
        for lower_id, upper_id in inventory:
            lower, upper = levels[lower_id], levels[upper_id]
            pair_rows.append(
                dict(
                    lower_level_id=lower_id,
                    upper_level_id=upper_id,
                    lower_configuration=lower.configuration,
                    upper_configuration=upper.configuration,
                    lower_J=lower.j_value,
                    upper_J=upper.j_value,
                    lower_degeneracy=lower.degeneracy,
                    upper_degeneracy=upper.degeneracy,
                    atomic_gap_eV=upper.energy_eV - lower.energy_eV,
                    verified_local_rate_available=False,
                    rate_coefficient_m3_s="",
                )
            )
        with (root / "state-pairs.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(pair_rows[0]))
            writer.writeheader()
            writer.writerows(pair_rows)
        for language in ("zh", "en"):
            note = (
                "# 4s→4p逐级激发输入清单\n\n接口已实现，数值来源未导入。缺失不等于零。"
                "本步不生成新的物理光谱。\n\n"
                if language == "zh"
                else "# 4s-to-4p stepwise input inventory\n\n"
                "Interface implemented; no numerical source imported. "
                "Missing does not mean zero. No new physical spectrum generated.\n\n"
            )
            note += (
                f"Local processes: {len(local)}; ground excitations: {ground_excitation}; "
                f"state pairs: {len(inventory)}.\n\n"
            )
            note += (
                "[Pair inventory](state-pairs.csv) / [Input schema](rate-manifest.schema.json)\n"
            )
            with (root / f"results.{language}.md").open("x", encoding="utf-8") as stream:
                stream.write(note)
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
    args = parser.parse_args()
    result = build(
        WORKSPACE / "data/raw/lxcat_puech_ar_complete_20260911.txt",
        WORKSPACE / "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
        WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        WORKSPACE / "data/manifests/ar_i_stepwise_source_candidates_stage156_v0.1.0.yaml",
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
