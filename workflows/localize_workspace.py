"""Import path-bound research metadata locally, retaining the pre-import byte snapshot.

Numerical payloads are not regenerated. Historical outcomes are imported, not rerun.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any

import yaml

from workflows.copy_project_workspace import SKIP_DIRS, no_links

HASH = re.compile(r"(?<![0-9a-f])(?:sha256:)?[0-9a-f]{64}(?![0-9a-f])")
TEXT = {".json", ".yaml", ".yml", ".csv", ".html", ".md", ".svg", ".txt"}


def checksum(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def collect(root: Path) -> list[Path]:
    no_links(root)
    files = []
    for base, dirs, names in os.walk(root, followlinks=False):
        parent = Path(base)
        dirs[:] = [
            d
            for d in dirs
            if d not in SKIP_DIRS | {".venv", "migrations"} and not d.startswith("pytest-")
        ]
        for name in dirs:
            path = parent / name
            if path.is_symlink() or path.is_junction():
                raise ValueError("linked corpus directory refused")
        for name in names:
            path = parent / name
            if name == "AGENTS.md" or path.suffix in {".pyc", ".pyo"}:
                continue
            if path.is_symlink() or path.is_junction():
                raise ValueError("linked corpus file refused")
            files.append(path)
    return sorted(files)


class ImportGraph:
    def __init__(self, root: Path, original_root: str):
        self.root = root.absolute()
        no_links(self.root)
        old = original_root.replace("\\", "/").rstrip("/")
        new = str(self.root).replace("\\", "/").rstrip("/")
        if old.casefold() == new.casefold():
            raise ValueError("distinct historical identity required")
        self.replacements = [(old, new), (old.replace("/", "\\"), new.replace("/", "\\"))]
        self.replacements.append((old.replace("/", "\\\\"), new.replace("/", "\\\\")))
        self.original_root = original_root
        self.rows: dict[str, dict[str, Any]] = {}
        self.groups: dict[str, list[str]] = {}
        self.text: dict[str, tuple[str, Any]] = {}
        self.formats: dict[str, str] = {}
        self.rendered: dict[str, bytes] = {}
        self.new_hashes: dict[str, str] = {}
        self.active: set[str] = set()
        self.changed: list[str] = []
        for path in collect(self.root):
            relative = path.relative_to(self.root).as_posix()
            body = path.read_bytes()
            old_hash = checksum(body)
            self.rows[relative] = dict(sha256=old_hash, size_bytes=len(body))
            self.groups.setdefault(old_hash, []).append(relative)
            if path.suffix.lower() in TEXT:
                try:
                    text = body.decode("utf-8-sig")
                    try:
                        value = json.loads(text)
                        mode = "json"
                    except ValueError:
                        if path.suffix.lower() in {".yaml", ".yml"}:
                            value, mode = yaml.safe_load(text), "yaml"
                        else:
                            value, mode = text, "text"
                    self.text[relative] = (text, value)
                    self.formats[relative] = mode
                except (UnicodeDecodeError, ValueError, yaml.YAMLError):
                    pass

    def replace_paths(self, text: str) -> str:
        for old, new in self.replacements:
            text = text.replace(old, new)
        return text

    def hash_value(self, value: str) -> str:
        prefixed = value if value.startswith("sha256:") else "sha256:" + value
        if prefixed not in self.groups:
            return value
        candidates = self.groups[prefixed]
        changed = {self.render(p) for p in candidates}
        if len(changed) != 1:
            raise ValueError(
                "identical original bytes must import consistently: " + str(candidates)
            )
        result = self.new_hashes[candidates[0]]
        return result if value.startswith("sha256:") else result.removeprefix("sha256:")

    def transform(self, value: Any) -> Any:
        if isinstance(value, str):
            return HASH.sub(lambda match: self.hash_value(match.group()), self.replace_paths(value))
        if isinstance(value, list):
            return [self.transform(v) for v in value]
        if isinstance(value, dict):
            result = {self.replace_paths(str(k)): self.transform(v) for k, v in value.items()}
            if len(result) != len(value):
                raise ValueError("imported mapping keys collide")
            if "size_bytes" in value and value.get("sha256") in self.groups:
                target = self.groups[value["sha256"]][0]
                self.render(target)
                result["size_bytes"] = (
                    len(self.rendered[target])
                    if target in self.rendered
                    else self.rows[target]["size_bytes"]
                )
            if "content_sha256" in value:
                old_content = {k: v for k, v in value.items() if k != "content_sha256"}
                if value["content_sha256"] == checksum(canonical(old_content)):
                    result["content_sha256"] = checksum(
                        canonical({k: v for k, v in result.items() if k != "content_sha256"})
                    )
            return result
        return value

    def render(self, relative: str) -> str:
        if relative in self.new_hashes:
            return self.new_hashes[relative]
        if relative in self.active:
            raise ValueError("file-hash dependency cycle: " + relative)
        self.active.add(relative)
        row = self.rows[relative]
        if relative not in self.text:
            result = row["sha256"]
        else:
            text, value = self.text[relative]
            transformed = self.transform(value)
            if transformed == value:
                result = row["sha256"]
            else:
                mode = self.formats[relative]
                if mode == "json":
                    body = canonical(transformed) + b"\n"
                elif mode == "yaml":
                    body = yaml.safe_dump(transformed, allow_unicode=True, sort_keys=False).encode(
                        "utf-8"
                    )
                else:
                    body = str(transformed).encode("utf-8")
                self.rendered[relative] = body
                self.changed.append(relative)
                result = checksum(body)
        self.active.remove(relative)
        self.new_hashes[relative] = result
        return str(result)

    def prepare(self) -> None:
        for relative in self.rows:
            self.render(relative)

    def publish(self, evidence: Path) -> dict[str, Any]:
        evidence = evidence.absolute()
        no_links(evidence)
        if not evidence.is_relative_to(self.root / "migrations") or evidence.exists():
            raise ValueError("fresh evidence directory inside workspace migrations required")
        self.prepare()  # Resolve every dependency before changing a single corpus file.
        evidence.mkdir(parents=True, exist_ok=False)
        snapshot = evidence / "pre-import-corpus.zip"
        index: dict[str, Any] = dict(
            schema_version="1.0.0",
            status="snapshotting",
            original_identity=self.original_root,
            destination_root=str(self.root),
            scientific_runs=0,
            historical_outcomes="imported_recorded_outcomes__not_reexecuted",
            files=[],
            original_directory_read=False,
            changed_metadata_files=len(self.rendered),
            numerical_payloads_recomputed=False,
        )
        try:
            with zipfile.ZipFile(
                snapshot, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1
            ) as archive:
                for relative, row in self.rows.items():
                    body = (self.root / relative).read_bytes()
                    if checksum(body) != row["sha256"]:
                        raise ValueError("workspace changed during import: " + relative)
                    archive.writestr(relative, body)
                    index["files"].append(
                        dict(
                            relative_path=relative,
                            original_sha256=row["sha256"],
                            local_sha256=self.new_hashes[relative],
                            size_bytes=row["size_bytes"],
                        )
                    )
            # Preserve a verified byte snapshot before replacing any local metadata.
            with zipfile.ZipFile(snapshot) as archive:
                for relative, row in self.rows.items():
                    if checksum(archive.read(relative)) != row["sha256"]:
                        raise ValueError("pre-import snapshot verification failed")
            written = []
            try:
                for relative, body in self.rendered.items():
                    target = self.root / relative
                    no_links(target)
                    if checksum(target.read_bytes()) != self.rows[relative]["sha256"]:
                        raise ValueError("local publication conflict: " + relative)
                    pending = evidence / "publication.pending"
                    pending.write_bytes(body)
                    pending.replace(target)
                    written.append(relative)
            except BaseException:
                with zipfile.ZipFile(snapshot) as archive:
                    for relative in reversed(written):
                        target = self.root / relative
                        if checksum(target.read_bytes()) != self.new_hashes[relative]:
                            raise ValueError(
                                "rollback conflict; snapshot retained: " + relative
                            ) from None
                        target.write_bytes(archive.read(relative))
                raise
            index["status"] = "metadata_imported_not_scientifically_reexecuted"
            index["snapshot_sha256"] = checksum(snapshot.read_bytes())
        except BaseException as error:
            index.update(
                status="failed_retained", error=dict(type=type(error).__name__, message=str(error))
            )
            raise
        finally:
            (evidence / "import-index.json").write_bytes(canonical(index) + b"\n")
        return index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_identity")
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--publish", type=Path)
    args = parser.parse_args()
    graph = ImportGraph(args.workspace, args.original_identity)
    graph.prepare()
    print(
        json.dumps(
            dict(
                files=len(graph.rows),
                changed_metadata_files=len(graph.rendered),
                numerical_payloads_recomputed=False,
            ),
            ensure_ascii=False,
        ),
        flush=True,
    )
    if args.publish:
        result = graph.publish(args.publish)
        print(result["status"], flush=True)


if __name__ == "__main__":
    main()
