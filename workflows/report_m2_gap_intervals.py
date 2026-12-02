"""Describe omitted near-threshold intervals without assigning cross sections."""

import csv
import json
from pathlib import Path

from scipy.special import gammainc

from arspectwin.atomic import load_atomic_snapshot, parse_lxcat_cross_sections
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent

RATES = Path("reports/m2_temperature_rates_20261022_v0.1.0")
BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")
OUT = Path("reports/m2_gap_intervals_20261119_v0.1.0")
RAW = [Path(f"data/raw/lxcat_ngfsrdw_ar_1s{i}_20261022.txt") for i in (2, 3, 4, 5)]


def interval_probability(threshold, first, temperature):
    if not 0 <= threshold < first or temperature <= 0:
        raise ValueError("invalid interval or temperature")
    return float(gammainc(1.5, first / temperature) - gammainc(1.5, threshold / temperature))


def main():
    sources = []
    for root, name in ((RATES, "temperature-rates.manifest.json"), (BASE, "te2p5.manifest.json")):
        _, bindings = checked_parent(root, name)
        sources.extend(bindings)
    for path in RAW:
        expected = pin(path)
        if not any(
            row["path"] == expected["path"] and row["sha256"] == expected["sha256"]
            for row in sources
        ):
            raise ValueError("raw table not bound by frozen source")
    spec = read_json(BASE / "request.snapshot.json")
    atomic_path = Path(spec["atomic_path"])
    snapshot = load_atomic_snapshot(atomic_path).snapshot
    levels = {x.level_id: x for x in snapshot.levels}
    processes = {}
    for path in RAW:
        for process in parse_lxcat_cross_sections(path.read_text(encoding="utf-8")).processes:
            if process.process_id in processes:
                raise ValueError("duplicate process ID")
            processes[process.process_id] = process
    with (RATES / "coverage.csv").open(encoding="utf-8", newline="") as f:
        coverage = [
            r for r in csv.DictReader(f) if r["family"] == "stepwise" and r["status"] != "included"
        ]
    rows = []
    for gap in coverage:
        local_gap = (
            levels[gap["upper_level_id"]].energy_eV - levels[gap["lower_level_id"]].energy_eV
        )
        row = dict(
            lower_id=gap["lower_level_id"],
            upper_id=gap["upper_level_id"],
            status=gap["status"],
            process_id=gap["process_id"],
            local_gap_eV=local_gap,
            source_threshold_eV=None,
            first_sample_eV=None,
            last_sample_eV=None,
            missing_interval_eV=None,
            maxwell_energy_probability_te2p5=None,
        )
        if gap["status"] == "missing_threshold_interval":
            process = processes[gap["process_id"]]
            start, first = float(process.threshold_eV), float(process.energy_eV[0])
            row.update(
                source_threshold_eV=start,
                first_sample_eV=first,
                last_sample_eV=float(process.energy_eV[-1]),
                missing_interval_eV=first - start,
                maxwell_energy_probability_te2p5=interval_probability(start, first, 2.5),
            )
        elif gap["status"] != "absent_from_export":
            raise ValueError("unsupported coverage status")
        rows.append(row)
    if len(rows) != 6:
        raise ValueError("unexpected frozen coverage")
    sources = merge_sources([*sources, pin(atomic_path), pin(Path(__file__))])
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / "intervals.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=sources,
                output=pin(OUT / "intervals.csv"),
                count=len(rows),
                rate_averages=0,
                population_solves=0,
                spectrum_forwards=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for row in rows:
        print(
            row["status"],
            row["source_threshold_eV"],
            row["first_sample_eV"],
            row["maxwell_energy_probability_te2p5"],
        )


if __name__ == "__main__":
    main()
