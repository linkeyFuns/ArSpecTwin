# ruff: noqa: E501
"""Verify real-asset Python vs CLI vs FastAPI parity for R4.2 features."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

os.environ.setdefault("ARSPECTWIN_CR_ASSET_ROOT", str(Path("outputs/r4-1-restored").resolve()))
for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_v] = "1"

from arspectwin.simulate.cr_research import (  # noqa: E402
    CRForwardOptions,
    CROpticalDiagnosticOptions,
    CRResearchRequest,
    run_cr_research_spectrum,
)
from backend.main import app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--optical-diagnostics", action="store_true")
    args = parser.parse_args()
    asset_root = Path(os.environ["ARSPECTWIN_CR_ASSET_ROOT"]).resolve()
    req = CRResearchRequest(
        model_id="crv13_mcelroy45_explicit_560",
        mode="fixed_ne",
        te_eV=1.35,
        ne_m3=1e17,
        gas_temperature_K=600.0,
        pressure_Pa=10.0,
        pressure_eos="heavy_ideal_gas",
        min_nm=750.0,
        max_nm=752.0,
        instrument_fwhm_nm=0.01,
        forward=CRForwardOptions(
            policy="physical_voigt_v1",
            observe=True,
            include_natural=True,
            include_van_der_waals=True,
            include_stark=False,
        ),
        temperature_policy="continuous_upsilon_logte_v1",
        optical_diagnostics=(CROpticalDiagnosticOptions(continuum=True, signed_line_depth=True)
                             if args.optical_diagnostics else None),
    )
    py_res = run_cr_research_spectrum(req, asset_root=asset_root)

    with tempfile.TemporaryDirectory() as tmp:
        req_file = Path(tmp) / "req.json"
        out_file = Path(tmp) / "cli.json"
        req_file.write_text(req.model_dump_json(), encoding="utf-8")
        subprocess.run(
            [
                sys.executable, "-m", "arspectwin.cli", "cr-research",
                "--request-file", str(req_file),
                "--asset-root", str(asset_root),
                "--out", str(out_file),
            ],
            check=True, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        cli_data = json.loads(out_file.read_text(encoding="utf-8"))

    client = TestClient(app)
    resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json=req.model_dump(mode="json"))
    assert resp.status_code == 200, resp.text
    api_data = resp.json()

    computed = py_res.model_dump(mode="json")
    assert {key: value for key, value in computed.items() if key != "timings_s"} == {
        key: value for key, value in cli_data.items() if key != "timings_s"
    } == {key: value for key, value in api_data.items() if key != "timings_s"}
    assert py_res.forward is not None
    assert py_res.forward.source_identity == cli_data["forward"]["source_identity"] == api_data["forward"]["source_identity"]
    assert py_res.forward.emissivity_W_m3_sr_nm == cli_data["forward"]["emissivity_W_m3_sr_nm"] == api_data["forward"]["emissivity_W_m3_sr_nm"]
    assert py_res.state_conversion == cli_data["state_conversion"] == api_data["state_conversion"]
    assert py_res.applicability_status == "CONTINUOUS_TE_RESEARCH_CANDIDATE_OFFGRID"
    if args.out is not None:
        args.out.write_text(py_res.model_dump_json(), encoding="utf-8")
    print(
        f"PARITY_OK condition={py_res.condition_identity[:12]} "
        f"source={py_res.forward.source_identity[:12]} "
        f"points={len(py_res.theory_wavelength_nm)}"
    )


if __name__ == "__main__":
    main()
