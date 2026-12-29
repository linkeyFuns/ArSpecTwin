# ruff: noqa: E501
"""Feasibility review of continuum and line self-absorption on real 560-state CR populations.

Uses existing ``spectra.continuum`` and ``spectra.self_absorption`` WITHOUT injecting them
into the default optically-thin forward pipeline.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

import numpy as np  # noqa: E402

from arspectwin.kinetics.atomic_dataset_solver import (  # noqa: E402
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.schemas import WavelengthMedium  # noqa: E402
from arspectwin.simulate.cr_broadening import compute_cr_physical_broadening  # noqa: E402
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum  # noqa: E402
from arspectwin.spectra.cr_observables import thin_line_radiances  # noqa: E402
from arspectwin.spectra.lines import line_centers_for_medium  # noqa: E402
from arspectwin.spectra.self_absorption import compute_uniform_slab_self_absorption  # noqa: E402

ASSET_ROOT = Path("outputs/r4-1-restored")
OUT_PATH = Path("reports/r4-2/continuum-self-absorption-review.json")
LOS_M = 0.05
GAS_TEMP_K = 600.0
CASES = (
    (1.0, 1e18, 1e18),
    (1.5, 1e17, 1e18),
    (1.5, 1e18, 1e19),
    (2.0, 1e18, 1e20),
)


def main() -> None:
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    m45 = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=ASSET_ROOT)
    ds = m45.dataset
    levels_by_id = {lv.level_id: lv for lv in ds.snapshot.levels}
    # Select Ar I 4s<-4p window around 700-900 nm for self-absorption check
    ar1_tr = [
        t for t in ds.snapshot.transitions
        if levels_by_id[t.upper_level_id].species == "ArI"
        and 745.0 <= float(t.wavelength_nm) <= 820.0
        and t.wavelength_medium is WavelengthMedium.VACUUM
    ]
    wl_cont = np.linspace(200e-9, 1100e-9, 901)
    wl_sa = np.linspace(745e-9, 820e-9, 6001)
    rows: list[dict[str, Any]] = []
    for te, ne, n_tot in CASES:
        solved = solve_cr_condition(ds, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=n_tot)
        require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
        pops = solved["population_m3"]
        rad = thin_line_radiances(ds, pops, line_of_sight_m=LOS_M)
        line_sum_200_1100 = sum(
            rad[t.transition_id] for t in ds.snapshot.transitions
            if 200.0 <= float(t.wavelength_nm) <= 1100.0
        )
        n_ion = n_tot * (solved["fractions"]["ArII"] + solved["fractions"]["ArIII"])
        n_ar1 = n_tot * solved["fractions"]["ArI"]
        cont = electron_ion_continuum_spectrum(
            wl_cont, wavelength_medium=WavelengthMedium.VACUUM,
            electron_density_m3=ne, ion_density_m3=n_ion,
            electron_temperature_eV=te, line_of_sight_m=LOS_M,
        )
        centers, _ = line_centers_for_medium(ar1_tr, WavelengthMedium.VACUUM)
        br = compute_cr_physical_broadening(
            ds, ar1_tr, centers,
            gas_temperature_K=GAS_TEMP_K, neutral_ar_density_m3=n_ar1,
            electron_density_m3=ne, electron_temperature_eV=te,
            include_natural=True, include_van_der_waals=True, include_stark=False,
        )
        thin_zero = np.zeros_like(wl_sa)
        sa = compute_uniform_slab_self_absorption(
            wl_sa, thin_zero, ar1_tr, levels_by_id,
            lower_level_densities_m3=pops, upper_level_densities_m3=pops,
            gaussian_sigma_m=br.sigma_m, lorentz_hwhm_m=br.gamma_m,
            line_of_sight_m=LOS_M, wavelength_medium=WavelengthMedium.VACUUM,
        )
        cont_ratio = cont.integrated_total_W_m2_sr / max(line_sum_200_1100, 1e-300)
        rows.append({
            "te_eV": te,
            "ne_m3": ne,
            "total_ar_m3": n_tot,
            "los_m": LOS_M,
            "gas_temperature_K": GAS_TEMP_K,
            "ar1_fraction": solved["fractions"]["ArI"],
            "ar2_fraction": solved["fractions"]["ArII"],
            "line_sum_200_1100_W_m2_sr": line_sum_200_1100,
            "continuum_total_W_m2_sr": cont.integrated_total_W_m2_sr,
            "continuum_to_line_ratio": cont_ratio,
            "max_line_center_tau_745_820": float(sa.max_line_center_optical_depth),
            "optically_thick_line_count": int(sa.optically_thick_line_count),
            "inverted_line_count": int(sa.inverted_line_count),
        })
        print(
            f"Te={te:g} ne={ne:.0e} nAr={n_tot:.0e}: cont/line={cont_ratio:.3e} "
            f"tau_max={sa.max_line_center_optical_depth:.3e} thick={sa.optically_thick_line_count}",
            flush=True,
        )

    payload = {
        "schema_version": "r4.2-continuum-self-absorption-review/1",
        "model_id": "crv13_mcelroy45_explicit_560",
        "model_sha256": m45.entry["dataset_sha256"],
        "cases": rows,
        "recommendation": (
            "Keep continuum and self-absorption as separate optional research checks for now. "
            "At low density (nAr <= 1e18 m^-3), continuum-to-line ratio is negligible; "
            "self-absorption optical depth grows directly with metastable 4s density * L and "
            "should be gated as an explicit optically-thick advisory before entering the default forward path."
        ),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} in {payload['elapsed_s']} s")


if __name__ == "__main__":
    main()
