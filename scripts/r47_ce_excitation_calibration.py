"""R4.7 WP1: energy-calibrated FAC Ar I ground -> high-state excitation audit.

Compares the newly recomputed FAC 1.1.5 ground-to-high excitation table with the
frozen AKD-82 entries and with the calibrated-threshold recomputation (level
energies corrected to the frozen McElroy45 / NIST-aligned values). Also builds
the detailed-balance deexcitation rates and checks the reconstruction identity.
All rates remain research evidence only.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate

TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
NATIVE_TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
FAC_INDEX_TO_LOW_STATE = {
    0: "ArI:T01", 1: "ArI:T02", 2: "ArI:T03", 3: "ArI:T04", 4: "ArI:T05",
    5: "ArI:T06", 6: "ArI:T07", 7: "ArI:T08", 8: "ArI:T09", 9: "ArI:T10",
    10: "ArI:T12", 11: "ArI:T15", 12: "ArI:T13", 13: "ArI:T14", 14: "ArI:T11",
}
LOW_STATE_TO_FAC_INDEX = {value: key for key, value in FAC_INDEX_TO_LOW_STATE.items()}
HIGH_UNSHIFTED_OFFSET_EV = 1.0926302000000003
RADIAL_POINTS = 1500
LEVEL_ENERGY_TOLERANCE_EV = 1.0e-4
THRESHOLD_TOLERANCE_EV = 1.0e-4
BASELINE_NATIVE_REL_TOLERANCE = 1.0e-9
DETAILED_BALANCE_IDENTITY_TOLERANCE = 1.0e-9


def fac_high_state_id(fac_index: int) -> str:
    return f"ArI:AKD82_F{fac_index:03d}"


def fac_level_values(block: dict[str, Any]) -> dict[float, float]:
    return {round(float(row[0]), 6): float(row[2]) * 1.0e-16 for row in block["rows"]}


def enforce_ce_calibration_gates(
    level_energy_error: float, threshold_error: float,
) -> None:
    if level_energy_error > LEVEL_ENERGY_TOLERANCE_EV:
        raise ValueError(
            f"calibrated FAC level energy error {level_energy_error} eV exceeds "
            f"tolerance {LEVEL_ENERGY_TOLERANCE_EV} eV"
        )
    if threshold_error > THRESHOLD_TOLERANCE_EV:
        raise ValueError(
            f"calibrated FAC excitation threshold error {threshold_error} eV "
            f"exceeds tolerance {THRESHOLD_TOLERANCE_EV} eV"
        )


def build_calibration(
    asset_root: Path, reference_lev: Path,
) -> dict[str, Any]:
    lev = parse_fac_levels(reference_lev)
    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=asset_root)
    frozen = {level.level_id: level for level in model.dataset.snapshot.levels}
    energies: dict[str, float] = {}
    sources: dict[str, str] = {}
    high_state_offsets: dict[str, float] = {}
    for item in lev[:101]:
        index = int(item["index"])
        state_id = (
            FAC_INDEX_TO_LOW_STATE[index] if index <= 14 else fac_high_state_id(index)
        )
        if state_id not in frozen:
            raise ValueError(f"frozen calibration target level missing: {state_id}")
        frozen_energy = float(frozen[state_id].energy_eV)
        energies[str(index)] = frozen_energy
        sources[str(index)] = f"frozen:{state_id}"
        if index >= 15:
            high_state_offsets[str(index)] = frozen_energy - float(item["energy_eV"])
    offset_values = list(high_state_offsets.values())
    return {
        "scope": "FAC index -> frozen McElroy45/NIST-aligned neutral level energy (eV)",
        "raw_fac_level_sha256": sha256_file(reference_lev),
        "frozen_dataset_sha256": model.entry["dataset_sha256"],
        "high_state_shift_reference_eV": HIGH_UNSHIFTED_OFFSET_EV,
        "high_state_offset_min_eV": min(offset_values),
        "high_state_offset_max_eV": max(offset_values),
        "max_deviation_from_uniform_reference_shift_eV": max(
            abs(value - HIGH_UNSHIFTED_OFFSET_EV) for value in offset_values
        ),
        "level_count": len(energies),
        "energies_by_fac_index": energies,
        "energy_provenance": sources,
    }


def run_fac(
    mode: str, work_dir: Path, calibration_path: Path, repo_root: Path,
) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    script = repo_root / "scripts" / "fac_inputs" / "r47_ce_calibrated.py"
    wsl_dir = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(work_dir.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    wsl_script = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(script.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    wsl_cal = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(calibration_path.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    command = (
        f"cd '{wsl_dir}' && "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        "$HOME/akd-fac/env/bin/python "
        f"'{wsl_script}' --prefix ce --mode {mode} --calibration '{wsl_cal}'"
    )
    started = time.perf_counter()
    proc = subprocess.run(
        ["wsl", "-e", "bash", "-lc", command],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=1800, check=False,
    )
    (work_dir / "fac.log").write_text(
        f"exit_code={proc.returncode}\n---stdout---\n{proc.stdout}\n---stderr---\n{proc.stderr}\n",
        encoding="utf-8", newline="\n",
    )
    if proc.returncode != 0 or f"R47_CE_OK {mode}" not in (proc.stdout or ""):
        raise RuntimeError(f"FAC CE {mode} failed; see {work_dir / 'fac.log'}")
    print(f"FAC CE {mode} completed in {time.perf_counter() - started:.1f}s", flush=True)


def detailed_balance_arrays(
    excitation: tuple[float, ...], gap_eV: float, lower_g: int, upper_g: int,
) -> tuple[float, ...]:
    values = detailed_balance_deexcitation_rate(
        np.asarray(excitation, dtype=np.float64),
        np.asarray(TE_GRID, dtype=np.float64),
        gap_eV=gap_eV, lower_degeneracy=lower_g, upper_degeneracy=upper_g,
    )
    return tuple(float(value) for value in values)


def analyze(
    asset_root: Path, work_root: Path, calibration_path: Path, out: Path,
) -> dict[str, Any]:
    baseline_dir = work_root / "fac-ce-baseline"
    calibrated_dir = work_root / "fac-ce-calibrated"
    baseline_lev_path = baseline_dir / "ce.lev"
    calibrated_lev_path = calibrated_dir / "ce.lev"
    baseline_cer_path = baseline_dir / "ce.cer"
    calibrated_cer_path = calibrated_dir / "ce.cer"
    calibration = build_calibration(
        asset_root, Path("outputs/akd01-akd07/runs/akd82_fac_network/ce/net.lev"),
    )
    if calibration_path.is_file():
        existing = json.loads(calibration_path.read_text(encoding="utf-8"))
        if existing["energies_by_fac_index"] != calibration["energies_by_fac_index"]:
            raise ValueError("calibration file energies differ from regenerated calibration")
    else:
        calibration_path.write_text(json.dumps(calibration, indent=2) + "\n", encoding="utf-8")

    base_levels = parse_fac_levels(baseline_lev_path)
    cal_levels = parse_fac_levels(calibrated_lev_path)
    calibration_energy_error = max(
        abs(cal_levels[int(key)]["energy_eV"] - float(value))
        for key, value in calibration["energies_by_fac_index"].items()
    )
    calibrated_blocks_raw = parse_fac_rate_table(calibrated_cer_path)
    calibrated_threshold_error = 0.0
    for block in calibrated_blocks_raw:
        lower_index = int(block["lower_index"])
        fac_index = int(block["upper_index"])
        if lower_index != 0 or fac_index < 15:
            continue
        expected_threshold = (
            float(calibration["energies_by_fac_index"][str(fac_index)])
            - float(calibration["energies_by_fac_index"]["0"])
        )
        calibrated_threshold_error = max(
            calibrated_threshold_error,
            abs(float(block["threshold_eV"]) - expected_threshold),
        )
    enforce_ce_calibration_gates(calibration_energy_error, calibrated_threshold_error)
    baseline_blocks = {
        (b["lower_index"], b["upper_index"]): b
        for b in parse_fac_rate_table(baseline_cer_path)
    }
    calibrated_blocks = {
        (b["lower_index"], b["upper_index"]): b
        for b in parse_fac_rate_table(calibrated_cer_path)
    }
    if len(baseline_blocks) != 1290 or set(baseline_blocks) != set(calibrated_blocks):
        raise ValueError("expected 1290 matched low-to-high FAC CE blocks")

    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=asset_root)
    levels = {level.level_id: level for level in model.dataset.snapshot.levels}

    # Validate the ground-to-high baseline against frozen AKD-82 processes.
    max_native_diff = 0.0
    max_native_diff_case: dict[str, Any] | None = None
    max_direct_diff = 0.0
    max_direct_case: dict[str, Any] | None = None
    process_count = 0
    for fac_index in range(15, 101):
        state_id = fac_high_state_id(fac_index)
        process = next(
            item for item in model.dataset.processes
            if item.process_id == f"fac82_exc:ArI:T01->{state_id}"
        )
        process_count += 1
        frozen_values = {
            round(float(temp), 6): float(value)
            for temp, value in zip(process.grid_eV, process.values, strict=True)
        }
        baseline_values = fac_level_values(baseline_blocks[(0, fac_index)])
        for temp, value in frozen_values.items():
            diff = abs(baseline_values[temp] / value - 1.0)
            if diff > max_direct_diff:
                max_direct_diff = diff
                max_direct_case = {
                    "state_id": state_id, "temperature_eV": temp,
                    "baseline_m3_s": baseline_values[temp], "frozen_m3_s": value,
                }
            if any(abs(temp - native) < 1e-9 for native in NATIVE_TEMPS) and (
                diff > max_native_diff
            ):
                max_native_diff = diff
                max_native_diff_case = {
                    "state_id": state_id, "temperature_eV": temp,
                    "baseline_m3_s": baseline_values[temp], "frozen_m3_s": value,
                }
    if process_count != 86:
        raise ValueError("expected 86 frozen ground-to-high excitation processes")
    if max_native_diff > BASELINE_NATIVE_REL_TOLERANCE:
        raise ValueError(
            f"baseline FAC CE differs from frozen native-temperature rates by "
            f"{max_native_diff}, exceeds {BASELINE_NATIVE_REL_TOLERANCE}"
        )

    channel_rows = []
    ratios_at_1 = []
    ratios_at_4p5 = []
    detailed_balance_max_identity_error = 0.0
    detailed_balance_max_vs_frozen_error = 0.0
    calibrated_ground_rates: dict[str, Any] = {}
    for fac_index in range(15, 101):
        state_id = fac_high_state_id(fac_index)
        base_block = baseline_blocks[(0, fac_index)]
        cal_block = calibrated_blocks[(0, fac_index)]
        base_values = fac_level_values(base_block)
        cal_values = fac_level_values(cal_block)
        base_tuple = tuple(base_values[temp] for temp in TE_GRID)
        cal_tuple = tuple(cal_values[temp] for temp in TE_GRID)
        frozen_process = next(
            item for item in model.dataset.processes
            if item.process_id == f"fac82_exc:ArI:T01->{state_id}"
        )
        frozen_deexc = next(
            item for item in model.dataset.processes
            if item.process_id == f"fac82_deexc:{state_id}->ArI:T01"
        )
        gap = float(levels[state_id].energy_eV) - float(levels["ArI:T01"].energy_eV)
        deexc = detailed_balance_arrays(
            cal_tuple, gap, levels["ArI:T01"].degeneracy, levels[state_id].degeneracy,
        )
        # Identity check via the same detailed-balance definition.
        ratio_check = [
            (levels["ArI:T01"].degeneracy / levels[state_id].degeneracy)
            * math.exp(gap / temp) * exc
            for temp, exc in zip(TE_GRID, cal_tuple, strict=True)
        ]
        identity_error = max(
            abs(a / b - 1.0) for a, b in zip(deexc, ratio_check, strict=True)
        )
        detailed_balance_max_identity_error = max(
            detailed_balance_max_identity_error, identity_error,
        )
        frozen_deexc_values = tuple(float(value) for value in frozen_deexc.values)
        vs_frozen = max(
            abs(a / b - 1.0) for a, b in zip(deexc, frozen_deexc_values, strict=True)
            if b > 0
        )
        if identity_error > DETAILED_BALANCE_IDENTITY_TOLERANCE:
            raise ValueError(
                f"detailed-balance identity error {identity_error} for {state_id} "
                f"exceeds {DETAILED_BALANCE_IDENTITY_TOLERANCE}"
            )
        detailed_balance_max_vs_frozen_error = max(
            detailed_balance_max_vs_frozen_error, vs_frozen,
        )
        ratio_1 = cal_values[1.0] / base_values[1.0] if base_values[1.0] > 0 else None
        ratio_45 = cal_values[4.5] / base_values[4.5] if base_values[4.5] > 0 else None
        if ratio_1 is not None:
            ratios_at_1.append(ratio_1)
        if ratio_45 is not None:
            ratios_at_4p5.append(ratio_45)
        channel_rows.append({
            "state_id": state_id,
            "fac_index": fac_index,
            "configuration": levels[state_id].configuration,
            "frozen_energy_eV": float(levels[state_id].energy_eV),
            "baseline_fac_energy_eV": float(base_levels[fac_index]["energy_eV"]),
            "calibrated_fac_energy_eV": float(cal_levels[fac_index]["energy_eV"]),
            "baseline_threshold_eV": float(base_block["threshold_eV"]),
            "calibrated_threshold_eV": float(cal_block["threshold_eV"]),
            "baseline_1eV_m3_s": base_values[1.0],
            "calibrated_1eV_m3_s": cal_values[1.0],
            "calibrated_over_baseline_1eV": ratio_1,
            "calibrated_over_baseline_4p5eV": ratio_45,
            "ratio_curves": [
                cal_values[temp] / base_values[temp]
                for temp in TE_GRID if base_values[temp] > 0
            ],
            "calibrated_rates_m3_s": list(cal_tuple),
            "baseline_rates_m3_s": list(base_tuple),
            "frozen_rates_m3_s": [float(v) for v in frozen_process.values],
            "detailed_balance_deexcitation_m3_s": list(deexc),
            "detailed_balance_identity_max_rel_error": identity_error,
            "calibrated_deexcitation_vs_frozen_max_rel_change": vs_frozen,
        })
        calibrated_ground_rates[state_id] = {
            "fac_index": fac_index,
            "excitation_rate_m3_s": list(cal_tuple),
            "deexcitation_rate_m3_s": list(deexc),
            "energy_eV": float(levels[state_id].energy_eV),
            "gap_used_for_detailed_balance_eV": gap,
        }
    key_states = (
        "ArI:AKD82_F015", "ArI:AKD82_F019", "ArI:AKD82_F020",
        "ArI:AKD82_F021", "ArI:AKD82_F023", "ArI:AKD82_F027",
    )
    key_rows = [row for row in channel_rows if row["state_id"] in key_states]
    result = {
        "schema_version": "r4.7-ce-excitation-calibration/1",
        "scope": (
            "FAC 1.1.5 Ar I ground -> high-state excitation with level energies "
            "calibrated to the frozen McElroy45/NIST-aligned values; research only."
        ),
        "research_only": True,
        "production_admission": False,
        "fac_evidence": {
            "baseline_dir": baseline_dir.as_posix(),
            "calibrated_dir": calibrated_dir.as_posix(),
            "calibration_file": calibration_path.as_posix(),
            "calibration_file_sha256": sha256_file(calibration_path),
            "baseline_lev_sha256": sha256_file(baseline_lev_path),
            "baseline_cer_sha256": sha256_file(baseline_cer_path),
            "calibrated_lev_sha256": sha256_file(calibrated_lev_path),
            "calibrated_cer_sha256": sha256_file(calibrated_cer_path),
            "fac_input_script_sha256": sha256_file(
                Path(__file__).with_name("fac_inputs") / "r47_ce_calibrated.py"
            ),
            "radial_points": RADIAL_POINTS,
            "temperatures_eV": list(TE_GRID),
            "baseline_process_count": len(baseline_blocks),
            "ground_to_high_channel_count": len(channel_rows),
        },
        "level_calibration": {
            "max_calibrated_level_energy_error_eV": calibration_energy_error,
            "max_calibrated_excitation_threshold_error_eV": calibrated_threshold_error,
            "level_energy_tolerance_eV": LEVEL_ENERGY_TOLERANCE_EV,
            "threshold_tolerance_eV": THRESHOLD_TOLERANCE_EV,
            "per_state_frozen_energy_calibration": True,
            "high_state_offset_min_eV": calibration["high_state_offset_min_eV"],
            "high_state_offset_max_eV": calibration["high_state_offset_max_eV"],
            "max_deviation_from_uniform_reference_shift_eV": calibration[
                "max_deviation_from_uniform_reference_shift_eV"
            ],
            "f021": {
                "baseline_fac_energy_eV": float(base_levels[21]["energy_eV"]),
                "calibrated_fac_energy_eV": float(cal_levels[21]["energy_eV"]),
                "frozen_energy_eV": float(levels["ArI:AKD82_F021"].energy_eV),
            },
        },
        "baseline_validation_vs_frozen_akd82": {
            "ground_to_high_process_count": process_count,
            "max_relative_difference_native_temperatures": max_native_diff,
            "native_temperature_worst_case": max_native_diff_case,
            "max_relative_difference_all_15_temperatures": max_direct_diff,
            "all_temperature_worst_case": max_direct_case,
            "note": (
                "Frozen entries at non-native temperatures came from log-log "
                "interpolation of the 9-point FAC table; the new run evaluates all "
                "15 temperatures directly."
            ),
        },
        "calibrated_summary": {
            "ratio_1eV_min": min(ratios_at_1) if ratios_at_1 else None,
            "ratio_1eV_max": max(ratios_at_1) if ratios_at_1 else None,
            "ratio_1eV_median": sorted(ratios_at_1)[len(ratios_at_1) // 2] if ratios_at_1 else None,
            "ratio_4p5eV_min": min(ratios_at_4p5) if ratios_at_4p5 else None,
            "ratio_4p5eV_max": max(ratios_at_4p5) if ratios_at_4p5 else None,
            "key_3d_and_4p_channels": key_rows,
        },
        "mandatory_gates": {
            "level_energy_tolerance_eV": LEVEL_ENERGY_TOLERANCE_EV,
            "threshold_tolerance_eV": THRESHOLD_TOLERANCE_EV,
            "baseline_native_relative_tolerance": BASELINE_NATIVE_REL_TOLERANCE,
            "detailed_balance_identity_tolerance": DETAILED_BALANCE_IDENTITY_TOLERANCE,
            "all_passed": True,
        },
        "detailed_balance": {
            "max_identity_relative_error": detailed_balance_max_identity_error,
            "max_deexcitation_change_vs_frozen": detailed_balance_max_vs_frozen_error,
            "note": (
                "Deexcitation is reconstructed from the calibrated excitation rate "
                "with frozen state energy gap and statistical weights; identity "
                "error checks the reconstruction only."
            ),
        },
        "channels": channel_rows,
        "ground_to_high_rates_for_candidate": calibrated_ground_rates,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, default=Path("outputs/r4-7"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-7/ce-excitation-calibration.json"),
    )
    parser.add_argument("--run-fac", action="store_true")
    args = parser.parse_args()
    calibration_path = args.work_root / "fac-ce-calibration.json"
    baseline_dir = args.work_root / "fac-ce-baseline"
    calibrated_dir = args.work_root / "fac-ce-calibrated"
    if args.run_fac:
        repo_root = Path(__file__).resolve().parents[1]
        reference_lev = Path("outputs/akd01-akd07/runs/akd82_fac_network/ce/net.lev")
        calibration = build_calibration(args.asset_root, reference_lev)
        calibration_path.write_text(json.dumps(calibration, indent=2) + "\n", encoding="utf-8")
        if not (baseline_dir / "ce.cer").is_file():
            run_fac("baseline", baseline_dir, calibration_path, repo_root)
        if not (calibrated_dir / "ce.cer").is_file():
            run_fac("calibrated", calibrated_dir, calibration_path, repo_root)
    result = analyze(args.asset_root, args.work_root, calibration_path, args.out)
    print(json.dumps({
        "channels": len(result["channels"]),
        "baseline_native_max_diff": result["baseline_validation_vs_frozen_akd82"][
            "max_relative_difference_native_temperatures"
        ],
        "calibrated_ratio_1eV": [
            result["calibrated_summary"]["ratio_1eV_min"],
            result["calibrated_summary"]["ratio_1eV_median"],
            result["calibrated_summary"]["ratio_1eV_max"],
        ],
        "db_identity_error": result["detailed_balance"]["max_identity_relative_error"],
    }, indent=2))


if __name__ == "__main__":
    main()
