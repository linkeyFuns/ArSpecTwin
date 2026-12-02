"""Read-only replay receipt; retain the frozen legacy exact-comparison outcome."""

import argparse
import json
from pathlib import Path

from arspectwin.learn.m1_common_ridge_replay import MANIFEST, write_replay_report

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_directory", type=Path)
    parser.add_argument("new_report_directory", type=Path)
    args = parser.parse_args()
    root = write_replay_report(args.baseline_directory, args.new_report_directory)
    receipt = json.loads((root / MANIFEST).read_text("utf-8"))
    summary = {k: v for k, v in receipt.items() if k != "source_bindings"}
    print(json.dumps(summary, ensure_ascii=True))
