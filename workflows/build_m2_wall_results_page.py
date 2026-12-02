"""Build an offline, read-only browser for the saved 3% and 4% wall-return CSVs."""

import csv
import json
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check

CASES = {
    "3%": Path("reports/m2_described_pixels_3pct_20261119_v0.1.0"),
    "4%": Path("reports/m2_described_pixels_4pct_20261119_v0.1.0"),
}
OUT = Path("reports/m2_wall_results_page_20261119_v0.1.0")
FIELDS = (
    "pixel_index_zero_based",
    "wavelength_center_nm",
    "zero_onset_expected_linear_counts",
    "clipped_table_expected_linear_counts",
)


def load_case(root):
    manifest = read_json(root / "manifest.json")
    parallel_check(manifest["sources"])
    path = root / "expected_pixels.csv"
    if pin(path)["sha256"] != manifest["output"]["sha256"]:
        raise ValueError("CSV hash differs from export manifest")
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("unexpected pixel CSV columns")
        rows = list(reader)
    if len(rows) != manifest["pixels"] or any(int(r[FIELDS[0]]) != i for i, r in enumerate(rows)):
        raise ValueError("pixel count or index differs")
    return [[int(r[FIELDS[0]]), *[float(r[name]) for name in FIELDS[1:]]] for r in rows]


def main():
    data = {label: load_case(root) for label, root in CASES.items()}
    OUT.mkdir(parents=True, exist_ok=False)
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    html = Path("workflows/m2_wall_results_page.template.html").read_text(encoding="utf-8")
    (OUT / "index.html").write_text(html.replace("DATA_PLACEHOLDER", payload), encoding="utf-8")
    (OUT / "sources.json").write_text(
        json.dumps(
            {
                "cases": {
                    label: [pin(root / "manifest.json"), pin(root / "expected_pixels.csv")]
                    for label, root in CASES.items()
                },
                "builder": pin(Path(__file__)),
                "template": pin(Path("workflows/m2_wall_results_page.template.html")),
                "page": pin(OUT / "index.html"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Built offline page: {OUT / 'index.html'}")


if __name__ == "__main__":
    main()
