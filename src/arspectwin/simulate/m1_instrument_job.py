"""Run-once, provenance-bound instrument variants of the existing CPU golden forward chain."""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import (
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.instrument.config import LoadedGeneralSpectrometerModel
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_operating_sweep as cpu
from arspectwin.simulate import m1_simulation_job as durable
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST
from arspectwin.simulate.m1_simulation_demo import validate_m1_simulation_demo
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_spectrum

METHOD = "durable_run_once_m1_instrument_profile_cpu"
PROFILE_PATTERN = r"^[a-z][a-z0-9-]{0,39}$"


class M1InstrumentJobRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    job_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    backend: Literal["m1_instrument_profile_cpu"]
    profile_id: str = Field(pattern=PROFILE_PATTERN)
    instrument_config: Path
    operating_sweep: cpu.M1OperatingSweepConfig


def instrument_metadata(
    profile_id: str,
    loaded: LoadedGeneralSpectrometerModel,
) -> dict[str, Any]:
    c = loaded.config
    return dict(
        profile_id=profile_id,
        model_id=c.model_id,
        simulation_assumption_only=True,
        wavelength_medium=c.wavelength_medium,
        wavelength_bounds_m=[c.wavelength_min_nm * 1e-9, c.wavelength_max_nm * 1e-9],
        pixel_count=c.pixel_count,
        pixel_width_m=(c.wavelength_max_nm - c.wavelength_min_nm) * 1e-9 / c.pixel_count,
        ilsf_wavelength_m=[v * 1e-9 for v in c.ilsf_wavelength_nm],
        ilsf_fwhm_m=[v * 1e-9 for v in c.ilsf_fwhm_nm],
        instrument_config_path=str(loaded.path),
        instrument_config_sha256=loaded.file_hash,
    )


def _resolved(request: M1InstrumentJobRequest, origin: Path) -> M1InstrumentJobRequest:
    return request.model_copy(
        update={
            "instrument_config": (origin.parent / request.instrument_config).resolve(),
            "operating_sweep": request.operating_sweep.model_copy(
                update={
                    "source_demo_directory": (
                        origin.parent / request.operating_sweep.source_demo_directory
                    ).resolve(),
                }
            ),
        }
    )


def _instrument(request: M1InstrumentJobRequest) -> LoadedGeneralSpectrometerModel:
    loaded = load_general_spectrometer_config(request.instrument_config)
    if not loaded.config.simulation_assumption_only:
        raise ValueError("instrument profile must explicitly declare simulation assumptions")
    if loaded.model.nonlinearity_curvature != 0:
        raise ValueError("instrument profile requires the existing linear-count CPU backend")
    lo, hi = loaded.model.pixel_centers_m[[0, -1]]
    for bounds in (
        request.operating_sweep.plot_wavelength_bounds_m,
        request.operating_sweep.focus_wavelength_bounds_m,
    ):
        if (
            bounds[0] < loaded.config.wavelength_min_nm * 1e-9
            or (bounds[1] > loaded.config.wavelength_max_nm * 1e-9)
            or not np.any(
                (loaded.model.pixel_centers_m >= bounds[0])
                & (loaded.model.pixel_centers_m <= bounds[1])
            )
        ):
            raise ValueError("instrument profile display window lies outside detector domain")
    if not lo < hi:
        raise ValueError("instrument profile must have increasing pixel centers")
    return loaded


def submit_instrument_job(request_path: str | Path, directory: str | Path) -> Path:
    origin, root = Path(request_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite instrument job")
    raw = origin.read_bytes()
    request = _resolved(M1InstrumentJobRequest.model_validate(yaml.safe_load(raw)), origin)
    _instrument(request)
    parent_path = request.operating_sweep.source_demo_directory / DEMO_MANIFEST
    parent = durable._read(parent_path)
    bindings = [
        dict(
            role="instrument_job_implementation",
            path=str(Path(__file__).resolve()),
            sha256=file_sha256(__file__),
        ),
        dict(
            role="cpu_backend_implementation",
            path=str(Path(cpu.__file__).resolve()),
            sha256=file_sha256(cpu.__file__),
        ),
        dict(
            role="durable_job_implementation",
            path=str(Path(durable.__file__).resolve()),
            sha256=file_sha256(durable.__file__),
        ),
        dict(
            role="instrument_override",
            path=str(request.instrument_config),
            sha256=file_sha256(request.instrument_config),
        ),
        dict(role="source_demo_manifest", path=str(parent_path), sha256=file_sha256(parent_path)),
        *parent["source_records"],
    ]
    if len({r["role"] for r in bindings}) != len(bindings):
        raise ValueError("instrument job source roles must be unique")
    durable._assert_sources(dict(source_bindings=bindings))
    root.mkdir(parents=True, exist_ok=False)
    (root / "request.yaml").write_bytes(raw)
    (root / "request.resolved.json").write_bytes(
        durable._canonical(request.model_dump(mode="json")) + b"\n"
    )
    (root / "operating.config.json").write_bytes(
        durable._canonical(request.operating_sweep.model_dump(mode="json")) + b"\n"
    )
    spec = dict(
        schema_version="1.0.0",
        method=METHOD,
        job_id=request.job_id,
        request_origin=dict(path=str(origin), sha256=file_sha256(root / "request.yaml")),
        snapshot_hashes={name: file_sha256(root / name) for name in durable.SNAPSHOTS},
        source_bindings=bindings,
        validation_status="simulation_assumptions_only",
    )
    (root / durable.SPEC_NAME).write_bytes(durable._canonical(spec) + b"\n")
    durable._write_state(
        root,
        dict(
            schema_version="1.0.0",
            method=METHOD,
            job_id=request.job_id,
            input_manifest_sha256=file_sha256(root / durable.SPEC_NAME),
            status="queued",
            history=[dict(status="queued", timestamp_utc=durable._now())],
            duration_s=None,
            result=None,
            error=None,
            artifacts=[],
        ),
    )
    return root


def load_request(root: Path) -> M1InstrumentJobRequest:
    return M1InstrumentJobRequest.model_validate(durable._read(root / "request.resolved.json"))


def _load(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    if file_sha256(root / durable.SPEC_NAME) != state["input_manifest_sha256"]:
        raise ValueError("instrument job input manifest hash mismatch")
    spec = durable._read(root / durable.SPEC_NAME)
    if (
        spec["method"] != METHOD
        or spec["schema_version"] != "1.0.0"
        or spec["job_id"] != state["job_id"]
        or spec["validation_status"] != "simulation_assumptions_only"
        or set(spec["snapshot_hashes"]) != set(durable.SNAPSHOTS)
    ):
        raise ValueError("instrument job input identity mismatch")
    for name, digest in spec["snapshot_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("instrument job snapshot hash mismatch")
    raw = M1InstrumentJobRequest.model_validate(
        yaml.safe_load((root / "request.yaml").read_bytes())
    )
    request = _resolved(raw, Path(spec["request_origin"]["path"]))
    if (
        spec["request_origin"]["sha256"] != spec["snapshot_hashes"]["request.yaml"]
        or request.job_id != state["job_id"]
        or load_request(root) != request
        or durable._read(root / "operating.config.json")
        != request.operating_sweep.model_dump(mode="json")
    ):
        raise ValueError("instrument job request replay mismatch")
    bound = [r for r in spec["source_bindings"] if r["role"] == "instrument_override"]
    if len(bound) != 1 or Path(bound[0]["path"]).resolve() != request.instrument_config:
        raise ValueError("instrument override binding mismatch")
    return spec


def inspect_instrument_job(directory: str | Path) -> dict[str, Any]:
    """Read-only state/snapshot/artifact checks, without physical propagation or source replay."""
    root = Path(directory).resolve()
    state = durable._read(root / durable.STATE_NAME)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    status = state["status"]
    if (
        state["method"] != METHOD
        or state["schema_version"] != "1.0.0"
        or status not in {"queued", "running", "completed", "failed"}
        or state["content_sha256"]
        != "sha256:" + hashlib.sha256(durable._canonical(clean)).hexdigest()
    ):
        raise ValueError("instrument job state identity mismatch")
    _load(root, state)
    expected = ["queued"] + ([] if status == "queued" else ["running"])
    if status in {"completed", "failed"}:
        expected.append(status)
    if [r["status"] for r in state["history"]] != expected:
        raise ValueError("instrument job lifecycle mismatch")
    for row in state["history"]:
        if set(row) != {"status", "timestamp_utc"} or datetime.fromisoformat(
            row["timestamp_utc"]
        ).utcoffset() != UTC.utcoffset(None):
            raise ValueError("instrument job history must use UTC")
    if status != "queued":
        claim = durable._read(root / durable.CLAIM_NAME)
        if (
            claim["job_id"] != state["job_id"]
            or type(claim["pid"]) is not int
            or claim["pid"] <= 0
            or claim["timestamp_utc"] != state["history"][1]["timestamp_utc"]
        ):
            raise ValueError("instrument job runner claim mismatch")
    if status in {"queued", "running"}:
        if (
            any(state[k] is not None for k in ("result", "error", "duration_s"))
            or state["artifacts"]
        ):
            raise ValueError("nonterminal instrument job cannot claim results")
    else:
        if (
            not isinstance(state["duration_s"], (int, float))
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
            or state["artifacts"] != durable._inventory(root)
        ):
            raise ValueError("instrument job terminal artifact/duration mismatch")
        if status == "completed" and (state["result"] is None or state["error"] is not None):
            raise ValueError("instrument job completed outcome mismatch")
        if status == "failed" and (state["result"] is not None or not state["error"]):
            raise ValueError("failed instrument job must preserve error")
    return state


def build_instrument_sweep(root: Path) -> cpu.BuiltM1OperatingSweep:
    """Use the frozen source population/lines and unchanged CPU kernels with another detector."""
    request = load_request(root)
    config, loaded = request.operating_sweep, _instrument(request)
    source = config.source_demo_directory
    validate_m1_simulation_demo(source)
    parent = durable._read(source / DEMO_MANIFEST)
    matches = [r for r in parent["case_records"] if r["case_id"] == config.source_case_id]
    if len(matches) != 1 or matches[0]["status"] != "ready":
        raise ValueError("instrument source case is not uniquely ready")
    inputs = {r["role"]: r for r in parent["source_records"]}
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    transitions = match_line_selection(
        atomic.snapshot, load_line_selection(inputs["line_selection"]["path"])
    )
    preview = load_m1_simulation_preview_config(inputs["preview_config"]["path"]).config
    sizes = (preview.source_grid_points, 2 * (preview.source_grid_points - 1) + 1)
    grids = [
        np.linspace(
            preview.source_wavelength_min_nm * 1e-9, preview.source_wavelength_max_nm * 1e-9, size
        )
        for size in sizes
    ]

    def evaluate(
        physical: list[float], model: GeneralSpectrometerModel
    ) -> tuple[cpu.FloatArray, cpu.FloatArray]:
        current = response_tilt_model(model, physical[4])
        results = []
        for grid in grids:
            intrinsic = atomic_m1_spectrum(
                atomic.snapshot,
                transitions,
                grid,
                excitation_temperature_eV=physical[0],
                total_upper_column_density_m2=physical[1],
                gaussian_sigma_m=physical[2],
                lorentz_hwhm_m=0.0,
                wavelength_medium=current.wavelength_medium,
            )
            density = np.add(
                intrinsic.spectral_density_W_m2_sr_m,
                physical[3] * _source_continuum_shape(grid, physical[5]),
            )
            results.append(
                simulate_general_spectrometer(
                    grid,
                    density,
                    current,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=current.wavelength_medium,
                ).expected_linear_counts
            )
        return results[0], results[1]

    built = cpu.run_m1_operating_sweep(config, matches[0]["truth_physical"], loaded.model, evaluate)
    built.payload.update(
        config_path=str(root / "operating.config.json"),
        source_records=[
            dict(
                role="operating_config",
                path=str(root / "operating.config.json"),
                sha256=file_sha256(root / "operating.config.json"),
            ),
            *_load(root, durable._read(root / durable.STATE_NAME))["source_bindings"],
        ],
        atomic_sources=[s.model_dump(mode="json") for s in atomic.snapshot.sources],
        source_grid_points_coarse=sizes[0],
        source_grid_points_fine=sizes[1],
        selection_review_status=durable._read(Path(inputs["cpu_manifest"]["path"]))[
            "selection_review_status"
        ],
        instrument_profile=instrument_metadata(request.profile_id, loaded),
    )
    return built


def _validate_output(root: Path) -> None:
    cpu.validate_m1_operating_sweep(root / "outputs")
    request = load_request(root)
    loaded = _instrument(request)
    payload = durable._read(root / "outputs" / cpu.MANIFEST_NAME)
    with np.load(root / "outputs" / cpu.ARRAYS_NAME, allow_pickle=False) as arrays:
        if not np.array_equal(arrays["pixel_centers_m"], loaded.model.pixel_centers_m):
            raise ValueError("instrument profile pixel-grid replay mismatch")
    if (
        payload["instrument_profile"] != instrument_metadata(request.profile_id, loaded)
        or payload["base_exposure_s"] != loaded.model.exposure_s
        or any(
            payload[k] != getattr(loaded.model, k)
            for k in ("full_well_counts", "read_noise_std_counts", "adc_bits", "dark_rate_counts_s")
        )
    ):
        raise ValueError("instrument profile result replay mismatch")


def validate_instrument_job(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = inspect_instrument_job(root)
    if state["status"] != "failed":
        durable._assert_sources(_load(root, state))
    if state["status"] == "completed":
        _validate_output(root)
        if state["result"] != durable._result(root):
            raise ValueError("instrument job result replay mismatch")
    return state


def run_instrument_job(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = inspect_instrument_job(root)
    if state["status"] != "queued":
        raise ValueError("only a queued instrument job can run")
    claim = dict(job_id=state["job_id"], pid=os.getpid(), timestamp_utc=durable._now())
    with (root / durable.CLAIM_NAME).open("xb") as stream:
        stream.write(durable._canonical(claim) + b"\n")
    started = perf_counter()
    state.update(status="running")
    state["history"].append(dict(status="running", timestamp_utc=claim["timestamp_utc"]))
    durable._write_state(root, state)
    try:
        durable._assert_sources(_load(root, state))
        built = build_instrument_sweep(root)
        durable._assert_sources(_load(root, state))
        cpu.write_m1_operating_sweep(built, root / "outputs")
        _validate_output(root)
        durable._assert_sources(_load(root, state))
        state.update(status="completed", result=durable._result(root))
    except BaseException as error:
        state.update(
            status="failed", result=None, error=dict(type=type(error).__name__, message=str(error))
        )
        if not isinstance(error, Exception):
            raise
    finally:
        state.update(duration_s=perf_counter() - started, artifacts=durable._inventory(root))
        state["history"].append(dict(status=state["status"], timestamp_utc=durable._now()))
        durable._write_state(root, state)
    return state
