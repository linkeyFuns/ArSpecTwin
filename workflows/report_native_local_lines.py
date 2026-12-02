"""Render a local-only view and saved conditional covariance diagnostics."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_local_line_report import MANIFEST, write_local_line_report

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_directory", type=Path)
    parser.add_argument("new_report_directory", type=Path)
    args = parser.parse_args()
    out = write_local_line_report(args.source_directory, args.new_report_directory)
    receipt = json.loads((out / MANIFEST).read_text("utf-8"))
    print(
        json.dumps({k: v for k, v in receipt.items() if k != "source_bindings"}, ensure_ascii=True)
    )
