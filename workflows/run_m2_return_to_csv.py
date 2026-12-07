"""Run a self-describing wall-return case and export expected detector pixels."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import read_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_return_self_describing import BASE, PARENT, SAVED, Case, run
from workflows.export_m2_described_pixels import export
from workflows.run_m2_return_comparison import validate_baseline


def run_and_export(config: Path, result_dir: Path, csv_dir: Path) -> None:
    result = result_dir.resolve()
    csv_root = csv_dir.resolve()
    config = config.resolve()
    safe_output(result, [PARENT, BASE, SAVED, config, csv_root])
    safe_output(csv_root, [PARENT, BASE, SAVED, config, result])
    case = Case.model_validate(read_json(config))
    validate_baseline(case, read_json(SAVED / "request.json"))
    print(
        "Model scope: 34 of 40 candidate stepwise channels included; "
        "NGFSRDW near-threshold accuracy is limited. "
        "See docs/m2/m2_ngfsrdw_threshold_note_20261119.zh.md / .en.md"
    )
    run(config, result)
    try:
        export(result, csv_root)
    except Exception as error:
        raise RuntimeError(f"simulation saved at {result}; CSV export failed: {error}") from error
    print(f"Simulation: {result}\nCSV: {csv_root / 'expected_pixels.csv'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("result_dir", type=Path)
    parser.add_argument("csv_dir", type=Path)
    args = parser.parse_args()
    run_and_export(args.config, args.result_dir, args.csv_dir)
