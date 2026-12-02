"""Signed residuals using saved detector arrays and saved brightness factors."""

from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform.m2_saved_mixing import POLICIES
from arspectwin.platform.m2_saved_node_comparison import SavedNodeComparison
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes


def signed_residual(
    query: ArrayLike, candidate: ArrayLike, scale: float, dark: float
) -> NDArray[np.float64]:
    """a*(candidate-dark)-(query-dark); positive means candidate exceeds query."""
    q, c = np.asarray(query, dtype=float), np.asarray(candidate, dtype=float)
    if (
        q.ndim != 1
        or q.size == 0
        or q.shape != c.shape
        or not np.isfinite(q).all()
        or not np.isfinite(c).all()
        or not np.isfinite([scale, dark]).all()
        or min(scale, dark) < 0
        or (q < dark).any()
        or (c < dark).any()
    ):
        raise ValueError("matching finite signals, nonnegative scale and known dark required")
    with np.errstate(over="ignore", invalid="ignore"):
        result = scale * (c - dark) - (q - dark)
    if not np.isfinite(result).all():
        raise ValueError("finite residual required")
    return result


class SavedPixelResiduals(SavedNodeComparison):
    def __init__(self, nodes: SavedTemperatureNodes):
        super().__init__(nodes)
        self.sources = merge_sources([*self.sources, pin(Path(__file__))])
        self.check()
        with np.load(self.artifacts["holdout.npz"], allow_pickle=False) as arrays:
            temperatures = arrays["temperature_eV"].tolist()
            dark = float(arrays["known_dark_counts"])
            for pi, policy in enumerate(POLICIES):
                query_view = nodes.views["2.5", policy]
                q = arrays["query_expected_counts"][pi]
                wavelength = np.asarray(query_view["wavelength_nm"], dtype=float)
                if not np.array_equal(q, query_view["counts"]):
                    raise ValueError("query must match the same-policy saved direct node")
                cases: list[dict[str, Any]] = []
                for group in self.views[policy]["groups"]:
                    if group["domain"] != "pixel_counts":
                        continue
                    for row in group["rows"]:
                        te = row["temperature_eV"]
                        if te not in (2.25, 2.75):
                            continue
                        ti = temperatures.index(te)
                        candidate = arrays["candidate_expected_counts"][pi, ti]
                        if str(arrays["candidate_ids"][pi, ti]) != row[
                            "candidate_id"
                        ] or not np.array_equal(candidate, nodes.views[str(te), policy]["counts"]):
                            raise ValueError("candidate ID and saved direct-node pixels must match")
                        residual = signed_residual(q, candidate, row["brightness_scale"], dark)
                        peak = int(np.argmax(np.abs(residual)))
                        sse = float(np.sum(residual * residual))
                        if not np.isfinite(sse):
                            raise ValueError("finite reconstructed residual energy required")
                        cases.append(
                            dict(
                                row,
                                residual=residual.tolist(),
                                reconstructed_sse=sse,
                                sse_difference=sse - row["raw_sse"],
                                peak_wavelength_nm=float(wavelength[peak]),
                                peak_signed_counts=float(residual[peak]),
                            )
                        )
                self.views[policy]["pixel_residuals"] = dict(
                    wavelength_nm=wavelength.tolist(),
                    dark_counts=dark,
                    cases=cases,
                    sign="scaled_candidate_minus_query",
                    zoom_nm=[745.0, 825.0],
                )
        limits = {
            mode: max(
                abs(v)
                for view in self.views.values()
                for case in view["pixel_residuals"]["cases"]
                if case["mode"] == mode
                for v in case["residual"]
            )
            for mode in ("fixed", "profiled")
        }
        for view in self.views.values():
            view["pixel_residuals"]["symmetric_limits_counts"] = limits
