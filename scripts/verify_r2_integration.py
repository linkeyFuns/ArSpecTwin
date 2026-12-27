# ruff: noqa: E501
"""R2 clean-environment integration verification: bundle restore, CLI/API/workbench consistency and explicit rejection."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from arspectwin.simulate.cr_research import CRResearchRequest
from backend.main import app

ROOT = Path(__file__).resolve().parents[1]
MODEL_ID = "crv13_mcelroy45_explicit_560"
INTERNAL_MODEL_ID = "crv13_mcelroy250_internal_ar2"
BUNDLES = ROOT / "outputs/r2_mcelroy_release/bundles"
SHA45 = "19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477"
SHA250 = "79663419585fe603288ca23ca4b231e3478c4110dc78f974b7dcb13b6a4c4179"


def _cli_prefix() -> list[str]:
    exe = Path(sys.executable).with_name("arspec.exe" if os.name == "nt" else "arspec")
    return [str(exe)] if exe.is_file() else [sys.executable, "-m", "arspectwin.cli"]


def _run(args: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        args, cwd=cwd, env=merged, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=600,
    )


def run_study(*, browser_e2e: bool = False, log_dir: Path | None = None) -> dict[str, Any]:
    parent = ROOT / "reports/r2-final-freeze" if log_dir is None else log_dir
    parent.mkdir(parents=True, exist_ok=True)
    logs = Path(tempfile.mkdtemp(prefix="integration-", dir=parent.resolve()))
    (logs / "run-context.txt").write_text(
        f"Interpreter: {sys.executable}\n"
        f"Commit: {_run(['git', 'rev-parse', 'HEAD'], cwd=ROOT).stdout.strip()}\n",
        encoding="utf-8",
    )
    browser_result: dict[str, Any] | None = None
    missing_bundles = [str(BUNDLES / mid) for mid in (MODEL_ID, INTERNAL_MODEL_ID) if not (BUNDLES / mid / "BUNDLE_MANIFEST.json").is_file()]
    if missing_bundles:
        raise FileNotFoundError("R2 local model bundles missing; run scripts.build_mcelroy_ar2_data_product first: " + "; ".join(missing_bundles))
    cli = _cli_prefix()
    with tempfile.TemporaryDirectory(prefix="r2_clean_env_") as tmp:
        root = Path(tmp)
        work = root / "work"
        work.mkdir()
        asset_root = root / "asset_root"
        restore_access = {}
        for model_id in (MODEL_ID, INTERNAL_MODEL_ID):
            restored = _run(cli + [
                "cr-restore", "--model-id", model_id, "--bundle-dir", str(BUNDLES), "--asset-root", str(asset_root),
            ], cwd=work)
            if restored.returncode != 0:
                raise RuntimeError(f"cr-restore failed for {model_id}: {restored.stderr[-500:]}")
            (logs / f"{model_id}-restore.json").write_text(restored.stdout, encoding="utf-8")
            receipt = json.loads(restored.stdout)
            restore_access[model_id] = {
                "restore_mode": receipt["restored"]["restore_mode"],
                "dataset_sha256": receipt["verified"]["sha256"],
                "explicit_asset_root": receipt["verified"]["explicit_asset_root"],
                "verified": receipt["verified"]["sha256"] in (SHA45, SHA250),
                "provenance_restored": receipt["restored"].get("provenance") is not None,
            }
        models_proc = _run(cli + ["cr-models", "--asset-root", str(asset_root)], cwd=work)
        if models_proc.returncode != 0:
            raise RuntimeError(f"cr-models failed: {models_proc.stderr[-500:]}")
        catalog = json.loads(models_proc.stdout)
        mc45_catalog = next(item for item in catalog["models"] if item["model_id"] == MODEL_ID)
        mc250_catalog = next(item for item in catalog["models"] if item["model_id"] == INTERNAL_MODEL_ID)
        if mc45_catalog["availability"] != "available" or mc250_catalog["availability"] != "available":
            raise RuntimeError("restored models are not reported available by cr-models")
        cli_out = work / "cli_result.json"
        cli_proc = _run(cli + [
            "cr-research", "--model-id", MODEL_ID, "--asset-root", str(asset_root),
            "--mode", "fixed_ne", "--te", "1.5", "--ne", "1e17", "--total", "1e18",
            "--out", str(cli_out),
        ], cwd=work)
        if cli_proc.returncode != 0:
            raise RuntimeError(f"cr-research CLI failed: {cli_proc.stderr[-500:]}")
        cli_result = json.loads(cli_out.read_text(encoding="utf-8"))
        old_env = os.environ.get("ARSPECTWIN_CR_ASSET_ROOT")
        os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(asset_root)
        try:
            client = TestClient(app)
            catalog_resp = client.get("/api/scene-lab/virtual/coupled-cr/models")
            if catalog_resp.status_code != 200:
                raise RuntimeError(f"API catalog failed: {catalog_resp.text[:300]}")
            api_catalog = catalog_resp.json()
            api_mc45 = next(item for item in api_catalog["models"] if item["model_id"] == MODEL_ID)
            request_payload = {
                "model_id": MODEL_ID, "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17,
                "total_ar_m3": 1e18, "los_m": 0.05, "min_nm": 300.0, "max_nm": 900.0,
                "gaussian_sigma_nm": 0.05, "instrument_fwhm_nm": 0.2, "exposure_s": 0.01,
                "conversion_counts_m2_sr_per_joule": 1000.0, "pixel_count": 2048, "include_lines": True,
            }
            validated = CRResearchRequest.model_validate(request_payload).model_dump(mode="json")
            api_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json=validated)
            if api_resp.status_code != 200:
                raise RuntimeError(f"API research failed: {api_resp.text[:500]}")
            api_result = api_resp.json()
            mismatches = sorted(
                key for key in (cli_result.keys() | api_result.keys()) - {"timings_s"}
                if key not in cli_result or key not in api_result or cli_result[key] != api_result[key]
            )
            (logs / "cli.log").write_text(cli_proc.stdout + cli_proc.stderr, encoding="utf-8")
            (logs / "api-result.json").write_bytes(api_resp.content)
            (logs / "cli-result.json").write_bytes(cli_out.read_bytes())
            off_grid_checks = {}
            for model_id in (MODEL_ID, INTERNAL_MODEL_ID):
                for te in (1.3, 1.7):
                    rejection = client.post("/api/scene-lab/virtual/coupled-cr/research", json={
                        "model_id": model_id, "mode": "fixed_ne", "te_eV": te, "ne_m3": 1e17,
                    })
                    output = work / "off-grid.json"
                    rejected_cli = _run(cli + [
                        "cr-research", "--model-id", model_id, "--asset-root", str(asset_root),
                        "--mode", "fixed_ne", "--te", str(te), "--ne", "1e17", "--out", str(output),
                    ], cwd=work)
                    message = "not a verified McElroy temperature node"
                    off_grid_checks[f"{model_id}@{te}"] = {
                        "passed": rejection.status_code == 422 and message in rejection.text
                        and rejected_cli.returncode != 0 and message in rejected_cli.stderr and not output.exists(),
                        "api_status": rejection.status_code, "api_body": rejection.json(),
                        "cli_exit": rejected_cli.returncode, "cli_stderr": rejected_cli.stderr,
                    }
            internal_out = work / "internal_result.json"
            internal_proc = _run(cli + [
                "cr-research", "--model-id", INTERNAL_MODEL_ID, "--asset-root", str(asset_root),
                "--mode", "fixed_ne", "--te", "1.5", "--ne", "1e17", "--total", "3e17",
                "--out", str(internal_out),
            ], cwd=work)
            internal_result = json.loads(internal_out.read_text(encoding="utf-8")) if internal_proc.returncode == 0 else None
            if internal_result is not None:
                (logs / "internal-cli-result.json").write_bytes(internal_out.read_bytes())
            (logs / "internal-cli.log").write_text(internal_proc.stdout + internal_proc.stderr, encoding="utf-8")
            # Explicit rejection checks (no silent fallback).
            missing_root = root / "empty_root"
            missing_root.mkdir()
            bad_root = root / "bad_root"
            (bad_root / MODEL_ID).mkdir(parents=True)
            (bad_root / MODEL_ID / "dataset.json").write_bytes(b"wrong dataset version")
            os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(missing_root)
            try:
                missing_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": MODEL_ID, "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18})
            finally:
                os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(bad_root)
            try:
                hash_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": MODEL_ID, "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18})
            finally:
                os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(asset_root)
            unknown_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": "no_such_model", "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18})
            invalid_temp_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": MODEL_ID, "mode": "fixed_ne", "te_eV": 0.5, "ne_m3": 1e18})
            nonpositive_temp_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": MODEL_ID, "mode": "fixed_ne", "te_eV": 0.0, "ne_m3": 1e18})
            internal_quasi_resp = client.post("/api/scene-lab/virtual/coupled-cr/research", json={"model_id": INTERNAL_MODEL_ID, "mode": "quasineutral", "te_eV": 1.5, "total_ar_m3": 3e17})
        finally:
            if old_env is None:
                os.environ.pop("ARSPECTWIN_CR_ASSET_ROOT", None)
            else:
                os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = old_env
        missing_cli = _run(cli + ["cr-research", "--model-id", MODEL_ID, "--asset-root", str(missing_root), "--mode", "fixed_ne", "--te", "2.0", "--ne", "1e18", "--out", str(work / "missing_cli.json")], cwd=work)
        hash_cli = _run(cli + ["cr-research", "--model-id", MODEL_ID, "--asset-root", str(bad_root), "--mode", "fixed_ne", "--te", "2.0", "--ne", "1e18", "--out", str(work / "hash_cli.json")], cwd=work)
        temp_cli = _run(cli + ["cr-research", "--model-id", MODEL_ID, "--asset-root", str(asset_root), "--mode", "fixed_ne", "--te", "0.5", "--ne", "1e18", "--out", str(work / "temp_cli.json")], cwd=work)
        if browser_e2e:
            env = {
                "ARSPECTWIN_CR_ASSET_ROOT": str(asset_root),
                "ARSPECTWIN_R2_CLI_RESULT": str(cli_out),
                "ARSPECTWIN_R2_INTERNAL_CLI_RESULT": str(internal_out),
                "PLAYWRIGHT_JSON_OUTPUT_FILE": str(logs / "playwright.json"),
            }
            command = [
                "npm.cmd" if os.name == "nt" else "npm", "run", "test:e2e",
                "--", "e2e/r2_mcelroy_real.spec.ts", "--reporter=line,json",
            ]
            proc = _run(command, cwd=ROOT / "frontend", env=env)
            (logs / "playwright.stdout.log").write_text(proc.stdout, encoding="utf-8")
            (logs / "playwright.stderr.log").write_text(proc.stderr, encoding="utf-8")
            report_path = logs / "playwright.json"
            stats = json.loads(report_path.read_text(encoding="utf-8"))["stats"] if report_path.is_file() else {}
            browser_result = {
                "test_file": "frontend/e2e/r2_mcelroy_real.spec.ts",
                "returncode": proc.returncode,
                "stats": stats,
                "passed": proc.returncode == 0 and stats.get("expected") == 1
                and all(stats.get(key) == 0 for key in ("unexpected", "skipped", "flaky")),
            }
    checks = {
        "bundles_restored_from_explicit_bundle_into_clean_temp_asset_root": all(
            item["restore_mode"] == "explicit_bundle_copy" and item["explicit_asset_root"] is True and item["verified"] and item["provenance_restored"]
            for item in restore_access.values()
        ),
        "catalog_lists_models_and_default_crv12": catalog["default_model_id"] == "crv12_306state" and any(item["model_id"] == MODEL_ID for item in catalog["models"]),
        "restored_mcelroy45_available_in_cli_and_api_catalog": mc45_catalog["availability"] == "available" and api_mc45["availability"] == "available" and mc45_catalog["dataset_sha256"] == SHA45,
        "restored_mcelroy250_internal_available_and_scoped": mc250_catalog["availability"] == "available" and mc250_catalog["model_scope"] == "internal_ar2_fixed_density_comparison" and mc250_catalog["supported_modes"] == ["fixed_ne"],
        "mcelroy_doi_preserved_in_catalog_license": "10.1016/j.jqsrt.2024.109080" in mc45_catalog["license_access"] and "10.1016/j.jqsrt.2024.109080" in api_mc45["license_access"],
        "CLI_and_API_same_condition_identity_hash_and_results": not mismatches and cli_result["dataset_sha256"] == api_result["dataset_sha256"] == SHA45 and cli_result["asset_resolution_mode"] == "explicit_asset_root",
        "internal_250_state_runs_through_same_cli_solver": internal_result is not None and internal_result["model_scope"] == "internal_ar2_fixed_density_comparison" and internal_result["dataset_sha256"] == SHA250 and len(internal_result["populations_m3"]) == 250 and abs(internal_result["fractions"]["ArII"] - 1.0) < 1e-12,
        "missing_asset_rejected_without_fallback": missing_resp.status_code == 409 and "dataset missing" in missing_resp.text and missing_cli.returncode != 0 and "dataset missing" in missing_cli.stderr,
        "hash_mismatch_rejected_without_fallback": hash_resp.status_code == 409 and "hash mismatch" in hash_resp.text and hash_cli.returncode != 0 and "hash mismatch" in hash_cli.stderr,
        "unknown_model_rejected_explicitly": unknown_resp.status_code == 422 and "unknown CR research model id" in unknown_resp.text,
        "illegal_temperature_rejected_explicitly": invalid_temp_resp.status_code == 422 and "outside hard domain" in invalid_temp_resp.text and nonpositive_temp_resp.status_code == 422 and temp_cli.returncode != 0 and "outside hard domain" in temp_cli.stderr,
        "internal_model_quasineutral_rejected_explicitly": internal_quasi_resp.status_code == 422 and "not supported" in internal_quasi_resp.text,
        "off_grid_cli_and_api_rejected_for_both_models": all(row["passed"] for row in off_grid_checks.values()),
        "browser_workbench_real_asset_verified": browser_result is not None and browser_result["passed"] is True if browser_e2e else False,
    }
    summary = {
        "milestone": "R2 clean-environment bundle restore and CLI/API/browser workbench real-asset consistency verification",
        "research_only": True, "production_admission": False,
        "logs": str(logs),
        "evidence_layers": {
            "independent_directory_reproduction": "bundle copied/restored into external system temp asset root and temp cwd; CLI cr-research ran with explicit --asset-root",
            "local_real_data_tests": "real McElroy45 560-state and 250-state internal assets verified; no mock/synthetic result used",
            "ci_tests": "portable tests do not require local restricted data; real-asset tests use local markers",
        },
        "bundles_root": "outputs/r2_mcelroy_release/bundles",
        "restore_checks": restore_access,
        "catalog_summary": {
            "default_model_id": catalog["default_model_id"],
            "model_count": len(catalog["models"]),
            "mcelroy45": {k: mc45_catalog[k] for k in ("model_id", "role", "availability", "dataset_sha256", "supported_modes", "evidence_status", "license_access", "temperature_bounds_eV", "temperature_domain_eV")},
            "mcelroy250_internal": {k: mc250_catalog[k] for k in ("model_id", "role", "model_scope", "availability", "dataset_sha256", "supported_modes", "evidence_status", "license_access")},
        },
        "same_condition": {
            "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18,
            "condition_identity": api_result["condition_identity"],
            "observation_identity": api_result["observation_identity"],
            "dataset_sha256": api_result["dataset_sha256"],
            "asset_resolution_mode": api_result["asset_resolution_mode"],
            "fractions": api_result["fractions"],
            "line_count": api_result["line_count"],
            "key_line_radiances_W_m2_sr": {item["name"]: item["radiance_W_m2_sr"] for item in api_result["key_lines"]},
            "visible_line_radiance_W_m2_sr": api_result["visible_line_radiance_W_m2_sr"],
            "full_line_radiance_W_m2_sr": api_result["full_line_radiance_W_m2_sr"],
            "instrument_expected_counts_sum": sum(api_result["instrument_expected_counts"]),
            "cli_api_mismatched_fields": mismatches,
        },
        "rejection_checks": {
            "missing_asset_api_status": missing_resp.status_code, "missing_asset_cli_exit": missing_cli.returncode,
            "hash_mismatch_api_status": hash_resp.status_code, "hash_mismatch_cli_exit": hash_cli.returncode,
            "unknown_model_api_status": unknown_resp.status_code,
            "invalid_temperature_api_status": invalid_temp_resp.status_code, "invalid_temperature_cli_exit": temp_cli.returncode,
            "nonpositive_temperature_api_status": nonpositive_temp_resp.status_code,
            "internal_quasineutral_api_status": internal_quasi_resp.status_code,
        },
        "internal_250_run": {
            "model_id": INTERNAL_MODEL_ID, "dataset_sha256": SHA250,
            "fractions": internal_result["fractions"] if internal_result else None,
            "line_count": internal_result["line_count"] if internal_result else None,
            "model_scope": internal_result["model_scope"] if internal_result else None,
            "warnings": internal_result["warnings"] if internal_result else None,
        },
        "browser_workbench_e2e": browser_result,
        "off_grid_checks": off_grid_checks,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Browser workbench real-asset verification requires local-only bundles/assets; in CI without local restricted data the conditional e2e test is skipped and the corresponding local evidence check remains false.",
            "All outputs are theoretical research-candidate calculations; no experimental validation or production admission is claimed.",
            "Default crv12_306state remains unchanged.",
        ],
    }
    (logs / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser-e2e", action="store_true")
    parser.add_argument("--log-dir", type=Path)
    args = parser.parse_args()
    summary = run_study(browser_e2e=args.browser_e2e, log_dir=args.log_dir)
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"], "logs": summary["logs"],
        "restore_checks": summary["restore_checks"],
        "same_condition": summary["same_condition"],
        "rejection_checks": summary["rejection_checks"],
        "browser_workbench_e2e": None if summary["browser_workbench_e2e"] is None else {k: v for k, v in summary["browser_workbench_e2e"].items() if k != "output_tail"},
    }, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "PASS_RESEARCH_CANDIDATE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
