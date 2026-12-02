"""Generate the M1 signal-resolution-coverage local-identifiability map."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.identifiability import (
    SpectralCoverage,
    evaluate_m1_identifiability_grid,
)
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.spectra import atomic_m1_line_radiance, atomic_m1_spectrum


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="configs/identifiability/ar_i_m1_signal_resolution_coverage_map_v0.1.0.yaml",
    )
    parser.add_argument(
        "--output-directory",
        default="reports/m8_ar_i_m1_signal_resolution_coverage_map_v0.1.0",
    )
    return parser.parse_args()


def _repo_path(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _mapping(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError(f"expected a mapping in {path}")
    return payload


def _canonical_json(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _backend_agreement(
    *,
    atomic: Any,
    transitions: Any,
    base_instrument: Any,
    fwhm_values_m: tuple[float, ...],
    excitation_temperature_eV: float,
    total_upper_column_density_m2: float,
    intrinsic_gaussian_sigma_m: float,
    contract: dict[str, Any],
) -> list[dict[str, float]]:
    wavelength_m = np.linspace(
        base_instrument.pixel_edges_m[0],
        base_instrument.pixel_edges_m[-1],
        int(contract["cpu_reference_source_grid_points"]),
    )
    centers_m = np.asarray(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    line_result = atomic_m1_line_radiance(
        atomic,
        transitions,
        excitation_temperature_eV=excitation_temperature_eV,
        total_upper_column_density_m2=total_upper_column_density_m2,
    )
    diagnostics: list[dict[str, float]] = []
    for fwhm_m in fwhm_values_m:
        instrument = replace(
            base_instrument,
            ilsf_fwhm_m=np.full_like(base_instrument.ilsf_fwhm_m, fwhm_m),
        )
        spectrum = atomic_m1_spectrum(
            atomic,
            transitions,
            wavelength_m,
            excitation_temperature_eV=excitation_temperature_eV,
            total_upper_column_density_m2=total_upper_column_density_m2,
            gaussian_sigma_m=intrinsic_gaussian_sigma_m,
            lorentz_hwhm_m=0.0,
        )
        golden = simulate_general_spectrometer(
            wavelength_m,
            spectrum.spectral_density_W_m2_sr_m,
            instrument,
        ).expected_linear_counts
        fast = GaussianLineInstrumentOperator.from_model(
            instrument, centers_m
        ).expected_linear_counts(
            line_result.integrated_line_radiance_W_m2_sr,
            intrinsic_gaussian_sigma_m,
        )
        relative_l2 = float(np.linalg.norm(fast - golden) / np.linalg.norm(golden))
        active = golden > float(contract["active_pixel_minimum_expected_counts"])
        maximum_active = float(
            np.max(np.abs(fast[active] - golden[active]) / golden[active])
        )
        if relative_l2 > float(contract["maximum_relative_l2_error"]) or maximum_active > float(
            contract["maximum_active_pixel_relative_error"]
        ):
            raise ValueError(
                "analytic line backend failed its CPU golden tolerance: "
                f"fwhm_m={fwhm_m:.8g}, relative_l2={relative_l2:.8g}, "
                f"maximum_active_relative={maximum_active:.8g}"
            )
        diagnostics.append(
            {
                "ilsf_fwhm_m": fwhm_m,
                "relative_l2_error": relative_l2,
                "maximum_active_pixel_relative_error": maximum_active,
            }
        )
    return diagnostics


def _plot(
    records: list[dict[str, Any]],
    coverage_ids: list[str],
    fwhm_nm: list[float],
    column_density_m2: list[float],
    output_path: Path,
) -> None:
    sigma_values = [
        float(record["sigma_ln_excitation_temperature"])
        for record in records
        if record["sigma_ln_excitation_temperature"] is not None
    ]
    log_min = float(np.floor(np.log10(min(sigma_values)) * 2.0) / 2.0)
    log_max = float(np.ceil(np.log10(max(sigma_values)) * 2.0) / 2.0)
    figure, axes = plt.subplots(2, 2, figsize=(13.2, 8.6), constrained_layout=True)
    image = None
    for axis, coverage_id in zip(axes.flat, coverage_ids, strict=True):
        subset = [record for record in records if record["coverage_id"] == coverage_id]
        matrix = np.full((len(fwhm_nm), len(column_density_m2)), np.nan)
        labels = [["" for _ in column_density_m2] for _ in fwhm_nm]
        for record in subset:
            row = fwhm_nm.index(float(record["ilsf_fwhm_m"]) * 1e9)
            column = column_density_m2.index(
                float(record["total_upper_column_density_m2"])
            )
            sigma = record["sigma_ln_excitation_temperature"]
            if sigma is not None:
                matrix[row, column] = np.log10(float(sigma))
                snr = float(record["peak_signal_to_noise"])
                verdict = "P" if record["meets_fixed_fisher_rule"] else "W"
                saturated = "*" if int(record["saturated_pixel_count"]) else ""
                labels[row][column] = f"{snr:.0f}\n{verdict}{saturated}"
            else:
                labels[row][column] = "NA"
        image = axis.imshow(
            matrix,
            origin="lower",
            aspect="auto",
            cmap="viridis_r",
            vmin=log_min,
            vmax=log_max,
        )
        for row in range(len(fwhm_nm)):
            for column in range(len(column_density_m2)):
                axis.text(
                    column,
                    row,
                    labels[row][column],
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="black",
                )
        axis.set_title(coverage_id.replace("_", " "))
        axis.set_xticks(
            range(len(column_density_m2)),
            [f"{value:.0e}" for value in column_density_m2],
            rotation=35,
            ha="right",
        )
        axis.set_yticks(range(len(fwhm_nm)), [f"{value:g}" for value in fwhm_nm])
        axis.set_xlabel(r"Total upper column density (m$^{-2}$)")
        axis.set_ylabel("Assumed Gaussian ILSF FWHM (nm)")
    assert image is not None
    figure.colorbar(
        image,
        ax=axes,
        label=r"log10 predicted $sigma[\ln(T_{exc})]$",
        shrink=0.92,
    )
    figure.suptitle(
        "M1 local-identifiability assumption map\n"
        "cell: peak SNR and P=meets fixed Fisher rule, W=warning, *=saturated pixels masked",
        fontsize=13,
    )
    figure.savefig(output_path, dpi=180)
    plt.close(figure)


def main() -> None:
    arguments = _arguments()
    root = Path(__file__).resolve().parents[1]
    config_path = _repo_path(root, str(arguments.config))
    output_directory = _repo_path(root, str(arguments.output_directory))
    config = _mapping(config_path)
    atomic_path = _repo_path(root, str(config["atomic_snapshot"]))
    selection_path = _repo_path(root, str(config["line_selection"]))
    instrument_path = _repo_path(root, str(config["instrument"]))
    rule_source = config["fixed_fisher_rule_source"]
    if not isinstance(rule_source, dict):
        raise ValueError("fixed_fisher_rule_source must be a mapping")
    rule_path = _repo_path(root, str(rule_source["path"]))
    if file_sha256(rule_path) != str(rule_source["sha256"]):
        raise ValueError("fixed Fisher rule source hash mismatch")
    source_rule = _mapping(rule_path)["decision_rule"]
    decision = config["decision_reference"]
    if not isinstance(source_rule, dict) or not isinstance(decision, dict):
        raise ValueError("Fisher decision sections must be mappings")
    if int(decision["required_numerical_rank"]) != int(
        source_rule["required_numerical_rank"]
    ) or float(
        decision["maximum_predicted_standard_deviation_ln_excitation_temperature"]
    ) != float(
        source_rule["maximum_predicted_standard_deviation_ln_excitation_temperature"]
    ):
        raise ValueError("map decision reference differs from the frozen Fisher rule")

    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    transitions = match_line_selection(atomic.snapshot, selection)
    loaded_instrument = load_general_spectrometer_config(instrument_path)
    reference = config["reference_parameters"]
    signal_axis = config["signal_axis"]
    resolution_axis = config["resolution_axis"]
    coverage_axis = config["coverage_axis"]
    observation = config["observation_contract"]
    finite_difference = config["finite_difference"]
    backend_contract = config["backend_contract"]
    if not all(
        isinstance(section, dict)
        for section in (
            reference,
            signal_axis,
            resolution_axis,
            coverage_axis,
            observation,
            finite_difference,
            backend_contract,
        )
    ):
        raise ValueError("map configuration sections must be mappings")
    coverage_rows = coverage_axis["windows"]
    if not isinstance(coverage_rows, list):
        raise ValueError("coverage windows must be a list")
    coverages = tuple(
        SpectralCoverage(
            str(row["coverage_id"]),
            float(row["wavelength_min_nm"]) * 1e-9,
            float(row["wavelength_max_nm"]) * 1e-9,
        )
        for row in coverage_rows
    )
    fwhm_values_m = tuple(float(value) * 1e-9 for value in resolution_axis["values"])
    column_values = tuple(float(value) for value in signal_axis["values"])
    excitation_temperature_eV = float(reference["excitation_temperature_eV"])
    intrinsic_sigma_m = float(reference["intrinsic_gaussian_sigma_m"])
    grid = evaluate_m1_identifiability_grid(
        atomic.snapshot,
        transitions,
        loaded_instrument.model,
        coverages=coverages,
        ilsf_fwhm_m=fwhm_values_m,
        total_upper_column_density_m2=column_values,
        excitation_temperature_eV=excitation_temperature_eV,
        intrinsic_gaussian_sigma_m=intrinsic_sigma_m,
        line_window_half_width_m=float(observation["line_window_half_width_m"]),
        minimum_fit_pixels=int(observation["minimum_fit_pixels"]),
        relative_step_in_log_parameter_space=float(
            finite_difference["relative_step_in_log_parameter_space"]
        ),
        svd_relative_rank_threshold=float(
            finite_difference["svd_relative_rank_threshold"]
        ),
        maximum_sigma_ln_excitation_temperature=float(
            decision["maximum_predicted_standard_deviation_ln_excitation_temperature"]
        ),
    )
    backend = _backend_agreement(
        atomic=atomic.snapshot,
        transitions=transitions,
        base_instrument=loaded_instrument.model,
        fwhm_values_m=fwhm_values_m,
        excitation_temperature_eV=excitation_temperature_eV,
        total_upper_column_density_m2=1.0e9,
        intrinsic_gaussian_sigma_m=intrinsic_sigma_m,
        contract=backend_contract,
    )
    records = [asdict(record) for record in grid.records]
    status_counts = {
        status: sum(record["status"] == status for record in records)
        for status in ("success", "insufficient_information", "model_failed")
    }
    summaries: list[dict[str, object]] = []
    for coverage in coverages:
        for fwhm_m in fwhm_values_m:
            subset = [
                record
                for record in records
                if record["coverage_id"] == coverage.coverage_id
                and record["ilsf_fwhm_m"] == fwhm_m
            ]
            passing = [record for record in subset if record["meets_fixed_fisher_rule"]]
            summaries.append(
                {
                    "coverage_id": coverage.coverage_id,
                    "ilsf_fwhm_m": fwhm_m,
                    "selected_line_count": subset[0]["selected_line_count"],
                    "passing_point_count": len(passing),
                    "minimum_peak_signal_to_noise_meeting_rule": (
                        min(float(record["peak_signal_to_noise"]) for record in passing)
                        if passing
                        else None
                    ),
                    "minimum_column_density_m2_meeting_rule": (
                        min(
                            float(record["total_upper_column_density_m2"])
                            for record in passing
                        )
                        if passing
                        else None
                    ),
                }
            )
    payload: dict[str, object] = {
        "schema_version": str(config["schema_version"]),
        "map_id": str(config["map_id"]),
        "purpose": str(config["purpose"]),
        "validation_status": str(config["validation_status"]),
        "scope_statement": (
            "Local Fisher map on deterministic synthetic expected counts under explicit generic "
            "instrument assumptions; not calibrated or experimental validation."
        ),
        "temperature_semantics": (
            "excitation_temperature_eV is an effective excitation temperature, not electron "
            "temperature"
        ),
        "input_identity": {
            "software_base_git_commit": str(config["software_base_git_commit"]),
            "config_file_sha256": file_sha256(config_path),
            "workflow_file_sha256": file_sha256(Path(__file__)),
            "grid_implementation_file_sha256": file_sha256(
                root / "src" / "arspectwin" / "identifiability" / "m1_grid.py"
            ),
            "atomic_snapshot_id": atomic.snapshot.snapshot_id,
            "atomic_snapshot_file_sha256": atomic.file_hash,
            "line_selection_id": selection.selection_id,
            "line_selection_file_sha256": file_sha256(selection_path),
            "instrument_model_id": loaded_instrument.model.model_id,
            "instrument_config_file_sha256": loaded_instrument.file_hash,
            "fixed_fisher_rule_source_file_sha256": file_sha256(rule_path),
        },
        "reference_parameters": reference,
        "signal_axis": signal_axis,
        "resolution_axis": resolution_axis,
        "coverage_axis": coverage_axis,
        "observation_contract": observation,
        "finite_difference": finite_difference,
        "decision_reference": decision,
        "backend_contract": backend_contract,
        "backend_cpu_agreement": backend,
        "process_switches": config["process_switches"],
        "ablation_path": str(config["ablation_path"]),
        "sample_count": len(records),
        "status_counts": status_counts,
        "meets_fixed_fisher_rule_count": sum(
            bool(record["meets_fixed_fisher_rule"]) for record in records
        ),
        "scenario_summaries": summaries,
        "records": records,
    }
    content_hash = hashlib.sha256(_canonical_json(payload)).hexdigest()
    payload["content_sha256"] = content_hash

    output_directory.mkdir(parents=True, exist_ok=True)
    report_path = output_directory / f"{config['map_id']}.json"
    csv_path = output_directory / f"{config['map_id']}.csv"
    figure_path = output_directory / "identifiability_map_v0.1.0.png"
    data_card_path = output_directory / "DATA_CARD.md"
    inspection_path = output_directory / "INSPECTION.md"
    existing = [
        path
        for path in (report_path, csv_path, figure_path, data_card_path, inspection_path)
        if path.exists()
    ]
    if existing:
        raise FileExistsError(f"refusing to overwrite map artifacts: {existing}")
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    _plot(
        records,
        [coverage.coverage_id for coverage in coverages],
        [value * 1e9 for value in fwhm_values_m],
        list(column_values),
        figure_path,
    )
    data_card_path.write_text(
        "# M8 M1 signal-resolution-coverage identifiability map\n\n"
        "This artifact is a deterministic Asimov-count local Fisher assumption scan. It is not "
        "instrument calibration or experimental validation. Excitation temperature is not "
        "electron temperature.\n\n"
        f"- Grid points: {len(records)}\n"
        f"- Status counts: `{status_counts}`\n"
        f"- Points meeting the fixed Fisher rule: "
        f"{payload['meets_fixed_fisher_rule_count']}\n"
        f"- CPU-backend agreement: `{backend}`\n"
        f"- Canonical content SHA-256: `{content_hash}`\n",
        encoding="utf-8",
    )
    inspection_path.write_text(
        "# M8 identifiability-map inspection\n\n"
        "The figure scans seven column-density assumptions, four constant Gaussian ILSF widths, "
        "and four spectral crops. Cell text gives derived peak SNR followed by `P` when the fixed "
        "Fisher rule is met or `W` when it warns; `*` marks a scenario in which expected-saturated "
        "pixels were masked.\n\n"
        f"- Status counts: `{status_counts}`\n"
        f"- Fixed-rule pass count: {payload['meets_fixed_fisher_rule_count']} of {len(records)}\n"
        f"- Scenario threshold summaries: `{summaries}`\n\n"
        "The 0.25 nm ILSF case is narrower than the fixed generic detector pixel pitch and must be "
        "read as an undersampled numerical assumption, not an achievable hardware specification. "
        "No map cell is experimental evidence.\n",
        encoding="utf-8",
    )
    for path in (report_path, csv_path, figure_path, data_card_path, inspection_path):
        print(path)
    print(f"content sha256: {content_hash}")
    print(f"status counts: {status_counts}")
    print(f"fixed-rule pass count: {payload['meets_fixed_fisher_rule_count']}")


if __name__ == "__main__":
    main()
