"""Run a return-fraction comparison against the matching saved baseline."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import read_json
from workflows.build_m2_excited_return import SAVED, Case, run
from workflows.build_m2_te2p5_holdout import checked_parent

COMPARISON_FIELDS = (
    "radius_m",
    "length_m",
    "reference_ion_density_m3",
    "total_nuclei_density_m3",
    "radial_ratio",
    "radial_speed_m_s",
    "axial_ratio",
    "axial_speed_m_s",
)


def validate_baseline(case: Case, baseline: dict) -> None:
    missing = [name for name in COMPARISON_FIELDS if name not in baseline]
    if missing:
        raise ValueError(f"baseline is missing comparison fields: {missing}")
    different = [name for name in COMPARISON_FIELDS if getattr(case, name) != baseline[name]]
    if different:
        raise ValueError(f"baseline conditions differ: {different}; use a matching baseline")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    case = Case.model_validate(read_json(args.config))
    checked_parent(SAVED, "manifest.json")
    validate_baseline(case, read_json(SAVED / "request.json"))
    run(args.config, args.output)


if __name__ == "__main__":
    main()
