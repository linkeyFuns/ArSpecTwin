"""Physical model validation and screening CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.cli_commands.apps import model_app
from arspectwin.identifiability import (
    audit_m1_line_selection,
    evaluate_m1_instrument_nuisance_fisher,
    evaluate_m1_line_set_instrument_robustness,
    evaluate_m1_wrong_instrument_bias,
    load_m1_candidate_screen_config,
    load_m1_instrument_nuisance_fisher_config,
    load_m1_instrument_robustness_config,
    load_m1_wrong_instrument_bias_config,
    screen_m1_line_candidates,
)
from arspectwin.instrument import (
    load_general_spectrometer_config,
)
from arspectwin.kinetics import (
    build_relaxation_evidence_request,
    load_effective_relaxation_snapshot,
    load_reduced_cr_topology,
    load_relaxation_evidence_request_config,
    validate_effective_relaxation_snapshot,
    validate_reduced_cr_topology,
    validate_relaxation_evidence_request_bundle,
    write_relaxation_evidence_request_bundle,
)


@model_app.command("screen-m1-lines")
def screen_m1_lines(
    screen_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Compare baseline and nominal bright/isolated M1 line sets without choosing a winner."""

    try:
        loaded_config = load_m1_candidate_screen_config(screen_config_path)
        config = loaded_config.config
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 candidate screen requires a simulation-assumption-only instrument")
        result = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        for path, expected in (
            (loaded_config.path, loaded_config.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 candidate-screen source changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 candidate screen blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; simulation assumptions only")
    typer.echo(f"screen: {config.screen_id}; baseline selection: {selection.selection_id}")
    typer.echo(f"selection review: {selection.review_status}")
    typer.echo(
        f"reference excitation temperature: {config.reference_excitation_temperature_eV:.9g} eV; "
        f"selected-upper column density: {config.total_upper_column_density_m2:.9g} m^-2"
    )
    typer.echo(
        f"intrinsic Gaussian sigma: {config.intrinsic_gaussian_sigma_m:.9g} m; "
        f"minimum pair separation: {config.minimum_separation_local_fwhm:.9g} local FWHM"
    )
    statuses = [record.status for record in result.candidate_build.pool_records]
    typer.echo(
        f"pool selected: {statuses.count('selected')}; "
        f"rejected proximity: {statuses.count('rejected_proximity')}; "
        f"rejected saturation: {statuses.count('rejected_saturation')}; "
        f"not selected: {statuses.count('not_selected')}; "
        f"not evaluated: {statuses.count('not_evaluated')}"
    )
    typer.echo(
        "nominal candidate transition IDs: "
        + ", ".join(line.transition_id for line in result.candidate_build.selected_transitions)
    )
    for record in result.set_records:
        typer.echo(
            f"{record.set_id}: {record.status}; lines: {len(record.selected_transition_ids)}"
        )
        audit = record.energy_audit
        point = record.fisher_point
        if audit is not None:
            typer.echo(
                f"  upper levels: {audit.unique_upper_level_count}; "
                f"energy span: {audit.upper_energy_span_eV:.9g} eV; "
                f"adjacent <1 FWHM: {audit.adjacent_pairs_closer_than_one_fwhm}"
            )
        if point is not None:
            typer.echo(
                f"  rank: {point.numerical_rank}; "
                f"sigma ln(excitation temperature): "
                f"{point.sigma_ln_excitation_temperature}; "
                f"peak nominal SNR: {point.peak_signal_to_noise}; "
                f"saturated fit-window pixels: {point.saturated_pixel_count}"
            )
        if record.reason_code is not None:
            typer.echo(f"  reason: {record.reason_code}")
    typer.echo(f"config file hash: {loaded_config.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("test-m1-line-robustness")
def test_m1_line_robustness(
    screen_config_path: Path,
    robustness_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Recompute frozen M1 line sets under hypothetical response/ILSF tilts."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 robustness requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_line_set_instrument_robustness(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 robustness input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 line-set robustness blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; simulation assumptions only")
    typer.echo(
        f"robustness: {robustness_loaded.config.robustness_id}; frozen screen: {config.screen_id}"
    )
    typer.echo(
        "perturbations: hypothetical, correctly specified instrument models; "
        "not measured calibration or miscalibration bias"
    )
    for variant in result.variants:
        baseline_record, alternative_record = variant.set_records
        typer.echo(
            f"{variant.variant_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"response tilt {variant.response_tilt_fraction:+.3f}; "
            f"ILSF FWHM tilt {variant.ilsf_fwhm_tilt_fraction:+.3f}; "
            f"sigma ln(excitation temperature) ratio "
            f"{variant.sigma_ln_excitation_temperature_ratio}"
        )
        for record in variant.set_records:
            typer.echo(
                f"  {record.set_id}: rank {record.numerical_rank}; "
                f"sigma ln(excitation temperature) "
                f"{record.sigma_ln_excitation_temperature}; "
                f"fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"peak nominal SNR {record.peak_nominal_signal_to_noise}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("test-m1-calibration-bias")
def test_m1_calibration_bias(
    screen_config_path: Path,
    robustness_config_path: Path,
    bias_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Fit synthetic tilted-instrument M1 counts with the deliberately wrong nominal model."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        bias_loaded = load_m1_wrong_instrument_bias_config(bias_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 mismatch bias requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_wrong_instrument_bias(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            bias_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
            robustness_config_file_sha256=robustness_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (bias_loaded.path, bias_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 mismatch-bias input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 calibration-assumption bias blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; synthetic model mismatch only")
    typer.echo(
        f"bias study: {bias_loaded.config.bias_id}; "
        f"frozen screen: {config.screen_id}; "
        f"tilt assumptions: {robustness_loaded.config.robustness_id}"
    )
    typer.echo(
        "generating instrument: simulated tilt; fitting instrument: nominal; "
        "Asimov expected-linear counts, no random observation"
    )
    for variant in result.variants:
        baseline_record, alternative_record = variant.set_records
        typer.echo(
            f"{variant.variant_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"response tilt {variant.response_tilt_fraction:+.3f}; "
            f"ILSF FWHM tilt {variant.ilsf_fwhm_tilt_fraction:+.3f}"
        )
        for record in variant.set_records:
            typer.echo(
                f"  {record.set_id}: log excitation-temperature bias "
                f"{record.log_excitation_temperature_bias}; "
                f"log column bias {record.log_total_upper_column_density_bias}; "
                f"log intrinsic-width bias {record.log_intrinsic_gaussian_sigma_bias}; "
                f"weighted RMS residual {record.weighted_rms_residual}; "
                f"chi-square {record.chi_square}; fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"evaluations {record.optimizer_evaluations}; bounds {record.active_bounds}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"bias config file hash: {bias_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("audit-m1-instrument-nuisance")
def audit_m1_instrument_nuisance(
    screen_config_path: Path,
    robustness_config_path: Path,
    nuisance_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Audit no-prior M1 response/ILSF tilt nuisance identifiability on frozen line sets."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        nuisance_loaded = load_m1_instrument_nuisance_fisher_config(nuisance_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 nuisance audit requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_instrument_nuisance_fisher(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            nuisance_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
            robustness_config_file_sha256=robustness_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (nuisance_loaded.path, nuisance_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 nuisance-audit input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 instrument-nuisance audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; no calibration prior; simulation assumptions only")
    typer.echo(
        f"nuisance audit: {nuisance_loaded.config.nuisance_id}; frozen screen: {config.screen_id}"
    )
    typer.echo(
        "temperature parameter: excitation temperature, not electron temperature; "
        "precision values are local no-prior Fisher assumptions"
    )
    for ablation in result.ablations:
        baseline_record, alternative_record = ablation.set_records
        typer.echo(
            f"{ablation.ablation_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"parameters {ablation.parameter_count}; "
            f"response switch {ablation.enable_response_tilt}; "
            f"ILSF switch {ablation.enable_ilsf_fwhm_tilt}"
        )
        for record in ablation.set_records:
            typer.echo(
                f"  {record.set_id}: rank {record.numerical_rank}; "
                f"condition {record.condition_number}; "
                f"sigma ln(excitation temperature) "
                f"{record.sigma_ln_excitation_temperature}; "
                f"precision inflation {record.temperature_precision_inflation_vs_fixed}; "
                f"sigma response tilt {record.sigma_response_tilt_fraction}; "
                f"sigma ILSF tilt {record.sigma_ilsf_fwhm_tilt_fraction}; "
                f"corr ln(T)-response {record.correlation_ln_temperature_response_tilt}; "
                f"corr ln(T)-ILSF {record.correlation_ln_temperature_ilsf_tilt}; "
                f"corr ln(width)-ILSF "
                f"{record.correlation_ln_intrinsic_width_ilsf_tilt}; "
                f"response column norm {record.response_tilt_weighted_column_norm}; "
                f"ILSF column norm {record.ilsf_tilt_weighted_column_norm}; "
                f"fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"nuisance config file hash: {nuisance_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("experimental nuisance fit: not authorized")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("audit-m1-lines")
def audit_m1_lines(
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    reference_excitation_temperature_eV: float,
) -> None:
    """Inspect upper-energy leverage and line spacing without claiming resolution or accuracy."""

    try:
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        transitions = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        audit = audit_m1_line_selection(
            atomic.snapshot,
            transitions,
            instrument.model,
            reference_excitation_temperature_eV=reference_excitation_temperature_eV,
        )
        for path, expected in (
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 line-audit source changed during calculation: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 line selection audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("status: simulation design audit only; no experimental resolution claim")
    typer.echo(f"line selection: {selection.selection_id}; lines: {audit.line_count}")
    typer.echo(f"selection review: {selection.review_status}")
    typer.echo(
        f"upper levels: {audit.unique_upper_level_count}; "
        f"independent energy contrasts: {audit.independent_energy_contrast_count}"
    )
    typer.echo(f"branching redundancy: {audit.branching_redundancy_count}")
    typer.echo(
        f"upper-energy span: {audit.upper_energy_span_eV:.9g} eV; "
        f"span/reference excitation temperature: "
        f"{audit.energy_span_over_reference_excitation_temperature:.9g}"
    )
    typer.echo(f"temperature contrast: {audit.temperature_contrast_status}")
    closest = audit.closest_adjacent_pair
    if closest is not None:
        typer.echo(
            f"closest adjacent separation: {closest.separation_m * 1e9:.9g} nm; "
            f"local ILSF FWHM ratio: {closest.separation_over_local_ilsf_fwhm:.9g}; "
            f"local pixel-width ratio: {closest.separation_over_local_pixel_width:.9g}"
        )
    typer.echo(
        f"adjacent pairs closer than one nominal FWHM: {audit.adjacent_pairs_closer_than_one_fwhm}"
    )
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in audit.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )


@model_app.command("validate-cr")
def validate_cr_model(topology_path: Path, atomic_snapshot_path: Path) -> None:
    """Validate a reduced CR topology against an exact atomic snapshot file."""

    try:
        topology = load_reduced_cr_topology(topology_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    role_counts: dict[str, int] = {}
    for state in topology.topology.states:
        role_counts[state.role.value] = role_counts.get(state.role.value, 0) + 1
    typer.echo(f"valid reduced CR topology: {topology.topology.model_id}")
    typer.echo(f"states: {len(topology.topology.states)} {role_counts}")
    typer.echo(f"process groups: {len(topology.topology.process_controls)}")
    typer.echo(f"topology hash: {topology.file_hash}")


@model_app.command("validate-relaxation")
def validate_relaxation(relaxation_path: Path, topology_path: Path, source_path: Path) -> None:
    """Validate a provenance-bound effective 4s relaxation snapshot against a CR topology."""

    try:
        loaded = load_effective_relaxation_snapshot(relaxation_path)
        topology = load_reduced_cr_topology(topology_path)
        validate_effective_relaxation_snapshot(loaded.snapshot, topology.topology)
        actual_source_hash = file_sha256(source_path)
        expected_source_hash = f"sha256:{loaded.snapshot.source_sha256}"
        if actual_source_hash != expected_source_hash:
            raise ValueError("effective relaxation source hash does not match")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid effective relaxation snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"source: {loaded.snapshot.source_name} {loaded.snapshot.source_version}")
    typer.echo(f"4s rates: {len(loaded.snapshot.rates)}")
    typer.echo(f"source hash: {actual_source_hash}")
    typer.echo(f"file hash: {loaded.file_hash}")


@model_app.command("prepare-relaxation-request")
def prepare_relaxation_request(
    config_path: Path,
    topology_path: Path,
    atomic_snapshot_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a four-state evidence request without creating relaxation-rate values."""

    try:
        loaded_config = load_relaxation_evidence_request_config(config_path)
        topology = load_reduced_cr_topology(topology_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        request = build_relaxation_evidence_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            atomic=atomic,
            topology=topology,
        )
        written = write_relaxation_evidence_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"relaxation evidence request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"4s states: {len(request.states)}")
    typer.echo(f"missing condition fields: {len(request.required_conditions)}")
    typer.echo(f"bundle: {written}")


@model_app.command("validate-relaxation-request")
def validate_relaxation_request(directory: Path) -> None:
    """Verify a blocked relaxation evidence request and its derived files."""

    try:
        validated = validate_relaxation_evidence_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid relaxation evidence request: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid relaxation evidence request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; 4s states: {len(request.states)}")
    typer.echo("rate values present: false")

