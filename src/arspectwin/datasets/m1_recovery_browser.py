"""Read-only native recovery viewer: frozen inputs, predictions and attempts only."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_browser as browser
from arspectwin.infer import m1_native_recovery_run as saved
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

BrowserError = browser.BrowserError
TEMPLATES = Path(__file__).parent / "templates"
METHOD = "read_only_frozen_native_recovery_browser"
ASSET_STEM = "m1_dataset_browser.recovery"


class RegisteredRecovery(StrictModel):
    alias: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    directory: Path


class RecoveryBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    workbench_port: int | None = Field(default=None, ge=1024, le=65535)
    dataset_browser_port: int | None = Field(default=None, ge=1024, le=65535)
    runs: tuple[RegisteredRecovery, ...] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_aliases(self) -> RecoveryBrowserConfig:
        if len({r.alias for r in self.runs}) != len(self.runs):
            raise ValueError("recovery aliases must be unique")
        return self


def _arrays(path: Path) -> dict[str, Any]:
    with np.load(path, allow_pickle=False) as archive:
        return {name: archive[name].copy() for name in archive.files}


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    if not rows:
        raise ValueError("empty export")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(browser._nullable(rows))  # None -> empty field, never zero.
    return output.getvalue().encode("utf-8-sig")


class NativeRecoveryBrowser:
    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).resolve()
        self.config = RecoveryBrowserConfig.model_validate(
            yaml.safe_load(self.config_path.read_bytes())
        )
        self.roots = {
            r.alias: (self.config_path.parent / r.directory).resolve() for r in self.config.runs
        }
        roots = list(self.roots.values())
        if any(
            a.is_relative_to(b) or b.is_relative_to(a)
            for i, a in enumerate(roots)
            for b in roots[i + 1 :]
        ):
            raise ValueError("registered recovery directories must not overlap")
        self.bindings: dict[str, str] = {}
        self.runs: dict[str, dict[str, Any]] = {}
        self.native: dict[str, dict[str, dict[str, Any]]] = {}
        self.fitted: dict[str, dict[str, dict[str, Any]]] = {}
        self.download_hashes: dict[str, dict[str, str]] = {}
        self.records: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}
        self.attempts: dict[str, dict[tuple[str, int], list[dict[str, Any]]]] = {}
        # New assets match the existing datasets package-data glob; no frozen entrypoint edit.
        for path in (
            self.config_path,
            Path(__file__),
            Path(browser.__file__),
            Path(__file__).resolve().parents[3] / "workflows/serve_native_recovery.py",
            *(TEMPLATES / f"{ASSET_STEM}.{ext}" for ext in ("html", "css", "js")),
        ):
            # Workflow exists in a source checkout, but is not required inside an installed wheel.
            if path.name == "serve_native_recovery.py" and not path.is_file():
                continue
            self._pin(path, file_sha256(path))
        for alias, root in self.roots.items():
            saved.validate_native_recovery(
                root
            )  # Replay frozen objectives; no CPU corners or optimization.
            p = json.loads((root / saved.MANIFEST).read_bytes())
            self.runs[alias] = p
            hashes = dict(p["output_hashes"])
            hashes.update(
                {name: file_sha256(root / name) for name in (saved.MANIFEST, saved.STATE)}
            )
            self.download_hashes[alias] = hashes
            for relative, digest in hashes.items():
                self._pin(browser._safe_file(root, relative), digest)
            for record in p["source_bindings"]:
                self._pin(Path(record["path"]), record["sha256"])
            self.native[alias] = {
                name: _arrays(root / f"native/{name}.npz") for name in p["backend_profiles"]
            }
            self.fitted[alias] = {
                name: _arrays(root / f"native/fitted.{name}.npz") for name in p["backend_profiles"]
            }
            self.records[alias] = {
                (r["arm"], r["global_sample_index"]): r for r in p["sample_records"]
            }
            self.attempts[alias] = {}
            for attempt in p["optimizer_attempts"]:
                key = (attempt["arm"], attempt["global_sample_index"])
                self.attempts[alias].setdefault(key, []).append(attempt)
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def _pin(self, path: Path, digest: str) -> None:
        absolute = path.absolute()
        if absolute != absolute.resolve() or any(
            p.is_symlink() for p in (absolute, *absolute.parents)
        ):
            raise ValueError("symlinked registered files are not accepted")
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

    def _run(self, alias: str) -> dict[str, Any]:
        if alias not in self.runs:
            raise BrowserError(404, "unknown registered recovery")
        return self.runs[alias]

    def metadata(self) -> dict[str, Any]:
        return dict(
            schema_version="1.0.0",
            method=METHOD,
            read_only=True,
            browser_identity=self.identity,
            binding_count=len(self.bindings),
            new_optimizer_execution_count=0,
            new_cpu_propagation_count=0,
            workbench_base_url=(
                f"http://127.0.0.1:{self.config.workbench_port}"
                if self.config.workbench_port
                else None
            ),
            dataset_browser_base_url=(
                f"http://127.0.0.1:{self.config.dataset_browser_port}"
                if self.config.dataset_browser_port
                else None
            ),
            runs=[
                dict(alias=alias, run_id=p["config"]["run_id"]) for alias, p in self.runs.items()
            ],
        )

    def run_metadata(self, alias: str) -> dict[str, Any]:
        p = self._run(alias)
        arms = p["config"]["fit_arms"]
        observations = []
        for (arm, index), record in self.records[alias].items():
            if arm == arms[0]:
                observations.append(
                    dict(
                        record,
                        arm_statuses={a: self.records[alias][(a, index)]["status"] for a in arms},
                    )
                )
        return dict(
            alias=alias,
            run_id=p["config"]["run_id"],
            source_kind="simulation_development",
            evaluation_ready=False,
            manifest_sha256=self.download_hashes[alias][saved.MANIFEST],
            observation_slot_count=len(observations),
            arm_slot_count=len(p["sample_records"]),
            requested_observation_count=p["requested_observation_count"],
            optimizer_attempt_count=p["optimizer_attempt_count"],
            observations=observations,
            target_names=p["target_names"],
            target_units=p["target_units"],
            arms=arms,
            config=p["config"],
            comparison_metrics=p["comparison_metrics"],
            profiles=[
                dict(
                    profile_id=name,
                    pixel_count=len(a["pixel_centers_m"]),
                    observation_slot_count=len(a["global_sample_index"]),
                    admission_status=p["backend_profiles"][name]["status"],
                )
                for name, a in self.native[alias].items()
            ],
            downloads=sorted(self.download_hashes[alias]),
        )

    def sample(self, alias: str, profile: str, index: str) -> dict[str, Any]:
        p = self._run(alias)
        if profile not in self.native[alias] or not re.fullmatch(r"0|[1-9][0-9]{0,8}", index):
            raise BrowserError(404, "unknown profile/sample")
        arrays = self.native[alias][profile]
        matches = np.flatnonzero(arrays["global_sample_index"] == int(index))
        if len(matches) != 1:
            raise BrowserError(404, "sample does not belong to this instrument profile")
        row = int(matches[0])
        observed, sigma = arrays["spectra_counts"][row], arrays["sigma_counts"][row]
        mask = arrays["geometry_mask"] & arrays["feature_mask"][row]
        valid = mask & np.isfinite(observed) & np.isfinite(sigma) & (sigma > 0)
        arms: dict[str, Any] = {}
        for ai, arm in enumerate(p["config"]["fit_arms"]):
            prediction = self.fitted[alias][profile]["predicted_counts"][ai, row]
            residual = np.full(observed.shape, np.nan)
            finite = valid & np.isfinite(prediction)
            residual[finite] = (prediction[finite] - observed[finite]) / sigma[finite]
            key = (arm, int(index))
            arms[arm] = dict(
                record=self.records[alias][key],
                predicted_counts=prediction,
                weighted_residual=residual,
                residual_finite_pixel_count=int(finite.sum()),
                displayed_data_chi_square=(
                    float(np.dot(residual[finite], residual[finite])) if np.any(finite) else None
                ),
                parameter_is_fixed=[False] * 4 + [arm == "fixed_shapes"] * 2,
                attempts=self.attempts[alias].get(key, []),
            )
        return dict(
            record=self.records[alias][(p["config"]["fit_arms"][0], int(index))],
            source_kind="simulation_development",
            target_names=p["target_names"],
            target_units=p["target_units"],
            targets_SI=arrays["targets_SI"][row],
            exposure_s=float(arrays["exposure_s"][row]),
            pixel_centers_m=arrays["pixel_centers_m"],
            pixel_edges_m=arrays["pixel_edges_m"],
            spectra_counts=observed,
            sigma_counts=sigma,
            geometry_mask=arrays["geometry_mask"],
            feature_mask=arrays["feature_mask"][row],
            fit_mask=mask,
            residual_valid_mask=valid,
            arms=arms,
        )

    def spectrum_csv(self, alias: str, profile: str, index: str) -> bytes:
        s = self.sample(alias, profile, index)
        rows = []
        for i, center in enumerate(s["pixel_centers_m"]):
            row = dict(
                global_sample_index=int(index),
                profile_id=profile,
                pixel_index=i,
                pixel_left_m=float(s["pixel_edges_m"][i]),
                pixel_right_m=float(s["pixel_edges_m"][i + 1]),
                pixel_center_m=float(center),
                exposure_s=s["exposure_s"],
                observed_counts=float(s["spectra_counts"][i]),
                sigma_counts=float(s["sigma_counts"][i]),
                geometry_mask=bool(s["geometry_mask"][i]),
                feature_mask=bool(s["feature_mask"][i]),
                fit_mask=bool(s["fit_mask"][i]),
                residual_valid_mask=bool(s["residual_valid_mask"][i]),
            )
            for arm, result in s["arms"].items():
                row[arm + "_predicted_counts"] = float(result["predicted_counts"][i])
                row[arm + "_weighted_residual"] = float(result["weighted_residual"][i])
                row[arm + "_status"] = result["record"]["status"]
            rows.append(row)
        return _csv_bytes(rows)

    def parameters_csv(self, alias: str) -> bytes:
        p = self._run(alias)
        rows = []
        for record in p["sample_records"]:
            sample = self.sample(alias, record["profile_id"], str(record["global_sample_index"]))
            estimates = record.get("estimated_physical")
            for i, name in enumerate(p["target_names"]):
                rows.append(
                    dict(
                        global_sample_index=record["global_sample_index"],
                        profile_id=record["profile_id"],
                        source_dataset_index=record["source_dataset_index"],
                        source_sample_index=record["source_sample_index"],
                        source_physical_group=record["source_physical_group"],
                        frozen_split=record["frozen_split"],
                        arm=record["arm"],
                        status=record["status"],
                        recovery_requested=record["recovery_requested"],
                        best_on_boundary=record.get("best_on_boundary"),
                        inconsistent_solutions=record.get("inconsistent_solutions"),
                        target_name=name,
                        unit=p["target_units"][i],
                        is_fixed=(record["arm"] == "fixed_shapes" and i >= 4),
                        simulated_target_value_SI=float(sample["targets_SI"][i]),
                        estimated_value_SI=estimates[i] if estimates is not None else None,
                    )
                )
        return _csv_bytes(rows)

    def response(self, route: str) -> tuple[bytes, str, str | None]:
        self._check()  # Refuse stale cached spectra/results when any pinned source drifts.
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            language = "en" if route.endswith("en.html") else "zh"
            html = (TEMPLATES / f"{ASSET_STEM}.html").read_text("utf-8")
            return html.replace("{{LANG}}", language).encode("utf-8"), "text/html", None
        if route in {"/assets/recovery-browser.js", "/assets/recovery-browser.css"}:
            ext = route.rsplit(".", 1)[1]
            return (
                (TEMPLATES / f"{ASSET_STEM}.{ext}").read_bytes(),
                ("text/javascript" if ext == "js" else "text/css"),
                None,
            )
        if route == "/api/meta":
            return _canonical(self.metadata()), "application/json", None
        parts = route.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "runs"]:
            return (
                _canonical(browser._nullable(self.run_metadata(parts[2]))),
                "application/json",
                None,
            )
        if (
            len(parts) == 7
            and parts[0] in {"api", "exports"}
            and parts[1] == "runs"
            and parts[3] == "profiles"
            and parts[5] == "samples"
        ):
            if parts[0] == "api":
                return (
                    _canonical(browser._nullable(self.sample(parts[2], parts[4], parts[6]))),
                    "application/json",
                    None,
                )
            if parts[6].endswith(".csv"):
                index = parts[6][:-4]
                return (
                    self.spectrum_csv(parts[2], parts[4], index),
                    "text/csv",
                    f"native-{parts[4]}-{index}.csv",
                )
        if len(parts) == 3 and parts[0] == "exports" and parts[2] == "parameters.csv":
            return self.parameters_csv(parts[1]), "text/csv", "native-recovery-parameters-SI.csv"
        if len(parts) >= 3 and parts[0] in {"downloads", "figures"}:
            alias, relative = parts[1], "/".join(parts[2:])
            self._run(alias)
            if relative not in self.download_hashes[alias] or (
                parts[0] == "figures"
                and relative not in {"target-comparison.png", "physical-parity.png"}
            ):
                raise BrowserError(404, "unknown registered artifact")
            path = browser._safe_file(self.roots[alias], relative)
            body = path.read_bytes()
            if (
                "sha256:" + hashlib.sha256(body).hexdigest()
                != self.download_hashes[alias][relative]
            ):
                raise BrowserError(409, "artifact changed during read")
            return (
                body,
                "image/png" if parts[0] == "figures" else "application/octet-stream",
                None if parts[0] == "figures" else path.name,
            )
        raise BrowserError(404, "unknown route")


class RecoveryBrowserHTTPServer(ThreadingHTTPServer):
    app: NativeRecoveryBrowser
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    server: RecoveryBrowserHTTPServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10.0)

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
            body, mime, name = self.server.app.response(route)
            self._send(200, body, mime, name)
        except (OSError, ValueError, KeyError) as error:
            self._send(getattr(error, "status", 422), _canonical(dict(error=str(error))))

    def do_POST(self) -> None:
        self.close_connection = True
        self._send(
            405, _canonical(dict(error="read-only recovery browser; write methods disabled"))
        )

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST


def create_recovery_browser_server(
    app: NativeRecoveryBrowser, *, port: int | None = None
) -> RecoveryBrowserHTTPServer:
    server = RecoveryBrowserHTTPServer(
        ("127.0.0.1", app.config.port if port is None else port), _Handler
    )
    server.app = app
    return server


def audit_recovery_browser(app: NativeRecoveryBrowser) -> dict[str, Any]:
    """Audit the actual display/export contract, not browser interaction or fit accuracy."""
    app._check()
    runs = []
    for alias, p in app.runs.items():
        observations = app.run_metadata(alias)["observations"]
        fitted_rows = []
        for record in observations:
            sample = app.sample(alias, record["profile_id"], str(record["global_sample_index"]))
            for arm, result in sample["arms"].items():
                stored = result["record"]
                if stored.get("estimated_physical") is not None:
                    if result["residual_finite_pixel_count"] != stored[
                        "fit_pixel_count"
                    ] or not np.isclose(
                        result["displayed_data_chi_square"],
                        stored["data_chi_square"],
                        **p["replay_chi_square_tolerance"],
                    ):
                        raise ValueError("displayed residuals do not reproduce saved fit objective")
                    fitted_rows.append(
                        dict(
                            global_sample_index=record["global_sample_index"],
                            profile_id=record["profile_id"],
                            arm=arm,
                            status=stored["status"],
                            best_on_boundary=stored["best_on_boundary"],
                            inconsistent_solutions=stored["inconsistent_solutions"],
                            fit_pixel_count=stored["fit_pixel_count"],
                            saved_data_chi_square=stored["data_chi_square"],
                            displayed_data_chi_square=result["displayed_data_chi_square"],
                        )
                    )
            if record["recovery_requested"]:
                exported = list(
                    csv.DictReader(
                        io.StringIO(
                            app.spectrum_csv(
                                alias, record["profile_id"], str(record["global_sample_index"])
                            ).decode("utf-8-sig")
                        )
                    )
                )
                if len(exported) != len(sample["spectra_counts"]):
                    raise ValueError("export lost native pixels")
                for key, values in (
                    ("observed_counts", sample["spectra_counts"]),
                    ("pixel_left_m", sample["pixel_edges_m"][:-1]),
                    ("pixel_right_m", sample["pixel_edges_m"][1:]),
                ):
                    replay = np.asarray(
                        [float(row[key]) if row[key] else np.nan for row in exported]
                    )
                    if not np.array_equal(replay, values, equal_nan=True):
                        raise ValueError("CSV changed native data or precision")
        parameters = list(
            csv.DictReader(io.StringIO(app.parameters_csv(alias).decode("utf-8-sig")))
        )
        if len(parameters) != len(p["sample_records"]) * len(p["target_names"]):
            raise ValueError("parameter export lost arm/observation/target slots")
        downloads = []
        for relative, digest in app.download_hashes[alias].items():
            body, _, _ = app.response(f"/downloads/{alias}/{relative}")
            if "sha256:" + hashlib.sha256(body).hexdigest() != digest:
                raise ValueError("download changed bound artifact")
            downloads.append(dict(relative_path=relative, sha256=digest, byte_count=len(body)))
        runs.append(
            dict(
                alias=alias,
                manifest_sha256=app.download_hashes[alias][saved.MANIFEST],
                source_binding_count=len(p["source_bindings"]),
                observation_slot_count=len(observations),
                arm_slot_count=len(p["sample_records"]),
                requested_observation_count=p["requested_observation_count"],
                native_spectrum_csv_count=p["requested_observation_count"],
                parameter_csv_row_count=len(parameters),
                fitted_residual_records=fitted_rows,
                downloads=downloads,
                all_original_sources_unchanged=True,
            )
        )
    app._check()
    return dict(
        schema_version="1.0.0",
        method="frozen_native_recovery_display_export_audit",
        generated_at_utc=datetime.now(UTC).isoformat(),
        status="passed",
        browser_metadata=app.metadata(),
        runs=runs,
        scope=(
            "native residuals and exports; browser UI acceptance documented separately; "
            "no accuracy certification"
        ),
    )


def serve_native_recovery_browser(config_path: str | Path) -> None:
    app = NativeRecoveryBrowser(config_path)
    server = create_recovery_browser_server(app)
    print(
        f"Read-only native recovery: http://127.0.0.1:{app.config.port}/index.zh.html", flush=True
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
