"""Map omitted stepwise excitation channels to lines sharing their upper level."""

import csv
import json
from pathlib import Path

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent

RATES = Path("reports/m2_temperature_rates_20261022_v0.1.0")
BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")
OUT = Path("reports/m2_stepwise_gap_lines_20261119_v0.1.0")


def map_gaps(coverage, snapshot):
    levels = {level.level_id: level for level in snapshot.levels}
    rows = []
    for gap in coverage:
        if gap["family"] != "stepwise" or gap["status"] == "included":
            continue
        lower, upper = gap["lower_level_id"], gap["upper_level_id"]
        if lower not in levels or upper not in levels:
            raise ValueError("coverage level is missing from atomic snapshot")
        lines = [t for t in snapshot.transitions if t.upper_level_id == upper]
        for transition in lines:
            if transition.wavelength_medium.value != "air":
                raise ValueError("line wavelength is not in air")
            rows.append(
                dict(
                    status=gap["status"],
                    missing_process_id=gap["process_id"],
                    excitation_lower_id=lower,
                    excitation_lower_name=levels[lower].display_name,
                    upper_id=upper,
                    upper_name=levels[upper].display_name,
                    line_id=transition.transition_id,
                    air_wavelength_nm=transition.wavelength_nm,
                )
            )
    return rows


def main():
    bindings = []
    for root, name in ((RATES, "temperature-rates.manifest.json"), (BASE, "te2p5.manifest.json")):
        _, sources = checked_parent(root, name)
        bindings.extend(sources)
    spec = read_json(BASE / "request.snapshot.json")
    atomic_path = Path(spec["atomic_path"])
    bindings = merge_sources([*bindings, pin(atomic_path), pin(Path(__file__))])
    snapshot = load_atomic_snapshot(atomic_path).snapshot
    with (RATES / "coverage.csv").open(encoding="utf-8", newline="") as f:
        coverage = list(csv.DictReader(f))
    missing = [r for r in coverage if r["family"] == "stepwise" and r["status"] != "included"]
    rows = map_gaps(coverage, snapshot)
    if len(missing) != 6 or not rows:
        raise ValueError("unexpected frozen coverage; examine source before mapping")
    parallel_check(bindings)
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / "gap_line_map.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=bindings,
                output=pin(OUT / "gap_line_map.csv"),
                omitted_channels=len(missing),
                line_channel_pairs=len(rows),
                rate_averages=0,
                population_solves=0,
                spectrum_forwards=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("omitted channels", len(missing), "line-channel pairs", len(rows))
    for gap in missing:
        wavelengths = [
            r["air_wavelength_nm"]
            for r in rows
            if r["excitation_lower_id"] == gap["lower_level_id"]
            and r["upper_id"] == gap["upper_level_id"]
        ]
        print(gap["status"], gap["lower_level_id"], gap["upper_level_id"], wavelengths)


if __name__ == "__main__":
    main()
