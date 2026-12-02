"""Expose saved holdout scores through an already verified direct-node parent."""

import csv
from copy import deepcopy
from itertools import product
from pathlib import Path
from typing import Any

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_mechanisms import numeric
from arspectwin.platform.m2_saved_mixing import POLICIES
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes

DOMAINS = ("line_radiance", "pixel_counts")
MODES = ("fixed", "profiled")
CANDIDATES = (1.0, 2.0, 2.25, 2.75, 3.0, 4.0, 5.0)
EXPORTS = ("holdout-scores.csv", "holdout.npz", "local-holdout.png", "local-holdout.svg")


class SavedNodeComparison:
    def __init__(self, nodes: SavedTemperatureNodes):
        self.sources = merge_sources([*nodes.sources, pin(Path(__file__))])
        self.check()
        directory = nodes.artifacts["neighbors--manifest.json"].parent
        self.artifacts = {name: directory / name for name in EXPORTS}
        # All exports were already checked as parent outputs, not merely as local files.
        bound = {r["path"] for r in nodes.sources}
        if any(str(p) not in bound for p in self.artifacts.values()):
            raise ValueError("comparison exports must be parent-bound outputs")
        with self.artifacts["holdout-scores.csv"].open(encoding="utf-8", newline="") as stream:
            scores = numeric(
                list(csv.DictReader(stream)),
                ("temperature_eV", "brightness_scale", "raw_sse", "relative_l2", "rank"),
            )
        self.views: dict[str, dict[str, Any]] = {}
        for policy in POLICIES:
            groups = []
            for domain, mode in product(DOMAINS, MODES):
                rows = [
                    dict(r)
                    for r in scores
                    if (r["onset_policy"], r["domain"], r["mode"]) == (policy, domain, mode)
                ]
                if (
                    len(rows) != 7
                    or {r["temperature_eV"] for r in rows} != set(CANDIDATES)
                    or {r["rank"] for r in rows} != set(range(1, 8))
                    or len({r["candidate_id"] for r in rows}) != 7
                    or any(
                        r["raw_sse"] < 0 or r["relative_l2"] < 0 or r["brightness_scale"] < 0
                        for r in rows
                    )
                    or (mode == "fixed" and any(r["brightness_scale"] != 1 for r in rows))
                ):
                    raise ValueError("complete unique seven-candidate saved ranking required")
                rows.sort(key=lambda r: r["rank"])
                if [r["raw_sse"] for r in rows] != sorted(r["raw_sse"] for r in rows):
                    raise ValueError("saved rank must agree with raw SSE")
                for row in rows:
                    row["delta_sse"] = row["raw_sse"] - rows[0]["raw_sse"]
                groups.append(dict(domain=domain, mode=mode, rows=rows))
            self.views[policy] = dict(policy=policy, query_temperature_eV=2.5, groups=groups)
        if len(scores) != 56:
            raise ValueError("exactly 56 registered holdout scores required")

    def check(self) -> None:
        parallel_check(self.sources)

    def view(self, policy: str) -> dict[str, Any]:
        self.check()
        return deepcopy(self.views[policy])

    def artifact(self, token: str) -> Path:
        if token not in self.artifacts:
            raise ValueError("unregistered node-comparison artifact")
        self.check()
        return self.artifacts[token]
