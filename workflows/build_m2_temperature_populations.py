"""Te2/4 CR solutions plus exact old-grid reuse; no spectral broadening or detector work."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.ngfsrdw_stepwise import OnsetPolicy
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.kinetics.resonance_reweight import reweight_resonance_escape
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    solve_population,
)
from arspectwin.kinetics.temperature_population_grid import (
    DATA_FIELDS,
    IDENTITY_FIELDS,
    ArrayGrid,
    assemble_temperature_network,
    merge_temperature_grids,
    population_diagnostics,
    validate_temperature_grid,
)
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_4s_mixing as mixing_io
from workflows import build_m2_escape_scan as scan_io
from workflows import build_m2_multiline_confusion as confusion_io
from workflows import build_m2_ngfsrdw_comparison as table_io
from workflows import build_m2_temperature_rates as rate_io

WORKSPACE = Path(__file__).resolve().parents[1]
MANIFEST = "temperature-populations.manifest.json"


def prepare_inputs(
    scan_directory: Path,
    confusion_directory: Path,
    rate_directory: Path,
    atomic_path: Path,
    raw_path: Path,
) -> dict[str, Any]:
    """Bind old scan, its prior analysis and new rates before any population solve."""
    sm = scan_io.inspect(scan_directory)
    cm = confusion_io.inspect(confusion_directory)
    rm = rate_io.inspect(rate_directory)
    if any(m["status"] != "completed" for m in (sm, cm, rm)):
        raise ValueError("completed old scan/analysis and new rate bundle required")
    for p in scan_directory.iterdir():
        rate_io._bound(p, cm)
    for p in (atomic_path, raw_path):
        rate_io._bound(p, sm)
        rate_io._bound(p, rm)
    snapshot = read_json(scan_directory / "request.snapshot.json")
    mix_dir = Path(snapshot["baseline_directory"])
    for name in (
        mixing_io.MANIFEST,
        "mixing-reference.json",
        "processes.csv",
        "request.snapshot.json",
        "spectra.npz",
    ):
        rate_io._bound(mix_dir / name, sm)
        rate_io._bound(mix_dir / name, rm)
    atomic = load_atomic_snapshot(atomic_path).snapshot
    resonance = extract_resonance_snapshot(raw_path, atomic)
    rlevels = sorted(
        (level for level in resonance.levels if level.energy_eV > 0),
        key=lambda level: level.energy_eV,
    )
    if len(rlevels) != 2:
        raise ValueError("two source-bound resonance levels required")
    ids = {"1s4": rlevels[0].level_id, "1s2": rlevels[1].level_id}
    if snapshot["resonance_state_ids"] != ids:
        raise ValueError("source-bound resonance identity mismatch")
    with np.load(scan_directory / "scan.npz", allow_pickle=False) as z:
        old = {k: z[k].copy() for k in z.files}
    coords = validate_temperature_grid(old, (1.0, 3.0, 5.0))
    states = tuple(str(s) for s in old["state_ids"])
    if states != ("ar-i-ground", *(level.level_id for level in atomic.levels)) or tuple(
        old["transition_ids"]
    ) != tuple(t.transition_id for t in atomic.transitions):
        raise ValueError("source-bound atomic state/branch identity mismatch")
    meta = read_json(mix_dir / "mixing-reference.json")
    if meta["escape_factors"] != {s: 1.0 for s in ids.values()}:
        raise ValueError("old base network must declare both beta1 returns")
    request = PopulationSpectrumRequest.model_validate(
        read_json(mix_dir / "request.snapshot.json")["spectrum_request"]
    )
    cases = {
        (c["onset_policy"], float(c["electron_temperature_eV"]), float(c["electron_density_m3"])): c
        for c in meta["cases"]
    }
    if len(cases) != 18 or set(cases) != {
        (p, t, d) for p in old["onset_policies"] for t, d in coords
    }:
        raise ValueError("complete unique source-case coordinates required")
    rows = table_io._rows(mix_dir / "processes.csv")
    bases = {}
    with np.load(mix_dir / "spectra.npz", allow_pickle=False) as z:
        for k, policy in enumerate(old["onset_policies"]):
            for te, ne in coords:
                i = int(cases[policy, te, ne]["case_index"])
                active = tuple(
                    RateProcess(
                        r["process_id"],
                        r["from_state"],
                        r["to_state"] or None,
                        float(r["rate_s"]),
                        r["process_group"],
                        r["process_type"],
                    )
                    for r in rows
                    if r["onset_policy"] == policy and int(r["case_index"]) == i
                )
                if len(active) != 139:
                    raise ValueError("139 source processes per old condition required")
                base = MaxwellianReferenceNetwork(
                    RateSystem(states, z["matrix_s"][k, i].copy(), np.zeros(15)), active, (), ()
                )
                bases[str(policy), te, ne] = reweight_resonance_escape(
                    base,
                    atomic,
                    resonance,
                    baseline_escape_factors=meta["escape_factors"],
                    escape_factors=meta["escape_factors"],
                )
    policies: tuple[OnsetPolicy, ...] = ("zero_onset", "clipped_table")
    selections = {
        (te, p): rate_io.load_selection(
            rate_directory, atomic_path, electron_temperature_eV=te, onset_policy=p
        )
        for te in (2.0, 4.0)
        for p in policies
    }
    return dict(
        old=old,
        bases=bases,
        selections=selections,
        resonance_ids=ids,
        atomic=atomic,
        resonance=resonance,
        request=request,
        scan_manifest=sm,
        confusion_manifest=cm,
        rate_manifest=rm,
        escape_factors=meta["escape_factors"],
        rights=meta["rights"],
    )


def inspect(directory: Path) -> dict[str, Any]:
    """Inspect bytes and inventory only, without scientific replay."""
    no_links(directory.absolute())
    root = directory.resolve()
    m = read_json(root / MANIFEST)
    if m["content_sha256"] != digest({k: v for k, v in m.items() if k != "content_sha256"}):
        raise ValueError("population manifest identity mismatch")
    outputs = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat population output inventory required")
        if p.name != MANIFEST:
            outputs[p.name] = pin(p)["sha256"]
    if m["directory"] != str(root) or outputs != m["output_hashes"]:
        raise ValueError("population output inventory mismatch")
    for r in m["source_bindings"]:
        no_links(Path(r["path"]))
        if pin(Path(r["path"]))["sha256"] != r["sha256"]:
            raise ValueError("population source identity mismatch")
    return m


def _process_identity(net: MaxwellianReferenceNetwork) -> tuple[tuple[str, ...], ...]:
    return tuple(
        (p.process_id, p.from_state, p.to_state or "", p.process_group, p.process_type)
        for p in net.active_processes
    )


def _new_grid(x: dict[str, Any], m: dict[str, Any]) -> ArrayGrid:
    old, atomic, resonance = x["old"], x["atomic"], x["resonance"]
    z = {k: old[k].copy() for k in IDENTITY_FIELDS}
    z.update(
        temperature_eV=np.array([2.0, 4.0]),
        case_index=np.arange(6),
        case_temperature_eV=np.repeat([2.0, 4.0], 3),
        case_electron_density_m3=np.tile(old["electron_density_m3"], 2),
    )
    shape = (2, 6, 6, 6)
    for key, tail in DATA_FIELDS.items():
        z[key] = np.empty((*shape, *tail), dtype=np.float64)
    z["process_rate_s"] = np.empty((*shape, 139), dtype=np.float64)
    z["condition_number"] = np.empty(shape, dtype=np.float64)
    inventory = None
    for k, policy in enumerate(old["onset_policies"]):
        for i, (te, ne) in enumerate(
            zip(z["case_temperature_eV"], z["case_electron_density_m3"], strict=True)
        ):
            base = assemble_temperature_network(
                atomic,
                resonance,
                x["selections"][te, str(policy)],
                electron_density_m3=float(ne),
                escape_factors=x["escape_factors"],
            )
            for a, b4 in enumerate(old["beta_1s4"]):
                for b, b2 in enumerate(old["beta_1s2"]):
                    m["current_condition"] = dict(
                        electron_temperature_eV=float(te),
                        electron_density_m3=float(ne),
                        onset_policy=str(policy),
                        beta_1s4=float(b4),
                        beta_1s2=float(b2),
                    )
                    net = reweight_resonance_escape(
                        base,
                        atomic,
                        resonance,
                        baseline_escape_factors=x["escape_factors"],
                        escape_factors={
                            x["resonance_ids"]["1s4"]: float(b4),
                            x["resonance_ids"]["1s2"]: float(b2),
                        },
                    )
                    identity = _process_identity(net)
                    if inventory is None:
                        inventory = identity
                    elif identity != inventory:
                        raise ValueError("identical process definitions across conditions required")
                    m["population_solves"] += 1
                    sol = solve_population(net.system, PopulationConstraint(1.0))
                    diag = population_diagnostics(net.system, sol.population_m3)
                    for key, value in diag.items():
                        m["max_" + key] = max(m["max_" + key], value)
                    z["population_fraction"][k, i, a, b] = sol.population_m3
                    z["matrix_s"][k, i, a, b] = net.system.matrix_s
                    z["line_radiance_W_m2_sr"][k, i, a, b] = mixing_io._areas(
                        atomic, net.system.state_ids, sol.population_m3, x["request"]
                    )
                    z["process_rate_s"][k, i, a, b] = [p.rate_s for p in net.active_processes]
                    z["condition_number"][k, i, a, b] = sol.condition_number
    if inventory is None:
        raise ValueError("nonempty process inventory required")
    for j, key in enumerate(
        (
            "process_ids",
            "process_from_state_ids",
            "process_to_state_ids",
            "process_groups",
            "process_types",
        )
    ):
        z[key] = np.array([row[j] for row in inventory])
    return z


def _generate(root: Path, x: dict[str, Any], m: dict[str, Any], inputs: tuple[Path, ...]) -> None:
    atomic_json(
        root / "request.snapshot.json",
        dict(
            scan_directory=str(inputs[0].resolve()),
            confusion_directory=str(inputs[1].resolve()),
            rate_directory=str(inputs[2].resolve()),
            atomic_path=str(inputs[3].resolve()),
            raw_path=str(inputs[4].resolve()),
            spectrum_request=x["request"].model_dump(mode="json"),
            resonance_state_ids=x["resonance_ids"],
            primary_duplicate_policy="keep_first",
            new_temperature_eV=[2.0, 4.0],
            zero_beta_is_mathematical_boundary=True,
        ),
    )
    new = _new_grid(x, m)
    old = x["old"]
    old_rates = np.empty((2, 9, 6, 6, 139), dtype=np.float64)
    expected_identity = tuple(
        zip(
            *(
                new[key]
                for key in (
                    "process_ids",
                    "process_from_state_ids",
                    "process_to_state_ids",
                    "process_groups",
                    "process_types",
                )
            ),
            strict=True,
        )
    )
    for k, policy in enumerate(old["onset_policies"]):
        for i, (te, ne) in enumerate(
            zip(old["case_temperature_eV"], old["case_electron_density_m3"], strict=True)
        ):
            for a, b4 in enumerate(old["beta_1s4"]):
                for b, b2 in enumerate(old["beta_1s2"]):
                    net = reweight_resonance_escape(
                        x["bases"][str(policy), te, ne],
                        x["atomic"],
                        x["resonance"],
                        baseline_escape_factors=x["escape_factors"],
                        escape_factors={
                            x["resonance_ids"]["1s4"]: float(b4),
                            x["resonance_ids"]["1s2"]: float(b2),
                        },
                    )
                    if _process_identity(net) != expected_identity or not np.array_equal(
                        net.system.matrix_s, old["matrix_s"][k, i, a, b]
                    ):
                        raise ValueError(
                            "old process definitions or exact matrix identity mismatch"
                        )
                    old_rates[k, i, a, b] = [p.rate_s for p in net.active_processes]
                    m["reused_populations"] += 1
    z = merge_temperature_grids(old, new)
    z["process_rate_s"] = np.stack(
        [
            (old_rates if z["reused_old_scan"][0, j, 0, 0] else new["process_rate_s"])[
                :, int(z["origin_case_index"][j])
            ]
            for j in range(15)
        ],
        axis=1,
    )
    process_keys = (
        "process_ids",
        "process_from_state_ids",
        "process_to_state_ids",
        "process_groups",
        "process_types",
    )
    z.update({key: new[key].copy() for key in process_keys})
    rows: list[dict[str, Any]] = []
    states = tuple(str(s) for s in z["state_ids"])
    for k, policy in enumerate(z["onset_policies"]):
        for j, (te, ne) in enumerate(
            zip(z["case_temperature_eV"], z["case_electron_density_m3"], strict=True)
        ):
            for a, b4 in enumerate(z["beta_1s4"]):
                for b, b2 in enumerate(z["beta_1s2"]):
                    diag = population_diagnostics(
                        RateSystem(states, z["matrix_s"][k, j, a, b], np.zeros(15)),
                        z["population_fraction"][k, j, a, b],
                    )
                    for key, value in diag.items():
                        m["max_" + key] = max(m["max_" + key], value)
                    rows.append(
                        dict(
                            sample_index=len(rows),
                            onset_policy=str(policy),
                            case_index=j,
                            electron_temperature_eV=float(te),
                            electron_density_m3=float(ne),
                            beta_1s4=float(b4),
                            beta_1s2=float(b2),
                            origin=str(z["origin"][k, j, a, b]),
                            origin_case_index=int(z["origin_case_index"][j]),
                            onset_index=k,
                            beta_1s4_index=a,
                            beta_1s2_index=b,
                            condition_number=None
                            if z["reused_old_scan"][k, j, a, b]
                            else float(
                                new["condition_number"][k, int(z["origin_case_index"][j]), a, b]
                            ),
                            **diag,
                        )
                    )
    # NumPy reserves a bool keyword in its type signature; every payload value is an array.
    arrays_to_save: dict[str, Any] = dict(z)
    np.savez_compressed(root / "populations.npz", **arrays_to_save)
    table_io._csv(root / "case-origins.csv", rows)
    table_io._csv(
        root / "process-inventory.csv",
        [dict(zip(process_keys, row, strict=True)) for row in expected_identity],
    )
    flat_lines = z["line_radiance_W_m2_sr"].reshape(1080, 29)
    table_io._csv(
        root / "line-integrals.csv",
        [
            {
                **{
                    key: r[key]
                    for key in (
                        "sample_index",
                        "origin",
                        "electron_temperature_eV",
                        "electron_density_m3",
                        "onset_policy",
                        "beta_1s4",
                        "beta_1s2",
                    )
                },
                **{str(t): float(v) for t, v in zip(z["transition_ids"], line, strict=True)},
            }
            for r, line in zip(rows, flat_lines, strict=True)
        ],
    )
    atomic_json(
        root / "population-reference.json",
        dict(
            schema_version="1.0.0",
            model="conditional_sourced_temperature_extension",
            state_count=15,
            process_count=139,
            parameter_combinations=1080,
            population_solves=m["population_solves"],
            reused_populations=m["reused_populations"],
            new_rate_averages=0,
            source_forwards=0,
            instrument_forwards=0,
            fits=0,
            random_noise_draws=0,
            line_count=29,
            line_unit="W m-2 sr-1",
            temperature_eV=[1.0, 2.0, 3.0, 4.0, 5.0],
            source_review_status="unreviewed",
            human_review_granted=False,
            default_promoted=False,
            rights=x["rights"],
            complete_physical_4s_closure=False,
            radiation_transport_solved=False,
            optically_thin_red_nir_observation_imposed_not_verified=True,
            primary_duplicate_policy="keep_first",
            zero_beta_mathematical_boundary=True,
            new_populations_not_interpolated=True,
            old_populations_recomputed=False,
            adjacent_temperature_analysis_performed=False,
        ),
    )
    for lang in ("zh", "en"):
        text = (
            "# Te2/4新布居及旧点合并\n\n432新求解＋648精确复用；"
            "29线积分，不含展宽、仪器或相邻温度混淆分析。"
            if lang == "zh"
            else "# Te2/4 populations and exact old-grid reuse\n\n"
            "432new solves+648exact reuses;29line areas,"
            "no broadening,instrument or adjacent-Te analysis."
        )
        with (root / f"results.{lang}.md").open("x", encoding="utf-8") as stream:
            stream.write(
                text + "\n\n[Origins](case-origins.csv) / [Lines](line-integrals.csv) / "
                "[Processes](process-inventory.csv)\n"
            )
    m["current_condition"] = None


def load_grid(directory: Path, atomic_path: Path) -> ArrayGrid:
    """Read a complete source-bound library,without any CR or rate recalculation."""
    m = inspect(directory)
    if m["status"] != "completed":
        raise ValueError("completed population bundle required")
    rate_io._bound(atomic_path, m)
    with np.load(directory / "populations.npz", allow_pickle=False) as saved:
        z = {k: saved[k].copy() for k in saved.files}
    validate_temperature_grid(z, (1.0, 2.0, 3.0, 4.0, 5.0))
    expected_reused = np.broadcast_to(
        np.isin(z["case_temperature_eV"], [1.0, 3.0, 5.0])[None, :, None, None], (2, 15, 6, 6)
    )
    if (
        z["process_rate_s"].shape != (2, 15, 6, 6, 139)
        or not np.all(np.isfinite(z["process_rate_s"]))
        or np.any(z["process_rate_s"] < 0)
        or z["origin"].shape != (2, 15, 6, 6)
        or np.count_nonzero(z["origin"] == "reused") != 648
        or np.count_nonzero(z["origin"] == "computed") != 432
        or not np.array_equal(z["reused_old_scan"], expected_reused)
        or not np.array_equal(z["origin"], np.where(expected_reused, "reused", "computed"))
        or z["origin_case_index"].shape != (15,)
        or any(
            z[key].shape != (139,)
            for key in (
                "process_ids",
                "process_from_state_ids",
                "process_to_state_ids",
                "process_groups",
                "process_types",
            )
        )
        or len(set(z["process_ids"])) != 139
    ):
        raise ValueError("complete process/origin inventory required")
    return z


def build(
    scan_directory: Path,
    confusion_directory: Path,
    rate_directory: Path,
    atomic_path: Path,
    raw_path: Path,
    output: Path,
) -> dict[str, Any]:
    """Create a new, source-bound1080-point library;failed solves remain diagnosed."""
    started = perf_counter()
    inputs = (scan_directory, confusion_directory, rate_directory, atomic_path, raw_path)
    for p in (*inputs, output):
        no_links(p.absolute())
    root = output.resolve()
    safe_output(root, [p.resolve() for p in inputs])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen results forbidden")
    x = prepare_inputs(*inputs)
    paths = [
        p
        for parent in (scan_directory, confusion_directory, rate_directory)
        for p in parent.iterdir()
    ]
    paths += [
        Path(r["path"])
        for key in ("scan_manifest", "confusion_manifest", "rate_manifest")
        for r in x[key]["source_bindings"]
    ]
    paths += [Path(__file__), WORKSPACE / "src/arspectwin/kinetics/temperature_population_grid.py"]
    bindings = list({str(p.resolve()): pin(p) for p in paths}.values())
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        population_solves=0,
        reused_populations=0,
        new_rate_averages=0,
        source_forwards=0,
        instrument_forwards=0,
        fits=0,
        random_noise_draws=0,
        max_population_relative_residual=0.0,
        max_relative_column_conservation=0.0,
    )
    try:
        _generate(root, x, m, inputs)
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
    return inspect(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    m = build(
        WORKSPACE / "reports/m2_escape_scan_20261022_v0.1.0",
        WORKSPACE / "reports/m2_multiline_confusion_20261022_v0.1.0",
        WORKSPACE / "reports/m2_temperature_rates_20261022_v0.1.0",
        WORKSPACE / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        WORKSPACE / "data/raw/nist_asd_ArI_nist_export_20260911.txt",
        args.output,
    )
    print(
        json.dumps(
            {
                k: m[k]
                for k in (
                    "status",
                    "duration_s",
                    "population_solves",
                    "reused_populations",
                    "error",
                )
            },
            ensure_ascii=False,
        )
    )
    if m["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
