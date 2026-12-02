"""Read six registered direct forwards; never average, solve or interpolate."""

import csv
from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_inversion import Report
from arspectwin.platform.m2_saved_mixing import POLICIES

ROOT = Path(__file__).resolve().parents[3]
TEMPERATURES = ("2.25", "2.5", "2.75")
REPORTS = {
    "center": Report(
        "reports/m2_te2p5_forward_20261025_v0.1.1",
        "te2p5.manifest.json",
        "sha256:31873e8712266f761462abda82a14118f3dcd8f0e6b7e407b641e49a64d53aac",
        ("te2p5.png",),
    ),
    "neighbors": Report(
        "reports/m2_local_temperature_nodes_20261026_v0.1.1",
        "local-nodes.manifest.json",
        "sha256:d487075c8cc8eeda50c4c630ec41f1c1a7a4adb3902ae5c0ad888aecf4494f7b",
        ("local-nodes.png",),
    ),
}


class SavedTemperatureNodes:
    def __init__(self, project_root: Path | None = None):
        root = (project_root or ROOT).resolve()
        sources = [pin(Path(__file__))]
        self.artifacts: dict[str, Path] = {}
        self.identities: dict[str, str] = {}
        self.views: dict[tuple[str, str], dict[str, Any]] = {}
        for key, spec in REPORTS.items():
            directory = safe_path(root / spec.directory)
            manifest = safe_path(directory / spec.manifest)
            value = read_json(manifest)
            if (
                value.get("status") != "completed"
                or value.get("error") is not None
                or value.get("content_sha256") != spec.content_sha256
                or digest({k: v for k, v in value.items() if k != "content_sha256"})
                != spec.content_sha256
            ):
                raise ValueError("registered completed direct-forward report required")
            self.identities[key] = spec.content_sha256
            sources.extend([pin(manifest), *value["source_bindings"]])
            for name, expected in value["output_hashes"].items():
                path = safe_path(directory / name)
                if Path(name).name != name or not path.is_relative_to(directory):
                    raise ValueError("saved-node output escape")
                sources.append(dict(path=str(path), sha256=expected, role="saved_node_output"))
            # No raw cross-section tables or rate inventories are exported by this page.
            archive = "spectra.npz" if key == "center" else "nodes.npz"
            for name in ("request.snapshot.json", "lines.csv", archive, *spec.figures):
                if name not in value["output_hashes"]:
                    raise ValueError("registered forward export missing")
                self.artifacts[key + "--" + name] = directory / name
            self.artifacts[key + "--manifest.json"] = manifest
        self.sources = merge_sources(sources)
        self.check()
        for key, spec in REPORTS.items():
            directory = root / spec.directory
            request = read_json(directory / "request.snapshot.json")
            with (directory / "lines.csv").open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            summaries = read_json(directory / spec.manifest)[
                "summary" if key == "center" else "forward_summary"
            ]
            with np.load(
                directory / ("spectra.npz" if key == "center" else "nodes.npz"), allow_pickle=False
            ) as arrays:
                for temperature in ("2.5",) if key == "center" else ("2.25", "2.75"):
                    ti = (
                        None
                        if key == "center"
                        else list(arrays["temperature_eV"]).index(float(temperature))
                    )
                    for policy in POLICIES:
                        pi = list(arrays["onset_policies"]).index(policy)
                        counts = (
                            arrays["expected_linear_counts"][pi]
                            if ti is None
                            else arrays["expected_linear_counts"][ti, pi]
                        )
                        wavelengths = arrays["pixel_centers_m"] * 1e9
                        if (
                            counts.shape != (8192,)
                            or wavelengths.shape != counts.shape
                            or not np.isfinite(counts).all()
                            or not np.isfinite(wavelengths).all()
                            or (counts < 0).any()
                            or not (np.diff(wavelengths) > 0).all()
                        ):
                            raise ValueError("finite registered detector spectrum required")
                        lines = [
                            r
                            for r in rows
                            if r["onset_policy"] == policy
                            and float(r.get("temperature_eV", "2.5")) == float(temperature)
                        ]
                        if len(lines) != 29 or len({r["transition_id"] for r in lines}) != 29:
                            raise ValueError("29 unique saved optical branches required")
                        summary = next(
                            r
                            for r in summaries
                            if r["onset_policy"] == policy
                            and r["temperature_eV"] == float(temperature)
                        )
                        self.views[temperature, policy] = dict(
                            temperature_eV=float(temperature),
                            policy=policy,
                            report=key,
                            request=request,
                            summary=summary,
                            lines=lines,
                            wavelength_nm=wavelengths.tolist(),
                            counts=counts.tolist(),
                        )

    def check(self) -> None:
        parallel_check(self.sources)

    def view(self, temperature: str, policy: str) -> dict[str, Any]:
        self.check()
        return deepcopy(self.views[temperature, policy])

    def metadata(self) -> dict[str, Any]:
        self.check()
        return dict(
            identities=dict(self.identities),
            artifacts=list(self.artifacts),
            scientific_execution_requested=False,
            source_review_status="unreviewed",
        )

    def artifact(self, token: str) -> Path:
        if token not in self.artifacts:
            raise ValueError("unregistered saved-node artifact")
        self.check()
        return self.artifacts[token]
