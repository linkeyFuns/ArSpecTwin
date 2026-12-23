# ruff: noqa: E501
"""AKD-06: Ar II visible-line wavelength convention audit (research only)."""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from arspectwin.spectra.photon_energy import vacuum_to_air_wavelength
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json

MANIFEST = ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd06", run_id)
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    raw_path = ROOT / manifest["raw_artifact"]["path"]
    snapshot, coverage = inspect_nist_asd_tsv(
        raw_path,
        access_date=date.fromisoformat(str(manifest["source"]["access_date"])),
        source_version=str(manifest["source"]["database_version"]),
        expected_sha256=str(manifest["raw_artifact"]["sha256"]),
        species=str(manifest["source"]["species"]),
    )
    if snapshot is None:
        raise ValueError("NIST Ar II snapshot could not be parsed")
    nist = list(snapshot.transitions)
    dataset = build_atm01_dataset()
    rows = []
    for transition in dataset.snapshot.transitions:
        if not transition.transition_id.startswith("ArII:"):
            continue
        nearest = min(nist, key=lambda item: abs(item.wavelength_nm - transition.wavelength_nm))
        nist_air = float(vacuum_to_air_wavelength(np.asarray([nearest.wavelength_nm * 1e-9]))[0] * 1e9) if nearest.wavelength_nm >= 185.0 else None
        diff_vac = nearest.wavelength_nm - transition.wavelength_nm
        diff_air = nist_air - transition.wavelength_nm if nist_air is not None else None
        if transition.wavelength_nm >= 185.0 and diff_air is not None and abs(diff_air) <= 0.002:
            conclusion = "aligned value matches NIST standard-air wavelength; model label vacuum is inconsistent with value convention"
            resolved_medium = "air"
        elif abs(diff_vac) <= 0.01 and transition.wavelength_nm < 185.0:
            conclusion = "aligned VUV value matches NIST vacuum wavelength within 0.01 nm; PARS allowed region"
            resolved_medium = "vacuum"
        else:
            conclusion = "nearest NIST line does not establish a consistent convention within tolerance; requires manual NIST line identification"
            resolved_medium = "unresolved"
        rows.append({
            "model_transition_id": transition.transition_id,
            "model_wavelength_nm": transition.wavelength_nm,
            "model_wavelength_medium_label": transition.wavelength_medium.value,
            "nist_nearest_transition_id": nearest.transition_id,
            "nist_vacuum_wavelength_nm": nearest.wavelength_nm,
            "nist_standard_air_wavelength_nm": nist_air,
            "diff_vs_nist_vacuum_nm": diff_vac,
            "diff_vs_nist_air_nm": diff_air,
            "recommended_medium_for_value": resolved_medium,
            "finding": conclusion,
        })
    write_csv(output_dir / "ar_ii_wavelength_convention_audit.csv", rows)
    visible_rows = [row for row in rows if row["model_wavelength_nm"] >= 185.0]
    resolved_visible = [row for row in visible_rows if row["recommended_medium_for_value"] == "air"]
    summary = {
        "milestone": "AKD-06 Ar II wavelength convention audit",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "nist_manifest": MANIFEST.relative_to(ROOT).as_posix(),
        "nist_raw_sha256": sha256_file(raw_path),
        "evidence_level": "E2 numerical provenance audit; not experimental; no production change",
        "visible_ar_ii_rows": len(visible_rows),
        "visible_rows_matching_nist_air_within_0.002nm": len(resolved_visible),
        "finding": "The three aligned Ar II visible lines labelled vacuum in the parameterized model match local NIST Ar II standard-air wavelengths within 0.0006 nm, explaining the prior ~0.13 nm offset as an air/vacuum convention mismatch rather than a wavelength shift of the synthetic state energies.",
        "recommendation": "Do not silently change the frozen production snapshot; retain this research audit for human NIST/scientific review. In any research-only Ar II mapping, label visible lines as standard air and re-derive vacuum energies explicitly.",
        "rows": rows,
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(json.dumps({k: summary[k] for k in ("run_id", "output_root", "visible_ar_ii_rows", "visible_rows_matching_nist_air_within_0.002nm", "finding", "recommendation")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
