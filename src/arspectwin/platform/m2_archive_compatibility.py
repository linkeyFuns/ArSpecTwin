"""F2b-G1: explicit byte-preserving relocation of one historical CLI source."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.simulate.m1_planned_exposure_job import safe_output

ROOT = Path(__file__).resolve().parents[3]
DIAGNOSTICS = Path("m1_joint_diagnostics_20261005_v0.1.0")
SNAPSHOT = Path("m2_archive_provenance_audit_20261024_v0.1.0/cli.historical.py")
LEGACY_SHA = "sha256:af35a8796690f141aecad6e31e3a92b04236f22f878c2e79cd20e8accf2e560a"
DIAGNOSTIC_SHA = "sha256:0270892b07ec3861231b0f3e2d6607d643f2928fe839d6745cefaecf41addb06"
MANIFEST = "compatibility.manifest.json"
CONFIGS = (
    ("ar_i_m1_platform_v0.1.0.yaml", "base.json", "diagnostics_directory", "diagnostics"),
    ("ar_i_m1_native_platform_v0.1.0.yaml", "native.json", "base_platform_config", "base.json"),
    (
        "ar_i_m1_recovery_platform_v0.1.0.yaml",
        "recovery.json",
        "native_platform_config",
        "native.json",
    ),
    (
        "ar_i_m1_archive_platform_v0.1.0.yaml",
        "archive.json",
        "recovery_platform_config",
        "recovery.json",
    ),
)


def _plan(
    root: Path, *, reports_root: Path | None = None
) -> tuple[dict[str, bytes], list[dict[str, Any]]]:
    """Reconstruct the exact permitted derivative from original, checked bytes."""
    reports = ROOT / "reports" if reports_root is None else reports_root
    original = safe_path(reports / DIAGNOSTICS)
    manifest = original / "joint-diagnostics.manifest.json"
    snapshot = safe_path(reports / SNAPSHOT)
    if pin(manifest)["sha256"] != DIAGNOSTIC_SHA or pin(snapshot)["sha256"] != LEGACY_SHA:
        raise ValueError("approved historical manifest/snapshot hash mismatch")
    payload = read_json(manifest)
    old_cli = str((ROOT / "src/arspectwin/cli.py").resolve())
    matches = [r for r in payload["source_bindings"] if r["path"] == old_cli]
    if len(matches) != 1 or matches[0] != dict(
        path=old_cli, role="native_comparison_input", sha256=LEGACY_SHA
    ):
        raise ValueError("only the approved historical CLI binding may be relocated")
    relocated = [
        dict(r, path=str(root / "cli.historical.py")) if r == matches[0] else r
        for r in payload["source_bindings"]
    ]
    # Check against the existing retained snapshot before creating any output.
    check_sources(
        [dict(r, path=str(snapshot)) if r == matches[0] else r for r in payload["source_bindings"]]
    )
    files = {"cli.historical.py": snapshot.read_bytes()}
    sources = [pin(manifest), pin(snapshot)]
    sources.extend(r for r in relocated if r["path"] != str(root / "cli.historical.py"))
    for name, expected in payload["output_hashes"].items():
        path = safe_path(original / name)
        if not path.is_relative_to(original) or not path.is_file():
            raise ValueError("historical diagnostic output escape")
        bound = pin(path)
        if bound["sha256"] != expected:
            raise ValueError("historical diagnostic output hash mismatch")
        sources.append(bound)
        files["diagnostics/" + name] = path.read_bytes()
    state = original / "joint-diagnostics.state.json"
    sources.append(pin(state))
    files["diagnostics/joint-diagnostics.state.json"] = state.read_bytes()
    files["diagnostics/joint-diagnostics.manifest.json"] = canonical(
        dict(payload, source_bindings=relocated)
    )
    for old_name, new_name, field, target in CONFIGS:
        path = safe_path(ROOT / "configs/platform" / old_name)
        sources.append(pin(path))
        cfg = dict(yaml.safe_load(path.read_text("utf-8")))
        cfg = {
            k: str(safe_path(path.parent / v))
            if isinstance(v, str) and k.endswith(("_config", "_directory"))
            else v
            for k, v in cfg.items()
        }
        cfg[field] = str(root / target)
        files[new_name] = canonical(cfg)
    sources.extend(
        pin(path)
        for path in (
            ROOT / "src/arspectwin/cli.py",
            Path(__file__),
            Path(__file__).with_name("m2_compatible_runtime.py"),
            Path(__file__).resolve().parents[3] / "workflows/m2_archive_compatibility.py",
            Path(__file__).resolve().parents[3] / "scripts/legacy/Start-ArSpecTwin-M2-Unified.ps1",
        )
    )
    return files, merge_sources(sources)


def _receipt(files: dict[str, bytes], sources: list[dict[str, Any]]) -> dict[str, Any]:
    value = dict(
        schema="arspectwin.m2-archive-source-location/1.0.0",
        policy="F2b-G1",
        original_manifest_sha256=DIAGNOSTIC_SHA,
        original_cli_sha256=LEGACY_SHA,
        scientific_revalidation=False,
        source_bindings=sources,
        output_hashes={
            name: "sha256:" + hashlib.sha256(data).hexdigest() for name, data in files.items()
        },
    )
    return dict(value, content_sha256=digest(value))


def build(directory: str | Path, *, reports_root: Path | None = None) -> dict[str, Any]:
    root = safe_path(Path(directory))
    reports = ROOT / "reports" if reports_root is None else reports_root
    safe_output(root, [(reports / DIAGNOSTICS).resolve(), (reports / SNAPSHOT).parent.resolve()])
    files, sources = _plan(root, reports_root=reports)
    root.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    with (root / MANIFEST).open("xb") as stream:
        stream.write(canonical(_receipt(files, sources)))
    return inspect(root)


def inspect(directory: str | Path, *, reports_root: Path | None = None) -> dict[str, Any]:
    root = safe_path(Path(directory))
    files, sources = _plan(root, reports_root=reports_root)
    receipt = _receipt(files, sources)
    if read_json(root / MANIFEST) != receipt:
        raise ValueError("compatibility receipt differs from the permitted derivative")
    outputs = [
        dict(role="compatibility_output", path=str(root / n), sha256=h)
        for n, h in receipt["output_hashes"].items()
    ]
    for row in outputs:
        safe_path(Path(row["path"]))
    bound = merge_sources([*sources, *outputs, pin(root / MANIFEST)])
    check_sources(bound)
    return dict(
        status="verified_historical_source_location_compatibility",
        policy="F2b-G1",
        scientific_revalidation=False,
        directory=str(root),
        archive_config=str(root / "archive.json"),
        sources=bound,
    )
