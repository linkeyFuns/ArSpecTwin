"""Versioned Te2/4 coefficient bundle; exact ground reuse, no population solves."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

import yaml

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCrossSectionProcess, parse_lxcat_cross_sections
from arspectwin.kinetics.mixing_4s import map_4s_mixing, read_mixing_export
from arspectwin.kinetics.ngfsrdw_stepwise import OnsetPolicy, map_ngfsrdw_processes
from arspectwin.kinetics.stepwise_4s4p import stepwise_pair_inventory
from arspectwin.kinetics.temperature_rate_bundle import (
    PairedRate,
    TemperatureRateSelection,
    average_excited_rate,
    reuse_ground_rates,
    select_rate_records,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows import build_m2_4s_mixing as prior
from workflows import build_m2_electron_reference as ground_reference
from workflows import build_m2_ngfsrdw_comparison as table_io

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "temperature-rates.manifest.json"


class BlockedInputError(ValueError):
    """A required historical input is absent; no substitute may be fabricated."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


def _bound(path: Path, parent: dict[str, Any]) -> None:
    no_links(path.absolute())
    matches = [r for r in parent["source_bindings"] if Path(r["path"]).resolve() == path.resolve()]
    if len(matches) != 1 or pin(path)["sha256"] != matches[0]["sha256"]:
        raise ValueError("input identity not bound to the frozen baseline")


def _ground_reference(baseline: Path) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    """Accept a ground-reference directory directly, or locate it in a legacy baseline."""

    if (baseline / ground_reference.MANIFEST).is_file():
        manifest = ground_reference.inspect(baseline)
        if manifest["status"] != "completed":
            raise BlockedInputError(
                "ground_reference_incomplete", "completed ground reference required"
            )
        return manifest, baseline / "reference-rates.json", manifest
    try:
        parent = prior.inspect(baseline)
    except FileNotFoundError as error:
        raise BlockedInputError(
            "ground_reference_missing",
            "completed ground-reference directory or legacy mixing baseline required",
        ) from error
    if parent["status"] != "completed":
        raise BlockedInputError("legacy_baseline_incomplete", "completed legacy baseline required")
    ground_paths = [
        Path(r["path"])
        for r in parent["source_bindings"]
        if Path(r["path"]).name == "reference-rates.json"
    ]
    if len(ground_paths) != 1:
        raise BlockedInputError(
            "ground_reference_missing", "unique saved ground reference required"
        )
    try:
        manifest = ground_reference.inspect(ground_paths[0].parent)
    except FileNotFoundError as error:
        raise BlockedInputError(
            "ground_reference_missing", "saved ground reference is unavailable"
        ) from error
    if manifest["status"] != "completed":
        raise BlockedInputError(
            "ground_reference_incomplete", "completed ground reference required"
        )
    return manifest, ground_paths[0], parent


