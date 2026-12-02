"""Read verified H2/H3 summaries without solving, fitting or scientific replay."""

import csv
from copy import deepcopy
from itertools import product
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_inversion import Report
from arspectwin.platform.m2_saved_mechanisms import numeric

ROOT = Path(__file__).resolve().parents[3]
REPORTS = {
    "compute": Report(
        "reports/m2_mixing_perturbation_20261027_v0.1.0",
        "mixing-perturbation.manifest.json",
        "sha256:2189c7b7dff5516a0135114798410dd21d4eb036154f4b22fd5350e007169269",
        (),
    ),
    "analysis": Report(
        "reports/m2_mixing_analysis_20261027_v0.1.0",
        "mixing-analysis.manifest.json",
        "sha256:1fd8d38c06488b3c31ac7af1f74a1d8a6c439717ee06ff6e8bfd42d679579c0d",
        ("spectra.png", "ordering.png"),
    ),
}
CHECKS = {
    "compute": (
        "reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verification.json",
        "sha256:762a5de21de87d7026cdb9fac11f0cf0b5c1ba58c9fdd34e68bebc1feb0c686d",
    ),
    "analysis": (
        "reports/m2_mixing_analysis_verification_20261027_v0.1.0/verification.json",
        "sha256:0b595dbac4586f3a0db16e1a35a57963cd939f45075bb4ca4d8b9ce64b916aba",
    ),
}
DOWNLOADS = {
    "compute": ("summary.csv", "request.snapshot.json"),
    "analysis": (
        "responses.csv",
        "finite-secants.csv",
        "scores.csv",
        "ordering.csv",
        "observables.json",
        "residuals.npz",
        "results.zh.md",
        "results.en.md",
        "spectra.png",
        "spectra.svg",
        "ordering.png",
        "ordering.svg",
    ),
}
POLICIES = ("zero_onset", "clipped_table")
SCOPES = ("all_six_pairs", "donor_incident_three_pairs")


class SavedMixingDiagnostics:
    def __init__(self, project_root: Path | None = None):
        root = (project_root or ROOT).resolve()
        self.artifacts: dict[str, Path] = {}
        self.identities: dict[str, str] = {}
        self.directories: dict[str, Path] = {}
        sources = [pin(Path(__file__))]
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
                raise ValueError("registered completed mixing report required")
            self.identities[key] = spec.content_sha256
            self.directories[key] = directory
            self.artifacts[key + "--manifest.json"] = manifest
            sources.extend([pin(manifest), *value["source_bindings"]])
            for name, expected in value["output_hashes"].items():
                path = safe_path(directory / name)
                if Path(name).name != name or not path.is_relative_to(directory):
                    raise ValueError("mixing output escape")
                sources.append(dict(role="saved_mixing_output", path=str(path), sha256=expected))
            for name in DOWNLOADS[key]:
                if name not in value["output_hashes"]:
                    raise ValueError("registered mixing export missing")
                self.artifacts[key + "--" + name] = directory / name
            check_path, expected = CHECKS[key]
            path = safe_path(root / check_path)
            if pin(path)["sha256"] != expected:
                raise ValueError("registered verification bytes required")
            verification = read_json(path)
            if verification.get("status") != "passed" or verification.get("manifest") != pin(
                manifest
            ):
                raise ValueError("verification must bind the exact completed report")
            sources.extend([pin(path), verification["verifier"]])
            self.artifacts[key + "--verification.json"] = path
            if key == "analysis":
                for record in verification["profiled_plot"]:
                    image = safe_path(Path(record["path"]))
                    if image.parent != path.parent or image.name not in (
                        "ordering-profiled.png",
                        "ordering-profiled.svg",
                    ):
                        raise ValueError("registered profiled plot path required")
                    sources.append(record)
                    self.artifacts["checks--" + image.name] = image
        self.sources = merge_sources(sources)
        self.check()
        analysis = self.directories["analysis"]

        def rows(name: str) -> list[dict[str, str]]:
            with (analysis / name).open(encoding="utf-8", newline="") as stream:
                return list(csv.DictReader(stream))

        response = numeric(
            [
                r
                for r in rows("responses.csv")
                if r["kind"] == "line_radiance"
                and r["wavelength_nm"] in ("811.5311", "751.4652", "750.3869")
                and r["temperature_eV"] == "2.5"
            ],
            ("temperature_eV", "wavelength_nm", "factor", "fractional_change"),
        )
        secants = numeric(
            [
                r
                for r in rows("finite-secants.csv")
                if r["kind"] == "line_radiance"
                and r["wavelength_nm"] in ("811.5311", "751.4652", "750.3869")
                and r["temperature_eV"] == "2.5"
            ],
            ("temperature_eV", "wavelength_nm", "finite_log_secant"),
        )
        ordering = numeric(rows("ordering.csv"), ("factor", "sse_2p25", "sse_2p75", "delta_sse"))
        self.views = {}
        for policy in POLICIES:
            r = [x for x in response if x["onset_policy"] == policy]
            s = [x for x in secants if x["onset_policy"] == policy]
            o = [x for x in ordering if x["onset_policy"] == policy]
            configs = (("baseline", 1.0), *product(SCOPES, (0.8, 1.25)))
            if (
                len(r) != 12
                or {(x["scope"], x["factor"], x["wavelength_nm"]) for x in r}
                != set(product(SCOPES, (0.8, 1.25), (811.5311, 751.4652, 750.3869)))
                or len(s) != 6
                or {(x["scope"], x["wavelength_nm"]) for x in s}
                != set(product(SCOPES, (811.5311, 751.4652, 750.3869)))
                or len(o) != 20
                or {(x["scope"], x["factor"], x["domain"], x["mode"]) for x in o}
                != {
                    (scope, factor, domain, mode)
                    for scope, factor in configs
                    for domain in ("line_radiance", "pixel_counts")
                    for mode in ("fixed", "profiled")
                }
            ):
                raise ValueError("complete unique saved mixing cases required")
            self.views[policy] = dict(policy=policy, responses=r, secants=s, ordering=o)

    def check(self) -> None:
        parallel_check(self.sources)

    def view(self, policy: str) -> dict[str, Any]:
        self.check()
        return deepcopy(self.views[policy])

    def artifact(self, token: str) -> Path:
        if token not in self.artifacts:
            raise ValueError("unregistered mixing artifact")
        self.check()
        return self.artifacts[token]

    def metadata(self) -> dict[str, Any]:
        self.check()
        return dict(
            identities=dict(self.identities),
            artifacts=list(self.artifacts),
            scientific_execution_requested=False,
            source_review_status="unreviewed",
            figures=[
                "analysis--spectra.png",
                "checks--ordering-profiled.png",
                "analysis--ordering.png",
            ],
        )
