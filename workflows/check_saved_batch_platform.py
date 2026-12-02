"""Finite GET-only delivery check; original bytes and science inventories stay intact."""

from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import yaml

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m1_saved_comparison import DOWNLOADS
from arspectwin.platform.m1_scenario_browser import ScenarioBrowserConfig
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.serve_migrated_workspace import local_entries


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise ValueError("redirects not admitted in loopback delivery check")


class ChildLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = dict(attrs).get("href")
        if tag == "a" and href and "/runs/" in href:
            self.links.append(href)


def check(origin: str, directory: Path, session: Path) -> dict[str, Any]:
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or not parsed.port
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("explicit HTTP loopback origin required")
    origin = f"http://127.0.0.1:{parsed.port}"
    config = Path(local_entries()["scenarios"]["config_path"])
    cfg = ScenarioBrowserConfig.model_validate(yaml.safe_load(config.read_bytes()))
    reports = {r.comparison_key: (config.parent / r.directory).resolve() for r in cfg.comparisons}
    archives = {r.archive_key: (config.parent / r.directory).resolve() for r in cfg.archives}
    no_links(session)
    session = session.resolve()
    protected = [*reports.values(), *archives.values(), session]
    for root in reports.values():
        protected.append(Path(read_json(root / "comparison-summary.json")["batch_directory"]))
    no_links(directory)
    safe_output(directory.resolve(), protected)
    # Record complete batch/report inventory plus old archive state pins, not a replay
    # of all historical scientific audits. No NPZ is decoded.
    paths: set[Path] = set()
    for root in reports.values():
        batch = Path(read_json(root / "comparison-summary.json")["batch_directory"])
        paths.update(p for p in batch.rglob("*") if p.is_file())
        paths.update(p for p in root.iterdir() if p.is_file())
    paths.update(root / "scenario-pipeline.state.json" for root in archives.values())
    paths.update((config, session / "session.inputs.json"))

    def snapshot() -> dict[str, str]:
        for path in paths:
            no_links(path)
        return {str(path): pin(path)["sha256"] for path in sorted(paths)}

    before = snapshot()
    opener = build_opener(NoRedirect())

    def get(url: str) -> bytes:
        if not url.startswith(origin + "/"):
            raise ValueError("same-origin saved report URL required")
        with opener.open(url, timeout=45) as response:
            if response.status != 200:
                raise ValueError("GET delivery failed")
            return bytes(response.read())

    import json

    catalog = json.loads(get(origin + "/api/catalog"))
    if catalog["browser_id"] != cfg.browser_id or catalog["tasks"] or catalog["busy"]:
        raise ValueError("matching idle catalogue with zero session tasks required")
    if (
        {r["task_key"] for r in catalog["archives"]} != set(archives)
        or {r["comparison_key"] for r in catalog["comparisons"]} != set(reports)
        or any(r["can_run"] for r in catalog["archives"] + catalog["comparisons"])
    ):
        raise ValueError("registered read-only archive/comparison catalogue required")
    transferred: list[dict[str, str]] = []
    for row in catalog["comparisons"]:
        root = reports[row["comparison_key"]]
        for name, route in row["reports"].items():
            if name not in DOWNLOADS or route != f"/saved-reports/{root.name}/{name}":
                raise ValueError("exact allowlisted comparison URL required")
            body = get(origin + route)
            if body != (root / name).read_bytes():
                raise ValueError("saved report transfer bytes differ")
            transferred.append(dict(url=route, sha256="sha256:" + hashlib.sha256(body).hexdigest()))
            if name not in {"index.zh.html", "index.en.html"}:
                continue
            parser = ChildLinks()
            parser.feed(body.decode("utf-8"))
            language = "zh" if name == "index.zh.html" else "en"
            for href in parser.links:
                url = urljoin(origin + route, href)
                body = get(url)
                candidates = [
                    archives[k] / "review" / f"index.{language}.html" for k in row["archive_keys"]
                ]
                expected = [p for p in candidates if p.parent.parent.name in href]
                if len(expected) != 1 or body != expected[0].read_bytes():
                    raise ValueError("original child-link transfer mismatch")
                transferred.append(
                    dict(
                        url=urlsplit(url).path, sha256="sha256:" + hashlib.sha256(body).hexdigest()
                    )
                )
    if before != snapshot():
        raise ValueError("scientific inventory changed during GET-only check")
    session_inputs = read_json(session / "session.inputs.json")
    if (
        session_inputs["startup_execution_requested"]
        or any((session / "runs").iterdir())
        or any((session / "records").iterdir())
    ):
        raise ValueError("session must remain science-free and empty")
    result = dict(
        schema_version="1.0.0",
        status="verified_saved_only_platform_delivery",
        origin=origin,
        config_binding=pin(config),
        verifier_binding=pin(Path(__file__)),
        source_binding_count=catalog["source_binding_count"],
        archive_count=len(catalog["archives"]),
        comparison_count=len(catalog["comparisons"]),
        session_task_count=0,
        scientific_calls=0,
        array_decodes=0,
        report_renders=0,
        automatic_retry=False,
        automatic_resume=False,
        scientific_inventory_unchanged=True,
        inventory_bindings=before,
        transferred_files=transferred,
    )
    directory.mkdir(parents=True, exist_ok=False)
    atomic_json(directory / "delivery-receipt.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--session-directory", required=True, type=Path)
    args = parser.parse_args()
    result = check(args.origin, args.directory, args.session_directory)
    print(f"Verified {len(result['transferred_files'])} original-byte transfers; science calls: 0")


if __name__ == "__main__":
    main()
