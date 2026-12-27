"""Replay registered M10 in an independent local directory and retain run evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_model_registry import ROOT, restore_model_asset, verify_restored_asset
from arspectwin.simulate.cr_research import (
    M10_MODEL_ID,
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)

BASE = "fb9785e26d55cdb3a7dd3fa397959e05e9de7d20"
MANIFEST = ROOT / "docs/CRV13_M10_ASSET_MANIFEST.json"


def peak_process_rss_bytes() -> int:
    """Read the operating system's peak working set for the verification process."""
    if sys.platform != "win32":
        import resource

        rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return rss if sys.platform == "darwin" else rss * 1024
    import ctypes
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("faults", wintypes.DWORD),
            ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7),
        ]

    counters = MemoryCounters()
    counters.size = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.K32GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD,
    ]
    if not kernel.K32GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.size,
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(counters.peak)


def _write_new(path: Path, data: str) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
        handle.write("\n")


def restore_historical_bundle(destination: Path) -> dict[str, Any]:
    """Preserve original relative paths and verify all files after the copy has finished."""
    manifest = json.loads(MANIFEST.read_bytes())
    destination.mkdir(parents=True, exist_ok=False)
    expected: dict[str, str] = {}
    old_git_paths = []
    started = time.perf_counter()
    for item in manifest["assets"]:
        relative = item["path"]
        source = (ROOT / relative).resolve()
        target = (destination / relative).resolve()
        if not source.is_relative_to(ROOT.resolve()) or not target.is_relative_to(destination):
            raise ValueError(f"asset path outside bundle: {relative}")
        if target.exists() or relative in expected:
            raise ValueError(f"duplicate or existing restore path: {relative}")
        expected[relative] = item["sha256"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_file() and sha256_file(source) == item["sha256"]:
            shutil.copy2(source, target)
        elif item["kind"] in {"core_cli_metric", "registry_manifest", "test", "fac_input_script"}:
            # Retrieve changed tracked code/config from the preserved historical commit.
            frozen = subprocess.run(
                ["git", "show", f"{BASE}:{relative}"], cwd=ROOT, check=True,
                capture_output=True,
            ).stdout
            if hashlib.sha256(frozen).hexdigest() != item["sha256"]:
                raise ValueError(f"historical tracked asset hash mismatch: {relative}")
            target.write_bytes(frozen)
            old_git_paths.append(relative)
        else:
            raise ValueError(f"historical scientific asset missing or mismatched: {relative}")
    wrong = [p for p, digest in expected.items() if sha256_file(destination / p) != digest]
    total = sum((destination / p).stat().st_size for p in expected)
    if wrong or len(expected) != manifest["asset_count"] or total != manifest["total_bytes"]:
        raise ValueError(f"restored historical bundle incomplete: {wrong}")
    return {
        "count": len(expected), "bytes": total, "seconds": time.perf_counter() - started,
        "historical_git_paths": old_git_paths,
        "fac_log_count": sum(p.endswith("/ce.log") for p in expected),
    }


def verify_readiness(output: Path, external: Path) -> dict[str, Any]:
    """Keep outputs local and reuse one verified parse for the research examples."""
    output.mkdir(parents=True, exist_ok=False)
    external.mkdir(parents=True, exist_ok=False)
    restored = restore_model_asset(M10_MODEL_ID, external)
    if restored["provenance"] is None:
        raise ValueError("M10 provenance is missing or invalid")
    asset_identity = verify_restored_asset(M10_MODEL_ID, external)
    historical = restore_historical_bundle((external / "historical").resolve())
    model = load_cr_research_model(M10_MODEL_ID, asset_root=external)
    results: dict[str, Any] = {}
    primary = None
    for name, mode, te, ne, width in (
        ("primary", "fixed_ne", 2.0, 1e18, 0.2),
        ("restricted", "fixed_ne", 1.5, 1e17, 0.2),
        ("resolution", "fixed_ne", 2.0, 1e18, 1.0),
        ("quasineutral", "quasineutral", 2.0, None, 0.2),
    ):
        request = CRResearchRequest.model_validate({
            "model_id": M10_MODEL_ID, "mode": mode, "te_eV": te, "ne_m3": ne,
            "instrument_fwhm_nm": width, "include_lines": True,
        })
        result = run_cr_research_spectrum(request, loaded=model)
        if result.line_count != 86_260 or len(result.populations_m3) != 560:
            raise ValueError("M10 output is incomplete")
        if name == "primary":
            primary = result
        if name == "resolution" and primary is not None and (
            primary.theory_radiance_W_m2_sr_nm != result.theory_radiance_W_m2_sr_nm
            or primary.instrument_expected_counts == result.instrument_expected_counts
            or primary.observation_identity == result.observation_identity
            or primary.condition_identity != result.condition_identity
        ):
            raise ValueError("instrument resolution must change counts and preserve the source")
        filename = f"{name}.json"
        _write_new(output / filename, result.model_dump_json())
        results[name] = result.model_dump(exclude={
            "lines", "populations_m3", "theory_wavelength_nm", "theory_radiance_W_m2_sr_nm",
            "instrument_pixel_nm", "instrument_expected_counts",
        }) | {"output": filename, "expected_counts_total": sum(result.instrument_expected_counts)}
        print(name, result.applicability_status, result.timings_s, flush=True)
    summary = {
        "asset_identity": asset_identity, "historical_bundle": historical,
        "model_provenance": restored["provenance"],
        "model_bytes": (external / restored["dataset_relpath"]).stat().st_size,
        "level_count": len(model.dataset.snapshot.levels),
        "transition_count": len(model.dataset.snapshot.transitions),
        "process_count": len(model.dataset.processes), "examples": results,
        "peak_process_rss_bytes": peak_process_rss_bytes(),
    }
    _write_new(output / "summary.json", json.dumps(summary, allow_nan=False, indent=2))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--independent-asset-root", required=True, type=Path)
    args = parser.parse_args()
    verify_readiness(args.output.resolve(), args.independent_asset_root.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
