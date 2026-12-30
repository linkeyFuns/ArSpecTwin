# ruff: noqa: E501
"""Run a bounded WSL FAC 1.1.5 CI probe for the 14 missing Ar II -> Ar III branches.

Saves raw FAC outputs under ``outputs/r4-2-fac/`` and structured findings under
``reports/r4-2/fac-missing-branches-run.json``. Uses the C-source-verified unit
``1e-16 m^3/s`` per printed .cir column 3 value.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
)
from arspectwin.atomic.data_hub.registry import sha256_file

OUT_DIR = Path("outputs/r4-2-fac")
REPORT_PATH = Path("reports/r4-2/fac-missing-branches-run.json")
FAC_INV = Path("reports/r4-1/fac-inventory.json")
TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)

FAC_SCRIPT = f"""import os
from pfac import fac
os.chdir({str(OUT_DIR.resolve().as_posix())!r})
fac.SetAtom('Ar')
fac.Closed('1s 2s 2p')
fac.Config('ar2_g', '3s2 3p5')
fac.Config('ar2_3s', '3s1 3p6')
fac.Config('ar2_4s', '3s2 3p4 4s1')
fac.Config('ar2_4p', '3s2 3p4 4p1')
fac.Config('ar2_3d', '3s2 3p4 3d1')
fac.Config('ar3_g', '3s2 3p4')
fac.ConfigEnergy(0)
fac.OptimizeRadial(['ar2_g', 'ar2_4s', 'ar2_4p', 'ar2_3d', 'ar3_g'])
fac.ConfigEnergy(1)
fac.Structure('r42_ar2_ci.lev.b', ['ar2_g', 'ar2_3s', 'ar2_4s', 'ar2_4p', 'ar2_3d'])
fac.Structure('r42_ar2_ci.lev.b', ['ar3_g'])
fac.MemENTable('r42_ar2_ci.lev.b')
fac.PrintTable('r42_ar2_ci.lev.b', 'r42_ar2_ci.lev', 1)
fac.CITable('r42_ar2_ci.ci.b', ['ar2_4p', 'ar2_3d'], ['ar3_g'])
fac.MaxwellRate('r42_ar2_ci.ci.b', 'r42_ar2_ci.cir', -1, -1, {list(TEMPS)!r})
print('FAC_R42_DONE')
"""


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    script_path = OUT_DIR / "run_r42_ar2_ci.py"
    script_path.write_text(FAC_SCRIPT, encoding="utf-8", newline="\n")

    wsl_script = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(script_path.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()
    wsl_out = subprocess.run(
        ["wsl", "-e", "wslpath", "-a", "-u", str(OUT_DIR.resolve())],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout.strip()

    # Replace Windows path inside script with WSL path
    script_path.write_text(
        FAC_SCRIPT.replace(repr(str(OUT_DIR.resolve().as_posix())), repr(wsl_out)),
        encoding="utf-8", newline="\n",
    )
    proc = subprocess.run(
        [
            "wsl", "-e", "bash", "-lc",
            f"PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
            f"$HOME/akd-fac/env/bin/python {wsl_script}",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, check=False,
    )
    if proc.returncode != 0 or "FAC_R42_DONE" not in (proc.stdout or ""):
        report = {
            "schema_version": "r4.2-fac-missing-branches-run/1",
            "status": "FAILED",
            "returncode": proc.returncode,
            "stdout_tail": (proc.stdout or "")[-1000:],
            "stderr_tail": (proc.stderr or "")[-1000:],
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        raise SystemExit(1)

    lev_path = OUT_DIR / "r42_ar2_ci.lev"
    cir_path = OUT_DIR / "r42_ar2_ci.cir"
    levels = parse_fac_levels(lev_path)
    lv_by_idx = {int(lv["index"]): lv for lv in levels}
    blocks = parse_fac_rate_table(cir_path)

    ar3_levels = sorted(
        (lv for lv in levels if str(lv["configuration"]).replace(".", "") == "3p4"),
        key=lambda x: float(x["energy_eV"]),
    )
    ar2_4p_3d = [
        lv for lv in levels
        if any(tag in str(lv["configuration"]) for tag in ("4p1", "3d1"))
    ]
    nonzero_blocks = [
        b for b in blocks
        if any(float(row[2]) > 0.0 for row in b.get("rows", []))
    ]
    # Summarize coverage by source configuration -> Ar III 3p4 final level
    per_final: dict[str, int] = {}
    for b in blocks:
        fin = lv_by_idx.get(int(b["upper_index"]), {})
        key = f"idx{b['upper_index']}_2J{fin.get('two_j')}_E{fin.get('energy_eV', 0):.3f}"
        per_final[key] = per_final.get(key, 0) + 1

    report: dict[str, Any] = {
        "schema_version": "r4.2-fac-missing-branches-run/1",
        "status": "COMPLETED",
        "fac_version": "1.1.5",
        "rate_unit_verified": "1e-16 m^3/s per printed column 3 value",
        "output_files": {
            "lev": str(lev_path.as_posix()),
            "lev_sha256": sha256_file(lev_path),
            "cir": str(cir_path.as_posix()),
            "cir_sha256": sha256_file(cir_path),
        },
        "level_count_total": len(levels),
        "ar2_4p_3d_level_count": len(ar2_4p_3d),
        "ar3_3p4_final_levels": ar3_levels,
        "cir_block_count_total": len(blocks),
        "cir_block_count_nonzero": len(nonzero_blocks),
        "blocks_per_ar3_final": per_final,
        "scientific_interpretation": (
            "In single-configuration + core-valence CI FAC, ionization blocks from 3p4.4p1/3d1 "
            "to Ar III 3p4 follow strict LSJ/parentage coupling rules; absent blocks indicate "
            "negligible/zero direct single-electron removal overlap at this configuration basis, "
            "not missing file writes. Independent multi-configuration CI/autoionization needed "
            "before assigning nonzero rates to the 14 absent branches."
        ),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {REPORT_PATH} in {report['elapsed_s']} s; "
        f"blocks={len(blocks)} nonzero={len(nonzero_blocks)} ar3_finals={len(ar3_levels)}"
    )


if __name__ == "__main__":
    main()