def prepare_inputs(
    baseline: Path, atomic_path: Path, stepwise_manifest: Path, mixing_manifest: Path
) -> dict[str, Any]:
    """Verify actual source bytes before exposing mapped numerical inputs.

    ``baseline`` may be the saved ground-reference directory. The legacy mixing
    report is only a compatibility locator and is never required when the ground
    reference is supplied directly.
    """

    ground_manifest, ground_path, parent = _ground_reference(baseline)
    atomic = load_atomic_snapshot(atomic_path).snapshot
    _bound(atomic_path, ground_manifest)
    ground = read_json(ground_path)
    result: dict[str, Any] = dict(
        parent=parent,
        ground_manifest=ground_manifest,
        atomic=atomic,
        ground=ground,
        ground_directory=ground_path.parent,
        raw_paths=[],
        conflicts=[],
        coverage=[],
        process_sources=[],
        rights=ground["rights"],
    )
    for family, manifest_path in (("stepwise", stepwise_manifest), ("mixing", mixing_manifest)):
        no_links(manifest_path.absolute())
        source = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if (
            not isinstance(source, dict)
            or source["schema_version"] != "1.0.0"
            or source["database"] != "NGFSRDW database"
            or source["review_status"] != "unreviewed"
            or any(
                source[key] is not False
                for key in (
                    "human_review_granted",
                    "redistribution_allowed",
                    "commercial_use_allowed",
                    "threshold_model_physically_validated",
                )
            )
        ):
            raise ValueError("restricted unreviewed source metadata required")
        processes: list[LXCatCrossSectionProcess] = []
        for r in source["files"]:
            path = (WORKSPACE / r["path"]).resolve()
            no_links(path.absolute())
            if not path.is_relative_to(WORKSPACE):
                raise ValueError("raw source path escapes the project workspace")
            if pin(path)["sha256"] != r["sha256"]:
                raise ValueError("raw source hash mismatch")
            raw = path.read_text(encoding="utf-8")
            if family == "mixing":
                export = read_mixing_export(raw, duplicate_policy="keep_first")
                dataset = export.dataset
                result["conflicts"].extend(dict(raw_path=str(path), **c) for c in export.conflicts)
            else:
                dataset = parse_lxcat_cross_sections(raw)
            if dataset.database_name != source["database"] or len(dataset.processes) != len(
                r["selected_process_ids"]
            ):
                raise ValueError("raw database/process inventory mismatch")
            processes.extend(dataset.processes)
            result["raw_paths"].append(path)
            result["process_sources"].extend(
                dict(
                    family=family,
                    process_id=p.process_id,
                    raw_path=str(path),
                    raw_sha256=r["sha256"],
                )
                for p in dataset.processes
            )
        mapped = (
            map_4s_mixing(tuple(processes), atomic)
            if family == "mixing"
            else map_ngfsrdw_processes(tuple(processes), atomic)
        )
        supported = tuple(m for m in mapped if m.threshold_interval_supported)
        if len(supported) != (6 if family == "mixing" else 34):
            raise ValueError("frozen supported34/6 pair inventory required")
        result[family] = supported
        by_pair = {(m.lower_level_id, m.upper_level_id): m for m in mapped}
        inventory = tuple(by_pair) if family == "mixing" else stepwise_pair_inventory(atomic)
        for lo, hi in inventory:
            item = by_pair.get((lo, hi))
            result["coverage"].append(
                dict(
                    family=family,
                    lower_level_id=lo,
                    upper_level_id=hi,
                    process_id="" if item is None else item.process.process_id,
                    status="absent_from_export"
                    if item is None
                    else "included"
                    if item.threshold_interval_supported
                    else "missing_threshold_interval",
                )
            )
    return result


