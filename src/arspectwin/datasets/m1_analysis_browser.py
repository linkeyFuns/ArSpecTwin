"""Read-only views of saved sensitivity and finite paths; no physics execution."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_browser as browser
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

BrowserError = browser.BrowserError
TEMPLATES = Path(__file__).parent / "templates"
ASSET_STEM = "m1_dataset_browser.analysis"
MANIFEST = "weak-direction-paths.manifest.json"
ARRAYS = "weak-direction-paths.npz"
SOURCE_METHOD = "saved_native_basis_nonoptimized_finite_weak_direction_paths"
METHOD = "read_only_saved_sensitivity_and_finite_path_browser"
ARTIFACTS = {
    ARRAYS,
    "weak-direction-paths.zh.md",
    "weak-direction-paths.en.md",
    "weak-path-linearity.png",
    "weak-path-native-changes.png",
}


class AnalysisBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    observation_workbench_port: int | None = Field(default=None, ge=1024, le=65535)
    finite_paths_directory: Path


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(browser._nullable(rows))
    return output.getvalue().encode("utf-8-sig")


class AnalysisBrowser:
    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).absolute()
        self.config = AnalysisBrowserConfig.model_validate(
            yaml.safe_load(self.config_path.read_bytes())
        )
        directory = (self.config_path.parent / self.config.finite_paths_directory).absolute()
        if any(p.is_symlink() for p in (directory, *directory.parents)):
            raise ValueError("symlinked result directories are not accepted")
        self.root = directory.resolve()
        self.bindings: dict[str, str] = {}
        checkout = Path(__file__).resolve().parents[3]
        for path in (
            self.config_path,
            Path(__file__),
            Path(browser.__file__),
            checkout / "workflows/serve_analysis_browser.py",
            checkout / "tests/test_m1_analysis_browser.py",
            *(TEMPLATES / f"{ASSET_STEM}.{ext}" for ext in ("html", "css", "js")),
        ):
            if (
                path.name in {"serve_analysis_browser.py", "test_m1_analysis_browser.py"}
                and not path.is_file()
            ):
                continue
            self._pin(path, file_sha256(path))
        manifest_path = browser._safe_file(self.root, MANIFEST)
        self._pin(manifest_path, file_sha256(manifest_path))
        p = json.loads(manifest_path.read_bytes())
        if p["schema_version"] != "1.0.0" or p["method"] != SOURCE_METHOD:
            raise ValueError("unsupported saved finite-path schema/method")
        if set(p["output_hashes"]) - ARTIFACTS or ARRAYS not in p["output_hashes"]:
            raise ValueError("unregistered finite-path artifacts")
        self.manifest = p
        self.download_hashes = {MANIFEST: self.bindings[str(manifest_path)], **p["output_hashes"]}
        for name, digest in self.download_hashes.items():
            self._pin(browser._safe_file(self.root, name), digest)
        for record in p["source_bindings"]:
            self._pin(Path(record["path"]), record["sha256"])
        self._check()
        self.arrays: dict[str, Any] = {}
        # Do not load truth/oracle arrays, including any unrequested archive member.
        with np.load(self.root / ARRAYS, allow_pickle=False) as archive:
            self.arrays["support_steps"] = archive["support_steps"].copy()
            for record in p["records"]:
                prefix = record["array_prefix"]
                if not re.fullmatch(r"task[0-9]+_(joint_shapes|fixed_shapes)", prefix):
                    raise ValueError("invalid saved array prefix")
                shared = prefix.split("_")[0]
                for key in (
                    "pixel_edges_m",
                    "pixel_centers_m",
                    "fit_mask",
                    "sigma_counts",
                    "observed_counts",
                ):
                    name = shared + "_" + key
                    if name in archive and name not in self.arrays:
                        self.arrays[name] = archive[name].copy()
                for key in (
                    "candidate_coordinates",
                    "candidate_parameters_SI",
                    "predicted_counts",
                    "weighted_changes",
                    "linear_weighted_changes",
                    "baseline_counts",
                    "baseline_coordinates",
                    "lower_parameters_SI",
                    "upper_parameters_SI",
                ):
                    name = prefix + "_" + key
                    if name in archive:
                        self.arrays[name] = archive[name].copy()
        self.records = {(r["profile_id"], r["arm"]): r for r in p["records"]}
        if not self.records or len(self.records) != len(p["records"]):
            raise ValueError("empty or duplicate path slots")
        self._validate_shapes()
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def _pin(self, path: Path, digest: str) -> None:
        absolute = path.absolute()
        if absolute != absolute.resolve() or any(
            p.is_symlink() for p in (absolute, *absolute.parents)
        ):
            raise ValueError("symlinked registered files are not accepted")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            raise ValueError("invalid source digest")
        key = str(absolute)
        if key in self.bindings and self.bindings[key] != digest:
            raise ValueError("conflicting source hashes")
        self.bindings[key] = digest

    def _check(self) -> None:
        for name, digest in self.bindings.items():
            path = Path(name)
            try:
                if (
                    path.resolve() != path
                    or any(p.is_symlink() for p in (path, *path.parents))
                    or file_sha256(path) != digest
                ):
                    raise BrowserError(409, "registered file changed: " + path.name)
            except OSError as error:
                raise BrowserError(409, "registered file unavailable: " + path.name) from error

    def _validate_shapes(self) -> None:
        p = self.manifest
        steps = self.arrays["support_steps"]
        if (
            steps.ndim != 1
            or not np.array_equal(steps, p["config"]["support_steps"])
            or not np.isfinite(steps).all()
        ):
            raise ValueError("invalid saved step shape/values")
        if len(p["target_names"]) != 6 or len(p["target_units"]) != 6:
            raise ValueError("invalid parameter shape")
        n = len(steps)
        for r in p["records"]:
            prefix, shared = r["array_prefix"], r["array_prefix"].split("_")[0]
            centers = self.arrays[shared + "_pixel_centers_m"]
            pixels = len(centers)
            shapes = {
                shared + "_" + k: (pixels,)
                for k in ("pixel_centers_m", "fit_mask", "sigma_counts", "observed_counts")
            }
            shapes.update(
                {
                    prefix + "_" + k: (n, 6)
                    for k in ("candidate_coordinates", "candidate_parameters_SI")
                }
            )
            shapes.update(
                {
                    prefix + "_" + k: (n, pixels)
                    for k in ("predicted_counts", "weighted_changes", "linear_weighted_changes")
                }
            )
            for name, shape in shapes.items():
                if name not in self.arrays or self.arrays[name].shape != shape:
                    raise ValueError("invalid saved array shape: " + name)
            if self.arrays[shared + "_fit_mask"].dtype != np.bool_:
                raise ValueError("fit mask must be boolean")
            if not np.isfinite(centers).all() or not np.all(np.diff(centers) > 0):
                raise ValueError("invalid native centers")
            edges = self.arrays.get(shared + "_pixel_edges_m")
            if edges is not None and (
                edges.shape != (pixels + 1,)
                or not np.isfinite(edges).all()
                or not np.all(np.diff(edges) > 0)
                or not np.all((centers > edges[:-1]) & (centers < edges[1:]))
            ):
                raise ValueError("invalid native edge shape/geometry")
            if len(r["points"]) != n or [v["support_step"] for v in r["points"]] != steps.tolist():
                raise ValueError("point slot shape/steps changed")
            for name in (
                "baseline_coordinates",
                "lower_parameters_SI",
                "upper_parameters_SI",
                "baseline_counts",
            ):
                value = self.arrays.get(prefix + "_" + name)
                if value is not None and value.shape != (
                    (pixels,) if name == "baseline_counts" else (6,)
                ):
                    raise ValueError("invalid baseline shape")
            if r["status"] in {"completed", "completed_with_failures"} and (
                edges is None or prefix + "_baseline_counts" not in self.arrays
            ):
                raise ValueError("completed path missing native baseline/edges")
            for i, point in enumerate(r["points"]):
                valid = point["status"] in {"computed", "baseline_reused"}
                values = self.arrays[prefix + "_predicted_counts"][i]
                params = self.arrays[prefix + "_candidate_parameters_SI"][i]
                mask = self.arrays[shared + "_fit_mask"]
                if valid and (not np.isfinite(values[mask]).all() or not np.isfinite(params).all()):
                    raise ValueError("successful slot contains unavailable data")
                if not valid and not np.isnan(values).all():
                    raise ValueError("unavailable slot contains prediction values")
                if point["status"] == "numerical_failed" and not np.isfinite(params).all():
                    raise ValueError("failed feasible slot lost candidate parameters")
                if (
                    not valid
                    and point["status"] != "numerical_failed"
                    and not np.isnan(params).all()
                ):
                    raise ValueError("unavailable slot contains prediction/parameter values")

    def _metadata(self) -> dict[str, Any]:
        p = self.manifest
        paths = []
        for r in p["records"]:
            shared = r["array_prefix"].split("_")[0]
            paths.append(
                dict(
                    profile_id=r["profile_id"],
                    arm=r["arm"],
                    path_status=r["status"],
                    pixel_count=len(self.arrays[shared + "_pixel_centers_m"]),
                    fit_pixel_count=r["fit_pixel_count"],
                    point_count=len(r["points"]),
                )
            )
        return dict(
            schema_version="1.0.0",
            method=METHOD,
            read_only=True,
            browser_identity=self.identity,
            binding_count=len(self.bindings),
            manifest_sha256=self.download_hashes[MANIFEST],
            source_binding_count=len(p["source_bindings"]),
            source_physical_group=p["source_physical_group"],
            source_split=p["source_split"],
            target_names=p["target_names"],
            target_units=p["target_units"],
            path_count=len(paths),
            point_count=sum(v["point_count"] for v in paths),
            paths=paths,
            point_status_counts=dict(
                Counter(v["status"] for r in p["records"] for v in r["points"])
            ),
            upstream_fit_status_counts=dict(
                Counter(
                    r["source_sensitivity_record"]["source_fit_record"]["status"]
                    for r in p["records"]
                )
            ),
            sensitivity_status_counts=dict(
                Counter(r["source_sensitivity_record"]["status"] for r in p["records"])
            ),
            path_status_counts=dict(Counter(r["status"] for r in p["records"])),
            linearity_status_counts=dict(
                Counter(
                    v["metrics"]["linearity_status"]
                    for r in p["records"]
                    for v in r["points"]
                    if v["metrics"] is not None
                )
            ),
            maximum_relative_linearity_error=p["config"]["maximum_relative_linearity_error"],
            support_steps=self.arrays["support_steps"],
            downloads=sorted(self.download_hashes),
            observation_workbench_url=(
                f"http://127.0.0.1:{self.config.observation_workbench_port}/index.zh.html"
                if self.config.observation_workbench_port
                else None
            ),
            new_forward_evaluation_count=0,
            new_cpu_propagation_count=0,
            new_optimizer_execution_count=0,
            new_noise_draw_count=0,
        )

    def metadata(self) -> dict[str, Any]:
        self._check()
        return browser._nullable(self._metadata())  # type: ignore[no-any-return]

    def _record(self, profile: str, arm: str) -> dict[str, Any]:
        if (profile, arm) not in self.records:
            raise BrowserError(404, "unknown registered profile/arm")
        return self.records[profile, arm]  # type: ignore[no-any-return]

    def _path(self, profile: str, arm: str) -> dict[str, Any]:
        r = self._record(profile, arm)
        return dict(
            profile_id=profile,
            arm=arm,
            path_status=r["status"],
            points=r["points"],
            sensitivity=r["source_sensitivity_record"],
            upstream_error=r["upstream_error"],
        )

    def _point(self, profile: str, arm: str, index: str) -> dict[str, Any]:
        r = self._record(profile, arm)
        if not re.fullmatch(r"0|[1-9][0-9]{0,3}", index) or int(index) >= len(r["points"]):
            raise BrowserError(404, "unknown declared point")
        i = int(index)
        prefix, shared = r["array_prefix"], r["array_prefix"].split("_")[0]
        a = self.arrays
        baseline = r["source_sensitivity_record"]["source_fit_record"].get("estimated_physical")
        base_params = np.full(6, np.nan) if baseline is None else np.asarray(baseline, dtype=float)
        trial = a[prefix + "_candidate_parameters_SI"][i]
        actual, linear = (
            a[prefix + "_weighted_changes"][i],
            a[prefix + "_linear_weighted_changes"][i],
        )
        free = r["source_sensitivity_record"]["free_indices"]
        return dict(
            profile_id=profile,
            arm=arm,
            point_index=i,
            point=r["points"][i],
            path_status=r["status"],
            target_names=self.manifest["target_names"],
            target_units=self.manifest["target_units"],
            parameter_is_fixed=[k not in free for k in range(6)],
            baseline_parameters_SI=base_params,
            trial_parameters_SI=trial,
            parameter_changes_SI=trial - base_params,
            candidate_coordinates=a[prefix + "_candidate_coordinates"][i],
            baseline_coordinates=a.get(prefix + "_baseline_coordinates", np.full(6, np.nan)),
            lower_parameters_SI=a.get(prefix + "_lower_parameters_SI", np.full(6, np.nan)),
            upper_parameters_SI=a.get(prefix + "_upper_parameters_SI", np.full(6, np.nan)),
            pixel_centers_m=a[shared + "_pixel_centers_m"],
            pixel_edges_m=a.get(shared + "_pixel_edges_m"),
            grid_status="native_edges" if shared + "_pixel_edges_m" in a else "edges_unavailable",
            fit_mask=a[shared + "_fit_mask"],
            sigma_counts=a[shared + "_sigma_counts"],
            observed_counts=a[shared + "_observed_counts"],
            baseline_counts=a.get(prefix + "_baseline_counts", np.full(len(actual), np.nan)),
            predicted_counts=a[prefix + "_predicted_counts"][i],
            weighted_actual_changes=actual,
            weighted_linear_changes=linear,
            weighted_signed_remainder=actual - linear,
        )

    def _parameters_csv(self) -> bytes:
        rows = []
        for profile, arm in self.records:
            for index in range(len(self.records[profile, arm]["points"])):
                s = self._point(profile, arm, str(index))
                for axis, name in enumerate(s["target_names"]):
                    rows.append(
                        dict(
                            profile_id=profile,
                            arm=arm,
                            point_index=index,
                            support_step=s["point"]["support_step"],
                            point_status=s["point"]["status"],
                            target_name=name,
                            unit=s["target_units"][axis],
                            is_fixed=s["parameter_is_fixed"][axis],
                            baseline_value_SI=float(s["baseline_parameters_SI"][axis]),
                            trial_value_SI=float(s["trial_parameters_SI"][axis]),
                            change_SI=float(s["parameter_changes_SI"][axis]),
                            baseline_coordinate=float(s["baseline_coordinates"][axis]),
                            candidate_coordinate=float(s["candidate_coordinates"][axis]),
                            lower_bound_SI=float(s["lower_parameters_SI"][axis]),
                            upper_bound_SI=float(s["upper_parameters_SI"][axis]),
                            violates_bound=axis in s["point"]["violated_indices"],
                        )
                    )
        return _csv_bytes(rows)

    def _spectrum_csv(self, profile: str, arm: str, index: str) -> bytes:
        s = self._point(profile, arm, index)
        rows = []
        for i, center in enumerate(s["pixel_centers_m"]):
            edges = s["pixel_edges_m"]
            row = dict(
                profile_id=profile,
                arm=arm,
                point_index=int(index),
                point_status=s["point"]["status"],
                support_step=s["point"]["support_step"],
                pixel_index=i,
                pixel_center_m=float(center),
                pixel_left_m=None if edges is None else float(edges[i]),
                pixel_right_m=None if edges is None else float(edges[i + 1]),
                fit_mask=bool(s["fit_mask"][i]),
            )
            for field, key in (
                ("observed_counts", "observed_counts"),
                ("sigma_counts", "sigma_counts"),
                ("baseline_counts", "baseline_counts"),
                ("predicted_counts", "predicted_counts"),
                ("weighted_actual_change", "weighted_actual_changes"),
                ("weighted_linear_change", "weighted_linear_changes"),
                ("weighted_signed_remainder", "weighted_signed_remainder"),
            ):
                row[field] = float(s[key][i])
            rows.append(row)
        return _csv_bytes(rows)

    def response(self, route: str) -> tuple[bytes, str, str | None]:
        self._check()  # Applies to cached API, charts and exports, not only downloads.
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            lang = "en" if route.endswith("en.html") else "zh"
            return (
                (TEMPLATES / f"{ASSET_STEM}.html")
                .read_text("utf-8")
                .replace("{{LANG}}", lang)
                .encode("utf-8"),
                "text/html",
                None,
            )
        if route in {"/assets/analysis.js", "/assets/analysis.css"}:
            ext = route.rsplit(".", 1)[1]
            return (
                (TEMPLATES / f"{ASSET_STEM}.{ext}").read_bytes(),
                "text/javascript" if ext == "js" else "text/css",
                None,
            )
        if route == "/api/meta":
            return _canonical(browser._nullable(self._metadata())), "application/json", None
        if route == "/exports/parameters.csv":
            return self._parameters_csv(), "text/csv", "weak-path-parameters-SI.csv"
        parts = route.strip("/").split("/")
        if len(parts) == 5 and parts[:2] == ["api", "profiles"] and parts[3] == "arms":
            return (
                _canonical(browser._nullable(self._path(parts[2], parts[4]))),
                "application/json",
                None,
            )
        if (
            len(parts) == 7
            and parts[:2] == ["api", "profiles"]
            and parts[3] == "arms"
            and parts[5] == "points"
        ):
            return (
                _canonical(browser._nullable(self._point(parts[2], parts[4], parts[6]))),
                "application/json",
                None,
            )
        if (
            len(parts) == 5
            and parts[0] == "exports"
            and parts[3] == "points"
            and parts[4].endswith(".csv")
        ):
            return (
                self._spectrum_csv(parts[1], parts[2], parts[4][:-4]),
                "text/csv",
                f"native-{parts[1]}-{parts[2]}-{parts[4]}",
            )
        if len(parts) == 2 and parts[0] in {"downloads", "figures"}:
            name = parts[1]
            if name not in self.download_hashes or (
                parts[0] == "figures" and not name.endswith(".png")
            ):
                raise BrowserError(404, "unknown registered artifact")
            body = browser._safe_file(self.root, name).read_bytes()
            if "sha256:" + hashlib.sha256(body).hexdigest() != self.download_hashes[name]:
                raise BrowserError(409, "artifact changed during read")
            return (
                body,
                "image/png" if parts[0] == "figures" else "application/octet-stream",
                None if parts[0] == "figures" else name,
            )
        raise BrowserError(404, "unknown route")


class AnalysisBrowserHTTPServer(ThreadingHTTPServer):
    app: AnalysisBrowser
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    server: AnalysisBrowserHTTPServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(
        self, status: int, body: bytes, mime: str = "application/json", filename: str | None = None
    ) -> None:
        self.send_response(status)
        self.send_header(
            "Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else "")
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # The unified workbench embeds this read-only portal from a loopback origin; only the
        # frame-ancestors directive is widened, the rest of ``browser.CSP`` is emitted verbatim.
        csp = browser.CSP.replace(
            "frame-ancestors 'none'",
            "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*",
        )
        self.send_header("Content-Security-Policy", csp)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        try:
            authority = f"127.0.0.1:{self.server.server_address[1]}"
            origins = self.headers.get_all("Origin")
            if (
                self.headers.get_all("Host") != [authority]
                or self.headers.get("Sec-Fetch-Site", "none") not in {"none", "same-origin"}
                or (origins is not None and origins != [f"http://{authority}"])
            ):
                raise BrowserError(403, "same-origin loopback reads required")
            url = urlsplit(self.path)
            route = unquote(url.path, errors="strict")
            if (
                url.query
                or url.fragment
                or url.scheme
                or url.netloc
                or "\\" in route
                or ".." in route.split("/")
                or "\x00" in route
            ):
                raise BrowserError(404, "unknown route")
            self._send(200, *self.server.app.response(route))
        except (OSError, ValueError, KeyError) as error:
            self._send(getattr(error, "status", 422), _canonical(dict(error=str(error))))

    def do_POST(self) -> None:
        self.close_connection = True
        self._send(
            405, _canonical(dict(error="read-only analysis browser; write methods disabled"))
        )

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST


def create_analysis_browser_server(
    app: AnalysisBrowser, *, port: int | None = None
) -> AnalysisBrowserHTTPServer:
    server = AnalysisBrowserHTTPServer(
        ("127.0.0.1", app.config.port if port is None else port), _Handler
    )
    server.app = app
    return server


def audit_analysis_browser(app: AnalysisBrowser) -> dict[str, Any]:
    """Exercise views/exports; hash equality is not scientific accuracy certification."""
    meta = app.metadata()
    slots = []
    for profile, arm in app.records:
        for index in range(len(app.records[profile, arm]["points"])):
            s = json.loads(app.response(f"/api/profiles/{profile}/arms/{arm}/points/{index}")[0])
            rows = list(
                csv.DictReader(
                    io.StringIO(
                        app.response(f"/exports/{profile}/{arm}/points/{index}.csv")[0].decode(
                            "utf-8-sig"
                        )
                    )
                )
            )
            if len(rows) != len(s["pixel_centers_m"]):
                raise ValueError("export lost native pixels")
            for field, key in (
                ("pixel_center_m", "pixel_centers_m"),
                ("predicted_counts", "predicted_counts"),
                ("weighted_actual_change", "weighted_actual_changes"),
                ("weighted_signed_remainder", "weighted_signed_remainder"),
            ):
                replay = np.array([float(row[field]) if row[field] else np.nan for row in rows])
                expected = np.array([np.nan if v is None else v for v in s[key]])
                if not np.array_equal(replay, expected, equal_nan=True):
                    raise ValueError("CSV changed saved data/precision")
            slots.append(
                dict(
                    profile_id=profile,
                    arm=arm,
                    point_index=index,
                    status=s["point"]["status"],
                    native_csv_row_count=len(rows),
                )
            )
    parameters = list(
        csv.DictReader(io.StringIO(app.response("/exports/parameters.csv")[0].decode("utf-8-sig")))
    )
    if len(parameters) != meta["point_count"] * len(meta["target_names"]):
        raise ValueError("parameter export lost declared slots")
    downloads = []
    for name, digest in app.download_hashes.items():
        body = app.response("/downloads/" + name)[0]
        if "sha256:" + hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("download changed bound artifact")
        downloads.append(dict(name=name, sha256=digest, byte_count=len(body)))
    return dict(
        schema_version="1.0.0",
        method="saved_analysis_display_export_audit",
        generated_at_utc=datetime.now(UTC).isoformat(),
        status="passed",
        browser_metadata=meta,
        slots=slots,
        parameter_csv_row_count=len(parameters),
        downloads=downloads,
        all_bound_sources_unchanged=True,
        scope="saved views and exports; UI acceptance separate; not accuracy certification",
    )


def serve_analysis_browser(config_path: str | Path) -> None:
    app = AnalysisBrowser(config_path)
    server = create_analysis_browser_server(app)
    print(f"Read-only analysis: http://127.0.0.1:{app.config.port}/index.zh.html", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
