"""Read-only project inspection; outputs only into this new documentation evidence folder."""
from pathlib import Path
import ast
from collections import Counter
import csv
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from workflows.build_m2_te2p5_holdout import checked_parent


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect():
    sources = []
    for folder in ("src", "workflows", "tests", "configs", "docs", "tasks", ".github"):
        sources.extend(p for p in (ROOT / folder).rglob("*") if p.is_file()
                       and "__pycache__" not in p.parts
                       and OUT not in p.parents
                       and not p.name.startswith("project_structure_manual_20261029"))
    sources.extend(ROOT.glob("*.ps1"))
    sources.extend(ROOT / p for p in ("README.md", "pyproject.toml", ".gitignore"))
    identities = {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(sources))}
    inventory = {"date": "2026-10-29", "timezone": "Asia/Shanghai", "cwd": str(ROOT),
                 "existing_file_hashes": identities,
                 "git_head": subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT,
                                             capture_output=True, text=True).stdout.strip() or None,
                 "tracked_files": len(subprocess.run(["git", "ls-files"], cwd=ROOT,
                                      capture_output=True, text=True).stdout.splitlines()),
                 "python_version": sys.version,
                 "counts": {folder: len(list((ROOT / folder).rglob("*.py")))
                            for folder in ("src", "workflows", "tests")},
                 "launchers": sorted(p.name for p in ROOT.glob("*.ps1"))}
    inventory["module_counts"] = {p.name: len(list(p.glob("*.py")))
                                  for p in (ROOT / "src/arspectwin").iterdir() if p.is_dir() and p.name != "__pycache__"}
    inventory["largest_sources"] = sorted(
        [(p.relative_to(ROOT).as_posix(), len(p.read_text(encoding="utf-8-sig").splitlines()))
         for p in (ROOT / "src").rglob("*.py")], key=lambda x: x[1], reverse=True)[:12]
    inventory["runtime_classes"] = []
    for p in (ROOT / "src/arspectwin/platform").glob("*runtime*.py"):
        for node in ast.parse(p.read_text(encoding="utf-8-sig")).body:
            if isinstance(node, ast.ClassDef):
                inventory["runtime_classes"].append({"file":p.relative_to(ROOT).as_posix(),
                    "class": node.name, "bases": [ast.unparse(b) for b in node.bases]})
    (OUT / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    joint = "reports/m2_joint_condition_20261028_v0.1.1"
    gallery = "reports/m2_example_gallery_20261028_v0.1.0"
    admitted = {}
    for folder, name in ((joint,"joint-condition.manifest.json"),(gallery,"examples.manifest.json")):
        manifest, _ = checked_parent(ROOT / folder, name)
        admitted[folder] = {"content_sha256":manifest["content_sha256"],
                           "sources": len(manifest["source_bindings"]),
                           "outputs": len(manifest["output_hashes"])}
    child = ROOT / joint / "joint"
    with (child / "processes.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with np.load(child / "spectra.npz", allow_pickle=False) as arrays:
        ids = list(arrays["state_ids"])
        index = {s:i for i,s in enumerate(ids)}
        matrix = np.zeros((len(ids),len(ids)))
        for row in rows:
            i,j = index[row["from_state"]], index[row["to_state"]]
            rate = float(row["rate_s"])
            matrix[j,i] += rate
            matrix[i,i] -= rate
        result = {"matrix_exact_reconstruction": bool(np.array_equal(matrix, arrays["matrix_s"])),
                  "npz_shapes": {k:list(arrays[k].shape) for k in arrays.files},
                  "population_sum":float(arrays["population_fraction"].sum()),
                  "minimum_population":float(arrays["population_fraction"].min()),
                  "peak_expected_counts":float(arrays["expected_linear_counts"].max())}
    result["process_groups"] = dict(Counter(r["process_group"] for r in rows))
    result["process_types"] = dict(Counter(r["process_type"] for r in rows))
    result["request"] = read(joint + "/joint/request.snapshot.json")
    result["summary"] = read(joint + "/summary.json")
    result["diagnostics"] = read(joint + "/joint/diagnostics.json")
    history = {}
    for folder, name in (
        ("m2_joint_condition_evidence_20261028_v0.1.0", "tests.xml"),
        ("m2_example_gallery_evidence_20261028_v0.1.0", "tests.final.xml"),
        ("m2_configured_startup_evidence_20261028_v0.1.0", "tests.final.xml"),
        ("m2_temperature_rates_evidence_20261022_v0.1.0", "project-suite.xml")):
        p = ROOT / "reports" / folder / name
        tree = ET.parse(p)
        suites = [tree.getroot()] if tree.getroot().tag == "testsuite" else tree.findall("testsuite")
        history[p.relative_to(ROOT).as_posix()] = {
            "historical_only": True,
            **{key: sum(float(s.get(key,"0")) for s in suites)
               for key in ("tests","failures","errors","skipped","time")}}
    report = {"current_admission":admitted,"saved_example":result,"historical_junit":history,
              "new_cr_solves":0,"new_spectrum_forwards":0,"new_rate_averages":0}
    (OUT / "artifact_checks.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"counts":inventory["counts"],"modules":inventory["module_counts"],
                     "largest":inventory["largest_sources"],"admitted":admitted,
                     "example": {k:v for k,v in result.items() if k not in ("request", "summary")},
                     "history":history}, ensure_ascii=False,indent=2))


if __name__ == "__main__":
    inspect()
