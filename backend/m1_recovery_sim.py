"""Simulation-only M1 noisy detector recovery and local Fisher identifiability service.

Delegates stochastic detector sampling to ``simulate_general_spectrometer``, expected-count
modeling to ``GaussianLineInstrumentOperator`` + ``make_m1_log_expected_count_forward``, bounded
WLS optimization to ``fit_bounded_wls``, and local uncertainty analysis to ``fisher_diagnostics``.
Never fabricates missing atomic data and never claims experimental calibration or validation.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field, model_validator

from arspectwin.atomic import load_atomic_snapshot, load_line_selection, match_line_selection
from arspectwin.identifiability.local import finite_difference_jacobian, fisher_diagnostics
from arspectwin.infer.bounded_fit import BoundedFitSpec, BoundedParameter, fit_bounded_wls
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
    make_m1_log_expected_count_forward,
)
from arspectwin.instrument import GaussianLineInstrumentOperator, simulate_general_spectrometer
from arspectwin.spectra import atomic_m1_spectrum
from backend.m1_simulator import (
    DEFAULT_ATOMIC_SNAPSHOT,
    DEFAULT_INSTRUMENTS_DIR,
    DEFAULT_LINE_SELECTION,
    InstrumentParametersOverride,
    M1SimulatorStatusResponse,
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
    _sanitize_error,
    build_instrument_config,
    discover_instrument_presets,
)
from backend.runs import display_path
from backend.schemas import LineFitAttempt


class M1RecoverySimRequest(BaseModel):
    """Inputs for one noisy synthetic M1 observation + bounded WLS + Fisher identifiability run."""

    instrument_preset: str = Field(default="generic_silicon_oes_v1", min_length=1, max_length=128)
    instrument_overrides: InstrumentParametersOverride | None = None
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    true_excitation_temperature_eV: float = Field(default=1.5, gt=0.1, le=20.0)
    true_total_upper_column_density_m2: float = Field(default=1.0e10, gt=0.0)
    true_intrinsic_gaussian_sigma_pm: float = Field(default=20.0, gt=0.5, le=5000.0)
    initial_excitation_temperature_eV: float = Field(default=1.2, gt=0.1, le=20.0)
    initial_total_upper_column_density_m2: float = Field(default=0.7e10, gt=0.0)
    initial_intrinsic_gaussian_sigma_pm: float = Field(default=30.0, gt=0.5, le=5000.0)
    fix_intrinsic_width: bool = False
    max_evaluations: int = Field(default=300, ge=10, le=5000)
    plot_wavelength_min_nm: float = Field(default=650.0, gt=0.0)
    plot_wavelength_max_nm: float = Field(default=950.0, gt=0.0)

    @model_validator(mode="after")
    def validate_finite(self) -> M1RecoverySimRequest:
        values = (
            self.true_excitation_temperature_eV,
            self.true_total_upper_column_density_m2,
            self.true_intrinsic_gaussian_sigma_pm,
            self.initial_excitation_temperature_eV,
            self.initial_total_upper_column_density_m2,
            self.initial_intrinsic_gaussian_sigma_pm,
            self.plot_wavelength_min_nm,
            self.plot_wavelength_max_nm,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("M1 recovery simulation parameters must be finite")
        if self.plot_wavelength_max_nm <= self.plot_wavelength_min_nm:
            raise ValueError("plot_wavelength_max_nm must exceed plot_wavelength_min_nm")
        return self


class M1RecoveredParameterRow(BaseModel):
    """Comparison between synthetic ground truth, start, recovered value, and Fisher 1-sigma."""

    name: str
    unit: str
    true_value: float
    initial_value: float
    recovered_value: float | None
    relative_error_pct: float | None
    fisher_log_std: float | None
    hit_bound: bool


class M1FisherSummary(BaseModel):
    """Local Fisher information diagnostics at the evaluation point."""

    parameter_names: list[str]
    numerical_rank: int
    parameter_count: int
    full_rank: bool
    condition_number: float | None
    sigma_ln_T_exc: float | None
    warning_rule_passed: bool
    warning_rule_note: str
    correlation_matrix: list[list[float]] | None


class M1RecoverySimResponse(BaseModel):
    """Full output of one noisy synthetic M1 recovery + Fisher identifiability benchmark."""

    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    scientific_scope_note: str
    atomic_snapshot_id: str
    atomic_snapshot_sha256: str
    line_selection_id: str
    instrument_model_id: str
    instrument_preset: str
    seed: int
    fix_intrinsic_width: bool
    pixel_count: int
    usable_pixel_count: int
    saturated_pixel_count: int
    bad_pixel_count: int
    peak_observed_counts: float
    full_well_counts: float
    fit_status: str
    reason_code: str | None
    message: str
    objective: float | None
    evaluations: int
    attempts: list[LineFitAttempt]
    parameters: list[M1RecoveredParameterRow]
    fisher: M1FisherSummary
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    wavelength_nm: list[float]
    observed_counts: list[float | None]
    expected_true_counts: list[float | None]
    fitted_counts: list[float | None]
    weighted_residuals: list[float | None]


class M1RecoverySimService:
    """Thin service for noisy M1 simulation recovery and Fisher identifiability."""

    def __init__(
        self,
        *,
        atomic_snapshot: Path = DEFAULT_ATOMIC_SNAPSHOT,
        line_selection: Path = DEFAULT_LINE_SELECTION,
        instruments_dir: Path = DEFAULT_INSTRUMENTS_DIR,
    ) -> None:
        self._atomic_snapshot = atomic_snapshot
        self._line_selection = line_selection
        self._instruments_dir = instruments_dir

    def _missing_paths(self) -> list[str]:
        missing: list[str] = []
        for path in (self._atomic_snapshot, self._line_selection):
            if not path.is_file():
                missing.append(display_path(path))
        return missing

    def status(self) -> M1SimulatorStatusResponse:
        missing = self._missing_paths()
        presets = discover_instrument_presets(self._instruments_dir, medium="air")
        if not presets:
            missing.append(display_path(self._instruments_dir))
        if missing:
            return M1SimulatorStatusResponse(
                available=False,
                message="missing required public atomic snapshot or instrument presets: "
                + ", ".join(missing),
                missing=missing,
                atomic_snapshot=display_path(self._atomic_snapshot),
                line_selection=display_path(self._line_selection),
                instrument_preset_count=len(presets),
            )
        try:
            atomic = load_atomic_snapshot(self._atomic_snapshot)
            selection = load_line_selection(self._line_selection)
            match_line_selection(atomic.snapshot, selection)
        except Exception as error:
            return M1SimulatorStatusResponse(
                available=False,
                message=_sanitize_error(error),
                missing=[],
                atomic_snapshot=display_path(self._atomic_snapshot),
                line_selection=display_path(self._line_selection),
                instrument_preset_count=len(presets),
            )
        return M1SimulatorStatusResponse(
            available=True,
            message=None,
            missing=[],
            atomic_snapshot=display_path(self._atomic_snapshot),
            line_selection=display_path(self._line_selection),
            instrument_preset_count=len(presets),
        )

    def run(self, request: M1RecoverySimRequest) -> M1RecoverySimResponse:
        missing = self._missing_paths()
        if missing:
            raise SimulatorUnavailableError(
                "missing required public database files: " + ", ".join(missing)
            )
        try:
            atomic = load_atomic_snapshot(self._atomic_snapshot)
            selection = load_line_selection(self._line_selection)
            transitions = match_line_selection(atomic.snapshot, selection)
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        medium = transitions[0].wavelength_medium.value
        presets = discover_instrument_presets(self._instruments_dir, medium=medium)
        preset = presets.get(request.instrument_preset)
        if preset is None:
            raise SimulatorInvalidRequestError(
                f"unknown or incompatible instrument preset: {request.instrument_preset}"
            )
        instrument_cfg = build_instrument_config(preset, request.instrument_overrides)
        source_min_nm = instrument_cfg.wavelength_min_nm
        source_max_nm = instrument_cfg.wavelength_max_nm
        if (
            request.plot_wavelength_min_nm < source_min_nm
            or request.plot_wavelength_max_nm > source_max_nm
        ):
            raise SimulatorInvalidRequestError(
                f"plot wavelength range [{request.plot_wavelength_min_nm}, "
                f"{request.plot_wavelength_max_nm}] nm must lie inside instrument range "
                f"[{source_min_nm}, {source_max_nm}] nm"
            )

        try:
            model = instrument_cfg.to_model()
            line_centers_m = np.array([t.wavelength_nm * 1e-9 for t in transitions], dtype=float)
            operator = GaussianLineInstrumentOperator.from_model(model, line_centers_m)

            # Generate noisy synthetic detector observation using the full CPU spectrometer model.
            true_sigma_m = request.true_intrinsic_gaussian_sigma_pm * 1e-12
            min_step_m = min(true_sigma_m, float(np.min(model.ilsf_fwhm_m)) / 4.0)
            span_m = (source_max_nm - source_min_nm) * 1e-9
            grid_points = int(min(max(int(math.ceil(span_m / min_step_m)) + 1, 8001), 60001))
            source_grid_m = np.linspace(
                source_min_nm * 1e-9, source_max_nm * 1e-9, grid_points, dtype=np.float64
            )
            intrinsic = atomic_m1_spectrum(
                atomic.snapshot,
                transitions,
                source_grid_m,
                excitation_temperature_eV=request.true_excitation_temperature_eV,
                total_upper_column_density_m2=request.true_total_upper_column_density_m2,
                gaussian_sigma_m=true_sigma_m,
                lorentz_hwhm_m=0.0,
                wavelength_medium=model.wavelength_medium,
            )
            obs = simulate_general_spectrometer(
                intrinsic.wavelength_m,
                intrinsic.spectral_density_W_m2_sr_m,
                model,
                rng=np.random.default_rng(request.seed),
                cosmic_ray_probability=0.0,
                max_ilsf_truncated_mass_fraction=1.0e-3,
                wavelength_medium=model.wavelength_medium,
            )
            fit_mask = detector_count_fit_mask(
                obs.counts,
                model,
                saturated_mask=obs.saturated_mask,
                bad_pixel_mask=obs.bad_pixel_mask,
                cosmic_ray_mask=obs.cosmic_ray_mask,
            )
            sigma_counts = detector_count_standard_deviation_counts(obs.counts, model)

            fixed_width = true_sigma_m if request.fix_intrinsic_width else None
            forward = make_m1_log_expected_count_forward(
                atomic.snapshot,
                transitions,
                operator,
                fit_mask=fit_mask,
                fixed_intrinsic_gaussian_sigma_m=fixed_width,
            )
            full_forward = make_m1_log_expected_count_forward(
                atomic.snapshot,
                transitions,
                operator,
                fit_mask=None,
                fixed_intrinsic_gaussian_sigma_m=fixed_width,
            )
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        ln_t_init = math.log(request.initial_excitation_temperature_eV)
        ln_n_init = math.log(request.initial_total_upper_column_density_m2)
        ln_s_init = math.log(request.initial_intrinsic_gaussian_sigma_pm * 1e-12)
        ln_t_bounds = (
            min(math.log(0.2), ln_t_init - 1.5),
            max(math.log(25.0), ln_t_init + 1.5),
        )
        ln_n_bounds = (
            min(math.log(request.true_total_upper_column_density_m2) - 8.0, ln_n_init - 4.0),
            max(math.log(request.true_total_upper_column_density_m2) + 8.0, ln_n_init + 4.0),
        )
        ln_s_bounds = (
            min(math.log(1e-12), ln_s_init - 2.0),
            max(math.log(2e-9), ln_s_init + 2.0),
        )

        params_spec: list[BoundedParameter] = [
            BoundedParameter(
                name="ln_excitation_temperature_eV",
                lower=ln_t_bounds[0],
                upper=ln_t_bounds[1],
                initial=ln_t_init,
                scale=1.0,
            ),
            BoundedParameter(
                name="ln_total_upper_column_density_m2",
                lower=ln_n_bounds[0],
                upper=ln_n_bounds[1],
                initial=ln_n_init,
                scale=1.0,
            ),
        ]
        if not request.fix_intrinsic_width:
            params_spec.append(
                BoundedParameter(
                    name="ln_intrinsic_gaussian_sigma_m",
                    lower=ln_s_bounds[0],
                    upper=ln_s_bounds[1],
                    initial=ln_s_init,
                    scale=1.0,
                )
            )
        fit_spec = BoundedFitSpec(
            parameters=tuple(params_spec), max_evaluations=request.max_evaluations
        )
        fit_result = fit_bounded_wls(
            obs.counts[fit_mask], sigma_counts[fit_mask], forward, fit_spec
        )

        # Evaluate local Fisher diagnostics at the recovered point (or synthetic truth if blocked).
        true_log_vec = (
            np.array(
                [
                    math.log(request.true_excitation_temperature_eV),
                    math.log(request.true_total_upper_column_density_m2),
                ],
                dtype=np.float64,
            )
            if request.fix_intrinsic_width
            else np.array(
                [
                    math.log(request.true_excitation_temperature_eV),
                    math.log(request.true_total_upper_column_density_m2),
                    math.log(true_sigma_m),
                ],
                dtype=np.float64,
            )
        )
        eval_log_vec = fit_result.parameters if fit_result.parameters is not None else true_log_vec
        jacobian = finite_difference_jacobian(forward, eval_log_vec, relative_steps=1e-4)
        weighted_jacobian = jacobian / sigma_counts[fit_mask, np.newaxis]
        fisher = fisher_diagnostics(weighted_jacobian)

        def _hit_bound(val: float | None, lower: float, upper: float) -> bool:
            if val is None:
                return False
            span = max(upper - lower, 1.0)
            return (val - lower) <= 1e-4 * span or (upper - val) <= 1e-4 * span

        fitted_params = fit_result.parameters
        fisher_stds = fisher.parameter_standard_deviations
        param_meta: list[tuple[str, str, float, float, float, float, float]] = [
            (
                "excitation_temperature_eV",
                "eV",
                request.true_excitation_temperature_eV,
                request.initial_excitation_temperature_eV,
                1.0,
                ln_t_bounds[0],
                ln_t_bounds[1],
            ),
            (
                "total_upper_column_density_m2",
                "m^-2",
                request.true_total_upper_column_density_m2,
                request.initial_total_upper_column_density_m2,
                1.0,
                ln_n_bounds[0],
                ln_n_bounds[1],
            ),
        ]
        if not request.fix_intrinsic_width:
            param_meta.append(
                (
                    "intrinsic_gaussian_sigma_pm",
                    "pm",
                    request.true_intrinsic_gaussian_sigma_pm,
                    request.initial_intrinsic_gaussian_sigma_pm,
                    1e12,
                    ln_s_bounds[0],
                    ln_s_bounds[1],
                )
            )

        parameter_rows: list[M1RecoveredParameterRow] = []
        any_bound_hit = False
        for idx, (name, unit, true_v, init_v, scale_out, lo, hi) in enumerate(param_meta):
            log_rec = float(fitted_params[idx]) if fitted_params is not None else None
            rec_v = math.exp(log_rec) * scale_out if log_rec is not None else None
            rel_err = ((rec_v - true_v) / true_v * 100.0) if rec_v is not None else None
            f_std = float(fisher_stds[idx]) if fisher_stds is not None else None
            hit = _hit_bound(log_rec, lo, hi)
            any_bound_hit = any_bound_hit or hit
            parameter_rows.append(
                M1RecoveredParameterRow(
                    name=name,
                    unit=unit,
                    true_value=true_v,
                    initial_value=init_v,
                    recovered_value=rec_v,
                    relative_error_pct=rel_err,
                    fisher_log_std=f_std,
                    hit_bound=hit,
                )
            )

        param_count = len(param_meta)
        full_rank = fisher.numerical_rank == param_count
        sigma_ln_t = float(fisher_stds[0]) if fisher_stds is not None else None
        warning_passed = (
            full_rank
            and sigma_ln_t is not None
            and sigma_ln_t <= 0.1
            and not any_bound_hit
            and fit_result.status == "fitted"
        )
        cond_val = (
            float(fisher.condition_number) if math.isfinite(fisher.condition_number) else None
        )
        corr_matrix = (
            [[float(v) for v in row] for row in fisher.correlation_matrix.tolist()]
            if fisher.correlation_matrix is not None
            else None
        )
        fisher_summary = M1FisherSummary(
            parameter_names=[row.name for row in parameter_rows],
            numerical_rank=fisher.numerical_rank,
            parameter_count=param_count,
            full_rank=full_rank,
            condition_number=cond_val,
            sigma_ln_T_exc=sigma_ln_t,
            warning_rule_passed=warning_passed,
            warning_rule_note=(
                "Synthetic local-Fisher warning indicator (full rank, sigma[ln T_exc] <= 0.1, "
                "interior solution); advisory only for simulation design, not an experimental gate."
            ),
            correlation_matrix=corr_matrix,
        )

        # Build plot-window arrays with explicit ``None`` at unusable pixels (break lines).
        pixel_nm = obs.pixel_centers_m * 1e9
        fitted_full = full_forward(fitted_params) if fitted_params is not None else None
        win_indices = np.flatnonzero(
            (pixel_nm >= request.plot_wavelength_min_nm)
            & (pixel_nm <= request.plot_wavelength_max_nm)
        )
        wavelength_out: list[float] = []
        obs_out: list[float | None] = []
        true_out: list[float | None] = []
        fit_out: list[float | None] = []
        resid_out: list[float | None] = []
        for pixel_idx in win_indices:
            p = int(pixel_idx)
            wavelength_out.append(float(pixel_nm[p]))
            usable = bool(fit_mask[p])
            obs_val = float(obs.counts[p])
            obs_out.append(obs_val if usable else None)
            true_out.append(float(obs.expected_linear_counts[p]) if usable else None)
            if fitted_full is not None and usable:
                f_val = float(fitted_full[p])
                fit_out.append(f_val)
                resid_out.append((obs_val - f_val) / float(sigma_counts[p]))
            else:
                fit_out.append(None)
                resid_out.append(None)

        return M1RecoverySimResponse(
            scientific_scope_note=(
                "Synthetic noisy detector benchmark using configured instrument assumptions; "
                "T_exc is effective excitation temperature (not T_e); not experimental validation."
            ),
            atomic_snapshot_id=atomic.snapshot.snapshot_id,
            atomic_snapshot_sha256=atomic.file_hash,
            line_selection_id=selection.selection_id,
            instrument_model_id=model.model_id,
            instrument_preset=request.instrument_preset,
            seed=request.seed,
            fix_intrinsic_width=request.fix_intrinsic_width,
            pixel_count=int(obs.counts.size),
            usable_pixel_count=int(np.count_nonzero(fit_mask)),
            saturated_pixel_count=int(np.count_nonzero(obs.saturated_mask)),
            bad_pixel_count=int(np.count_nonzero(obs.bad_pixel_mask)),
            peak_observed_counts=float(np.max(obs.counts)) if obs.counts.size else 0.0,
            full_well_counts=model.full_well_counts,
            fit_status=fit_result.status,
            reason_code=fit_result.reason_code,
            message=fit_result.message,
            objective=fit_result.objective,
            evaluations=fit_result.evaluations,
            attempts=[
                LineFitAttempt(
                    start_index=attempt.start_index,
                    status=attempt.status,
                    evaluations=attempt.evaluations,
                    objective=attempt.objective,
                    message=attempt.message,
                )
                for attempt in fit_result.attempts
            ],
            parameters=parameter_rows,
            fisher=fisher_summary,
            plot_wavelength_min_nm=request.plot_wavelength_min_nm,
            plot_wavelength_max_nm=request.plot_wavelength_max_nm,
            wavelength_nm=wavelength_out,
            observed_counts=obs_out,
            expected_true_counts=true_out,
            fitted_counts=fit_out,
            weighted_residuals=resid_out,
        )


service = M1RecoverySimService()
