"""R4.7 WP2: fixed-internal-grid FAC RR convergence and overlap audit.

Analyzes the QK_INTERPOLATE fixed-radial/fixed-internal-grid runs produced by
``scripts/fac_inputs/r47_rr_fixed_internal.py``. Output sampling is changed via
32-point overlapping ``SetUsrPEGrid`` windows over a 64-point master grid.
Also records the QK_FIT limitation evidence and compares against the R4.5
single-grid tables. Research evidence only; no production admission.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_rr_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.r45_fac_capture_control import identify

TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
MASTER_COUNT = 64
WINDOW = 32
STRIDE = 16
SEGMENTS = 3
MASTER = [
    math.exp(math.log(1.0e-5) + (math.log(150.0) - math.log(1.0e-5)) * i / (MASTER_COUNT - 1))
    for i in range(MASTER_COUNT)
]
PANELS = {
    "internal32": ("int32", 32, 1500),
    "internal48": ("int48", 48, 1500),
    "internal64": ("int64", 64, 1500),
    "radial1800_internal64": ("radial1800", 64, 1800),
}
FIT_PANELS = ("int32", "int48", "int64", "radial1800")
TARGET_PAIRS = {
    (1, 33): ("ArII:T01", "ArI:T02"),
    (1, 34): ("ArII:T02", "ArI:T02"),
    (17, 33): ("ArII:T01", "ArI:AKD82_F021"),
}


def run_windows(repo_root: Path, work_root: Path) -> None:
    script = repo_root / "scripts" / "fac_inputs" / "r47_rr_fixed_internal.py"
    wsl_script = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(script.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    for _label, (folder_name, internal, radial) in PANELS.items():
        for index in range(SEGMENTS):
            folder = work_root / folder_name / f"seg{index}"
            if (folder / "rr.rr").is_file():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            wsl_dir = subprocess.run(
                ["wsl", "-e", "wslpath", "-a", "-u", str(folder.resolve())],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
            ).stdout.strip()
            command = (
                f"cd '{wsl_dir}' && "
                "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
                f"$HOME/akd-fac/env/bin/python '{wsl_script}' --prefix rr "
                f"--internal {internal} --window {index} --radial {radial} "
                "--qk-mode interpolate"
            )
            print(f"run FAC RR {folder_name} seg{index}", flush=True)
            proc = subprocess.run(
                ["wsl", "-e", "bash", "-lc", command],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=900, check=False,
            )
            (folder / "fac.log").write_text(
                f"exit_code={proc.returncode}\n---stdout---\n{proc.stdout}\n"
                f"---stderr---\n{proc.stderr}\n",
                encoding="utf-8", newline="\n",
            )
            if proc.returncode != 0 or "R47_RR_FIXED_OK" not in (proc.stdout or ""):
                raise RuntimeError(f"FAC RR failed: {folder / 'fac.log'}")


def analyze_panel(
    root: Path, expected_qk_mode: int | None = None, require_grid_labels: bool = True,
) -> dict[str, Any]:
    fragments = []
    block_maps = []
    for index in range(SEGMENTS):
        folder = root / f"seg{index}"
        rr_path = folder / "rr.rr"
        lev_path = folder / "rr.lev"
        blocks = parse_fac_rr_table(rr_path)
        if not blocks:
            raise ValueError(f"empty FAC RR output: {rr_path}")
        qk_modes = {block.get("qk_mode") for block in blocks}
        if expected_qk_mode is not None and qk_modes != {expected_qk_mode}:
            raise ValueError(f"unexpected qk_mode in {rr_path}: {qk_modes}")
        expected_grid = MASTER[index * STRIDE:index * STRIDE + WINDOW]
        if require_grid_labels:
            for block in blocks:
                energy = [float(row[0]) for row in block["rows"]]
                if len(energy) != WINDOW or any(
                    abs(a - b) > max(1e-12, 1.0e-3 * abs(b))
                    for a, b in zip(energy, expected_grid, strict=True)
                ):
                    raise ValueError(
                        f"RR window energy mismatch {rr_path} "
                        f"{block['lower_index']}<-{block['upper_index']}"
                    )
        block_maps.append({
            (block["lower_index"], block["upper_index"]): block for block in blocks
        })
        fragments.append({
            "segment": index,
            "rr_sha256": sha256_file(rr_path),
            "lev_sha256": sha256_file(lev_path),
            "block_count": len(blocks),
            "rows_per_block": sorted({len(block["rows"]) for block in blocks}),
            "qk_modes": sorted(str(mode) for mode in qk_modes),
            "sample_block_a": len(blocks[0]["rows"][0]) if blocks else 0,
        })
    overlaps = []
    for left_index in range(SEGMENTS - 1):
        left = block_maps[left_index]
        right = block_maps[left_index + 1]
        shared = sorted(set(left) & set(right))
        max_rel = 0.0
        worst = None
        for key in shared:
            for local in range(STRIDE):
                a = float(left[key]["rows"][STRIDE + local][1])
                b = float(right[key]["rows"][local][1])
                denom = max(abs(a), abs(b))
                rel = 0.0 if denom == 0.0 else abs(a - b) / denom
                if rel > max_rel:
                    max_rel = rel
                    worst = {
                        "lower_index": key[0],
                        "upper_index": key[1],
                        "energy_eV": MASTER[(left_index + 1) * STRIDE + local],
                        "left_cross_section": a,
                        "right_cross_section": b,
                    }
        overlaps.append({
            "segments": [left_index, left_index + 1],
            "shared_block_count": len(shared),
            "overlap_point_count": STRIDE,
            "max_relative_difference": max_rel,
            "worst_case": worst,
        })
    keys = sorted(set().union(*block_maps))
    merged: dict[tuple[int, int], list[float]] = {}
    for key in keys:
        values = []
        for master_index in range(MASTER_COUNT):
            segment = 0 if master_index < 32 else (1 if master_index < 48 else 2)
            local = master_index - segment * STRIDE
            values.append(float(block_maps[segment][key]["rows"][local][1]))
        merged[key] = values
    blocks = [
        {
            "lower_index": lower,
            "upper_index": upper,
            "threshold_eV": 0.0,
            "rows": [
                [MASTER[i], merged[(lower, upper)][i], merged[(lower, upper)][i], 1.0]
                for i in range(MASTER_COUNT)
            ],
        }
        for lower, upper in keys
    ]
    rates = rr_maxwellian_rates(blocks, list(TE_GRID))
    rates_by_key = {
        (item["lower_index"], item["upper_index"]): item for item in rates
    }
    quality = {
        "block_count": len(rates),
        "integration_quality_passed_count": sum(
            bool(item["quality"]["integration_quality_passed"]) for item in rates
        ),
        "status_counts": _count_statuses(rates),
        "max_quadrature_relative_difference": max(
            float(diag["quadrature_relative_difference"])
            for item in rates for diag in item["quality"]["temperatures"]
        ),
        "max_tail_fraction_bound": max(
            float(diag["tail_fraction_bound"])
            for item in rates for diag in item["quality"]["temperatures"]
        ),
        "max_low_tail_fraction_bound": max(
            float(diag["low_tail_fraction_bound"])
            for item in rates for diag in item["quality"]["temperatures"]
        ),
    }
    return {
        "root": root.as_posix(),
        "fragments": fragments,
        "overlaps": overlaps,
        "overlap_gate_passed": all(row["max_relative_difference"] <= 1.0e-6 for row in overlaps),
        "quality": quality,
        "rates_by_key": {
            f"{lower},{upper}": {
                "lower_index": lower,
                "upper_index": upper,
                "rates_m3_s": item["rate_coefficients_m3_s"],
                "quality": item["quality"],
            }
            for (lower, upper), item in rates_by_key.items()
        },
    }


def _count_statuses(rates: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in rates:
        status = str(item["quality"]["status"])
        counts[status] = counts.get(status, 0) + 1
    return counts


def compare_rates(
    reference: dict[str, Any], other: dict[str, Any],
) -> dict[str, Any]:
    reference_keys = set(reference["rates_by_key"])
    other_keys = set(other["rates_by_key"])
    missing_in_other = sorted(reference_keys - other_keys)
    extra_in_other = sorted(other_keys - reference_keys)
    max_rel = 0.0
    worst = None
    count = 0
    zero_mismatches = []
    for key in sorted(reference_keys & other_keys):
        row = reference["rates_by_key"][key]
        other_row = other["rates_by_key"][key]
        for index, (a, b) in enumerate(
            zip(row["rates_m3_s"], other_row["rates_m3_s"], strict=True)
        ):
            count += 1
            if a == 0.0 and b == 0.0:
                continue
            if a == 0.0 or b == 0.0:
                zero_mismatches.append({
                    "channel": key, "temperature_eV": TE_GRID[index],
                    "reference_m3_s": a, "other_m3_s": b,
                })
                continue
            if a > 0.0 and b > 0.0:
                rel = abs(a / b - 1.0)
                if rel > max_rel:
                    max_rel = rel
                    worst = {
                        "channel": key, "temperature_eV": TE_GRID[index],
                        "reference_m3_s": a, "other_m3_s": b,
                    }
    return {
        "compared_values": count,
        "channel_set_complete": not missing_in_other and not extra_in_other,
        "missing_channels_in_other": missing_in_other,
        "extra_channels_in_other": extra_in_other,
        "zero_value_mismatch_count": len(zero_mismatches),
        "zero_value_mismatches": zero_mismatches[:10],
        "max_relative_difference": max_rel,
        "worst_case": worst,
    }


def analyze(
    work_root: Path, out: Path, r45_root: Path, fit_root: Path | None,
) -> dict[str, Any]:
    panels = {}
    for label, (folder_name, internal, radial) in PANELS.items():
        panel = analyze_panel(work_root / folder_name, expected_qk_mode=1)
        panel["internal_grid_points"] = internal
        panel["radial_grid_points"] = radial
        panels[label] = panel
    reference = panels["internal64"]
    comparisons = {
        label: compare_rates(reference, panel)
        for label, panel in panels.items() if label != "internal64"
    }
    required_comparisons = ("internal48", "radial1800_internal64")
    converged = bool(
        reference["overlap_gate_passed"]
        and reference["quality"]["integration_quality_passed_count"]
        == reference["quality"]["block_count"]
        and all(
            comparisons[label]["channel_set_complete"]
            and comparisons[label]["zero_value_mismatch_count"] == 0
            for label in required_comparisons
        )
        and comparisons["internal48"]["max_relative_difference"] <= 0.01
        and comparisons["radial1800_internal64"]["max_relative_difference"] <= 0.02
    )
    fit_evidence = None
    if fit_root is not None and fit_root.is_dir():
        fit_rows = {}
        for name in FIT_PANELS:
            folder = fit_root / name
            if not (folder / "seg0" / "rr.rr").is_file():
                continue
            try:
                panel = analyze_panel(folder, expected_qk_mode=2, require_grid_labels=False)
                fit_rows[name] = {
                    "overlap_max_relative_differences": [
                        row["max_relative_difference"] for row in panel["overlaps"]
                    ],
                    "overlap_gate_passed": panel["overlap_gate_passed"],
                    "note": (
                        "QK_FIT writes internal-grid strengths under user-grid labels when "
                        "n_usr < n_egrid; fixed-internal qk=fit windows are inconsistent."
                    ),
                }
            except ValueError as exc:
                fit_rows[name] = {"status": "inconsistent_or_unparsed", "reason": str(exc)}
        fit_evidence = {
            "root": fit_root.as_posix(),
            "qk_fit_fixed_internal_windows": fit_rows,
            "conclusion": (
                "FAC 1.1.5 QK_FIT does not independently sample the requested output grid; "
                "fixed-internal-grid convergence requires QK_INTERPOLATE."
            ),
        }
    r45_compare = None
    r45_path = r45_root / "fac-rr-64" / "capture.rr"
    if r45_path.is_file():
        blocks = parse_fac_rr_table(r45_path)
        old = {
            f"{item['lower_index']},{item['upper_index']}": {
                "lower_index": item["lower_index"],
                "upper_index": item["upper_index"],
                "rates_m3_s": item["rate_coefficients_m3_s"],
            }
            for item in rr_maxwellian_rates(blocks, list(TE_GRID))
        }
        r45_compare = {
            "path": r45_path.as_posix(),
            "sha256": sha256_file(r45_path),
            "qk_mode": sorted({str(block.get("qk_mode")) for block in blocks}),
            "rate_comparison": compare_rates(reference, {"rates_by_key": old}),
            "note": (
                "R4.5 used a single SetPEGrid table under QK_FIT; the difference quantifies "
                "the prior output/internal grid coupling."
            ),
        }
    mapped = identify(work_root / "int64" / "seg0" / "rr.lev")
    max_mapping = {name: item["index"] for name, item in mapped.items()}
    channel_names = {}
    for key, (parent, target) in TARGET_PAIRS.items():
        key_string = f"{key[0]},{key[1]}"
        row = reference["rates_by_key"].get(key_string)
        channel_names[key_string] = {
            "from": parent,
            "to": target,
            "present": row is not None,
            "rates_m3_s": None if row is None else row["rates_m3_s"],
            "integration_quality_passed": (
                None if row is None else row["quality"]["integration_quality_passed"]
            ),
        }
    result = {
        "schema_version": "r4.7-fac-rr-convergence/1",
        "scope": (
            "FAC 1.1.5 fixed radial/internal-grid RR convergence audit with "
            "QK_INTERPOLATE overlapping output windows; research only."
        ),
        "research_only": True,
        "production_admission": False,
        "master_grid": {"points": MASTER_COUNT, "min_eV": MASTER[0], "max_eV": MASTER[-1]},
        "temperatures_eV": list(TE_GRID),
        "panels": {label: _strip_rates(panel) for label, panel in panels.items()},
        "comparisons_vs_internal64": comparisons,
        "grid_converged_research_rates": converged,
        "convergence_criteria": {
            "overlap_max_relative_difference_max": 1.0e-6,
            "internal48_vs_internal64_max_relative_difference_max": 0.01,
            "radial1800_vs_internal64_max_relative_difference_max": 0.02,
            "integration_quality_all_blocks_required": True,
            "complete_channel_set_required": True,
            "zero_vs_nonzero_mismatch_allowed": False,
        },
        "qk_fit_limitation_evidence": fit_evidence,
        "r45_single_grid64_comparison": r45_compare,
        "identity_map_in_int64_structure": max_mapping,
        "candidate_replaceable_channels": channel_names,
        "reference_rates_by_key": reference["rates_by_key"],
        "r47_fac_input_script_sha256": sha256_file(
            Path(__file__).with_name("fac_inputs") / "r47_rr_fixed_internal.py"
        ),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    return result


def _strip_rates(panel: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in panel.items() if key != "rates_by_key"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", type=Path, default=Path("outputs/r4-7/fac-rr-interp"))
    parser.add_argument("--fit-root", type=Path, default=Path("outputs/r4-7/fac-rr-fixed"))
    parser.add_argument("--r45-root", type=Path, default=Path("outputs/r4-5"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-7/fac-rr-convergence.json"))
    parser.add_argument("--run-fac", action="store_true")
    args = parser.parse_args()
    if args.run_fac:
        run_windows(Path(__file__).resolve().parents[1], args.work_root.parent)
    result = analyze(args.work_root, args.out, args.r45_root, args.fit_root)
    print(json.dumps({
        "grid_converged": result["grid_converged_research_rates"],
        "overlap": result["panels"]["internal64"]["overlap_gate_passed"],
        "quality": result["panels"]["internal64"]["quality"],
        "int48_vs_int64": result["comparisons_vs_internal64"]["internal48"][
            "max_relative_difference"
        ],
        "radial_vs_int64": result["comparisons_vs_internal64"][
            "radial1800_internal64"
        ]["max_relative_difference"],
    }, indent=2))


if __name__ == "__main__":
    main()
