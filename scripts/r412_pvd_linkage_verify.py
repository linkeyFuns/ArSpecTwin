"""Cross-project read-only linkage verification between PVDPlasmaTwin 0.1.0 and ArSpecTwin.

Invokes ``D:\\Dev\\Projects\\PVDPlasmaTwin\\.venv\\Scripts\\python.exe`` in a clean
subprocess (zero modification and zero Python import coupling to PVDPlasmaTwin) to
generate real global-model PlasmaState 0.1.0 and arspec_cr_request 0.1.0 files, then
executes ArSpecTwin's pure-file bridge.
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from arspectwin.simulate.cr_research import load_cr_research_model
from arspectwin.simulate.pvd_bridge import (
    PVDBridgeConfig,
    parse_pvd_source_file,
    run_pvd_bridge,
)

PVD_PYTHON = Path(r"D:\Dev\Projects\PVDPlasmaTwin\.venv\Scripts\python.exe")
PVD_ROOT = Path(r"D:\Dev\Projects\PVDPlasmaTwin")
MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
OUT_ROOT = Path("outputs/r4-12/pvd-bridge")

_PVD_GEN_CODE = r"""
import math, sys
from pathlib import Path
import numpy as np
from pvdplasmatwin.data.rates import load_bundled_synthetic_dataset
from pvdplasmatwin.discharge.global_ar import ArGlobalModel, ArGlobalParameters
from pvdplasmatwin.discharge.solver import solve_steady
from pvdplasmatwin.interop import build_arspec_cr_request, write_arspec_cr_request
from pvdplasmatwin.state.io import save_plasma_state
from pvdplasmatwin.state.plasma_state import PlasmaState, Zone

