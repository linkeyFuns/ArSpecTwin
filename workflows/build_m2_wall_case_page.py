"""Build a read-only page from selected self-describing wall-case exports."""

import argparse
import json
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.build_m2_wall_results_page import load_case
from workflows.export_m2_described_pixels import validate_metadata

TEMPLATE = Path("workflows/m2_wall_results_page.template.html")


def load_selected(root: Path):
    export_manifest = read_json(root / "manifest.json")
    source_record = export_manifest["source_manifest"]
    if source_record not in export_manifest["sources"]:
        raise ValueError("simulation manifest is not bound by export sources")
    source_manifest = Path(source_record["path"])
    if pin(source_manifest)["sha256"] != source_record["sha256"]:
        raise ValueError("source simulation manifest changed")
    result, bindings = checked_parent(source_manifest.parent, "manifest.json")
    validate_metadata(result, bindings)
    request = read_json(source_manifest.parent / "request.json")
    fraction = float(request["excited_fraction"])
    if not 0 <= fraction <= 1:
        raise ValueError("invalid saved return fraction")
    return f"{fraction * 100:g}%", load_case(root)


def build(cases: list[Path], output: Path):
    if not cases:
        raise ValueError("at least one case required")
    root = output.resolve()
    safe_output(root, [*cases, TEMPLATE])
    data = {}
    for case in cases:
        label, rows = load_selected(case)
        if label in data:
            raise ValueError(f"duplicate return-fraction label: {label}")
        data[label] = rows
    html = TEMPLATE.read_text(encoding="utf-8")
    original = "<option>3%</option><option>4%</option>"
    replacement = "".join(f"<option>{label}</option>" for label in data)
    if html.count(original) != 1 or html.count("DATA_PLACEHOLDER") != 1:
        raise ValueError("unexpected page template")
    html = html.replace(original, replacement).replace(
        "DATA_PLACEHOLDER", json.dumps(data, separators=(",", ":"), allow_nan=False)
    )
    root.mkdir(parents=True, exist_ok=False)
    (root / "index.html").write_text(html, encoding="utf-8")
    provenance = dict(
        cases=[pin(case / "manifest.json") for case in cases],
        template=pin(TEMPLATE),
        builder=pin(Path(__file__)),
        page=pin(root / "index.html"),
    )
    (root / "sources.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(f"Built {len(data)} cases: {root / 'index.html'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("cases", type=Path, nargs="+")
    args = parser.parse_args()
    build(args.cases, args.output)