def build(
    baseline_directory: Path,
    atomic_path: Path,
    stepwise_manifest: Path,
    mixing_manifest: Path,
    output: Path,
    *,
    temperatures_eV: tuple[float, ...] = (2.0, 4.0),
) -> dict[str, Any]:
    """Create an exclusive coefficient artifact; only Te2/4 extension is in scope."""
    started = perf_counter()
    for path in (baseline_directory, atomic_path, stepwise_manifest, mixing_manifest, output):
        no_links(path.absolute())
    baseline, atomic_path, stepwise_manifest, mixing_manifest, root = (
        p.resolve()
        for p in (baseline_directory, atomic_path, stepwise_manifest, mixing_manifest, output)
    )
    safe_output(root, [baseline, atomic_path, stepwise_manifest, mixing_manifest])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    if (
        not temperatures_eV
        or any(type(t) not in (float, int) or t not in (2.0, 4.0) for t in temperatures_eV)
        or tuple(sorted(set(temperatures_eV))) != temperatures_eV
    ):
        raise ValueError("ordered unique exactTe2/4 extension temperatures required")
    try:
        x = prepare_inputs(baseline, atomic_path, stepwise_manifest, mixing_manifest)
    except BlockedInputError as error:
        return dict(
            status="blocked",
            reason_code=error.reason_code,
            error=dict(type=type(error).__name__, message=str(error)),
            directory=str(root),
            duration_s=perf_counter() - started,
            source_bindings=[],
            new_rate_averages=0,
            reused_ground_coefficients=0,
            population_solves=0,
            source_forwards=0,
            instrument_forwards=0,
            fits=0,
            random_noise_draws=0,
        )
    atomic = x["atomic"]
    # Validate exact old rows before creating output or attempting new integration.
    ground = [r for temp in temperatures_eV for r in reuse_ground_rates(x["ground"], atomic, temp)]
    paths = [
        *(Path(r["path"]) for r in x["parent"]["source_bindings"]),
        *baseline.iterdir(),
        *x["ground_directory"].iterdir(),
        atomic_path,
        stepwise_manifest,
        mixing_manifest,
        *(Path(path) for path in x["raw_paths"]),
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/temperature_rate_bundle.py",
    ]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        new_rate_averages=0,
        reused_ground_coefficients=len(ground),
        population_solves=0,
        source_forwards=0,
        instrument_forwards=0,
        fits=0,
        random_noise_draws=0,
    )
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                schema_version="1.0.0",
                temperatures_eV=temperatures_eV,
                onset_policies=["zero_onset", "clipped_table"],
                duplicate_policy="keep_first",
                ground_rate_policy="exact_saved_fine_no_interpolation",
            ),
        )
        rows = list(ground)
        diagnostics = []
        for policy in ("zero_onset", "clipped_table"):
            for temp in temperatures_eV:
                for mapped in (*x["stepwise"], *x["mixing"]):
                    row, diagnostic = average_excited_rate(
                        mapped, atomic, temp, onset_policy=policy
                    )
                    m["new_rate_averages"] += 1
                    rows.append(row)
                    diagnostics.append(
                        dict(
                            family=row.family,
                            process_id=row.process_id,
                            electron_temperature_eV=temp,
                            **asdict(diagnostic),
                        )
                    )
                select_rate_records(rows, atomic, temp, onset_policy=policy)
        body = dict(
            schema_version="1.0.0",
            model="sourced_Maxwellian_Te2_4_rate_bundle",
            rate_axis="electron_temperature_eV",
            rate_unit="m3/s",
            distribution_model="Maxwellian",
            reduced_field_Td=None,
            atomic_path=str(atomic_path),
            atomic_sha256=pin(atomic_path)["sha256"],
            atomic_snapshot_id=atomic.snapshot_id,
            source_review_status="unreviewed",
            default_promoted=False,
            human_review_granted=False,
            radiation_transport_solved=False,
            complete_physical_4s_closure=False,
            rights=x["rights"],
            ground_original_review_status=x["ground"]["original_review_status"],
            ground_reference_directory=str(x["ground_directory"]),
            ground_reused_rows=[
                r for r in x["ground"]["rows"] if r["electron_temperature_eV"] in temperatures_eV
            ],
            rate_records=[r.model_dump(mode="json") for r in rows],
            diagnostics=diagnostics,
            process_sources=x["process_sources"],
        )
        atomic_json(root / "rates.json", body)
        table_io._csv(root / "rate-coefficients.csv", body["rate_records"])
        table_io._csv(root / "rate-diagnostics.csv", diagnostics)
        table_io._csv(root / "coverage.csv", x["coverage"])
        atomic_json(
            root / "source-conflicts.json",
            dict(
                policy="keep_first",
                conflicts=x["conflicts"],
                raw_bytes_modified=False,
                default_parser_policy="reject",
            ),
        )
        for lang in ("zh", "en"):
            text = (
                "# Te2/4来源速率包\n\n精确复用已有基态系数；新积分仅含逐级与4s混合。"
                "未求解CR，不表示光谱或物理闭合已完成。"
                if lang == "zh"
                else "# SourcedTe2/4 rate bundle\n\nExact saved ground reuse;"
                "new integrals cover stepwise and4s mixing only. No CR or physical closure solved."
            )
            with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
                stream.write(
                    text + "\n\n[Coefficients](rate-coefficients.csv) / "
                    "[Diagnostics](rate-diagnostics.csv)\n"
                )
        m["status"] = "completed"
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for r in bindings:
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            m.update(status="failed", error=dict(type="SourceChanged", message=r["path"]))
    m["duration_s"] = perf_counter() - started
    m["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.is_file()}
    m["content_sha256"] = digest(m)
    atomic_json(root / MANIFEST, m)
    return m


def inspect(directory: Path) -> dict[str, Any]:
    """Verify exact output inventory and all input bytes; never redo integrals."""
    no_links(directory.absolute())
    root = directory.resolve()
    m = read_json(root / MANIFEST)
    if m["content_sha256"] != digest({k: v for k, v in m.items() if k != "content_sha256"}):
        raise ValueError("rate manifest identity mismatch")
    outputs = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat rate inventory required")
        if p.name != MANIFEST:
            outputs[p.name] = pin(p)["sha256"]
    if outputs != m["output_hashes"] or m["directory"] != str(root):
        raise ValueError("rate output inventory mismatch")
    for r in m["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("rate source identity mismatch")
    return m


def load_selection(
    directory: Path,
    atomic_path: Path,
    *,
    electron_temperature_eV: float,
    onset_policy: OnsetPolicy,
) -> TemperatureRateSelection:
    """Read source-bound exact-Te coefficients for existing CR assembly APIs."""
    m = inspect(directory)
    if m["status"] != "completed":
        raise ValueError("completed rate bundle required")
    _bound(atomic_path, m)
    body = read_json(directory / "rates.json")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    if (
        body["schema_version"] != "1.0.0"
        or body["model"] != "sourced_Maxwellian_Te2_4_rate_bundle"
        or body["rate_unit"] != "m3/s"
        or body["rate_axis"] != "electron_temperature_eV"
        or body["distribution_model"] != "Maxwellian"
        or body["reduced_field_Td"] is not None
        or body["atomic_snapshot_id"] != atomic.snapshot_id
        or body["atomic_sha256"] != pin(atomic_path)["sha256"]
    ):
        raise ValueError("source-bound atomic and Maxwellian coefficient metadata required")
    records = [PairedRate.model_validate(r) for r in body["rate_records"]]
    selected = select_rate_records(
        records, atomic, electron_temperature_eV, onset_policy=onset_policy
    )
    original_path = Path(body["ground_reference_directory"]) / "reference-rates.json"
    _bound(original_path, m)
    original = reuse_ground_rates(read_json(original_path), atomic, electron_temperature_eV)
    if [(r.process_id, r.upper_level_id, r.excitation_m3_s) for r in original] != [
        (r.process_id, r.level_id, r.rate_coefficient_m3_s) for r in selected.ground
    ]:
        raise ValueError("saved ground fine coefficient reuse mismatch")
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--temperatures", type=float, nargs="+", default=[2.0, 4.0])
    parser.add_argument(
        "--ground-reference",
        type=Path,
        default=WORKSPACE / "reports/m2_electron_reference_20261021_v0.1.0",
    )
    parser.add_argument(
        "--atomic",
        type=Path,
        default=WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
    )
    parser.add_argument(
        "--stepwise-manifest",
        type=Path,
        default=WORKSPACE / "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml",
    )
    parser.add_argument(
        "--mixing-manifest",
        type=Path,
        default=WORKSPACE / "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml",
    )
    args = parser.parse_args()
    m = build(
        args.ground_reference,
        args.atomic,
        args.stepwise_manifest,
        args.mixing_manifest,
        args.output,
        temperatures_eV=tuple(args.temperatures),
    )
    print(
        json.dumps(
            {
                k: m[k]
                for k in ("status", "reason_code", "duration_s", "new_rate_averages", "error")
                if k in m
            },
            ensure_ascii=False,
        )
    )
    if m["status"] == "blocked":
        raise SystemExit(2)
    if m["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
