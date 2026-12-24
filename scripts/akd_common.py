"""Shared helpers for the AKD-01..AKD-07 atomic-data research closure."""

from __future__ import annotations

import csv
import hashlib
import json
import secrets
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "outputs" / "akd01-akd07" / "runs"


def new_run_dir(milestone: str, run_id: str | None = None) -> tuple[str, Path]:
    if run_id is None:
        run_id = secrets.token_hex(6)
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be a 12-character lowercase hex ID")
    directory = OUT_ROOT / f"{milestone.lower()}-{run_id}" if milestone else OUT_ROOT / run_id
    if directory.exists():
        raise FileExistsError(f"run directory already exists: {directory}")
    directory.mkdir(parents=True)
    return run_id, directory


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing to write empty CSV: {path}")
    columns = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in rows:
            missing = [key for key in columns if key not in row]
            if missing:
                raise ValueError(f"missing CSV keys {missing} in {path}")
            writer.writerow([_cell(row[key]) for key in columns])


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )


def write_yaml(path: Path, payload: Any) -> None:
    path.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, default_flow_style=False),
        encoding="utf-8", newline="\n",
    )


def configuration_parity(configuration: str | None) -> str:
    if not configuration:
        return "unknown"
    text = configuration.replace(" ", "")
    odd = 0
    index = 0
    while index < len(text):
        if text[index] in "spdf":
            orbital = text[index]
            index += 1
            digits = ""
            while index < len(text) and text[index].isdigit():
                digits += text[index]
                index += 1
            count = int(digits) if digits else 1
            if orbital in {"p", "f"} and count % 2:
                odd += 1
        else:
            index += 1
    return "odd" if odd % 2 else "even"
