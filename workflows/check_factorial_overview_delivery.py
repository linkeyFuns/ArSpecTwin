"""Finite original-byte HTTP audit for six saved research families; no science."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from arspectwin.platform import m1_factorial_overview as overview
from arspectwin.platform.m1_research_overview import byte_hash, canonical, local_file, no_links


def audit(origin: str, output: Path, workspace: Path) -> dict[str, Any]:
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or not parsed.port
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
    ):
        raise ValueError("explicit loopback HTTP origin required")
    origin = origin.rstrip("/")
    no_links(output.absolute())
    output = output.resolve()
    if not output.is_relative_to(workspace / "reports") or output.exists():
        raise ValueError("fresh evidence directory inside workspace/reports required")
    started = perf_counter()
    config = workspace / overview.DEFAULT_CONFIG
    app = overview.ResearchOverview(config, workspace=workspace)
    expected = {pair: byte_hash(body) for pair, body in app.bodies.items()}
    client = build_opener(ProxyHandler({}))

    def get(route: str) -> tuple[bytes, dict[str, str]]:
        with client.open(origin + route, timeout=60) as response:
            if not response.geturl().startswith(origin + "/"):
                raise ValueError("unexpected redirect")
            return response.read(), dict(response.headers)

    raw_catalog, _ = get("/api/catalog")
    catalog = json.loads(raw_catalog)
    if (
        catalog["snapshot_id"] != app.snapshot_id
        or catalog["config_sha256"] != byte_hash(config.read_bytes())
        or len(catalog["reports"]) != 6
        or any(
            catalog[k] != 0 for k in ("scientific_calls", "array_decodes", "report_regenerations")
        )
    ):
        raise ValueError("HTTP catalog differs from local verified snapshot")
    delivered = []
    for report in catalog["reports"]:
        for download in report["downloads"]:
            pair = (report["key"], download["name"])
            route = f"/saved-research/{catalog['snapshot_id']}/{pair[0]}/{pair[1]}"
            if pair not in expected or download["url"] != route:
                raise ValueError("unregistered HTTP artifact")
            body, headers = get(route)
            actual = byte_hash(body)
            if (
                actual != expected[pair]
                or actual != download["sha256"]
                or headers.get("X-ArSpec-Content-SHA256") != actual
                or headers.get("Cache-Control") != "no-store"
            ):
                raise ValueError("original bytes/integrity headers mismatch")
            delivered.append(dict(key=pair[0], name=pair[1], sha256=actual, bytes=len(body)))
    if len(delivered) != len(expected) or {(d["key"], d["name"]) for d in delivered} != set(
        expected
    ):
        raise ValueError("incomplete HTTP inventory")
    app.refresh()
    if expected != {pair: byte_hash(body) for pair, body in app.bodies.items()}:
        raise ValueError("saved reports changed during delivery")
    code_paths = [
        config,
        workspace / "scripts/legacy/Start-ArSpecTwin-Research-Complete.ps1",
        workspace / "src/arspectwin/platform/m1_factorial_overview.py",
        workspace / "src/arspectwin/platform/m1_factorial_overview_assets.py",
        workspace / "workflows/serve_factorial_overview.py",
        Path(__file__).resolve(),
        app.legacy.path,
        workspace / "src/arspectwin/platform/m1_research_overview.py",
        workspace / "src/arspectwin/platform/m1_research_overview_assets.py",
    ]
    receipt = dict(
        stage=145,
        status="http_original_byte_delivery_verified",
        origin=origin,
        verified_at=datetime.now(UTC).isoformat(),
        duration_s=perf_counter() - started,
        snapshot_id=catalog["snapshot_id"],
        reports=6,
        figures=sum(len(r["figures"]) for r in catalog["reports"]),
        delivered_artifacts=len(delivered),
        unique_source_files=catalog["unique_source_files"],
        scientific_calls=0,
        array_decodes=0,
        report_regenerations=0,
        preserved_report_files=len(expected),
        artifacts=delivered,
        factorial_saved_section_rows=[len(s["rows"]) for s in catalog["reports"][-1]["sections"]],
        code_bindings=[
            dict(path=str(local_file(p, workspace)), sha256=byte_hash(p.read_bytes()))
            for p in code_paths
        ],
        browser_review="Separate receipt; not inferred from HTTP delivery",
        source_policy="Startup/manual refresh checks sources; "
        "downloads use verified original-byte snapshots",
    )
    output.mkdir(parents=True, exist_ok=False)
    for name, data in (("execution-receipt.json", receipt), ("catalog-snapshot.json", catalog)):
        with (output / name).open("xb") as stream:
            stream.write(canonical(data))
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[1]
    result = audit(args.origin, workspace / args.output_directory, workspace)
    print(json.dumps({k: v for k, v in result.items() if k not in ("artifacts", "code_bindings")}))


if __name__ == "__main__":
    main()
