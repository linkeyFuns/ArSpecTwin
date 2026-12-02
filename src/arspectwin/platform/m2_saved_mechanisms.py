"""Read-only D/E/F views with explicit line and donor scope; no scientific replay."""

import csv
from copy import deepcopy
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_session_archive import safe_path
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_inversion import Report, number

ROOT = Path(__file__).resolve().parents[3]
REPORTS = {
    "residual": Report(
        "reports/m2_residual_attribution_20261026_v0.1.0",
        "residual-attribution.manifest.json",
        "sha256:84610de6c24e3a5cbf94d45c171fe546ccf3e0f8537588272935b50beb4460e3",
        ("contributions.png", "signed-residuals.png"),
    ),
    "upper": Report(
        "reports/m2_upper_state_budgets_20261026_v0.1.0",
        "upper-state-budgets.manifest.json",
        "sha256:7c3eaa52f97eb1de193bbb9bc728a9d19b1101b92da475feb18befaf6f86dd87",
        ("feeding.png",),
    ),
    "donor": Report(
        "reports/m2_donor_budget_20261026_v0.1.0",
        "donor-budget.manifest.json",
        "sha256:0581abce4b09fbd451701b0f14e915b0d5ef4bdd5269a8ccbd9582896af5f67f",
        ("donor-flows.png", "link-changes.png"),
    ),
}


def numeric(rows: list[dict[str, str]], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    return [dict(r, **{key: number(r[key]) for key in fields}) for r in rows]


def require_cases(rows: list[dict[str, Any]], temperatures: set[float]) -> None:
    expected = {(policy, te) for policy in ("zero_onset", "clipped_table") for te in temperatures}
    if (
        len(rows) != len(expected)
        or {(r["onset_policy"], r["temperature_eV"]) for r in rows} != expected
    ):
        raise ValueError("unique complete same-policy saved cases required")


class SavedMechanismDiagnostics:
    def __init__(self, project_root: Path | None = None):
        root = project_root or ROOT
        self.directories: dict[str, Path] = {}
        self.artifacts: dict[str, Path] = {}
        self.identities: dict[str, str] = {}
        self.figures: dict[str, list[str]] = {}
        sources: list[dict[str, Any]] = [pin(Path(__file__))]
        for key, spec in REPORTS.items():
            directory = safe_path(root / spec.directory)
            manifest = directory / spec.manifest
            value = read_json(manifest)
            if (
                value.get("status") != "completed"
                or value.get("error") is not None
                or value.get("content_sha256") != spec.content_sha256
                or digest({k: v for k, v in value.items() if k != "content_sha256"})
                != spec.content_sha256
            ):
                raise ValueError("registered completed mechanism report required: " + key)
            self.directories[key] = directory
            self.identities[key] = spec.content_sha256
            sources.extend([pin(manifest), *value["source_bindings"]])
            self.artifacts[key + "--manifest.json"] = manifest
            for name, expected in value["output_hashes"].items():
                path = safe_path(directory / name)
                if Path(name).name != name or not path.is_relative_to(directory):
                    raise ValueError("mechanism output escape")
                sources.append(dict(role="saved_mechanism_output", path=str(path), sha256=expected))
                self.artifacts[key + "--" + name] = path
            if any(name not in value["output_hashes"] for name in spec.figures):
                raise ValueError("registered mechanism figure missing")
            self.figures[key] = [key + "--" + name for name in spec.figures]
        self.sources = merge_sources(sources)
        self.check()
        residual = numeric(
            self._rows("residual", "line-contributions.csv"),
            ("wavelength_nm", "temperature_eV", "residual", "squared_residual", "sse_fraction"),
        )
        upper = numeric(
            self._rows("upper", "summary.csv"),
            (
                "wavelength_nm",
                "temperature_eV",
                "population_fraction",
                "ground_incoming_fraction",
                "stepwise_incoming_fraction",
                "radiative_outgoing_fraction",
                "profiled_population_ratio",
            ),
        )
        donor = numeric(
            self._rows("donor", "summary.csv"),
            (
                "temperature_eV",
                "population_fraction",
                "incoming_s",
                "outgoing_s",
                "relative_imbalance",
            ),
        )
        link = numeric(
            self._rows("donor", "dominant-link.csv"),
            ("temperature_eV", "rate_s", "donor_population_fraction", "normalized_flux_s"),
        )
        changes = numeric(
            self._rows("donor", "link-changes.csv"),
            (
                "before_temperature_eV",
                "after_temperature_eV",
                "population_component",
                "rate_component",
                "delta_flux",
            ),
        )
        require_cases(donor, {2.25, 2.5, 2.75})
        require_cases(link, {2.25, 2.5, 2.75})
        donor_id = read_json(self.directories["donor"] / "donor.json")["donor"]["level_id"]
        targets = read_json(self.directories["upper"] / "targets.json")["targets"]
        self.lines: dict[float, dict[str, Any]] = {}
        for nm in (811.5311, 751.4652, 750.3869):
            target = next(t for t in targets if t["wavelength_nm"] == nm)
            r = [x for x in residual if x["wavelength_nm"] == nm]
            u = [x for x in upper if x["wavelength_nm"] == nm]
            require_cases(r, {2.25, 2.75})
            require_cases(u, {2.25, 2.5, 2.75})
            if any(x["transition_id"] != target["transition_id"] for x in (*r, *u)) or any(
                x["upper_level_id"] != target["upper_level_id"] for x in (*r, *u)
            ):
                raise ValueError("line/upper-state identity mismatch")
            has_donor = nm == 811.5311
            if has_donor and any(
                x["from_state"] != donor_id or x["to_state"] != target["upper_level_id"]
                for x in link
            ):
                raise ValueError("donor link identity mismatch")
            self.lines[nm] = dict(
                wavelength_nm=nm,
                transition_id=target["transition_id"],
                upper_level=target["upper_level"],
                residual=r,
                upper=u,
                donor_available=has_donor,
                donor=donor if has_donor else [],
                dominant_link=link if has_donor else [],
                link_changes=changes if has_donor else [],
            )

    def _rows(self, key: str, name: str) -> list[dict[str, str]]:
        with (self.directories[key] / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def check(self) -> None:
        parallel_check(self.sources)

    def metadata(self) -> dict[str, Any]:
        self.check()
        return dict(
            scientific_execution_requested=False,
            wavelengths_nm=list(self.lines),
            identities=dict(self.identities),
            figures=deepcopy(self.figures),
            artifacts=list(self.artifacts),
            source_review_status="unreviewed",
            donor_scope="only the studied 811.5311 nm main stepwise donor",
        )

    def line_details(self, wavelength_nm: float) -> dict[str, Any]:
        self.check()
        return deepcopy(self.lines[wavelength_nm])

    def artifact(self, name: str) -> Path:
        if name not in self.artifacts:
            raise ValueError("unregistered mechanism artifact")
        self.check()
        return self.artifacts[name]
