# ruff: noqa: E501
"""R4.2 independent external verification: ColRadPy 1.1 multi-condition & OPEN-ADAS ADF11.

All comparisons live strictly in the independent external verification layer (ADR-0031).
ADF11 effective coefficients are NEVER injected into the explicit CR rate matrix.
"""

from __future__ import annotations

import argparse
import collections
import collections.abc
import hashlib
import importlib.metadata
import json
import math
import os
import re
import sys
import time
import warnings
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

import numpy as np  # noqa: E402
from scipy.interpolate import RegularGridInterpolator  # noqa: E402

from arspectwin.atomic.data_hub.registry import sha256_file  # noqa: E402
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source  # noqa: E402
from arspectwin.kinetics.atomic_dataset_solver import (  # noqa: E402
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.simulate.cr_model_registry import condition_identity  # noqa: E402
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402
from arspectwin.simulate.external_verification import (  # noqa: E402
    ExternalReferenceSpec,
    ExternalVerificationDiscrepancy,
    ExternalVerificationReport,
)

ASSET_ROOT = Path("outputs/r4-1-restored")
COLRADPY_PKG = Path("outputs/colradpy_pkg")
ADF11_SCD = Path("data/raw/open_adas/scd89_ar.dat")
ADF11_ACD = Path("data/raw/open_adas/acd89_ar.dat")
OUT_PATH = Path("reports/r4-3/external-verification.json")
TOTAL_AR_M3 = 1e18
_Z1_RE = re.compile(r"Z1=\s*(\d+)")


def _load_colradpy() -> Any:
    sys.path.insert(0, str(COLRADPY_PKG.resolve()))
    import colradpy

    if not hasattr(collections, "Mapping"):
        collections.Mapping = collections.abc.Mapping  # type: ignore[attr-defined]
    if not hasattr(np, "in1d"):
        np.in1d = np.isin  # type: ignore[attr-defined]
    return colradpy


def _parse_adf11_blocks(text: str) -> tuple[np.ndarray, np.ndarray, dict[int, np.ndarray]]:
    """Parse standard ADF11 tables (log10 ne [cm^-3], log10 Te [eV], log10 coeff [cm^3/s])."""
    lines = [line for line in text.splitlines() if line.strip()]
    header_parts = lines[0].split()
    n_ne = int(header_parts[1])
    n_te = int(header_parts[2])
    idx = 2  # skip dashed separator
    ne_vals: list[float] = []
    while len(ne_vals) < n_ne:
        ne_vals.extend(float(tok) for tok in lines[idx].split())
        idx += 1
    te_vals: list[float] = []
    while len(te_vals) < n_te:
        te_vals.extend(float(tok) for tok in lines[idx].split())
        idx += 1
    blocks: dict[int, np.ndarray] = {}
    while idx < len(lines):
        line = lines[idx]
        idx += 1
        if "Z1=" not in line:
            continue
        match = _Z1_RE.search(line)
        if not match:
            continue
        z1 = int(match.group(1))
        values: list[float] = []
        expected = n_ne * n_te
        while len(values) < expected and idx < len(lines):
            if lines[idx].lstrip().startswith("---"):
                break
            values.extend(float(tok) for tok in lines[idx].split())
            idx += 1
        if len(values) == expected and z1 not in blocks:
            blocks[z1] = np.asarray(values, dtype=np.float64).reshape((n_te, n_ne))
    return np.asarray(te_vals, dtype=np.float64), np.asarray(ne_vals, dtype=np.float64), blocks


def _colradpy_populations(solver: Any, n: int) -> np.ndarray:
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        solver.solve_quasi_static()
    processed = solver.data["processed"]
    expected = int(np.count_nonzero(~np.isfinite(processed["wave_vac"])))
    if len(captured) != expected or any(
        str(w.message) != "divide by zero encountered in scalar divide" for w in captured
    ):
        raise ValueError("unexpected warnings from ColRadPy's quasi-static solution")
    result = np.empty(n)
    result[processed["excited_levels"]] = processed["pops"][:, 0, 0, 0]
    result[0] = 1.0 - result[1:].sum()
    return result


def _run_colradpy_250_multi(raw_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    colradpy = _load_colradpy()
    _, raw_sha = load_parsed_source(raw_path)
    raw = colradpy.read_adf04(str(raw_path))
    m250 = load_cr_research_model("crv13_mcelroy250_internal_ar2", asset_root=ASSET_ROOT)
    ds = m250.dataset
    levels = sorted(ds.snapshot.levels, key=lambda level: level.level_id)
    ids = [level.level_id for level in levels]
    n = len(levels)
    if ids != [f"ArII:MC2024:L{i:03d}" for i in range(1, n + 1)] or n != 250:
        raise ValueError("expected the frozen, closed 250-state McElroy Ar II model")
    indices = {level_id: i for i, level_id in enumerate(ids)}
    raw_weights = raw["atomic"]["w"]
    energies = raw["atomic"]["energy"]
    np.testing.assert_array_equal(2 * raw_weights + 1, [level.degeneracy for level in levels])
    pairs = {(indices[p.from_level_id], indices[p.to_level_id])
             for p in ds.processes if p.kind == "deexcitation"}
    raw_pairs = raw["rates"]["excit"]["col_transitions"]
    mask = np.asarray([(upper - 1, lower - 1) in pairs for upper, lower in raw_pairs])
    if set(map(tuple, raw_pairs[mask] - 1)) != pairs or int(np.sum(mask)) != len(pairs):
        raise ValueError("ColRadPy ADF04 collision endpoints do not match the registered block")
    optical_pairs = {
        (indices[t.upper_level_id], indices[t.lower_level_id]): t.einstein_a_s
        for t in ds.snapshot.transitions
    }
    col_input = {
        "atomic": {"energy": energies, "w": raw_weights, "ion_pot": np.array([])},
        "input_file": {"temp_grid": raw["input_file"]["temp_grid"]},
        "rates": {
            "excit": {"col_transitions": raw_pairs[mask], "col_excit": raw["rates"]["excit"]["col_excit"][mask]},
            "a_val": np.asarray([optical_pairs.get((upper - 1, lower - 1), 0.0) for upper, lower in raw_pairs[mask]]),
            "ioniz": {}, "recomb": {},
        },
    }

    grid = (
        (1.0, 1e16), (1.0, 1e18),
        (1.5, 1e17), (1.5, 1e18),
        (2.5, 1e17), (4.0, 1e17),
    )
    rows: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    ver = importlib.metadata.version("colradpy")
    code_sha = sha256_file(Path(colradpy.__file__).with_name("colradpy_class.py"))
    reader_sha = sha256_file(Path(sys.modules[colradpy.read_adf04.__module__].__file__))
    for te, ne in grid:
        solved = solve_cr_condition(
            ds, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
        )
        require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
        positions = {state_id: i for i, state_id in enumerate(solved["state_ids"])}
        order = [positions[state_id] for state_id in ids]
        p_arspec = np.asarray(solved["population_array_m3"])[order] / TOTAL_AR_M3
        solver = colradpy.colradpy(
            col_input, metas=np.array([0]), temp_grid=np.array([te]),
            electron_den=np.array([ne * 1e-6]), use_ionization=False,
            suppliment_with_ecip=False, use_recombination_three_body=False,
            use_recombination=False, default_pop_norm=True,
        )
        solver.make_electron_excitation_rates()
        solver.populate_cr_matrix()
        native = _colradpy_populations(solver, n)
        solver.data["cr_matrix"]["cr"][:, :, 0, 0] = solved["matrix"][np.ix_(order, order)]
        p_col = _colradpy_populations(solver, n)
        if not np.all(np.isfinite(p_col)) or np.min(p_col) < -1e-14:
            raise ValueError("ColRadPy returned invalid populations")

        l1_diff = float(np.sum(np.abs(p_col - p_arspec)))
        mask = p_col >= 1e-12
        max_rel = float(np.max(np.abs(p_col[mask] - p_arspec[mask]) / p_col[mask])) if np.any(mask) else 0.0
        if l1_diff > 1e-10 or max_rel > 1e-6:
            raise ValueError("ColRadPy same-matrix solver comparison exceeded its acceptance limits")
        rows.append({
            "te_eV": te, "ne_m3": ne,
            "population_l1_fraction": l1_diff,
            "max_population_rel_diff_ge_1e12": max_rel,
            "colradpy_version": ver,
            "native_upsilon_population_l1_fraction": float(np.sum(np.abs(native - p_arspec))),
            "same_matrix_solver": "colradpy.colradpy.solve_quasi_static",
            "colradpy_source_sha256": code_sha,
            "raw_adf04_sha256": raw_sha,
        })
        rep = ExternalVerificationReport(
            category="solver_verification",
            run_condition_identity=condition_identity(
                model_id=m250.entry["model_id"], dataset_sha256=m250.entry["dataset_sha256"],
                mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
            ),
            arspectwin_model_id="crv13_mcelroy250_internal_ar2",
            arspectwin_dataset_sha256=m250.entry["dataset_sha256"],
            reference=ExternalReferenceSpec(
                name="ColRadPy", kind="ColRadPy", version=ver,
                same_atomic_dataset=True,
                dataset_sha256=m250.entry["dataset_sha256"],
                asset_sha256_by_role={"adf04": raw_sha, "solver": code_sha, "reader": reader_sha},
            ),
            discrepancy=ExternalVerificationDiscrepancy(
                max_population_relative_diff=max_rel,
                notes=f"250-state internal Ar II same-matrix solve parity; L1={l1_diff:.3e}",
            ),
            applicability_scope=f"Closed internal Ar II, Te={te:g} eV, ne={ne:.0e} m^-3, optically thin",
            validates_physical_data_truth=False,
        )
        reports.append(rep.model_dump(mode="json"))
    return rows, reports


def _interp_grid(log_te: np.ndarray, log_ne: np.ndarray, table: np.ndarray, te_eV: float, ne_m3: float) -> float:
    interp = RegularGridInterpolator((log_te, log_ne), table, bounds_error=True)
    log_val_cm3_s = float(interp([[math.log10(te_eV), math.log10(ne_m3 * 1e-6)]])[0])
    return (10.0 ** log_val_cm3_s) * 1e-6  # m^3 / s


def _run_adf11_comparison() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    scd_bytes, acd_bytes = ADF11_SCD.read_bytes(), ADF11_ACD.read_bytes()
    scd_te, scd_ne, scd_blocks = _parse_adf11_blocks(scd_bytes.decode("utf-8"))
    acd_te, acd_ne, acd_blocks = _parse_adf11_blocks(acd_bytes.decode("utf-8"))
    reference = ExternalReferenceSpec(
        name="OPEN-ADAS ADF11 scd89/acd89 (personal research only)",
        kind="ADF11", version="89_ar (DATE 02.07.98)", same_atomic_dataset=False,
        asset_sha256_by_role={
            "scd": hashlib.sha256(scd_bytes).hexdigest(), "acd": hashlib.sha256(acd_bytes).hexdigest(),
        },
    )
    m45 = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=ASSET_ROOT)
    rows: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for te in (1.0, 1.25, 1.5, 2.0, 3.0, 4.0):
        for ne in (1e16, 1e17, 1e18):
            solved = solve_cr_condition(
                m45.dataset, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
            )
            require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
            fr = solved["fractions"]
            s0 = _interp_grid(scd_te, scd_ne, scd_blocks[1], te, ne)
            a0 = _interp_grid(acd_te, acd_ne, acd_blocks[1], te, ne)
            s1 = _interp_grid(scd_te, scd_ne, scd_blocks[2], te, ne)
            a1 = _interp_grid(acd_te, acd_ne, acd_blocks[2], te, ne)
            adas_r10 = s0 / max(a0, 1e-300)
            adas_r21 = s1 / max(a1, 1e-300)
            arspec_r10 = fr["ArII"] / max(fr["ArI"], 1e-300)
            arspec_r21 = fr["ArIII"] / max(fr["ArII"], 1e-300)
            denom = 1.0 + adas_r10 + adas_r10 * adas_r21
            adas_fr = {"ArI": 1.0 / denom, "ArII": adas_r10 / denom, "ArIII": (adas_r10 * adas_r21) / denom}
            max_frac_diff = max(abs(fr[k] - adas_fr[k]) for k in ("ArI", "ArII", "ArIII"))
            rows.append({
                "te_eV": te, "ne_m3": ne,
                "arspectwin_fractions": fr,
                "adas_adf11_fractions": adas_fr,
                "arspectwin_ar2_over_ar1": arspec_r10,
                "adas_ar2_over_ar1": adas_r10,
                "log10_ratio_ar2_ar1": math.log10(max(arspec_r10, 1e-300) / max(adas_r10, 1e-300)),
                "arspectwin_ar3_over_ar2": arspec_r21,
                "adas_ar3_over_ar2": adas_r21,
                "scd_0_m3_s": s0, "acd_0_m3_s": a0,
                "max_charge_fraction_abs_diff": max_frac_diff,
            })
            reports.append(ExternalVerificationReport(
                category="model_comparison",
                run_condition_identity=condition_identity(
                    model_id=m45.entry["model_id"], dataset_sha256=m45.entry["dataset_sha256"],
                    mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
                ),
                arspectwin_model_id=m45.entry["model_id"],
                arspectwin_dataset_sha256=m45.entry["dataset_sha256"],
                reference=reference,
                discrepancy=ExternalVerificationDiscrepancy(
                    max_charge_fraction_absolute_diff=max_frac_diff,
                ),
                applicability_scope=f"Fixed ne model comparison, Te={te:g} eV, ne={ne:.0e} m^-3",
            ).model_dump(mode="json"))
    return rows, reports


def main() -> None:
    global ASSET_ROOT, COLRADPY_PKG, ADF11_SCD, ADF11_ACD, OUT_PATH
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, default=ASSET_ROOT)
    parser.add_argument("--colradpy-pkg", type=Path, default=COLRADPY_PKG)
    parser.add_argument("--adf04", type=Path, default=default_raw_path())
    parser.add_argument("--scd", type=Path, default=ADF11_SCD)
    parser.add_argument("--acd", type=Path, default=ADF11_ACD)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args()
    ASSET_ROOT, COLRADPY_PKG = args.asset_root, args.colradpy_pkg
    ADF11_SCD, ADF11_ACD, OUT_PATH = args.scd, args.acd, args.out
    t0 = time.perf_counter()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    col_rows, col_reports = _run_colradpy_250_multi(args.adf04)
    adas_rows, adas_reports = _run_adf11_comparison()
    payload = {
        "schema_version": "r4.2-external-verification/3",
        "colradpy_250_multi": col_rows,
        "adas_adf11_comparison": adas_rows,
        "external_verification_reports": col_reports + adas_reports,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    with OUT_PATH.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    print(f"Wrote {OUT_PATH} in {payload['elapsed_s']} s")


if __name__ == "__main__":
    main()
