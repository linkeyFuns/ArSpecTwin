"""Frozen M2 ranking and identifiability reports, read without physical replay."""

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.platform.m2_parallel_runtime import parallel_check

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Report:
    directory: str
    manifest: str
    content_sha256: str
    figures: tuple[str, ...]


REPORTS = {
    "ranking": Report(
        "reports/m2_continuous_refinement_20261023_v0.1.0",
        "refinement.manifest.json",
        "sha256:b4ed724f6f3c3d2d08f905a2c0aebdad92bb7b9da568a834b6e5205d0d530f7c",
        ("refinement.png",),
    ),
    "profiles": Report(
        "reports/m2_parameter_profiles_20261024_v0.1.0",
        "profiles.manifest.json",
        "sha256:005482c35b6cdb66182d020b697e43de0f54c9394610c5e3e489e775348debc8",
        (
            "residual-heldout-10.png",
            "compensation-heldout-10.png",
            "residual-heldout-18.png",
            "compensation-heldout-18.png",
        ),
    ),
    "control": Report(
        "reports/m2_fixed_beta_control_20261024_v0.1.0",
        "fixed-beta.manifest.json",
        "sha256:abce9ee0afefbf95e3dc61793207d63cd6b92c14bfcba274596d878416537af5",
        ("density-control-heldout-10.png", "density-control-heldout-18.png"),
    ),
}


def number(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("finite saved numerical value required")
    return result


class SavedInversionDiagnostics:
    def __init__(self, project_root: Path | None = None):
        root = project_root or ROOT
        sources = []
        self.directories = {}
        self.artifacts: dict[str, Path] = {}
        self.identities = {}
        self.figures = {}
        for key, spec in REPORTS.items():
            directory = safe_path(root / spec.directory)
            manifest = directory / spec.manifest
            payload = read_json(manifest)
            if (
                payload.get("status") != "completed"
                or payload.get("content_sha256") != spec.content_sha256
                or digest({k: v for k, v in payload.items() if k != "content_sha256"})
                != spec.content_sha256
            ):
                raise ValueError("registered completed inversion report required: " + key)
            self.directories[key] = directory
            self.identities[key] = spec.content_sha256
            sources.extend([pin(manifest), *payload["source_bindings"]])
            self.artifacts[key + "--manifest.json"] = manifest
            for name, expected in payload["output_hashes"].items():
                path = safe_path(directory / name)
                if not path.is_relative_to(directory):
                    raise ValueError("saved inversion output escape")
                sources.append(dict(role="saved_inversion_output", path=str(path), sha256=expected))
                if Path(name).name == name and (
                    path.suffix in {".csv", ".png", ".svg", ".md"}
                    or name == "request.snapshot.json"
                ):
                    self.artifacts[key + "--" + name] = path
            self.figures[key] = [key + "--" + name for name in spec.figures]
            if any(name not in payload["output_hashes"] for name in spec.figures):
                raise ValueError("registered diagnostic figures missing")
        self.sources = merge_sources(sources)
        self.check()
        self.cases = self._rows("ranking", "cases.csv")
        self.controls = self._rows("control", "summary.csv")
        self.profile_cases = len(self._rows("profiles", "cases.csv"))

    def _rows(self, key: str, filename: str) -> list[dict[str, str]]:
        with (self.directories[key] / filename).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def check(self) -> None:
        parallel_check(self.sources)

    def metadata(self) -> dict[str, Any]:
        self.check()
        ranking = []
        for kind, strategy in sorted({(r["input_kind"], r["strategy"]) for r in self.cases}):
            rows = [r for r in self.cases if (r["input_kind"], r["strategy"]) == (kind, strategy)]
            ranking.append(
                dict(
                    input_kind=kind,
                    strategy=strategy,
                    n=len(rows),
                    grid_matches=sum(
                        number(r["grid_Te_eV"]) == number(r["true_Te_eV"]) for r in rows
                    ),
                    refined_matches=sum(
                        number(r["refined_Te_eV"]) == number(r["true_Te_eV"]) for r in rows
                    ),
                )
            )
        noisy = [r for r in self.cases if r["input_kind"] == "noisy"]
        return dict(
            scientific_execution_requested=False,
            case_count=len(self.cases),
            ranking=ranking,
            noisy_count=len(noisy),
            noisy_boundary=sum(r["selected_on_boundary"] == "True" for r in noisy),
            profile_cases=self.profile_cases,
            controls=self.controls,
            figures=self.figures,
            identities=self.identities,
            artifacts=list(self.artifacts),
        )

    def artifact(self, name: str) -> Path:
        if name not in self.artifacts:
            raise ValueError("unregistered inversion artifact")
        self.check()
        return self.artifacts[name]
