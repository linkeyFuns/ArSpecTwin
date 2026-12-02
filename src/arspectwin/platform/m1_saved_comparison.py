"""Read-only adapter for sealed batch reports; never loads arrays or runs science."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from pydantic import Field

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.schemas import StrictModel

MANIFEST = "batch-comparison.manifest.json"

FIGURES = (
    "reference-spectra",
    "matched-recovery-errors",
    "paired-cost-differences",
    "temperature-response",
)
DOWNLOADS = frozenset(
    (
        MANIFEST,
        "comparison-summary.json",
        "point-summary.csv",
        "recovery-rows.csv",
        "paired-costs.csv",
        "temperature-response.csv",
        "index.zh.html",
        "index.en.html",
        "results.zh.md",
        "results.en.md",
        *(f"{name}.{suffix}" for name in FIGURES for suffix in ("png", "svg")),
    )
)


class Comparison(StrictModel):
    comparison_key: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    directory: Path
    manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    archive_keys: tuple[str, ...] = Field(min_length=1, max_length=8)


class SavedComparison:
    def __init__(self, registration: Comparison, base: Path, archives: dict[str, Path]):
        raw = base / registration.directory
        no_links(raw)
        self.root = raw.resolve()
        self.registration = registration
        self.expected = registration.manifest_sha256
        self.key = registration.comparison_key
        manifest, summary = self.verify()
        batch = Path(summary["batch_directory"])
        no_links(batch)
        batch = batch.resolve()
        # The original HTML uses sibling-directory links. Only exact registered aliases
        # are mounted; this is not a directory server or a rewritten scientific report.
        if batch.parent != self.root.parent:
            raise ValueError("saved comparison and batch must share a report parent")
        children = summary["batch_summary"]["children"]
        if len(set(registration.archive_keys)) != len(registration.archive_keys):
            raise ValueError("duplicate comparison archive registration")
        selected = {key: archives[key] for key in registration.archive_keys}
        expected_roots = {batch / "runs" / c["recipe_id"] for c in children}
        if set(selected.values()) != expected_roots:
            raise ValueError("comparison children must match registered terminal archives")
        sources = {r["path"]: r["sha256"] for r in manifest["source_bindings"]}
        for child in children:
            path = batch / "runs" / child["recipe_id"] / "scenario-pipeline.inputs.json"
            if sources.get(str(path)) != child["inputs_sha256"]:
                raise ValueError("comparison child input identity mismatch")
        self.archive_keys = selected
        self.sources = [
            *manifest["source_bindings"],
            pin(self.root / MANIFEST),
            *(pin(self.root / name) for name in manifest["output_hashes"]),
        ]

    def verify(self) -> tuple[dict[str, Any], dict[str, Any]]:
        # The batch coordinator itself imports preview_recipe from the task entry.
        # Delay the saved-only inspector import until that entry is initialized.
        from arspectwin.simulate.m1_scenario_batch_report import inspect_comparison

        if pin(self.root / MANIFEST)["sha256"] != self.expected:
            raise ValueError("registered comparison manifest hash mismatch")
        manifest = inspect_comparison(self.root)
        summary = read_json(self.root / "comparison-summary.json")
        if pin(self.root / MANIFEST)["sha256"] != self.expected:
            raise ValueError("comparison changed while loading")
        return manifest, summary

    def url(self, name: str) -> str:
        return f"/saved-reports/{self.root.name}/{name}"

    def aliases(self, archive_downloads: frozenset[str]) -> dict[str, tuple[str, str]]:
        return {
            "/saved-reports/"
            + os.path.relpath(root, self.root.parent).replace("\\", "/")
            + "/"
            + name: (key, name)
            for key, root in self.archive_keys.items()
            for name in archive_downloads
        }

    def record(self) -> dict[str, Any]:
        manifest, summary = self.verify()
        batch = summary["batch_summary"]
        return dict(
            comparison_key=self.key,
            status="verified_saved_report",
            can_run=False,
            inventory_verified=True,
            metadata_only=True,
            browsing_array_decodes=0,
            browsing_scientific_calls=0,
            saved_report_status=manifest["status"],
            batch_id=batch["batch_id"],
            batch_status=batch["status"],
            source_points=batch["source_points"],
            observation_slots=batch["observation_slots"],
            branch_slots=batch["branch_slots"],
            counters=batch["counters"],
            budget=batch["budget"],
            points=summary["points"],
            fits=summary["fits"],
            pairs=summary["pairs"],
            temperatures=summary["temperatures"],
            widths=summary["widths"],
            reference_exposure_s=summary["reference_exposure_s"],
            noisy_replicates=summary["noisy_replicates"],
            archive_keys=list(self.archive_keys),
            reports={
                name: self.url(name)
                for name in sorted(DOWNLOADS)
                if name == MANIFEST or name in manifest["output_hashes"]
            },
        )

    def artifact(self, name: str) -> bytes:
        if name not in DOWNLOADS:
            raise ValueError("allowlisted saved comparison file required")
        manifest, _ = self.verify()
        expected = self.expected if name == MANIFEST else manifest["output_hashes"][name]
        path = self.root / name
        no_links(path)
        body = path.read_bytes()
        if "sha256:" + hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("comparison bytes changed while reading")
        return body