out_dir = Path(sys.argv[1])
rates = load_bundled_synthetic_dataset()
vol = math.pi * 0.05**2 * 0.05
area = 2.0 * math.pi * 0.05**2 + 2.0 * math.pi * 0.05 * 0.05
params = ArGlobalParameters(
    volume_m3=vol,
    effective_wall_loss_area_m2=area,
    absorbed_power_W=20.0,
    gas_pressure_Pa=1.0,
    gas_temperature_K=400.0,
    gas_exchange_frequency_per_s=10.0,
    edge_to_center_ratio=0.5,
    wall_kinetic_energy_factor=2.0,
    wall_sheath_energy_eV=15.0,
    include_excited_pool=True,
    star_quench_frequency_per_s=1000.0,
)
sol = solve_steady(ArGlobalModel(rates, params))
diag = sol.diagnostics
zone = Zone(
    id="bulk_zone_1",
    volume_m3=vol,
    wall_loss_area_m2=area,
    description="R4.12 read-only PVDPlasmaTwin pure-Ar DCMS linkage benchmark (1.0 Pa, 20 W)",
)
state = PlasmaState(
    state_id="r412-pvd-pure-ar-dcms-1pa-20w",
    mode="A",
    time_s=np.array([0.0]),
    zones=[zone],
    species_densities_m3={
        "Ar": np.array([[diag.ground_ar_density_m3]]),
        "Ar+": np.array([[diag.electron_density_m3]]),
        "Ar*": np.array([[diag.excited_ar_density_m3]]),
    },
    electron_density_m3=np.array([[diag.electron_density_m3]]),
    electron_temperature_eV=np.array([[diag.electron_temperature_eV]]),
    gas_pressure_Pa=np.array([[1.0]]),
    gas_temperature_K=np.array([[400.0]]),
    absorbed_power_W=np.array([[20.0]]),
    uncertainty={
        "electron_temperature_eV": np.array([[0.1]]),
        "electron_density_m3": np.array([[0.1 * diag.electron_density_m3]]),
    },
    provenance={"model": "pvdplasmatwin.discharge.global_ar", "synthetic_rates": True},
)
save_plasma_state(state, out_dir / "plasma_state.json")
req_payload = build_arspec_cr_request(state, request_id="r412-linkage-req")
write_arspec_cr_request(req_payload, out_dir / "arspec_cr_request.json")
"""


def _generate_pvd_state(out_dir: Path) -> tuple[Path, Path]:
    if not PVD_PYTHON.is_file():
        raise FileNotFoundError(f"PVDPlasmaTwin python not found: {PVD_PYTHON}")
    proc = subprocess.run(
        [str(PVD_PYTHON), "-c", _PVD_GEN_CODE, str(out_dir.resolve())],
        cwd=str(PVD_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"PVDPlasmaTwin state generation failed ({proc.returncode}): {proc.stderr}"
        )
    return out_dir / "plasma_state.json", out_dir / "arspec_cr_request.json"


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    out_dir = Path(mkdtemp(prefix="run-", dir=OUT_ROOT))
    print(f"Writing PVD linkage verification artifacts to {out_dir}", flush=True)
    ps_path, req_path = _generate_pvd_state(out_dir)

    model = load_cr_research_model(MODEL_ID, asset_root=ASSET_ROOT)
    src_req = parse_pvd_source_file(req_path)
    src_ps = parse_pvd_source_file(ps_path)

    boundary = {
        "ion_loss_mode": "cylinder_bohm_magnetized_v1",
        "chamber_radius_m": 0.05,
        "chamber_length_m": 0.05,
        "magnetic_field_T": 0.03,
        "cross_field_transport_model": "bohm_diffusion_v1",
        "metastable_wall_loss_s": 1000.0,
        "escape_factor_mode": "voigt_slab_self_consistent_v1",
        "escape_length_m": 0.025,
    }
    vol = math.pi * 0.05**2 * 0.05
    physics_power = {
        "volume_m3": vol,
        "absorbed_power_W": 20.0,
        "power_tolerance_W": 0.05,
        "reference": "R4.12 PVD linkage physics-driven energy losses",
    }

    cfg_fwd = PVDBridgeConfig.model_validate({
        "mode": "diagnostic_forward",
        "model_id": MODEL_ID,
        "boundary": boundary,
        "transport_reference": "R4.12 PVD linkage cylinder Bohm B=0.03T",
        "physics_power_template": physics_power,
        "spectrum": "uniform_slab_isolated_v1",
        "propagate_uncertainty": True,
    })
    res_fwd_req = run_pvd_bridge(src_req, cfg_fwd, loaded=model)
    res_fwd_ps = run_pvd_bridge(src_ps, cfg_fwd, loaded=model)

    cfg_sc = PVDBridgeConfig.model_validate({
        "mode": "discharge_self_consistent",
        "model_id": MODEL_ID,
        "boundary": boundary,
        "transport_reference": "R4.12 PVD linkage cylinder Bohm B=0.03T",
        "physics_power_template": physics_power,
        "joint_solve": {
            "te_bracket_eV": [2.80, 3.35],
            "density_bracket_m3": [5.0e15, 1.0e18],
            "te_scan_points": 6,
            "density_scan_points": 11,
        },
        "spectrum": "uniform_slab_isolated_v1",
    })
    res_sc = run_pvd_bridge(src_req, cfg_sc, loaded=model)

    (out_dir / "bridge_diagnostic_from_request.json").write_text(
        res_fwd_req.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "bridge_diagnostic_from_plasma_state.json").write_text(
        res_fwd_ps.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "bridge_self_consistent.json").write_text(
        res_sc.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    r_req = res_fwd_req.records[0]
    r_ps = res_fwd_ps.records[0]
    r_sc = res_sc.records[0]
    summary = {
        "output_dir": str(out_dir),
        "pvd_source_te_eV": r_req.source_te_eV,
        "pvd_source_ne_m3": r_req.source_ne_m3,
        "diagnostic_parity_req_vs_ps": {
            "charge_state_densities_match": (
                r_req.charge_state_densities_m3 == r_ps.charge_state_densities_m3
            ),
            "key_lines_match": r_req.key_line_radiances_W_m2_sr == r_ps.key_line_radiances_W_m2_sr,
        },
        "diagnostic_forward": {
            "status": r_req.status,
            "charge_state_densities_m3": r_req.charge_state_densities_m3,
            "v01_projection": (
                None if r_req.pvd_v01_projection is None else r_req.pvd_v01_projection.model_dump()
            ),
            "uncertainty_propagation": r_req.uncertainty_propagation,
            "key_lines_W_m2_sr": r_req.key_line_radiances_W_m2_sr,
        },
        "discharge_self_consistent": {
            "status": r_sc.status,
            "reason": r_sc.reason,
            "solved_te_eV": r_sc.solved_te_eV,
            "solved_ne_m3": r_sc.solved_ne_m3,
            "delta_te_eV": r_sc.delta_te_eV,
            "delta_ne_rel": r_sc.delta_ne_rel,
            "power_residual_W": r_sc.power_residual_W,
            "charge_state_densities_m3": r_sc.charge_state_densities_m3,
            "v01_projection": (
                None if r_sc.pvd_v01_projection is None else r_sc.pvd_v01_projection.model_dump()
            ),
            "key_lines_W_m2_sr": r_sc.key_line_radiances_W_m2_sr,
        },
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
