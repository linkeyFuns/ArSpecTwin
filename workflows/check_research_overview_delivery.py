"""One finite loopback delivery audit; no fitting, array decoding or report rendering."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import yaml

from arspectwin.platform.m1_research_overview import (
    DEFAULT_CONFIG,
    SPECS,
    OverviewConfig,
    byte_hash,
    canonical,
    local_file,
    no_links,
)


def audit(origin: str, output: Path, workspace: Path) -> dict[str, object]:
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
        raise ValueError("explicit 127.0.0.1 HTTP origin required")
    origin = origin.rstrip("/")
    no_links(output.absolute())
    output = output.resolve()
    if not output.is_relative_to(workspace / "reports") or output.exists():
        raise ValueError("new evidence directory within workspace/reports required")
    config_path = local_file(workspace / DEFAULT_CONFIG, workspace)
    config_bytes = config_path.read_bytes()
    cfg = OverviewConfig.model_validate(yaml.safe_load(config_bytes))
    expected: dict[tuple[str, str], str] = {}
    source_paths: dict[Path, str] = {}
    roots: dict[str, Path] = {}
    for r in cfg.reports:
        root = (config_path.parent / r.directory).resolve()
        roots[r.key] = root
        manifest_path = local_file(root / SPECS[r.family]["manifest"], workspace)
        raw = manifest_path.read_bytes()
        if byte_hash(raw) != r.manifest_sha256:
            raise ValueError("registered manifest changed before delivery")
        m = json.loads(raw)
        for s in m["source_bindings"]:
            p = local_file(Path(s["path"]), workspace)
            if p in source_paths and source_paths[p] != s["sha256"]:
                raise ValueError("conflicting source hashes")
            source_paths[p] = s["sha256"]
        for p in root.iterdir():
            expected[(r.key, p.name)] = byte_hash(local_file(p, workspace).read_bytes())
    started = perf_counter()
    client = build_opener(ProxyHandler({}))

    def get(route: str) -> tuple[bytes, dict[str, str]]:
        with client.open(origin + route, timeout=60) as response:
            if not response.geturl().startswith(origin + "/"):
                raise ValueError("unexpected redirect")
            return response.read(), dict(response.headers)

    raw_catalog, _ = get("/api/catalog")
    catalog = json.loads(raw_catalog)
    if (
        catalog["config_sha256"] != byte_hash(config_bytes)
        or catalog["unique_source_files"] != len(source_paths)
        or any(
            catalog[k] != 0 for k in ("scientific_calls", "array_decodes", "report_regenerations")
        )
        or {r["key"] for r in catalog["reports"]} != {r.key for r in cfg.reports}
    ):
        raise ValueError("actual catalogue differs from registered read-only story")
    delivered = []
    for r in catalog["reports"]:
        registered = next(item for item in cfg.reports if item.key == r["key"])
        if r["manifest_sha256"] != registered.manifest_sha256 or r["family"] != registered.family:
            raise ValueError("actual report identity differs from registration")
        for d in r["downloads"]:
            pair = (r["key"], d["name"])
            route = f"/saved-research/{catalog['snapshot_id']}/{r['key']}/{d['name']}"
            if pair not in expected or d["url"] != route:
                raise ValueError("unregistered actual delivery route")
            body, headers = get(route)
            actual = byte_hash(body)
            if (
                actual != expected[pair]
                or actual != d["sha256"]
                or headers.get("X-ArSpec-Content-SHA256") != actual
                or headers.get("Cache-Control") != "no-store"
            ):
                raise ValueError("delivered bytes/header differ from frozen original")
            delivered.append(dict(key=pair[0], name=pair[1], sha256=actual, bytes=len(body)))
    if len(delivered) != len(expected) or {(r["key"], r["name"]) for r in delivered} != set(
        expected
    ):
        raise ValueError("incomplete delivery inventory")
    after = {
        (key, p.name): byte_hash(local_file(p, workspace).read_bytes())
        for key, root in roots.items()
        for p in root.iterdir()
    }
    if after != expected or config_path.read_bytes() != config_bytes:
        raise ValueError("original reports/registration changed during audit")
    code_paths = [
        workspace / "src/arspectwin/platform/m1_research_overview.py",
        workspace / "src/arspectwin/platform/m1_research_overview_assets.py",
        workspace / "workflows/serve_research_overview.py",
        Path(__file__).resolve(),
        config_path,
    ]
    receipt: dict[str, object] = dict(
        stage=143,
        status="http_original_byte_delivery_verified",
        origin=origin,
        verified_at=datetime.now(UTC).isoformat(),
        duration_s=perf_counter() - started,
        snapshot_id=catalog["snapshot_id"],
        reports=len(cfg.reports),
        figures=sum(len(r["figures"]) for r in catalog["reports"]),
        delivered_artifacts=len(delivered),
        unique_source_files=len(source_paths),
        scientific_calls=0,
        array_decodes=0,
        report_regenerations=0,
        preserved_report_files=len(after),
        artifacts=delivered,
        code_bindings=[dict(path=str(p), sha256=byte_hash(p.read_bytes())) for p in code_paths],
        browser_review="separate browser-review.json; not inferred from HTTP checks",
        source_policy="server rehashes all deduplicated sources per catalogue GET; "
        "artifact GETs deliver pinned original-byte snapshots, not current disk",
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
