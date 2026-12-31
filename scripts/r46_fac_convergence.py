"""Run segmented FAC RR grids and audit Maxwellian/quality convergence evidence.

WP2 evidence only: all FAC rates remain theoretical research comparisons and are
not admitted to a model. The runner distinguishes an absent block (uncomputed)
from a printed all-zero cross section and rejects negative/malformed tables.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_rr_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.r45_fac_capture_control import (
    CAPTURE_TARGETS,
    GRID,
    PARENTS,
    identify,
)

MASTER_COUNT = 96
SEGMENT_COUNT = 3
WINDOW = 48
STRIDE = 24
TEMPS = list(GRID)
EXPECTED_PAIRS = [
    (parent, target) for target in CAPTURE_TARGETS for parent in PARENTS
]


def master_grid() -> list[float]:
    lo, hi = math.log(1e-5), math.log(150.0)
    return [math.exp(lo + (hi - lo) * i / (MASTER_COUNT - 1)) for i in range(MASTER_COUNT)]


def segment_slice(index: int) -> tuple[int, int]:
    start = index * STRIDE
    return start, start + WINDOW


def validate_segment_energy_grid(
    blocks: list[dict[str, Any]], expected: list[float],
) -> None:
    """Reject FAC RR blocks whose printed energy grid differs from the segment plan.

    FAC prints energies with about six significant digits, so comparison uses a
    1e-4 relative tolerance; this still rejects a wrong slice or point count.
    """
    if not blocks:
        raise ValueError("segmented FAC output has no RR blocks")
    if not expected or any(
        (not math.isfinite(value)) or value <= 0.0 for value in expected
    ) or any(b <= a for a, b in zip(expected, expected[1:], strict=False)):
        raise ValueError("expected segment energy grid must be finite, positive and increasing")
    for block in blocks:
        rows = block.get("rows") or []
        energy = [float(row[0]) for row in rows]
        if len(energy) != len(expected) or any(
            abs(a - b) > max(1e-12, 1.0e-4 * abs(b))
            for a, b in zip(energy, expected, strict=True)
        ):
            raise ValueError(
                f"segmented FAC energy grid mismatch for block "
                f"{block.get('lower_index')}<-{block.get('upper_index')}"
            )


def run_segment(index: int, work_root: Path, repo_root: Path) -> dict[str, Any]:
    folder = work_root / f"seg{index}"
    folder.mkdir(parents=True, exist_ok=True)
    log_path = folder / "fac.log"
    if (folder / f"seg{index}.rr").is_file() and log_path.is_file() and (
        "R46_SEG_OK" in log_path.read_text(encoding="utf-8", errors="replace")
    ):
        return {"segment": index, "status": "reused", "work_dir": str(folder)}
    script = repo_root / "scripts" / "fac_inputs" / "r46_segmented_rr.py"
    wsl_dir = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(folder.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    wsl_script = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(script.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    command = (
        f"cd '{wsl_dir}' && PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"$HOME/akd-fac/env/bin/python '{wsl_script}' --segment {index}"
    )
    started = time.perf_counter()
    proc = subprocess.run(
        ["wsl", "-e", "bash", "-lc", command],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=900, check=False,
    )
    elapsed = round(time.perf_counter() - started, 2)
    log_path.write_text(
        f"exit_code={proc.returncode}\n---stdout---\n{proc.stdout}\n---stderr---\n{proc.stderr}\n",
        encoding="utf-8",
    )
    ok = proc.returncode == 0 and f"R46_SEG_OK {index}" in (proc.stdout or "")
    if not ok:
        return {
            "segment": index, "status": "failed", "returncode": proc.returncode,
            "elapsed_s": elapsed, "stderr_tail": (proc.stderr or "")[-800:],
            "work_dir": str(folder),
        }
    return {"segment": index, "status": "completed", "elapsed_s": elapsed, "work_dir": str(folder)}


def classify_block(block: dict[str, Any] | None) -> str:
    if block is None:
        return "uncomputed_no_FAC_block"
    rows = block.get("rows") or []
    if not rows:
        return "uncomputed_empty_block"
    sigma = [float(row[1]) for row in rows]
    if any(value < 0.0 for value in sigma):
        return "rejected_negative_cross_section"
    if all(value == 0.0 for value in sigma):
        return "computed_zero_printed"
    return "computed_positive"


def quality_summary(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    results = rr_maxwellian_rates(blocks, TEMPS)
    status_counts: dict[str, int] = {}
    for item in results:
        status = item["quality"]["status"]
        status_counts[status] = status_counts.get(status, 0) + 1
    max_quad = 0.0
    max_tail = 0.0
    for item in results:
        for diag in item["quality"]["temperatures"]:
            max_quad = max(max_quad, float(diag["quadrature_relative_difference"]))
            max_tail = max(max_tail, float(diag["tail_fraction_bound"]))
    return {
        "block_count": len(blocks),
        "integration_quality_passed_count": sum(
            bool(item["quality"]["integration_quality_passed"]) for item in results
        ),
        "status_counts": status_counts,
        "max_quadrature_relative_difference": max_quad,
        "max_tail_fraction_bound": max_tail,
        "temperatures_eV": TEMPS,
        "quadrature_relative_tolerance": results[0]["quality"]["quadrature_relative_tolerance"]
        if results else None,
        "tail_fraction_tolerance": results[0]["quality"]["tail_fraction_tolerance"]
        if results else None,
    }


def analyze(work_root: Path, r45_root: Path) -> dict[str, Any]:
    master = master_grid()
    segment_runs = []
    segment_blocks: list[dict[tuple[int, int], dict[str, Any]]] = []
    segment_maps: list[dict[str, dict[str, Any]]] = []
    segment_files: list[dict[str, str]] = []
    for index in range(SEGMENT_COUNT):
        folder = work_root / f"seg{index}"
        rr_path = folder / f"seg{index}.rr"
        lev_path = folder / f"seg{index}.lev"
        segment_runs.append({"segment": index, "work_dir": folder.as_posix()})
        if not rr_path.is_file() or not lev_path.is_file():
            segment_runs[-1]["status"] = "missing_outputs"
            segment_blocks.append({})
            segment_maps.append({})
            continue
        blocks = parse_fac_rr_table(rr_path)
        segment_blocks.append({(b["lower_index"], b["upper_index"]): b for b in blocks})
        mapped = identify(lev_path)
        segment_maps.append(mapped)
        segment_runs[-1].update({
            "status": "parsed",
            "block_count": len(blocks),
            "file_sha256": {"rr": sha256_file(rr_path), "lev": sha256_file(lev_path)},
        })
        segment_files.append({
            "rr_sha256": sha256_file(rr_path), "lev_sha256": sha256_file(lev_path),
        })
    if len(segment_blocks) != SEGMENT_COUNT or any(not item for item in segment_maps):
        raise RuntimeError("segmented FAC outputs incomplete; inspect segment logs")
    expected_grids = {}
    for index in range(SEGMENT_COUNT):
        start, _stop = segment_slice(index)
        expected_grids[index] = master[start:start + WINDOW]
    target_maps = segment_maps[0]
    for name, mapped in target_maps.items():
        for other in segment_maps[1:]:
            if mapped != other[name]:
                raise ValueError(f"FAC level identity differs across segments for {name}")
    channel_keys = [
        (f"{parent}->{target}", (target_maps[target]["index"], target_maps[parent]["index"]))
        for target in CAPTURE_TARGETS for parent in PARENTS
    ]
    for index in range(SEGMENT_COUNT):
        validate_segment_energy_grid(
            list(segment_blocks[index].values()), expected_grids[index],
        )
        segment_runs[index]["energy_grid_matches_expected"] = True
    overlap_rows = []
    for index in range(SEGMENT_COUNT - 1):
        left = segment_blocks[index]
        right = segment_blocks[index + 1]
        shared_keys = sorted(set(left) & set(right))
        overlap_indices = list(range((index + 1) * STRIDE, index * STRIDE + WINDOW))
        max_rel = 0.0
        max_key_list = []
        for key in shared_keys:
            lrows = left[key]["rows"]
            rrows = right[key]["rows"]
            diffs = []
            for master_i in overlap_indices:
                li = master_i - index * STRIDE
                ri = master_i - (index + 1) * STRIDE
                a, b = float(lrows[li][1]), float(rrows[ri][1])
                denom = max(abs(a), abs(b))
                diff = 0.0 if denom == 0 else abs(a - b) / denom
                diffs.append(diff)
                max_rel = max(max_rel, diff)
            max_key_list.append({
                "lower_index": key[0], "upper_index": key[1],
                "max_relative_difference": max(diffs),
            })
        max_key_list.sort(key=lambda row: -row["max_relative_difference"])
        overlap_rows.append({
            "segments": [index, index + 1],
            "overlap_master_indices": overlap_indices,
            "overlap_point_count": len(overlap_indices),
            "shared_block_count": len(shared_keys),
            "max_relative_difference": max_rel,
            "top_block_differences": max_key_list[:5],
            "within_1e_12": max_rel <= 1e-12,
        })
    merged_rows: dict[str, Any] = {}
    for name, key in channel_keys:
        per_segment_presence = [classify_block(seg.get(key)) for seg in segment_blocks]
        selected_blocks = [seg[key] for seg in segment_blocks if key in seg]
        if not selected_blocks:
            merged_rows[name] = {
                "segment_presence": per_segment_presence,
                "status": "uncomputed_no_FAC_block",
                "rates_m3_s": None,
            }
            continue
        reference = selected_blocks[0]
        sigma_master: list[float] = []
        for master_i in range(MASTER_COUNT):
            chosen = None
            for index in range(SEGMENT_COUNT):
                start, stop = segment_slice(index)
                if start <= master_i < stop and key in segment_blocks[index]:
                    chosen = float(segment_blocks[index][key]["rows"][master_i - start][1])
                    break
            if chosen is None:
                raise ValueError(f"merge coverage gap for {name} at master index {master_i}")
            sigma_master.append(chosen)
        merged_block = {
            "lower_index": key[0],
            "upper_index": key[1],
            "threshold_eV": float(reference["threshold_eV"]),
            "rows": [
                [master[i], sigma_master[i], sigma_master[i], 1.0]
                for i in range(MASTER_COUNT)
            ],
        }
        try:
            rate_result = rr_maxwellian_rates([merged_block], TEMPS)[0]
            merged_rows[name] = {
                "segment_presence": per_segment_presence,
                "status": rate_result["quality"]["status"],
                "threshold_eV": float(reference["threshold_eV"]),
                "rates_m3_s": rate_result["rate_coefficients_m3_s"],
                "quality": rate_result["quality"],
                "merged_grid_points": MASTER_COUNT,
            }
        except ValueError as exc:
            merged_rows[name] = {
                "segment_presence": per_segment_presence,
                "status": "rejected_quality",
                "threshold_eV": float(reference["threshold_eV"]),
                "rates_m3_s": None,
                "reason": str(exc),
            }
    # Compare with the existing R4.5 32/64 single-grid tables.
    baseline: dict[str, Any] = {}
    r45_dirs = {"grid32": r45_root / "fac-rr-32", "grid64": r45_root / "fac-rr-64"}
    for label, folder in r45_dirs.items():
        rr_path = folder / "capture.rr"
        if not rr_path.is_file():
            continue
        blocks = parse_fac_rr_table(rr_path)
        keyed = {(b["lower_index"], b["upper_index"]): b for b in blocks}
        baseline[label] = {
            "quality": quality_summary(blocks),
            "channel_status": {
                name: classify_block(keyed.get(key)) for name, key in channel_keys
            },
        }
        rates = {
            (item["lower_index"], item["upper_index"]): item
            for item in rr_maxwellian_rates(blocks, TEMPS)
        }
        for name, key in channel_keys:
            if key not in rates:
                continue
            baseline[label].setdefault("rates", {})[name] = rates[key]["rate_coefficients_m3_s"]
    comparisons = {}
    if "grid64" in baseline:
        for name, _key in channel_keys:
            merged = merged_rows[name]
            if merged["rates_m3_s"] is None or name not in baseline["grid64"].get("rates", {}):
                continue
            base_rates = baseline["grid64"]["rates"][name]
            changes = [
                abs(a / b - 1.0) for a, b in zip(merged["rates_m3_s"], base_rates, strict=True)
                if b != 0
            ]
            comparisons[name] = {
                "max_relative_change_segmented96_vs_single64": max(changes) if changes else None,
                "relative_changes_by_temperature": changes,
                "baseline_table": "r4-5/fac-rr-64",
            }
    return {
        "schema_version": "r4.6-fac-convergence/1",
        "scope": "FAC 1.1.5 segmented RR quality and Maxwellian integration audited only; "
        "no rate is admitted to the frozen model.",
        "master_grid": {"points": MASTER_COUNT, "min_eV": master[0], "max_eV": master[-1]},
        "segments": segment_runs,
        "segment_file_sha256": segment_files,
        "overlap_checks": overlap_rows,
        "overlap_gate_passed": all(row["within_1e_12"] for row in overlap_rows),
        "merged_channels": merged_rows,
        "r45_single_grid_quality": baseline,
        "segmented_vs_single64": comparisons,
        "status_taxonomy": {
            "uncomputed_no_FAC_block": (
                "FAC output contains no block for this endpoint pair; not a zero rate"
            ),
            "uncomputed_empty_block": "block exists but has no printed rows; not a zero rate",
            "computed_zero_printed": "block printed all-zero cross sections on this grid",
            "computed_positive": "block contains positive cross sections",
            "rejected_negative_cross_section": (
                "block contains negative cross sections and is rejected"
            ),
            "rejected_quality": "grid or quadrature/tail quality gate rejected the block",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-root", type=Path, default=Path("outputs/r4-6/fac-rr-segmented"))
    parser.add_argument("--r45-root", type=Path, default=Path("outputs/r4-5"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-6/fac-convergence.json"))
    parser.add_argument("--no-run", action="store_true")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    run_rows = []
    if not args.no_run:
        for index in range(SEGMENT_COUNT):
            row = run_segment(index, args.work_root, repo_root)
            run_rows.append(row)
            print(f"segment {index}: {row['status']}", flush=True)
            if row["status"] == "failed":
                raise SystemExit(f"FAC segment {index} failed; see {row['work_dir']}/fac.log")
    result = analyze(args.work_root, args.r45_root)
    result["segment_runs"] = run_rows
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
