"""Regenerate local console launchers offline and preserve their original bytes."""

from __future__ import annotations

import importlib
import importlib.metadata
import json
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

from workflows.copy_project_workspace import no_links
from workflows.localize_workspace import canonical, checksum


def finish_aliases() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence = root / "migrations/20261008_full_v0.1.0"
    output = evidence / "runtime-aliases.json"
    if output.exists():
        raise FileExistsError("new alias receipt required")
    maker = importlib.import_module("pip._vendor.distlib.scripts").ScriptMaker(
        None, str(root / ".venv/Scripts")
    )
    maker.executable, maker.variants, maker.clobber = (
        str(root / ".venv/Scripts/python.exe"),
        {""},
        True,
    )
    if not callable(getattr(importlib.import_module("pytest"), "console_main", None)):
        raise ValueError("local pytest console API missing")
    generated = []
    for name in ("pytest", "py.test"):
        generated.extend(maker.make(name + " = pytest:console_main"))
    output.write_bytes(
        canonical(dict(status="relocated", files=generated, no_install_or_network=True)) + b"\n"
    )
    print("Local pytest aliases regenerated; no installation or network.")


def main() -> None:
    if sys.argv[1:] == ["--finish-aliases"]:
        finish_aliases()
        return
    root = Path(__file__).resolve().parents[1]
    evidence = root / "migrations/20261008_full_v0.1.0"
    record = evidence / "runtime-relocation.json"
    if record.exists():
        raise FileExistsError("runtime relocation is not automatically replayed")
    index = json.loads((evidence / "import-index.json").read_bytes())
    old = index["original_identity"].replace("/", "\\")
    scripts = root / ".venv/Scripts"
    no_links(scripts)
    original_files = [p for p in scripts.iterdir() if p.is_file()]
    original_files.extend(
        [
            root / ".venv/pyvenv.cfg",
            root / ".venv/Lib/site-packages/arspectwin-0.1.0.dist-info/direct_url.json",
        ]
    )
    with zipfile.ZipFile(
        evidence / "pre-runtime-relocation.zip", "x", zipfile.ZIP_DEFLATED
    ) as archive:
        for path in original_files:
            no_links(path)
            archive.writestr(path.relative_to(root).as_posix(), path.read_bytes())
    before = {p: checksum(p.read_bytes()) for p in original_files}
    distlib = importlib.import_module("pip._vendor.distlib.scripts")
    maker = distlib.ScriptMaker(None, str(scripts))
    maker.executable = str(root / ".venv/Scripts/python.exe")
    maker.variants = {""}
    maker.clobber = True
    specifications = {}
    for distribution in importlib.metadata.distributions():
        for entry in distribution.entry_points:
            if entry.group == "console_scripts":
                specifications[entry.name] = entry.value
    # Preserve installed version aliases, but bind every generated shim to the local interpreter.
    if "pip" in specifications:
        for alias in ("pip3", f"pip{sys.version_info.major}.{sys.version_info.minor}"):
            specifications[alias] = specifications["pip"]
    generated = []
    for name, value in sorted(specifications.items()):
        if not name or any(c in name for c in "/\\:"):
            raise ValueError("bounded console script name required")
        generated.extend(maker.make(f"{name} = {value}"))
    for path in original_files:
        if path.suffix.lower() not in {".cfg", ".bat", ".ps1", ".fish", ".json", ""}:
            continue
        try:
            body = path.read_text("utf-8")
        except UnicodeDecodeError:
            continue
        if path.name == "direct_url.json":
            metadata = json.loads(body)
            if old.casefold() in unquote(metadata["url"]).replace("/", "\\").casefold():
                metadata["url"] = root.as_uri()
                body = canonical(metadata).decode("utf-8")
        else:
            body = body.replace(old, str(root)).replace(old.replace("\\", "/"), root.as_posix())
        path.write_text(body, encoding="utf-8")
    unresolved = []
    for path in scripts.iterdir():
        if path.is_file():
            launcher_body = path.read_bytes()
            if (
                old.encode("utf-8") in launcher_body
                or old.replace("\\", "/").encode("utf-8") in launcher_body
            ):
                unresolved.append(path.name)
    result = dict(
        status="relocated" if not unresolved else "retained_launcher_limits",
        local_python=str(root / ".venv/Scripts/python.exe"),
        generated_console_files=len(generated),
        unresolved_old_root_scripts=unresolved,
        original_directory_accessed=False,
        network_or_installation_requested=False,
        changed_files=[
            dict(path=str(p.relative_to(root)), before=sha, after=checksum(p.read_bytes()))
            for p, sha in before.items()
            if checksum(p.read_bytes()) != sha
        ],
    )
    record.write_bytes(canonical(result) + b"\n")
    print(canonical(result).decode("utf-8"))


if __name__ == "__main__":
    main()
