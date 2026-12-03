"""Read only the frozen five-temperature comparison and its corrected display figures."""

import csv
import math
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.platform.m2_parallel_runtime import parallel_check

ROOT = Path(__file__).resolve().parents[3]
COMPARISON_RELATIVE = Path("m2_temperature_demo_comparison_20261024_v0.1.0")
DISPLAY_RELATIVE = Path("m2_temperature_demo_check_20261024_v0.1.0")
COMPARISON_SHA = "sha256:6075193e7331c2eb2bc2a0403c390c4b67d5cd6beb75259ae4d4d6d36708f4a2"
DISPLAY_SHA = "sha256:b8d8e2b9fa6f5aa103650dea489f901547cf21a835b469ea564f444c605c71de"
FIGURES = (
    "temperature-spectra.png",
    "temperature-spectra.svg",
    "line-fractions.png",
    "line-fractions.svg",
)
DOWNLOADS = (
    "summary.csv",
    "comparison.npz",
    "request.snapshot.json",
    "results.zh.md",
    "results.en.md",
    "comparison.manifest.json",
)


class SavedTemperatureComparison:
    def __init__(
        self,
        directory: Path | None = None,
        display: Path | None = None,
        *,
        reports_root: Path | None = None,
    ):
        reports = ROOT / "reports" if reports_root is None else reports_root
        root_path = directory or reports / COMPARISON_RELATIVE
        display_path = display or reports / DISPLAY_RELATIVE
        if reports_root is not None:
            missing = [str(path) for path in (root_path, display_path) if not path.exists()]
            if missing:
                raise ValueError(
                    "reports_root missing required comparison artifacts: " + ", ".join(missing)
                )
        self.root = safe_path(root_path)
        self.display = safe_path(display_path)
        manifest = self.root / "comparison.manifest.json"
        parent = read_json(manifest)
        if (
            parent.get("status") != "completed"
            or parent.get("content_sha256") != COMPARISON_SHA
            or digest({k: v for k, v in parent.items() if k != "content_sha256"}) != COMPARISON_SHA
        ):
            raise ValueError("the registered frozen temperature comparison is required")
        sources = [pin(manifest), *parent["source_bindings"]]
        for name, expected in parent["output_hashes"].items():
            path = safe_path(self.root / name)
            if not path.is_relative_to(self.root):
                raise ValueError("comparison output escape")
            sources.append(dict(role="saved_comparison_output", path=str(path), sha256=expected))
        verification = self.display / "verification.json"
        if pin(verification)["sha256"] != DISPLAY_SHA:
            raise ValueError("registered display verification hash mismatch")
        checked = read_json(verification)
        if (
            checked.get("status") != "passed"
            or not checked.get("corrected_display_only")
            or checked.get("comparison_manifest_sha256") != COMPARISON_SHA
        ):
            raise ValueError("display verification does not identify this comparison")
        sources.append(pin(verification))
        for name, expected in checked["display_hashes"].items():
            if Path(name).name != name:
                raise ValueError("flat display source required")
            path = safe_path(self.display / name)
            sources.append(
                dict(role="corrected_comparison_display", path=str(path), sha256=expected)
            )
        if any(name not in checked["display_hashes"] for name in FIGURES):
            raise ValueError("both corrected figures and SVG exports required")
        self.artifacts = {n: self.root / n for n in DOWNLOADS}
        self.artifacts.update({n: self.display / n for n in FIGURES})
        self.artifacts["display-verification.json"] = verification
        self.sources = merge_sources(sources)
        self.check()
        self.request = read_json(self.root / "request.snapshot.json")
        with (self.root / "summary.csv").open(encoding="utf-8", newline="") as stream:
            self.rows = [
                {
                    k: float(row[k])
                    for k in (
                        "temperature_eV",
                        "exposure_s",
                        "line_radiance_sum_W_m2_sr",
                        "expected_peak_counts",
                    )
                }
                for row in csv.DictReader(stream)
            ]
        if [r["temperature_eV"] for r in self.rows] != [1, 2, 3, 4, 5] or not all(
            math.isfinite(v) for row in self.rows for v in row.values()
        ):
            raise ValueError("finite registered five-temperature summary required")

    def check(self) -> None:
        parallel_check(self.sources)

    def metadata(self) -> dict[str, Any]:
        self.check()
        return dict(
            kind="saved_temperature_comparison",
            scientific_execution_requested=False,
            comparison_content_sha256=COMPARISON_SHA,
            conditions=self.request["common_frame_config"],
            instrument=self.request["spectrum_request"]["instrument"],
            rows=self.rows,
            artifacts=list(self.artifacts),
        )

    def artifact(self, name: str) -> Path:
        if name not in self.artifacts:
            raise ValueError("unregistered saved comparison artifact")
        self.check()
        return self.artifacts[name]
