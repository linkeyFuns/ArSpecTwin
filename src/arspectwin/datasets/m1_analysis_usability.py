"""Read-only batch status joins; availability is not scientific accuracy."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_queue_browser as batch
from arspectwin.datasets.m1_analysis_browser import AnalysisBrowserHTTPServer
from arspectwin.identifiability.m1_analysis_queue import MANIFEST
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

BrowserError = batch.BrowserError
TEMPLATES = Path(__file__).parent / "templates"
ASSET_STEM = "m1_dataset_browser.usability"
METHOD = "read_only_batch_source_and_saved_status_usability_join"
POLICY = "display_and_saved_prediction_availability_only_not_accuracy_or_training_eligibility"


class UsabilityConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    batch_browser_config: Path


def _csv(rows: list[dict[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    if not rows:
        raise ValueError("empty usability inventory")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        encoded = {}
        for key, value in row.items():
            if isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                value = "'" + value
            encoded[key] = value
        writer.writerow(encoded)
    return output.getvalue().encode("utf-8-sig")


class AnalysisUsabilityBrowser(batch.AnalysisQueueBrowser):
    def __init__(self, config_path: str | Path) -> None:
        config_path = Path(config_path).absolute()
        self.usability_config = UsabilityConfig.model_validate(
            yaml.safe_load(config_path.read_bytes())
        )
        super().__init__(
            (config_path.parent / self.usability_config.batch_browser_config).resolve()
        )
        self.parent_browser_identity = self.identity
        checkout = Path(__file__).resolve().parents[3]
        for path in (
            config_path,
            Path(__file__),
            checkout / "workflows/serve_analysis_usability.py",
            checkout / "tests/test_m1_analysis_usability.py",
            checkout / "tests/test_m1_analysis_usability_frontend.cjs",
            *(TEMPLATES / f"{ASSET_STEM}.{ext}" for ext in ("html", "css", "js")),
        ):
            self._pin(path, file_sha256(path))
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def _view(self) -> dict[str, Any]:
        groups = {g["alias"]: g for g in self.groups}
        originals = {g["alias"]: g for g in self.state["groups"]}
        slots: list[dict[str, Any]] = []
        points: list[dict[str, Any]] = []
        keys = set()
        for slot in self.state["slots"]:
            alias, profile, arm = slot["group_alias"], slot["profile_id"], slot["arm"]
            key = (alias, profile, arm)
            if key in keys or alias not in groups:
                raise ValueError("duplicate or unknown usability slot")
            keys.add(key)
            group, original = groups[alias], originals[alias]
            source = group["availability"]
            if source == "ready":
                source = (
                    "group_error"
                    if original.get("error") is not None or original.get("source_errors")
                    else "verified"
                )
            viewable = source == "verified"
            common = dict(
                queue_id=self.state["queue_id"],
                queue_manifest_sha256=self.download_hashes[MANIFEST],
                usability_identity=self.identity,
                group_alias=alias,
                source_physical_group=group["source_physical_group"],
                source_split=group["source_split"],
                group_status=group["status"],
                group_error=group["error"],
                source_errors=original.get("source_errors", []),
                queue_sources_verified=True,
                source_status=source,
                analysis_viewable=viewable,
                profile_id=profile,
                arm=arm,
                fit_status=slot["fit_status"],
                sensitivity_status=slot["sensitivity_status"],
                path_status=slot["path_status"],
                slot_error=slot.get("error"),
                policy=POLICY,
            )
            reasons = []
            if not viewable:
                reasons.append("source_" + source)
            if slot["fit_status"] != "converged":
                reasons.append(
                    "fit_boundary_limited"
                    if slot["fit_status"] == "boundary_limited"
                    else "fit_not_converged"
                )
            if slot["sensitivity_status"] != "accepted":
                reasons.append("sensitivity_not_accepted")
            if slot["path_status"] != "completed":
                reasons.append("path_not_completed")
            if slot.get("error") is not None:
                reasons.append("slot_error")
            record = (
                self.children[alias].records.get((profile, arm)) if alias in self.children else None
            )
            saved_points = record["points"] if record else slot.get("point_records", [])
            count = slot.get("point_count")
            planned = slot.get("planned_point_count", count)
            if count is not None and saved_points and count != len(saved_points):
                raise ValueError("saved point count mismatch")
            if planned is not None and (
                type(planned) is not int or planned < len(saved_points) or planned < 0
            ):
                raise ValueError("invalid planned point inventory")
            total = planned if planned is not None else count
            if total is None and saved_points:
                total = len(saved_points)
            slot_points = []
            # Unknown total is a marker for the whole slot, never a fabricated physical point.
            for index in range(total if total is not None else 1):
                saved = saved_points[index] if index < len(saved_points) else None
                status = saved.get("status") if saved else None
                point_error = saved.get("error") if saved else None
                metrics = saved.get("metrics") if saved else None
                linearity = metrics.get("linearity_status") if metrics else None
                available = (
                    viewable
                    and slot.get("error") is None
                    and slot["path_status"] in {"completed", "completed_with_failures"}
                    and status in {"computed", "baseline_reused"}
                    and point_error is None
                )
                assessable = (
                    available
                    and status == "computed"
                    and slot["sensitivity_status"] == "accepted"
                    and linearity in {"within_declared_limit", "outside_declared_limit"}
                )
                point_reasons = reasons.copy()
                if saved is None:
                    point_reasons.append("point_record_unavailable")
                elif status not in {"computed", "baseline_reused"}:
                    point_reasons.append("point_" + str(status))
                if point_error is not None:
                    point_reasons.append("point_error")
                if status == "computed" and linearity == "outside_declared_limit":
                    point_reasons.append("linearity_outside_declared_limit")
                elif status == "computed" and linearity not in {
                    "within_declared_limit",
                    "outside_declared_limit",
                }:
                    point_reasons.append("linearity_unavailable")
                path = (
                    "/groups/"
                    + alias
                    + "/index.{lang}.html#"
                    + urlencode(dict(profile=profile, arm=arm, point=index, window="fit"))
                    if viewable and saved
                    else None
                )
                row = dict(
                    **common,
                    point_index=index if total is not None else None,
                    support_step=saved.get("support_step") if saved else None,
                    record_kind="saved"
                    if saved
                    else "planned_unavailable"
                    if total is not None
                    else "unknown_inventory_marker",
                    point_status=status,
                    point_error=point_error,
                    linearity_status=linearity,
                    prediction_available=bool(available),
                    prediction_kind="saved_candidate"
                    if available and status == "computed"
                    else "saved_baseline"
                    if available
                    else "not_available",
                    finite_change_assessable=bool(assessable),
                    passes_linearity_rule=(linearity == "within_declared_limit")
                    if assessable
                    else None,
                    is_anomaly=bool(point_reasons),
                    reason_codes=point_reasons,
                    inspection_path=path,
                )
                points.append(row)
                slot_points.append(row)
            slots.append(
                dict(
                    **common,
                    saved_point_count=count,
                    planned_point_count=planned,
                    point_row_count=len(slot_points),
                    prediction_available_point_count=sum(
                        p["prediction_available"] for p in slot_points
                    ),
                    anomaly_point_count=sum(p["is_anomaly"] for p in slot_points),
                    baseline_point_count=sum(
                        p["point_status"] == "baseline_reused" for p in slot_points
                    ),
                    is_anomaly=bool(reasons) or any(p["is_anomaly"] for p in slot_points),
                    reason_codes=list(
                        dict.fromkeys(reasons + [r for p in slot_points for r in p["reason_codes"]])
                    ),
                    inspection_path=slot_points[0]["inspection_path"] if slot_points else None,
                )
            )
        return dict(
            schema_version="1.0.0",
            method=METHOD,
            policy=POLICY,
            usability_identity=self.identity,
            slots=slots,
            points=points,
            summary=dict(
                slot_row_count=len(slots),
                point_row_count=len(points),
                viewable_slot_count=sum(s["analysis_viewable"] for s in slots),
                anomaly_slot_count=sum(s["is_anomaly"] for s in slots),
                anomaly_point_count=sum(p["is_anomaly"] for p in points),
                prediction_available_point_count=sum(p["prediction_available"] for p in points),
                finite_change_assessable_point_count=sum(
                    p["finite_change_assessable"] for p in points
                ),
                baseline_point_count=sum(p["point_status"] == "baseline_reused" for p in points),
                record_kind_counts=dict(Counter(p["record_kind"] for p in points)),
                source_status_counts=dict(Counter(s["source_status"] for s in slots)),
            ),
        )

    def usability(self) -> dict[str, Any]:
        self._check()
        return self._view()

    def metadata(self) -> dict[str, Any]:
        meta = super().metadata()
        meta.update(
            method=METHOD,
            parent_browser_identity=self.parent_browser_identity,
            usability_summary=self._view()["summary"],
            policy=POLICY,
        )
        return meta

    def response(self, route: str) -> tuple[bytes, str, str | None]:
        self._check()
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            lang = "en" if route.endswith("en.html") else "zh"
            html = (TEMPLATES / f"{ASSET_STEM}.html").read_text("utf-8")
            return html.replace("{{LANG}}", lang).encode(), "text/html", None
        if route in {"/assets/usability.js", "/assets/usability.css"}:
            ext = route.rsplit(".", 1)[1]
            return (
                (TEMPLATES / f"{ASSET_STEM}.{ext}").read_bytes(),
                "text/javascript" if ext == "js" else "text/css",
                None,
            )
        if route == "/api/usability":
            return _canonical(self._view()), "application/json", None
        if route in {"/exports/usability-slots.csv", "/exports/usability-points.csv"}:
            kind = "slots" if "slots" in route else "points"
            return _csv(self._view()[kind]), "text/csv", f"batch-usability-{kind}.csv"
        return super().response(route)


def create_usability_server(
    app: AnalysisUsabilityBrowser, *, port: int | None = None
) -> AnalysisBrowserHTTPServer:
    return batch.create_analysis_queue_browser_server(
        app, port=app.usability_config.port if port is None else port
    )


def audit_usability(app: AnalysisUsabilityBrowser) -> dict[str, Any]:
    """One status/CSV round trip; no repeated native-spectrum audits."""
    result = app.usability()
    if [(s["group_alias"], s["profile_id"], s["arm"]) for s in result["slots"]] != [
        (s["group_alias"], s["profile_id"], s["arm"]) for s in app.state["slots"]
    ]:
        raise ValueError("usability join lost or reordered declared slots")
    exports = {}
    for kind in ("slots", "points"):
        body = app.response(f"/exports/usability-{kind}.csv")[0]
        parsed = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
        expected = list(csv.DictReader(io.StringIO(_csv(result[kind]).decode("utf-8-sig"))))
        if parsed != expected:
            raise ValueError("usability CSV changed row order or status")
        exports[kind] = dict(
            row_count=len(parsed),
            bytes=len(body),
            sha256="sha256:" + hashlib.sha256(body).hexdigest(),
        )
    return dict(
        method="status_join_and_self_contained_csv_round_trip",
        checked_at_utc=datetime.now(UTC).isoformat(),
        metadata=app.metadata(),
        exports=exports,
        preserved_slot_row_count=len(result["slots"]),
        preserved_point_row_count=len(result["points"]),
    )


def export_usability(app: AnalysisUsabilityBrowser, directory: str | Path) -> Path:
    """Export one checked snapshot into a new directory; preserve partial failures."""
    target = Path(directory).absolute()
    if any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError("symlinked export directories are not accepted")
    target = target.resolve()
    if (
        target.exists()
        or target.is_relative_to(app.root)
        or any(Path(p).is_relative_to(target) for p in app.bindings)
    ):
        raise ValueError("export directory must be new and outside registered sources")
    view = app.usability()
    bodies = {
        "usability.json": _canonical(view) + b"\n",
        **{f"usability-{kind}.csv": _csv(view[kind]) for kind in ("slots", "points")},
    }
    app._check()
    target.mkdir(parents=True, exist_ok=False)
    try:
        for name, body in bodies.items():
            with (target / name).open("xb") as output:
                output.write(body)
        app._check()
        manifest = dict(
            schema_version="1.0.0",
            method=METHOD,
            status="completed",
            exported_at_utc=datetime.now(UTC).isoformat(),
            usability_identity=app.identity,
            policy=POLICY,
            summary=view["summary"],
            output_hashes={
                name: "sha256:" + hashlib.sha256(body).hexdigest() for name, body in bodies.items()
            },
            source_bindings=[
                dict(path=name, sha256=digest) for name, digest in sorted(app.bindings.items())
            ],
        )
        with (target / "usability-export.manifest.json").open("xb") as output:
            output.write(_canonical(manifest) + b"\n")
    except (OSError, ValueError) as error:
        try:
            with (target / "export-status.json").open("xb") as output:
                output.write(
                    _canonical(
                        dict(status="failed", error=str(error), completed_manifest_required=True)
                    )
                    + b"\n"
                )
        except OSError:
            pass  # Original exception remains visible; partial files are never removed.
        raise
    return target
