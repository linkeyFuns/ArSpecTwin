"""Compute a sampled-rate reference and an explicitly conditional gap cap."""

import json
from pathlib import Path

from arspectwin.atomic import parse_lxcat_cross_sections
from arspectwin.kinetics.maxwell_interval_bound import maxwell_interval_rate_upper_bound
from arspectwin.kinetics.maxwell_sampled_interval import sampled_interval_rate
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent

SOURCE = Path("data/raw/lxcat_ngfsrdw_ar_1s2_20261022.txt")
PARENT = Path("reports/m2_temperature_rates_20261022_v0.1.0")
OUT = Path("reports/m2_sampled_gap_reference_20261119_v0.1.1")
PROCESS = "lxcat-1e1f87a35e6090c6"


def main():
    _, sources = checked_parent(PARENT, "temperature-rates.manifest.json")
    raw = pin(SOURCE)
    if not any(x["path"] == raw["path"] and x["sha256"] == raw["sha256"] for x in sources):
        raise ValueError("raw file not bound by parent")
    dataset = parse_lxcat_cross_sections(SOURCE.read_text(encoding="utf-8"))
    matches = [p for p in dataset.processes if p.process_id == PROCESS]
    if len(matches) != 1:
        raise ValueError("expected one selected process")
    process = matches[0]
    first, last, threshold = (
        float(process.energy_eV[0]),
        float(process.energy_eV[-1]),
        float(process.threshold_eV),
    )
    if not 0 <= threshold < first < last:
        raise ValueError("expected a missing near-threshold interval")
    rows = []
    for temperature in (1.0, 2.5, 5.0):
        known = sampled_interval_rate(
            process.energy_eV, process.cross_section_m2, temperature_eV=temperature
        )
        per_cap = maxwell_interval_rate_upper_bound(
            lower_eV=threshold,
            upper_eV=first,
            electron_temperature_eV=temperature,
            sigma_upper_m2=1.0,
        )
        if per_cap <= 0:
            raise ValueError("reference coefficient must be positive")
        rows.append(
            dict(
                temperature_eV=temperature,
                sampled_contribution_m3_s=known,
                gap_cap_for_equal_upper_bound_m2=known / per_cap,
            )
        )
    sources = merge_sources(
        [
            *sources,
            pin(Path(__file__)),
            pin(Path("src/arspectwin/kinetics/maxwell_sampled_interval.py")),
            pin(Path("src/arspectwin/kinetics/maxwell_interval_bound.py")),
        ]
    )
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    result = dict(
        process_id=PROCESS,
        nominal_threshold_eV=threshold,
        first_sample_eV=first,
        last_sample_eV=last,
        rows=rows,
        note=(
            "sampled contribution only; gap cap is a hypothetical equivalence, "
            "not an inferred physical cap"
        ),
    )
    (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=sources,
                output=pin(OUT / "result.json"),
                population_solves=0,
                spectrum_forwards=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
