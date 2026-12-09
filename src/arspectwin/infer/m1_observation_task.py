"""Durable, run-once SI recovery of native observations without truth-valued inputs."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import scipy
import yaml
from pydantic import Field, model_validator
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer import m1_native_forward as fast_module
from arspectwin.infer import m1_native_recovery as numerical
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer.m1_joint_response_background import (
    decode_joint_parameters,
    encode_joint_parameters,
)
from arspectwin.infer.m1_native_recovery import (
    backend_agreement,
    fit_observation_SI,
    starts_from_bounds,
)
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import (
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _write_state
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_spectrum

STATE = "job.state.json"  # Reuse unchanged atomic state writer's exact filename.
SPEC = "task.inputs.manifest.json"
RESULT = "observation-recovery.manifest.json"
ADMISSION = "backend-admission.manifest.json"
CLAIM = "runner.claim.json"
METHOD = "run_once_truth_free_native_count_SI_recovery"
TARGET_NAMES = (
    "excitation_temperature_K",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
    "response_tilt_fraction",
    "background_slope_fraction",
)
TARGET_UNITS = ("K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1")
_build_backend = fast_module.build_native_forward


class ObservationTaskRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    task_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    observation_directory: Path
    instrument_config: Path
    atomic_snapshot: Path
    line_selection: Path
    preview_config: Path
    fit_wavelength_bounds_m: tuple[float, float]
    lower_parameters_SI: tuple[float, float, float, float, float, float]
    upper_parameters_SI: tuple[float, float, float, float, float, float]
    initial_bound_fractions: tuple[float, ...] = Field(min_length=1, max_length=8)
    fit_arms: tuple[numerical.Arm, ...] = Field(min_length=1, max_length=2)
    fixed_shapes: tuple[float, float]
    relative_solution_tolerance: float = Field(gt=0, allow_inf_nan=False)
    minimum_fit_pixels: int = Field(ge=7)

    @model_validator(mode="after")
    def declared_support(self) -> ObservationTaskRequest:
        starts_from_bounds(
            np.asarray(self.lower_parameters_SI),
            np.asarray(self.upper_parameters_SI),
            self.initial_bound_fractions,
        )
        if (
            len(set(self.fit_arms)) != len(self.fit_arms)
            or not np.isfinite(self.fit_wavelength_bounds_m).all()
            or not 0 < self.fit_wavelength_bounds_m[0] < self.fit_wavelength_bounds_m[1]
            or not np.isfinite(self.fixed_shapes).all()
            or any(
                not lo <= fixed <= hi
                for fixed, lo, hi in zip(
                    self.fixed_shapes,
                    self.lower_parameters_SI[4:],
                    self.upper_parameters_SI[4:],
                    strict=True,
                )
            )
        ):
            raise ValueError(
                "unique arms, finite wavelength domain and in-bound fixed shapes required"
            )
        return self


def _read(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("task JSON must be a mapping")
    return value


def _write(path: Path, value: Any) -> None:
    path.write_bytes(_canonical(value) + b"\n")


def _inventory(root: Path) -> dict[str, str]:
    found = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("task inventory escape")
        if path.is_file() and path.name not in {STATE, "job.state.pending.json"}:
            found[path.relative_to(root).as_posix()] = file_sha256(path)
    return found


def _checkpoint(root: Path, state: dict[str, Any], phase: str) -> None:
    state["phase"] = phase
    state["history"].append(dict(phase=phase, timestamp_utc=_now()))
    state["output_hashes"] = _inventory(root)
    _write_state(root, state)


def inspect_observation_task(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    checksum = (
        "sha256:"
        + hashlib.sha256(
            _canonical({k: v for k, v in state.items() if k != "content_sha256"})
        ).hexdigest()
    )
    if (
        state["directory"] != str(root)
        or state["method"] != METHOD
        or state["content_sha256"] != checksum
    ):
        raise ValueError("task state identity/checksum mismatch")
    if state["output_hashes"] != _inventory(root):
        raise ValueError("task inventory hash mismatch; running transition or changed file")
    return state


def _load_instrument(path: Path) -> GeneralSpectrometerModel:
    return load_general_spectrometer_config(path).model


def _geometry(
    config: ObservationTaskRequest,
    packet: inputs.ObservationPacket,
    model: GeneralSpectrometerModel,
) -> Any:
    if (
        model.wavelength_medium.value != packet.manifest.wavelength_medium
        or not np.array_equal(model.pixel_edges_m, packet.arrays["pixel_edges_m"])
        or not np.array_equal(model.pixel_centers_m, packet.arrays["pixel_centers_m"])
    ):
        raise ValueError(
            "instrument and observation native grid/medium must match exactly; no interpolation"
        )
    if model.nonlinearity_curvature != 0:
        raise ValueError("current native-count task requires a linear detector assumption")
    if model.bad_pixel_indices and np.any(packet.arrays["usable_mask"][:, model.bad_pixel_indices]):
        raise ValueError("usable_mask must explicitly exclude instrument bad pixels")
    x = packet.arrays["pixel_centers_m"]
    lo, hi = config.fit_wavelength_bounds_m
    mask = (x >= lo) & (x < hi)
    if mask.sum() < config.minimum_fit_pixels:
        raise ValueError("insufficient declared native geometry pixels")
    return mask


def _physical_bindings(config: ObservationTaskRequest) -> list[dict[str, Any]]:
    return [
        dict(role=role, path=str(getattr(config, role)), sha256=file_sha256(getattr(config, role)))
        for role in ("atomic_snapshot", "line_selection", "preview_config")
    ]


def submit_observation_task(request_path: str | Path, directory: str | Path) -> Path:
    """Freeze source identity and observations, with no CPU propagation or optimizer."""
    origin, root = Path(request_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite observation task")
    raw_request = origin.read_bytes()
    config = ObservationTaskRequest.model_validate(yaml.safe_load(raw_request))
    config = config.model_copy(
        update={
            name: (origin.parent / getattr(config, name)).resolve()
            for name in (
                "observation_directory",
                "instrument_config",
                "atomic_snapshot",
                "line_selection",
                "preview_config",
            )
        }
    )
    packet = inputs.load_observation_packet(config.observation_directory)
    model = _load_instrument(config.instrument_config)
    _geometry(config, packet, model)
    physical = _physical_bindings(config)
    # Bind package implementations, including transitive physical/numerical kernels.
    package_root = Path(__file__).resolve().parents[1]
    code_paths = list(package_root.rglob("*.py"))
    sources = physical + [r.model_dump(mode="json") for r in packet.manifest.source_bindings]
    sources += [
        dict(role=role, path=str(p.resolve()), sha256=file_sha256(p))
        for p, role in (
            (origin, "task_request"),
            (config.instrument_config, "instrument_config"),
            (packet.directory / inputs.MANIFEST, "observation_manifest"),
            (packet.directory / inputs.ARRAYS, "observation_arrays"),
            *((p, "package_implementation") for p in code_paths),
            (package_root.parents[1] / "workflows/run_observation_task.py", "task_workflow"),
        )
    ]
    sources = list({r["path"]: r for r in sources}.values())
    expected = {
        str(origin): "sha256:" + hashlib.sha256(raw_request).hexdigest(),
        str(packet.directory / inputs.MANIFEST): packet.manifest_sha256,
        str(packet.directory / inputs.ARRAYS): packet.manifest.array_sha256,
    }
    for binding in sources:
        if binding["path"] in expected:
            binding["sha256"] = expected[binding["path"]]
    inputs.check_sources(sources)
    frozen_roots = [packet.directory, package_root]
    frozen_roots += [
        Path(r["path"]).resolve().parent
        for r in sources
        if r["role"] in {"native_observation_source", "source_manifest", "source_state"}
    ]
    if any(root.is_relative_to(source) or source.is_relative_to(root) for source in frozen_roots):
        raise ValueError("task directory must stay outside source directories")
    root.mkdir(parents=True, exist_ok=False)
    (root / "request.yaml").write_bytes(raw_request)
    _write(root / "request.resolved.json", config.model_dump(mode="json"))
    np.savez(root / inputs.ARRAYS, **packet.arrays)
    normalized = packet.manifest.model_copy(
        update={"array_sha256": file_sha256(root / inputs.ARRAYS)}
    )
    _write(root / inputs.MANIFEST, normalized.model_dump(mode="json"))
    spec = dict(
        schema_version="1.0.0",
        method=METHOD,
        task_id=config.task_id,
        request=config.model_dump(mode="json"),
        source_bindings=sources,
        physical_bindings=physical,
        observation_manifest_sha256=file_sha256(root / inputs.MANIFEST),
        truth_policy="not_an_input_no_truth_initialization_or_scoring",
        software=dict(
            python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__
        ),
    )
    _write(root / SPEC, spec)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        task_id=config.task_id,
        directory=str(root),
        status="submitted",
        phase="submitted",
        history=[],
        error=None,
        observation_count=len(packet.manifest.records),
        arm_slot_count=len(config.fit_arms) * len(packet.manifest.records),
        optimizer_attempt_count=0,
        new_noise_draw_count=0,
        new_cpu_propagation_count=0,
        cpu_count_complete=True,
        duration_s=None,
    )
    _checkpoint(root, state, "submitted")
    return root


def _cpu_probe_counts(
    model: GeneralSpectrometerModel,
    bindings: list[dict[str, Any]],
    physical_SI: Any,
    exposure_s: float,
) -> Any:
    """Unchanged full CPU line+continuum chain at declared probes, never observation truth."""
    paths = {r["role"]: r["path"] for r in bindings}
    preview = load_m1_simulation_preview_config(paths["preview_config"]).config
    atomic = load_atomic_snapshot(paths["atomic_snapshot"])
    lines = match_line_selection(atomic.snapshot, load_line_selection(paths["line_selection"]))
    grid = np.linspace(
        preview.source_wavelength_min_nm * 1e-9,
        preview.source_wavelength_max_nm * 1e-9,
        2 * (preview.source_grid_points - 1) + 1,
    )
    t, n, width, amplitude, r, b = physical_SI
    density = atomic_m1_spectrum(
        atomic.snapshot,
        lines,
        grid,
        excitation_temperature_eV=float(t * Boltzmann / elementary_charge),
        total_upper_column_density_m2=float(n),
        gaussian_sigma_m=float(width),
        lorentz_hwhm_m=0,
        wavelength_medium=model.wavelength_medium,
    ).spectral_density_W_m2_sr_m
    native = replace(response_tilt_model(model, float(r)), exposure_s=exposure_s)
    return simulate_general_spectrometer(
        grid,
        density + amplitude * _source_continuum_shape(grid, float(b)),
        native,
        rng=None,
        max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
        wavelength_medium=native.wavelength_medium,
    ).expected_linear_counts


def _probes(config: ObservationTaskRequest) -> Any:
    starts = starts_from_bounds(
        np.asarray(config.lower_parameters_SI),
        np.asarray(config.upper_parameters_SI),
        config.initial_bound_fractions,
    )
    result: list[Any] = []
    for arm in config.fit_arms:
        for start in starts:
            point = start.copy()
            if arm == "fixed_shapes":
                point[4:] = config.fixed_shapes
            if not any(np.array_equal(point, old) for old in result):
                result.append(point)
    return np.stack(result)


def _empty_records(
    config: ObservationTaskRequest, packet: inputs.ObservationPacket
) -> list[dict[str, Any]]:
    return [
        dict(
            observation_index=i,
            observation_id=r.observation_id,
            source_global_index=r.source_global_index,
            source_profile_id=r.source_profile_id,
            source_split=r.source_split,
            source_status=r.source_status,
            arm=arm,
            status="pending",
            estimated_physical=None,
            data_chi_square=None,
            fit_pixel_count=0,
            successful_attempts=0,
            best_attempt_index=None,
            best_on_boundary=None,
            inconsistent_solutions=None,
            maximum_scaled_solution_separation=None,
            error_type=None,
            error_message=None,
        )
        for arm in config.fit_arms
        for i, r in enumerate(packet.manifest.records)
    ]


def _results_csv(records: list[dict[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    fields = [
        "observation_index",
        "observation_id",
        "source_global_index",
        "arm",
        "status",
        "fit_pixel_count",
        "data_chi_square",
        "successful_attempts",
        "best_on_boundary",
        "inconsistent_solutions",
        *TARGET_NAMES,
        "error_message",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for record in records:
        row = {k: record[k] for k in fields if k not in TARGET_NAMES}
        row.update(zip(TARGET_NAMES, record["estimated_physical"] or [None] * 6, strict=True))
        writer.writerow(row)
    return output.getvalue().encode("utf-8-sig")


def _save_results(
    root: Path,
    config: ObservationTaskRequest,
    packet: inputs.ObservationPacket,
    records: list[dict[str, Any]],
    attempts: list[dict[str, Any]],
    estimates: Any,
    predicted: Any,
    masks: Any,
    admission: dict[str, Any],
    status: str,
) -> None:
    np.savez(
        root / "results.npz",
        estimated_parameters_SI=estimates,
        predicted_counts=predicted,
        fit_mask=masks,
        arm_id=np.asarray(config.fit_arms),
        observation_id=np.asarray([r.observation_id for r in packet.manifest.records]),
    )
    _write(
        root / RESULT,
        dict(
            schema_version="1.0.0",
            method=METHOD,
            task_id=config.task_id,
            status=status,
            truth_policy="not_an_input_no_truth_initialization_or_scoring",
            evaluation_ready=False,
            target_names=list(TARGET_NAMES),
            target_units=list(TARGET_UNITS),
            sample_records=records,
            optimizer_attempts=attempts,
            status_counts=dict(Counter(r["status"] for r in records)),
            backend_status=admission.get("status"),
            replay_chi_square_tolerance=dict(rtol=1e-10, atol=1e-8),
        ),
    )
    (root / "fit-results-SI.csv").write_bytes(_results_csv(records))


def _report(
    config: ObservationTaskRequest,
    packet: inputs.ObservationPacket,
    records: list[dict[str, Any]],
    admission: dict[str, Any],
    lang: str,
) -> str:
    zh = lang == "zh"
    lines = [
        "# 原生观测反演任务结果" if zh else "# Native observation recovery task results",
        "",
        (
            f"Task: `{config.task_id}`; observations: {len(packet.manifest.records)}; "
            f"arm slots: {len(records)}."
        ),
        "",
        "输入无真值、CPU 期望谱或旧估计；初值来自声明边界，不计算参数真值误差。"
        if zh
        else (
            "No targets, CPU expected observation spectra or old estimates in input; "
            "starts from declared bounds; no target-error scoring."
        ),
        "激发温度以 K 表示，不是电子温度；固定形状后两项为设定值。"
        if zh
        else (
            "Excitation temperature is in K, not electron temperature; "
            "the last two fixed-shape entries are constants."
        ),
        "",
        (
            f"Backend admission: `{admission.get('status')}`; "
            f"probes: {len(admission.get('probe_records', []))}."
        ),
        "",
        "| Observation | Arm | Status | Fit pixels | Data χ² | Boundary | Start disagreement |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for r in records:
        lines.append(
            f"| {r['observation_id']} | {r['arm']} | {r['status']} | {r['fit_pixel_count']} | "
            f"{r['data_chi_square']} | {r['best_on_boundary']} | {r['inconsistent_solutions']} |"
        )
    lines += [
        "",
        "![Native counts and masked weighted residuals](native-fit.png)",
        "",
        "收敛与较小 χ² 不代表参数准确或可辨识；数值入场检查不覆盖连续参数域。"
        if zh
        else (
            "Convergence and small χ² do not establish accuracy or identifiability; "
            "numerical admission does not cover the continuous domain."
        ),
    ]
    return "\n".join(lines) + "\n"


def _plot(
    root: Path,
    config: ObservationTaskRequest,
    packet: inputs.ObservationPacket,
    predicted: Any,
    masks: Any,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    arrays = packet.arrays
    ready = next((i for i, r in enumerate(packet.manifest.records) if r.status == "ready"), 0)
    edges = arrays["pixel_edges_m"] * 1e9
    fig, axes = plt.subplots(
        2,
        1,
        figsize=(10, 6),
        sharex=True,
        gridspec_kw={"height_ratios": [2, 1]},
        layout="constrained",
    )
    axes[0].stairs(
        arrays["observed_counts"][ready],
        edges,
        color="#637287",
        label="Observed native counts",
        linewidth=1,
    )
    for ai, arm in enumerate(config.fit_arms):
        color = "#215db1" if arm == "joint_shapes" else "#8152a1"
        axes[0].stairs(predicted[ai, ready], edges, color=color, label=arm, linewidth=1.2)
        residual = np.full(edges.size - 1, np.nan)
        valid = (
            masks[ready]
            & np.isfinite(predicted[ai, ready])
            & np.isfinite(arrays["observed_counts"][ready])
            & np.isfinite(arrays["sigma_counts"][ready])
            & (arrays["sigma_counts"][ready] > 0)
        )
        residual[valid] = (
            predicted[ai, ready, valid] - arrays["observed_counts"][ready, valid]
        ) / arrays["sigma_counts"][ready, valid]
        axes[1].stairs(residual, edges, color=color, linewidth=0.8)
    axes[0].set(
        ylabel="Native counts",
        title=f"Truth-free task: {packet.manifest.records[ready].observation_id}",
    )
    axes[0].legend(fontsize=9)
    axes[1].axhline(0, color="#98a5b8", lw=0.7)
    axes[1].set(
        xlabel="Wavelength / nm",
        ylabel="(fit − obs) / σ [1]",
        xlim=np.asarray(config.fit_wavelength_bounds_m) * 1e9,
    )
    for ax in axes:
        ax.grid(alpha=0.2)
    fig.savefig(root / "native-fit.png", dpi=150)
    plt.close(fig)


def run_observation_task(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_observation_task(root)
    if state["status"] != "submitted":
        raise RuntimeError("observation tasks run once; create a new task instead of retrying")
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        json.dump(dict(task_id=state["task_id"], claimed_at_utc=_now()), stream)
    spec = _read(root / SPEC)
    config = ObservationTaskRequest.model_validate(spec["request"])
    # Read frozen task arrays, preserving every known observation before source checks.
    packet = inputs.load_observation_packet(root, verify_sources=False)
    records = _empty_records(config, packet)
    n, p = len(packet.manifest.records), packet.arrays["pixel_centers_m"].size
    estimates = np.full((len(config.fit_arms), n, 6), np.nan)
    predicted = np.full((len(config.fit_arms), n, p), np.nan)
    masks = np.zeros((n, p), dtype=bool)
    attempts: list[dict[str, Any]] = []
    admission: dict[str, Any] = dict(
        status="pending", optimizer_started_at_freeze=False, probe_records=[]
    )
    started = perf_counter()
    state["status"] = "running"
    _save_results(
        root, config, packet, records, attempts, estimates, predicted, masks, admission, "running"
    )
    _checkpoint(root, state, "running")
    try:
        inputs.check_sources(spec["source_bindings"])
        model = _load_instrument(config.instrument_config)
        geometry = _geometry(config, packet, model)
        masks = packet.arrays["usable_mask"] & geometry
        lo, hi = np.asarray(config.lower_parameters_SI), np.asarray(config.upper_parameters_SI)
        starts = starts_from_bounds(lo, hi, config.initial_bound_fractions)
        _checkpoint(root, state, "backend_build")
        backend = None
        try:
            backend = _build_backend(model, spec["physical_bindings"], lo, hi)
            state["new_cpu_propagation_count"] = backend.new_cpu_corner_evaluation_count
            np.savez(
                root / "continuum-basis.npz",
                corner_unit_rate_counts_s=backend.corner_unit_rate_counts_s,
            )
            points = _probes(config)
            exposures = sorted(
                {
                    float(packet.arrays["exposure_s"][i])
                    for i, r in enumerate(packet.manifest.records)
                    if r.status == "ready"
                    and np.isfinite(packet.arrays["exposure_s"][i])
                    and packet.arrays["exposure_s"][i] > 0
                }
            )
            cpu = np.full((len(exposures), len(points), p), np.nan)
            fast = np.full_like(cpu, np.nan)
            for ei, exposure in enumerate(exposures):
                for pi, point in enumerate(points):
                    try:
                        state["new_cpu_propagation_count"] += 1
                        cpu[ei, pi] = _cpu_probe_counts(
                            model, spec["physical_bindings"], point, exposure
                        )
                        fast[ei, pi] = backend.predict_counts_SI(point, exposure)
                        check = backend_agreement(
                            cpu[ei, pi], fast[ei, pi], geometry, model.dark_rate_counts_s * exposure
                        )
                    except Exception as error:
                        check = dict(
                            status="numerical_failed",
                            relative_l2_signal_difference=None,
                            active_max_relative_signal_difference=None,
                            error=dict(type=type(error).__name__, message=str(error)),
                        )
                    admission["probe_records"].append(
                        dict(exposure_s=exposure, probe_index=pi, **check)
                    )
            np.savez(
                root / "admission-probes.npz",
                parameters_SI=points,
                exposure_s=np.asarray(exposures),
                cpu_counts=cpu,
                fast_counts=fast,
                geometry_mask=geometry,
            )
            admitted = bool(admission["probe_records"]) and all(
                r["status"] == "within_tolerance" for r in admission["probe_records"]
            )
            admission.update(
                status="admitted" if admitted else "not_admitted",
                error=None,
                cpu_count_policy="successful four-corner build plus attempted full-CPU probes",
                probe_policy="declared_start_points_and_fixed_shape_variants_no_observation_truth",
                relative_l2_tolerance=1e-3,
                active_max_relative_tolerance=7e-3,
            )
        except Exception as error:
            admission.update(
                status="backend_build_failed",
                error=dict(type=type(error).__name__, message=str(error)),
                partial_cpu_corner_count_unknown=backend is None,
            )
            state["cpu_count_complete"] = backend is not None
        _write(root / ADMISSION, admission)  # Freeze gate before the first optimizer call.
        _checkpoint(root, state, "admission_frozen")
        for ai, arm in enumerate(config.fit_arms):
            for i, observation in enumerate(packet.manifest.records):
                row = records[ai * n + i]
                row["fit_pixel_count"] = int(masks[i].sum())
                if observation.status == "blocked":
                    row.update(status="source_blocked", error_message=observation.error_message)
                elif admission["status"] != "admitted" or backend is None:
                    row.update(
                        status="backend_not_admitted",
                        error_message="declared CPU probes not admitted",
                    )
                elif (
                    not np.isfinite(packet.arrays["exposure_s"][i])
                    or packet.arrays["exposure_s"][i] <= 0
                ):
                    row.update(
                        status="invalid_exposure",
                        error_message="positive finite exposure_s required",
                    )
                elif row["fit_pixel_count"] < config.minimum_fit_pixels:
                    row.update(
                        status="insufficient_fit_pixels",
                        error_message="original mask leaves too few pixels",
                    )
                else:
                    try:
                        result, prediction = fit_observation_SI(
                            packet.arrays["observed_counts"][i],
                            packet.arrays["sigma_counts"][i],
                            masks[i],
                            float(packet.arrays["exposure_s"][i]),
                            backend.predict_counts_SI,
                            lo,
                            hi,
                            starts,
                            arm=arm,
                            fixed_shapes=config.fixed_shapes,
                            full_well_counts=model.full_well_counts,
                            relative_solution_tolerance=config.relative_solution_tolerance,
                        )
                        row.update(result["row"])
                        predicted[ai, i] = prediction
                        if row["estimated_physical"] is not None:
                            estimates[ai, i] = row["estimated_physical"]
                        attempts += [
                            dict(
                                a,
                                observation_index=i,
                                observation_id=observation.observation_id,
                                arm=arm,
                            )
                            for a in result["attempts"]
                        ]
                    except Exception as error:
                        row.update(
                            status="sample_failed",
                            error_type=type(error).__name__,
                            error_message=str(error),
                        )
                state["optimizer_attempt_count"] = len(attempts)
                _save_results(
                    root,
                    config,
                    packet,
                    records,
                    attempts,
                    estimates,
                    predicted,
                    masks,
                    admission,
                    "running",
                )
                _checkpoint(root, state, f"saved:{arm}:{observation.observation_id}")
        inputs.check_sources(spec["source_bindings"])
        status = (
            "completed"
            if all(r["estimated_physical"] is not None for r in records)
            else "completed_with_failures"
        )
        _save_results(
            root, config, packet, records, attempts, estimates, predicted, masks, admission, status
        )
        _plot(root, config, packet, predicted, masks)
        for lang in ("zh", "en"):
            (root / f"task-result.{lang}.md").write_text(
                _report(config, packet, records, admission, lang), encoding="utf-8"
            )
        state.update(status=status, duration_s=perf_counter() - started)
        _checkpoint(root, state, status)
    except Exception as error:
        for row in records:
            if row["status"] == "pending":
                row.update(
                    status="task_failed", error_type=type(error).__name__, error_message=str(error)
                )
        _save_results(
            root,
            config,
            packet,
            records,
            attempts,
            estimates,
            predicted,
            masks,
            admission,
            "failed",
        )
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - started,
        )
        _checkpoint(root, state, "failed")
        raise
    return root


def validate_observation_task(directory: str | Path) -> None:
    """Integrity, probe, endpoint, status and prediction replay; no CPU or optimizer."""
    root = Path(directory).resolve()
    state = inspect_observation_task(root)
    if not state["status"].startswith("completed"):
        raise ValueError("completed task required for replay; use inspect for partial/failed tasks")
    spec = _read(root / SPEC)
    inputs.check_sources(spec["source_bindings"])
    config = ObservationTaskRequest.model_validate(spec["request"])
    packet = inputs.load_observation_packet(root)
    if file_sha256(root / inputs.MANIFEST) != spec["observation_manifest_sha256"]:
        raise ValueError("frozen observation manifest differs")
    model = _load_instrument(config.instrument_config)
    geometry = _geometry(config, packet, model)
    admission = _read(root / ADMISSION)
    result = _read(root / RESULT)
    backend = None
    if (root / "continuum-basis.npz").exists():
        with np.load(root / "continuum-basis.npz", allow_pickle=False) as stored:
            backend = _build_backend(
                model,
                spec["physical_bindings"],
                np.asarray(config.lower_parameters_SI),
                np.asarray(config.upper_parameters_SI),
                corners_counts_s=stored["corner_unit_rate_counts_s"],
            )
    if (root / "admission-probes.npz").exists():
        with np.load(root / "admission-probes.npz", allow_pickle=False) as probes:
            if not np.array_equal(probes["parameters_SI"], _probes(config)) or not np.array_equal(
                probes["geometry_mask"], geometry
            ):
                raise ValueError("declared probe/geometry replay differs")
            for k, record in enumerate(admission["probe_records"]):
                pi = record["probe_index"]
                ei = k // len(probes["parameters_SI"])
                cpu = probes["cpu_counts"][ei, pi]
                fast = probes["fast_counts"][ei, pi]
                if record["error"] is None and backend is not None:
                    current = backend.predict_counts_SI(
                        probes["parameters_SI"][pi], record["exposure_s"]
                    )
                    if not np.array_equal(fast, current):
                        raise ValueError("saved probe prediction differs")
                    check = backend_agreement(
                        cpu, fast, geometry, model.dark_rate_counts_s * record["exposure_s"]
                    )
                    if any(check[key] != record[key] for key in check):
                        raise ValueError("saved CPU probe agreement differs")
    n = len(packet.manifest.records)
    starts = starts_from_bounds(
        np.asarray(config.lower_parameters_SI),
        np.asarray(config.upper_parameters_SI),
        config.initial_bound_fractions,
    )
    estimates = np.full((len(config.fit_arms), n, 6), np.nan)
    predictions = np.full((len(config.fit_arms), n, model.pixel_centers_m.size), np.nan)
    masks = packet.arrays["usable_mask"] & geometry
    if (
        len(result["sample_records"]) != len(config.fit_arms) * n
        or admission["optimizer_started_at_freeze"]
    ):
        raise ValueError("task record inventory/admission order differs")
    for ai, arm in enumerate(config.fit_arms):
        for i, observation in enumerate(packet.manifest.records):
            row = result["sample_records"][ai * n + i]
            if (
                row["observation_index"] != i
                or row["observation_id"] != observation.observation_id
                or row["arm"] != arm
            ):
                raise ValueError("task observation/arm identity differs")
            attempts = [
                a
                for a in result["optimizer_attempts"]
                if a["observation_index"] == i and a["arm"] == arm
            ]
            dimension = 6 if arm == "joint_shapes" else 4
            if attempts and (
                admission["status"] != "admitted"
                or observation.status != "ready"
                or backend is None
            ):
                raise ValueError("unadmitted/blocked optimizer execution")
            for k, attempt in enumerate(attempts):
                if (
                    attempt["attempt_index"] != k
                    or attempt["initial_encoded_parameters"]
                    != encode_joint_parameters(starts[k])[:dimension].tolist()
                ):
                    raise ValueError("declared start replay differs")
                if attempt["encoded_parameters"] is not None and backend is not None:
                    encoded = np.asarray(attempt["encoded_parameters"])
                    value = decode_joint_parameters(
                        encoded if dimension == 6 else np.r_[encoded, config.fixed_shapes]
                    )
                    fitted = backend.predict_counts_SI(value, float(packet.arrays["exposure_s"][i]))
                    residual = (
                        fitted[masks[i]] - packet.arrays["observed_counts"][i, masks[i]]
                    ) / packet.arrays["sigma_counts"][i, masks[i]]
                    if not np.isclose(
                        float(residual @ residual),
                        attempt["data_chi_square"],
                        rtol=1e-10,
                        atol=1e-8,
                    ):
                        raise ValueError("saved optimizer endpoint objective differs")
            successes = [a for a in attempts if a["status"] == "success"]
            if successes and backend is not None:
                best = min(successes, key=lambda a: a["data_chi_square"])
                encoded = np.asarray(best["encoded_parameters"])
                value = decode_joint_parameters(
                    encoded if dimension == 6 else np.r_[encoded, config.fixed_shapes]
                )
                boundary = bool(any(best["active_bounds"]))
                scales = np.r_[
                    np.ones(4),
                    np.asarray(config.upper_parameters_SI)[4:]
                    - np.asarray(config.lower_parameters_SI)[4:],
                ][:dimension]
                separation = max(
                    float(
                        np.max(
                            np.abs(
                                np.asarray(a["encoded_parameters"])
                                - np.asarray(b["encoded_parameters"])
                            )
                            / scales
                        )
                    )
                    for a in successes
                    for b in successes
                )
                inconsistent = separation > config.relative_solution_tolerance
                status = (
                    "boundary_limited"
                    if boundary
                    else "inconsistent_solutions"
                    if inconsistent
                    else "converged"
                )
                if (
                    not np.array_equal(value, row["estimated_physical"])
                    or row["best_attempt_index"] != best["attempt_index"]
                    or row["successful_attempts"] != len(successes)
                    or row["best_on_boundary"] != boundary
                    or row["inconsistent_solutions"] != inconsistent
                    or row["maximum_scaled_solution_separation"] != separation
                    or row["status"] != status
                ):
                    raise ValueError("saved best estimate/boundary/disagreement differs")
                estimates[ai, i] = value
                predictions[ai, i] = backend.predict_counts_SI(
                    value, float(packet.arrays["exposure_s"][i])
                )
            elif row["estimated_physical"] is not None:
                raise ValueError("failed/no attempts cannot have estimates")
    with np.load(root / "results.npz", allow_pickle=False) as stored:
        for key, value in dict(
            estimated_parameters_SI=estimates, predicted_counts=predictions, fit_mask=masks
        ).items():
            if not np.array_equal(stored[key], value, equal_nan=True):
                raise ValueError("saved task array replay differs: " + key)
    if (root / "fit-results-SI.csv").read_bytes() != _results_csv(result["sample_records"]):
        raise ValueError("SI CSV replay differs")
    for lang in ("zh", "en"):
        if (root / f"task-result.{lang}.md").read_text("utf-8") != _report(
            config, packet, result["sample_records"], admission, lang
        ):
            raise ValueError("bilingual task report replay differs")
