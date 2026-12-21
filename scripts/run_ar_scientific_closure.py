"""Run AR-01..AR-09 Ar scientific closure cases through authoritative services.

This script performs orchestration, CSV/NPZ export, plotting, and independent
validation bookkeeping only. All physics comes from VirtualLabService and the
existing sweep/dataset services; no parallel physics implementation is added.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from scipy.constants import elementary_charge
from scipy.special import voigt_profile as scipy_voigt_profile

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.scientific_spec import (
    PersistenceOptions,
    ScientificSynthesisRequest,
    TransferModelSpec,
    build_preset_scientific_spec,
)
from arspectwin.spectra.lines import voigt_profile as repository_voigt_profile
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.virtual_lab import ScientificObservationRequest, VirtualLabService
from backend.virtual_sweep import WorkbenchSweepRequest, run_workbench_sweep

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "reports" / "ar-scientific-closure-20261221"
_NM = 1.0e-9
_INSTRUMENT_ID = "array-standard-v08"
_SCANNING_INSTRUMENT_ID = "scanning-sr430-parametric-v08"


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        temporary.write_bytes(text.encode("utf-8"))
        replace_with_retry(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_json(path: Path, payload: Any) -> None:
    _write_text(path, json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def _write_csv(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    lines = [",".join(header)]
    for row in rows:
        values = []
        for cell in row:
            if isinstance(cell, float):
                values.append(f"{cell:.12g}")
            else:
                values.append(str(cell))
        lines.append(",".join(values))
    _write_text(path, "\n".join(lines) + "\n")


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _git_head() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _strict_json(path: Path) -> Any:
    def reject(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant: {token}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)


def _result_document(svc: VirtualLabService, run_id: str) -> dict[str, Any]:
    path = svc.runs_root / "virtual_lab" / run_id / "output" / "result.json"
    return _strict_json(path)


def _archive_artifact(svc: VirtualLabService, run_id: str, name: str) -> Path:
    return svc.runs_root / "virtual_lab" / run_id / "output" / name


def _ensure_finite_nonnegative(values: np.ndarray, label: str) -> dict[str, Any]:
    finite = bool(np.all(np.isfinite(values)))
    nonnegative = bool(np.all(values >= 0.0))
    return {
        "label": label,
        "finite": finite,
        "nonnegative": nonnegative,
        "minimum": float(np.min(values)) if values.size else None,
        "maximum": float(np.max(values)) if values.size else None,
    }


def _top_peaks(
    wavelength_nm: np.ndarray, density_nm: np.ndarray, count: int = 20
) -> list[dict[str, float]]:
    if density_nm.size == 0:
        return []
    indices = np.argsort(density_nm)[::-1]
    chosen: list[int] = []
    for index in indices:
        if density_nm[index] <= 0.0:
            break
        wavelength = float(wavelength_nm[index])
        if any(abs(wavelength - float(wavelength_nm[item])) < 0.05 for item in chosen):
            continue
        chosen.append(int(index))
        if len(chosen) >= count:
            break
    return [
        {
            "wavelength_nm": float(wavelength_nm[item]),
            "spectral_density_W_m2_sr_nm": float(density_nm[item]),
        }
        for item in chosen
    ]


def _spectrum_from_doc(document: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    emergent = document["spectra"]["emergent"]
    intrinsic = document["spectra"]["intrinsic"]
    wavelength_nm = np.asarray(emergent["wavelength_m"], dtype=np.float64) / _NM
    emergent_nm = np.asarray(emergent["spectral_density"], dtype=np.float64) * _NM
    intrinsic_nm = np.asarray(intrinsic["spectral_density"], dtype=np.float64) * _NM
    return wavelength_nm, intrinsic_nm, emergent_nm


def _export_source_case(
    svc: VirtualLabService,
    case_dir: Path,
    spec: Any,
    *,
    case_id: str,
    title: str,
    label: str,
) -> tuple[dict[str, Any], dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    request = ScientificSynthesisRequest(
        scientific_spec=spec,
        persistence_options=PersistenceOptions(save_artifacts=True, label=label),
    )
    response = svc.synthesize_spec(request)
    assert response.run_id is not None
    document = _result_document(svc, response.run_id)
    wavelength_m = np.asarray(document["spectra"]["emergent"]["wavelength_m"], dtype=np.float64)
    wavelength_nm, intrinsic_nm, emergent_nm = _spectrum_from_doc(document)
    case_dir.mkdir(parents=True, exist_ok=True)
    _write_json(
        case_dir / "config.json",
        {
            "case_id": case_id,
            "title": title,
            "request": request.model_dump(mode="json"),
            "authoritative_entry": "backend.virtual_lab.VirtualLabService.synthesize_spec",
        },
    )
    np.savez_compressed(
        case_dir / "spectrum.npz",
        wavelength_m=wavelength_m,
        wavelength_nm=wavelength_nm,
        intrinsic_W_m2_sr_nm=intrinsic_nm,
        emergent_W_m2_sr_nm=emergent_nm,
    )
    rows = [
        [float(wm), float(w), float(i), float(e)]
        for wm, w, i, e in zip(wavelength_m, wavelength_nm, intrinsic_nm, emergent_nm, strict=True)
    ]
    _write_csv(
        case_dir / "spectrum.csv",
        ["wavelength_m", "wavelength_nm", "intrinsic_W_m2_sr_nm", "emergent_W_m2_sr_nm"],
        rows,
    )
    peaks = _top_peaks(wavelength_nm, emergent_nm)
    _write_csv(
        case_dir / "lines.csv",
        ["rank", "wavelength_nm", "spectral_density_W_m2_sr_nm"],
        [
            [rank + 1, item["wavelength_nm"], item["spectral_density_W_m2_sr_nm"]]
            for rank, item in enumerate(peaks)
        ],
    )
    summary = {
        "case_id": case_id,
        "title": title,
        "run_id": response.run_id,
        "physics_cache_id": response.physics_cache_id,
        "species_mode": response.species_mode,
        "wavelength_medium": response.wavelength_medium,
        "spectrum_sha256": response.spectrum_sha256,
        "line_counts": response.line_counts,
        "scientific_scope": response.scientific_scope,
        "review_status": response.review_status,
        "evidence_level": response.evidence_level,
        "simulation_assumption_only": response.simulation_assumption_only,
        "experimental_validation": response.experimental_validation,
        "missing_physics": list(response.missing_physics),
        "source_sha256_by_role": response.source_sha256_by_role,
        "photon_energy_convention": response.photon_energy_convention,
        "domain_ledger": None
        if response.domain_ledger is None
        else response.domain_ledger.model_dump(mode="json"),
        "kinetics_diagnostics": None
        if response.kinetics_diagnostics is None
        else response.kinetics_diagnostics.model_dump(mode="json"),
        "broadband_summary": None
        if response.broadband_summary is None
        else response.broadband_summary.model_dump(mode="json"),
        "composition_inventory": None
        if response.composition_inventory is None
        else response.composition_inventory.model_dump(mode="json"),
        "transient_source": None
        if response.transient_source is None
        else response.transient_source.model_dump(mode="json"),
        "conservation": document["spectra"]["emergent"]["conservation"],
        "wavelength_grid_strictly_increasing_m": bool(np.all(np.diff(wavelength_m) > 0.0)),
        "wavelength_nm_non_decreasing": bool(np.all(np.diff(wavelength_nm) >= 0.0)),
        "wavelength_nm_duplicate_count": int(np.count_nonzero(np.diff(wavelength_nm) == 0.0)),
        "full_point_count": int(wavelength_nm.size),
        "top_peaks": peaks,
        "artifacts": response.artifacts,
    }
    _write_json(case_dir / "summary.json", summary)
    return summary, document, wavelength_nm, intrinsic_nm, emergent_nm


def _independent_thin_radiance(
    snapshot: Any,
    *,
    wavelength_min_nm: float,
    wavelength_max_nm: float,
    total_upper_column_density_m2: float,
    excitation_temperature_eV: float,
) -> dict[str, Any]:
    levels = {level.level_id: level for level in snapshot.levels}
    transitions = [
        item
        for item in snapshot.transitions
        if wavelength_min_nm <= item.wavelength_nm <= wavelength_max_nm and item.einstein_a_s > 0.0
    ]
    upper_ids_unsorted = {item.upper_level_id for item in transitions}
    upper_ids = sorted(upper_ids_unsorted, key=lambda item: (levels[item].energy_eV, item))
    energies = np.asarray([levels[item].energy_eV for item in upper_ids], dtype=np.float64)
    degeneracies = np.asarray([levels[item].degeneracy for item in upper_ids], dtype=np.float64)
    log_weights = np.log(degeneracies) - energies / excitation_temperature_eV
    log_weights -= float(np.max(log_weights))
    population = np.exp(log_weights)
    population /= float(np.sum(population))
    population_by_level = dict(zip(upper_ids, population, strict=True))
    radiances = []
    for transition in transitions:
        upper_energy_eV = levels[transition.upper_level_id].energy_eV
        lower_energy_eV = levels[transition.lower_level_id].energy_eV
        photon_energy_J = (upper_energy_eV - lower_energy_eV) * elementary_charge
        upper_column = (
            population_by_level[transition.upper_level_id] * total_upper_column_density_m2
        )
        radiances.append(upper_column * transition.einstein_a_s * photon_energy_J / (4.0 * math.pi))
    branch_sums: dict[str, float] = {}
    for transition in snapshot.transitions:
        if transition.einstein_a_s > 0.0:
            branch_sums[transition.upper_level_id] = (
                branch_sums.get(transition.upper_level_id, 0.0) + transition.einstein_a_s
            )
    multi_levels = [
        upper_id
        for upper_id in branch_sums
        if sum(1 for item in snapshot.transitions if item.upper_level_id == upper_id) >= 2
    ]
    branch_deviation = 0.0
    for upper_id in multi_levels:
        a_values = [
            item.einstein_a_s
            for item in snapshot.transitions
            if item.upper_level_id == upper_id and item.einstein_a_s > 0.0
        ]
        total = float(sum(a_values))
        if total > 0.0:
            branch_deviation = max(branch_deviation, abs(sum(a / total for a in a_values) - 1.0))
    return {
        "transition_count": len(transitions),
        "upper_level_count": len(upper_ids),
        "independent_total_radiance_W_m2_sr": float(sum(radiances)),
        "multi_branch_upper_level_count": len(multi_levels),
        "max_branching_sum_deviation": branch_deviation,
        "min_einstein_a_s": float(min(item.einstein_a_s for item in transitions)),
        "max_einstein_a_s": float(max(item.einstein_a_s for item in transitions)),
    }


def _check_spectrum_basics(
    wavelength_nm: np.ndarray,
    intrinsic_nm: np.ndarray,
    emergent_nm: np.ndarray,
    *,
    min_nm: float,
    max_nm: float,
) -> dict[str, Any]:
    return {
        "wavelength_non_decreasing_nm": bool(np.all(np.diff(wavelength_nm) >= 0.0)),
        "wavelength_nm_duplicate_count": int(np.count_nonzero(np.diff(wavelength_nm) == 0.0)),
        "wavelength_in_bounds": bool(
            float(wavelength_nm[0]) >= min_nm - 1e-9 and float(wavelength_nm[-1]) <= max_nm + 1e-9
        ),
        "intrinsic": _ensure_finite_nonnegative(intrinsic_nm, "intrinsic"),
        "emergent": _ensure_finite_nonnegative(emergent_nm, "emergent"),
        "grid_points": int(wavelength_nm.size),
    }


def _save_plot(case_dir: Path, figure: Any, stem: str = "spectrum") -> list[str]:
    paths = []
    figure.tight_layout()
    for suffix, kwargs in (
        (".png", {"dpi": 300, "bbox_inches": "tight"}),
        (".svg", {"bbox_inches": "tight"}),
        (".pdf", {"bbox_inches": "tight"}),
    ):
        target = case_dir / f"{stem}{suffix}"
        figure.savefig(target, **kwargs)
        paths.append(target.name)
    plt.close(figure)
    return paths


def _sci_math(value: float) -> str:
    exponent = int(math.floor(math.log10(value)))
    mantissa = value / (10.0**exponent)
    if abs(mantissa - 1.0) < 1e-9:
        return f"10^{{{exponent}}}"
    return f"{mantissa:.1f}\\times10^{{{exponent}}}"


def _set_plot_style() -> None:
    plt.rcParams.update(
        {
            "font.family": ["Arial", "DejaVu Sans"],
            "font.size": 9,
            "axes.labelsize": 9,
            "axes.titlesize": 9,
            "legend.fontsize": 8,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "axes.edgecolor": "#686868",
            "axes.linewidth": 0.65,
            "lines.linewidth": 0.8,
            "figure.dpi": 100,
            "savefig.facecolor": "white",
            "axes.facecolor": "white",
            "text.color": "#202020",
            "axes.labelcolor": "#202020",
            "xtick.color": "#202020",
            "ytick.color": "#202020",
            "legend.frameon": False,
        }
    )


def _readiness(svc: VirtualLabService) -> dict[str, Any]:
    manifests = [
        ("ar_i_full_vacuum", "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"),
        ("ar_ii_full_vacuum", "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"),
        ("ar_i_4p4s_650_950", "data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml"),
        ("ar_ii_broadband", "data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml"),
        ("lxcat_puech_ar", "data/manifests/lxcat_puech_ar_complete_20260911.yaml"),
    ]
    entries = []
    all_verified = True
    for name, relative in manifests:
        path = ROOT / relative
        entry: dict[str, Any] = {"name": name, "manifest_path": relative, "exists": path.is_file()}
        if path.is_file():
            entry["manifest_sha256"] = file_sha256(path)
            try:
                content = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, yaml.YAMLError) as error:
                entry["parse_error"] = str(error)
                content = None
            if isinstance(content, dict):
                entry["review_status"] = content.get("review_status")
                source = content.get("source")
                if isinstance(source, dict):
                    entry["source_name"] = source.get("name")
                    entry["source_version"] = source.get("version")
                    entry["rights_status"] = source.get("rights_status")
                raw = content.get("raw_artifact")
                if isinstance(raw, dict) and isinstance(raw.get("path"), str):
                    raw_path = ROOT / raw["path"]
                    entry["raw_path"] = raw["path"]
                    entry["raw_exists"] = raw_path.is_file()
                    if raw_path.is_file():
                        actual = file_sha256(raw_path)
                        entry["raw_sha256"] = actual
                        expected_raw = str(raw.get("sha256", ""))
                        expected_raw = (
                            expected_raw
                            if expected_raw.startswith("sha256:")
                            else "sha256:" + expected_raw
                        )
                        entry["raw_sha256_expected"] = expected_raw
                        entry["raw_sha256_verified"] = actual == expected_raw
                        if not entry["raw_sha256_verified"]:
                            all_verified = False
                    else:
                        all_verified = False
                counts = content.get("counts")
                if isinstance(counts, dict):
                    entry["counts"] = counts
        else:
            all_verified = False
        entries.append(entry)
    presets = svc.presets()
    return {
        "schema_version": "ar-scientific-closure-readiness/1",
        "base_commit": None,
        "manifests": entries,
        "all_manifest_raw_hashes_verified": all_verified,
        "service_availability": {
            "ar_i_available": presets.ar_i_available,
            "ar_ii_available": presets.ar_ii_available,
            "m2_available": presets.m2_available,
            "m2_eedf_available": presets.m2_eedf_available,
            "m2_eedf_review_status": "unreviewed",
        },
        "blocked_boundaries": {
            "EXP-AR-v1.0.0": "PAUSED / BLOCKED",
            "layer_D": "BLOCKED",
            "m2_eedf": "unreviewed",
            "AR_COUPLED_CR_READINESS": "blocked",
            "experimental_validation": False,
        },
    }


def _instrument_config(svc: VirtualLabService, config_id: str = _INSTRUMENT_ID) -> Any:
    presets = svc.presets().builtin_presets
    for config in presets:
        if config.config_id == config_id:
            return config
    raise ValueError(f"missing builtin instrument {config_id}")


def _authoritative_cr_matrix_recheck(spec: Any) -> dict[str, Any]:
    pop = spec.population_model
    rad = spec.radiation_structure
    rep = spec.spectral_representation
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    scene = repo.synthesize_maxwellian_source(
        electron_temperature_eV=float(pop.electron_temperature_eV),
        electron_density_m3=float(pop.electron_density_m3),
        neutral_argon_density_m3=float(pop.neutral_argon_density_m3),
        beta_1s4=float(pop.beta_1s4),
        beta_1s2=float(pop.beta_1s2),
        onset_policy=pop.onset_policy or "zero_onset",
        source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
        sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
        line_of_sight_m=float(pop.line_of_sight_m),
        gaussian_sigma_pm=float((rad.gaussian_sigma_m or 20.0e-12) * 1e12),
        lorentz_hwhm_pm=float(rad.lorentz_hwhm_m * 1e12),
        wavelength_medium=rep.wavelength_medium,
        photon_energy_convention=PhotonEnergyConvention(rad.photon_energy_convention),
        source_grid_points=2001,
    )
    native = scene.native
    system = native.network.system
    matrix = np.asarray(system.matrix_s, dtype=np.float64)
    source = np.asarray(system.source_m3_s, dtype=np.float64)
    population = np.asarray(native.solution.population_m3, dtype=np.float64)
    residual = matrix @ population + source
    scale = max(
        float(np.linalg.norm(source)),
        float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(population)),
        float(np.finfo(np.float64).tiny),
    )
    relative_residual = float(np.linalg.norm(residual) / scale)
    column_error = float(np.max(np.abs(matrix.sum(axis=0))))
    total_density = float(np.sum(population))
    return {
        "state_count": int(population.size),
        "matrix_shape": [int(matrix.shape[0]), int(matrix.shape[1])],
        "matrix_finite": bool(np.all(np.isfinite(matrix))),
        "source_finite": bool(np.all(np.isfinite(source))),
        "population_finite_nonnegative": bool(
            np.all(np.isfinite(population)) and np.all(population >= 0.0)
        ),
        "rechecked_relative_residual": relative_residual,
        "rechecked_column_conservation_error": column_error,
        "total_population_m3": total_density,
        "neutral_density_m3": float(pop.neutral_argon_density_m3),
        "total_density_relative_difference": abs(
            total_density - float(pop.neutral_argon_density_m3)
        )
        / float(pop.neutral_argon_density_m3),
    }


def run_all(output_directory: Path) -> dict[str, Any]:
    if output_directory.exists():
        raise FileExistsError(f"output directory already exists: {output_directory}")
    output_directory.mkdir(parents=True)
    runs_root = output_directory / "runs"
    cases_root = output_directory / "cases"
    svc = VirtualLabService(ROOT, runs_root)
    array_instrument = _instrument_config(svc)
    scanning_instrument = _instrument_config(svc, _SCANNING_INSTRUMENT_ID)
    _set_plot_style()
    checks: list[dict[str, Any]] = []
    case_summaries: list[dict[str, Any]] = []

    def record(name: str, passed: bool, details: dict[str, Any]) -> None:
        checks.append({"name": name, "passed": bool(passed), "details": details})

    readiness = _readiness(svc)
    _write_json(output_directory / "data-readiness.json", readiness)
    record(
        "data_readiness_local_ar_manifests",
        bool(readiness["all_manifest_raw_hashes_verified"]),
        {"manifests": len(readiness["manifests"])},
    )
    center_m = 750.0e-9
    sigma_m = 20.0e-12
    gamma_m = 5.0e-12
    voigt_offsets = np.linspace(-40.0e-9, 40.0e-9, 400001)
    voigt_grid = center_m + voigt_offsets
    repo_voigt = repository_voigt_profile(voigt_grid, center_m, sigma_m, gamma_m)
    scipy_voigt = scipy_voigt_profile(voigt_grid - center_m, sigma_m, gamma_m)
    voigt_max_abs_diff = float(np.max(np.abs(repo_voigt - scipy_voigt)))
    voigt_peak = float(np.max(np.abs(scipy_voigt)))
    voigt_max_rel_diff = voigt_max_abs_diff / voigt_peak
    voigt_integral = float(np.trapezoid(repo_voigt, voigt_grid))
    voigt_details = {
        "center_m": center_m,
        "gaussian_sigma_m": sigma_m,
        "lorentz_hwhm_m": gamma_m,
        "sample_max_abs_difference_per_m": voigt_max_abs_diff,
        "sample_max_relative_difference": voigt_max_rel_diff,
        "numerical_integral_truncated_pm_40nm": voigt_integral,
        "integral_abs_error_vs_unit_area": abs(voigt_integral - 1.0),
    }
    _write_json(output_directory / "voigt-check.json", voigt_details)
    record(
        "line_profile_voigt_integral_independent_comparison",
        voigt_max_rel_diff < 1.0e-12 and abs(voigt_integral - 1.0) < 1.0e-4,
        voigt_details,
    )

    # AR-01: Ar I 200-1100 nm vacuum broad spectrum.
    ar01_dir = cases_root / "AR-01"
    spec01 = build_preset_scientific_spec("ar_i")
    spec01 = spec01.model_copy(
        update={
            "spectral_representation": spec01.spectral_representation.model_copy(
                update={
                    "wavelength_medium": WavelengthMedium.VACUUM,
                    "source_min_nm": 200.0,
                    "source_max_nm": 1100.0,
                    "source_sampling_fwhm_nm": 0.2,
                }
            )
        }
    )
    s01, _, w01, i01, e01 = _export_source_case(
        svc,
        ar01_dir,
        spec01,
        case_id="AR-01",
        title="Ar I 200-1100 nm vacuum broad spectrum",
        label="AR-01",
    )
    snapshot_i = load_nist_line_source(
        ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml", ROOT, "Ar I"
    ).snapshot
    assert snapshot_i is not None
    independent01 = _independent_thin_radiance(
        snapshot_i,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        total_upper_column_density_m2=1.0e15,
        excitation_temperature_eV=1.0,
    )
    integral01 = float(np.trapezoid(e01 / _NM, w01 * _NM))
    independent01["spectrum_integrated_radiance_W_m2_sr"] = integral01
    independent01["relative_difference"] = abs(
        integral01 - independent01["independent_total_radiance_W_m2_sr"]
    ) / max(independent01["independent_total_radiance_W_m2_sr"], 1e-30)
    basics01 = _check_spectrum_basics(w01, i01, e01, min_nm=200.0, max_nm=1100.0)
    peaks01 = _top_peaks(w01, e01, 10)
    nearest = []
    for peak in peaks01:
        distances = [abs(peak["wavelength_nm"] - tr.wavelength_nm) for tr in snapshot_i.transitions]
        nearest.append(min(distances))
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    mask = e01 > 1e-6
    ax.semilogy(w01[mask], e01[mask], color="#275D7F", linewidth=0.65)
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.set_xlim(200.0, 1100.0)
    _write_json(
        ar01_dir / "verified.json",
        {
            "independent_radiance": independent01,
            "spectrum_basics": basics01,
            "top_peak_nearest_nist_wavelength_max_abs_nm": float(max(nearest)),
        },
    )
    _save_plot(ar01_dir, figure)
    record(
        "AR-01_independent_einstein_a_and_population_radiance",
        independent01["relative_difference"] < 1.0e-6,
        independent01,
    )
    record(
        "AR-01_spectrum_basics",
        all(
            [
                s01["wavelength_grid_strictly_increasing_m"],
                basics01["wavelength_non_decreasing_nm"],
                basics01["wavelength_in_bounds"],
                basics01["intrinsic"]["finite"],
                basics01["intrinsic"]["nonnegative"],
                basics01["emergent"]["finite"],
                basics01["emergent"]["nonnegative"],
            ]
        ),
        basics01,
    )
    record(
        "AR-01_peak_wavelength_matches_nist",
        max(nearest) < 0.25,
        {"max_abs_nm": float(max(nearest)), "peaks": len(nearest)},
    )
    case_summaries.append(
        {
            "case_id": "AR-01",
            "run_id": s01["run_id"],
            "status": "executed",
            "files": [
                "config.json",
                "summary.json",
                "spectrum.csv",
                "spectrum.npz",
                "lines.csv",
                "verified.json",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-02: Ar I + Ar II independent population vacuum spectrum.
    ar02_dir = cases_root / "AR-02"
    spec02 = build_preset_scientific_spec("ar_i_ar_ii")
    spec02 = spec02.model_copy(
        update={
            "spectral_representation": spec02.spectral_representation.model_copy(
                update={
                    "wavelength_medium": WavelengthMedium.VACUUM,
                    "source_min_nm": 200.0,
                    "source_max_nm": 1100.0,
                    "source_sampling_fwhm_nm": 0.2,
                }
            )
        }
    )
    s02, _, w02, i02, e02 = _export_source_case(
        svc,
        ar02_dir,
        spec02,
        case_id="AR-02",
        title="Ar I + Ar II independent population spectrum",
        label="AR-02",
    )
    snapshot_ii = load_nist_line_source(
        ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml", ROOT, "Ar II"
    ).snapshot
    assert snapshot_ii is not None
    independent_ar_i = _independent_thin_radiance(
        snapshot_i,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        total_upper_column_density_m2=1.0e15,
        excitation_temperature_eV=1.0,
    )
    independent_ar_ii = _independent_thin_radiance(
        snapshot_ii,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        total_upper_column_density_m2=1.0e15 * 0.05,
        excitation_temperature_eV=1.8,
    )
    independent02 = {
        "ar_i": independent_ar_i,
        "ar_ii": independent_ar_ii,
        "independent_total_radiance_W_m2_sr": (
            independent_ar_i["independent_total_radiance_W_m2_sr"]
            + independent_ar_ii["independent_total_radiance_W_m2_sr"]
        ),
    }
    integral02 = float(np.trapezoid(e02 / _NM, w02 * _NM))
    independent02["spectrum_integrated_radiance_W_m2_sr"] = integral02
    independent02["relative_difference"] = abs(
        integral02 - independent02["independent_total_radiance_W_m2_sr"]
    ) / max(independent02["independent_total_radiance_W_m2_sr"], 1e-30)
    basics02 = _check_spectrum_basics(w02, i02, e02, min_nm=200.0, max_nm=1100.0)
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    mask = e02 > 1e-6
    ax.semilogy(w02[mask], e02[mask], color="#275D7F", linewidth=0.65)
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.set_xlim(200.0, 1100.0)
    _write_json(
        ar02_dir / "verified.json",
        {"independent_radiance": independent02, "spectrum_basics": basics02},
    )
    _save_plot(ar02_dir, figure)
    record(
        "AR-02_mixed_independent_radiance",
        independent02["relative_difference"] < 1.0e-6,
        independent02,
    )
    record(
        "AR-02_spectrum_basics",
        all(
            [
                s02["wavelength_grid_strictly_increasing_m"],
                basics02["wavelength_non_decreasing_nm"],
                basics02["wavelength_in_bounds"],
                basics02["intrinsic"]["finite"],
                basics02["intrinsic"]["nonnegative"],
                basics02["emergent"]["finite"],
                basics02["emergent"]["nonnegative"],
            ]
        ),
        basics02,
    )
    case_summaries.append(
        {
            "case_id": "AR-02",
            "run_id": s02["run_id"],
            "status": "executed",
            "files": [
                "config.json",
                "summary.json",
                "spectrum.csv",
                "spectrum.npz",
                "lines.csv",
                "verified.json",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-03: Ar I 15-state Maxwellian steady CR 650-950 nm.
    ar03_dir = cases_root / "AR-03"
    spec03 = build_preset_scientific_spec("m2_cr")
    spec03 = spec03.model_copy(
        update={
            "spectral_representation": spec03.spectral_representation.model_copy(
                update={
                    "wavelength_medium": WavelengthMedium.VACUUM,
                    "source_min_nm": 650.0,
                    "source_max_nm": 950.0,
                    "source_sampling_fwhm_nm": 0.1,
                }
            )
        }
    )
    s03, _, w03, i03, e03 = _export_source_case(
        svc,
        ar03_dir,
        spec03,
        case_id="AR-03",
        title="Ar I 15-state Maxwellian steady CR 650-950 nm",
        label="AR-03",
    )
    kinetics03 = s03["kinetics_diagnostics"]
    populations03 = np.asarray(
        list(kinetics03["population_by_state_m3"].values()), dtype=np.float64
    )
    basics03 = _check_spectrum_basics(w03, i03, e03, min_nm=650.0, max_nm=950.0)
    population03_check = _ensure_finite_nonnegative(populations03, "CR population_m3")
    residual03 = float(kinetics03["relative_residual"])
    conservation03 = float(kinetics03["column_conservation_error"])
    independent03 = _authoritative_cr_matrix_recheck(spec03)
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    mask = e03 > 1e-6
    ax.semilogy(w03[mask], e03[mask], color="#275D7F", linewidth=0.65)
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.set_xlim(650.0, 950.0)
    _save_plot(ar03_dir, figure)
    _write_json(
        ar03_dir / "verified.json",
        {
            "spectrum_basics": basics03,
            "kinetics_diagnostics": kinetics03,
            "authoritative_matrix_recheck": independent03,
            "population_nonnegative_finite": population03_check,
            "state_count_is_15": kinetics03["state_count"] == 15,
            "relative_residual_below_1e-11": abs(residual03) < 1.0e-11,
            "column_conservation_error_below_1e-6": abs(conservation03) < 1.0e-6,
            "residual_threshold_basis": ("tests/test_v091_scientific_regressions.py uses < 1e-11"),
            "column_conservation_threshold_basis": (
                "tests/test_v091_scientific_regressions.py uses < 1e-6"
            ),
            "wavelength_grid_strictly_increasing_m": s03["wavelength_grid_strictly_increasing_m"],
            "wavelength_nm_duplicate_count": s03["wavelength_nm_duplicate_count"],
            "review_status": s03["review_status"],
            "evidence_level": s03["evidence_level"],
        },
    )
    record(
        "AR-03_cr_steady_residual_and_conservation",
        abs(residual03) < 1.0e-11 and abs(conservation03) < 1.0e-6,
        {
            "relative_residual": residual03,
            "column_conservation_error": conservation03,
            "residual_threshold": 1.0e-11,
            "column_conservation_threshold": 1.0e-6,
            "threshold_basis": "tests/test_v091_scientific_regressions.py",
        },
    )
    record(
        "AR-03_authoritative_cr_matrix_residual_recheck",
        bool(
            independent03["matrix_finite"]
            and independent03["source_finite"]
            and independent03["population_finite_nonnegative"]
            and independent03["state_count"] == 15
            and independent03["rechecked_relative_residual"] < 1.0e-11
            and independent03["rechecked_column_conservation_error"] < 1.0e-6
        ),
        independent03,
    )
    record(
        "AR-03_cr_population_15_states_finite_nonnegative",
        kinetics03["state_count"] == 15
        and population03_check["finite"]
        and population03_check["nonnegative"],
        population03_check,
    )
    record(
        "AR-03_spectrum_basics",
        all(
            [
                s03["wavelength_grid_strictly_increasing_m"],
                basics03["wavelength_non_decreasing_nm"],
                basics03["wavelength_in_bounds"],
                basics03["intrinsic"]["finite"],
                basics03["intrinsic"]["nonnegative"],
                basics03["emergent"]["finite"],
                basics03["emergent"]["nonnegative"],
            ]
        ),
        basics03,
    )
    case_summaries.append(
        {
            "case_id": "AR-03",
            "run_id": s03["run_id"],
            "status": "executed",
            "files": [
                "config.json",
                "summary.json",
                "spectrum.csv",
                "spectrum.npz",
                "lines.csv",
                "verified.json",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-04: excitation temperature sweep.
    ar04_dir = cases_root / "AR-04"
    ar04_dir.mkdir(parents=True)
    spec04 = build_preset_scientific_spec("ar_i")
    values04 = (0.8, 1.0, 1.2, 1.4)
    sweep04 = run_workbench_sweep(
        svc,
        WorkbenchSweepRequest(
            scientific_spec=spec04,
            parameter="excitation_temperature_eV",
            values=values04,
            instruments=(array_instrument,),
            save_artifacts=True,
        ),
    )
    assert sweep04.run_id is not None
    sweep04_npz_path = runs_root / "virtual_sweeps" / sweep04.run_id / "dataset.npz"
    sweep04_npz = np.load(sweep04_npz_path, allow_pickle=False)
    condition_rows04 = []
    spectra04: list[tuple[float, np.ndarray, np.ndarray, np.ndarray]] = []
    source_run_ids04 = []
    for index, temperature in enumerate(values04):
        condition_spec = spec04.model_copy(
            update={
                "population_model": spec04.population_model.model_copy(
                    update={"excitation_temperature_eV": temperature}
                )
            }
        )
        cond_summary, _, wc, ic, ec = _export_source_case(
            svc,
            ar04_dir / f"source-T{temperature:.2f}",
            condition_spec,
            case_id="AR-04",
            title=f"Ar I excitation temperature {temperature:.2f} eV",
            label=f"AR-04-T{temperature:.2f}",
        )
        source_run_ids04.append(cond_summary["run_id"])
        observed_counts = sweep04_npz[f"{index}_expected"]
        observed_wavelength_m = sweep04_npz[f"{index}_wavelength_m"]
        spectra04.append((temperature, wc, ic, ec))
        condition_rows04.append(
            [
                temperature,
                float(np.max(ec)),
                float(np.trapezoid(ec / _NM, wc * _NM)),
                float(np.max(observed_counts)),
                float(observed_counts.sum()),
                float(observed_wavelength_m[0] / _NM),
                float(observed_wavelength_m[-1] / _NM),
            ]
        )
    sweep04_npz.close()
    _write_csv(
        ar04_dir / "conditions.csv",
        [
            "excitation_temperature_eV",
            "source_peak_W_m2_sr_nm",
            "source_integral_W_m2_sr",
            "observed_peak_counts",
            "observed_counts_sum",
            "instrument_min_nm",
            "instrument_max_nm",
        ],
        condition_rows04,
    )
    with (
        np.load(sweep04_npz_path, allow_pickle=False) as z,
        (ar04_dir / "sweep-counts.csv").open("w", encoding="utf-8", newline="") as stream,
    ):
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["condition_index", "excitation_temperature_eV", "wavelength_nm", "expected_counts"]
        )
        for index, temperature in enumerate(values04):
            wavelength_m = z[f"{index}_wavelength_m"]
            counts = z[f"{index}_expected"]
            for wl, val in zip(wavelength_m, counts, strict=True):
                writer.writerow(
                    [index, temperature, f"{float(wl) / _NM:.12g}", f"{float(val):.12g}"]
                )
    np.savez_compressed(
        ar04_dir / "spectra.npz",
        **{f"T{temp:.2f}_wavelength_nm": w for temp, w, _, _ in spectra04},
        **{f"T{temp:.2f}_intrinsic_W_m2_sr_nm": i for temp, _, i, _ in spectra04},
        **{f"T{temp:.2f}_emergent_W_m2_sr_nm": e for temp, _, _, e in spectra04},
    )
    source_peaks04 = [row[1] for row in condition_rows04]
    observed_peaks04 = [row[3] for row in condition_rows04]
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    for index, temperature in enumerate(values04):
        with np.load(sweep04_npz_path, allow_pickle=False) as z:
            wl = z[f"{index}_wavelength_m"] / _NM
            counts = z[f"{index}_expected"]
        ax.plot(
            wl,
            counts,
            linewidth=0.7,
            label=rf"$T_{{\mathrm{{exc}}}}={temperature:.1f}$ eV",
        )
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel("Expected counts")
    ax.legend()
    _save_plot(ar04_dir, figure)
    _write_json(
        ar04_dir / "config.json",
        {
            "case_id": "AR-04",
            "title": "Ar I excitation temperature variation and line response",
            "sweep_request": WorkbenchSweepRequest(
                scientific_spec=spec04,
                parameter="excitation_temperature_eV",
                values=values04,
                instruments=(array_instrument,),
                save_artifacts=True,
            ).model_dump(mode="json"),
            "authoritative_entry": "backend.virtual_sweep.run_workbench_sweep",
            "source_run_ids": source_run_ids04,
        },
    )
    _write_json(
        ar04_dir / "summary.json",
        {
            "case_id": "AR-04",
            "status": "executed",
            "evidence_level": "E2",
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "sweep_run_id": sweep04.run_id,
            "dataset_sha256": sweep04.dataset_sha256,
            "leakage_audit_passed": sweep04.leakage_audit.passed,
            "physical_synthesis_count": sweep04.physical_synthesis_count,
            "total_observations": sweep04.total_observations,
            "source_run_ids": source_run_ids04,
            "values_excitation_temperature_eV": list(values04),
            "source_peak_variation_ratio": max(source_peaks04) / min(source_peaks04),
            "observed_peak_variation_ratio": max(observed_peaks04) / min(observed_peaks04),
            "artifacts": sweep04.artifacts,
        },
    )
    record(
        "AR-04_sweep_leakage_audit",
        bool(sweep04.leakage_audit.passed),
        {
            "dataset_sha256": sweep04.dataset_sha256,
            "total_observations": sweep04.total_observations,
        },
    )
    record(
        "AR-04_parameter_response_nonzero",
        max(observed_peaks04) > min(observed_peaks04) and max(source_peaks04) > min(source_peaks04),
        {
            "source_peak_ratio": max(source_peaks04) / min(source_peaks04),
            "observed_peak_ratio": max(observed_peaks04) / min(observed_peaks04),
        },
    )
    case_summaries.append(
        {
            "case_id": "AR-04",
            "status": "executed",
            "sweep_run_id": sweep04.run_id,
            "files": [
                "config.json",
                "summary.json",
                "conditions.csv",
                "sweep-counts.csv",
                "spectra.npz",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-05: electron temperature and electron density CR sweeps.
    ar05_dir = cases_root / "AR-05"
    ar05_dir.mkdir(parents=True)
    spec05 = build_preset_scientific_spec("m2_cr")
    te_values05 = (1.5, 2.0, 2.5, 3.0)
    ne_values05 = (1.0e15, 3.0e15, 1.0e16, 3.0e16)
    sweep05_te = run_workbench_sweep(
        svc,
        WorkbenchSweepRequest(
            scientific_spec=spec05,
            parameter="electron_temperature_eV",
            values=te_values05,
            instruments=(array_instrument,),
            save_artifacts=True,
        ),
    )
    sweep05_ne = run_workbench_sweep(
        svc,
        WorkbenchSweepRequest(
            scientific_spec=spec05,
            parameter="electron_density_m3",
            values=ne_values05,
            instruments=(array_instrument,),
            save_artifacts=True,
        ),
    )
    assert sweep05_te.run_id is not None and sweep05_ne.run_id is not None
    te_npz_path = runs_root / "virtual_sweeps" / sweep05_te.run_id / "dataset.npz"
    ne_npz_path = runs_root / "virtual_sweeps" / sweep05_ne.run_id / "dataset.npz"
    te_rows05 = []
    ne_rows05 = []
    te_runs05 = []
    ne_runs05 = []
    for temperature in te_values05:
        condition_spec = spec05.model_copy(
            update={
                "population_model": spec05.population_model.model_copy(
                    update={"electron_temperature_eV": temperature}
                )
            }
        )
        cond_summary, _, wc, ic, ec = _export_source_case(
            svc,
            ar05_dir / f"te-{temperature:.2f}",
            condition_spec,
            case_id="AR-05",
            title=f"m2_cr Te {temperature:.2f} eV",
            label=f"AR-05-Te{temperature:.2f}",
        )
        te_runs05.append(cond_summary["run_id"])
        kd = cond_summary["kinetics_diagnostics"]
        te_rows05.append(
            [
                temperature,
                float(np.max(ec)),
                float(np.trapezoid(ec / _NM, wc * _NM)),
                float(kd["relative_residual"]),
                float(kd["column_conservation_error"]),
                int(kd["state_count"]),
            ]
        )
    for density in ne_values05:
        condition_spec = spec05.model_copy(
            update={
                "population_model": spec05.population_model.model_copy(
                    update={"electron_density_m3": density}
                )
            }
        )
        cond_summary, _, wc, ic, ec = _export_source_case(
            svc,
            ar05_dir / f"ne-{density:.2e}",
            condition_spec,
            case_id="AR-05",
            title=f"m2_cr ne {density:.2e} m^-3",
            label=f"AR-05-Ne{density:.2e}",
        )
        ne_runs05.append(cond_summary["run_id"])
        kd = cond_summary["kinetics_diagnostics"]
        ne_rows05.append(
            [
                density,
                float(np.max(ec)),
                float(np.trapezoid(ec / _NM, wc * _NM)),
                float(kd["relative_residual"]),
                float(kd["column_conservation_error"]),
                int(kd["state_count"]),
            ]
        )
    _write_csv(
        ar05_dir / "te-conditions.csv",
        [
            "electron_temperature_eV",
            "source_peak_W_m2_sr_nm",
            "source_integral_W_m2_sr",
            "relative_residual",
            "column_conservation_error",
            "state_count",
        ],
        te_rows05,
    )
    _write_csv(
        ar05_dir / "ne-conditions.csv",
        [
            "electron_density_m3",
            "source_peak_W_m2_sr_nm",
            "source_integral_W_m2_sr",
            "relative_residual",
            "column_conservation_error",
            "state_count",
        ],
        ne_rows05,
    )
    for axis_name, npz_path, values in (
        ("te", te_npz_path, te_values05),
        ("ne", ne_npz_path, ne_values05),
    ):
        with (
            np.load(npz_path, allow_pickle=False) as z,
            (ar05_dir / f"{axis_name}-sweep-counts.csv").open(
                "w", encoding="utf-8", newline=""
            ) as stream,
        ):
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(
                ["condition_index", "parameter_value", "wavelength_nm", "expected_counts"]
            )
            for index, value in enumerate(values):
                wl = z[f"{index}_wavelength_m"]
                counts = z[f"{index}_expected"]
                for x, y in zip(wl, counts, strict=True):
                    writer.writerow([index, value, f"{float(x) / _NM:.12g}", f"{float(y):.12g}"])
    figure = plt.figure(figsize=(5.9, 4.2))
    ax1 = figure.add_subplot(2, 1, 1)
    with np.load(te_npz_path, allow_pickle=False) as z:
        for index, temperature in enumerate(te_values05):
            ax1.plot(
                z[f"{index}_wavelength_m"] / _NM,
                z[f"{index}_expected"],
                linewidth=0.7,
                label=rf"$T_{{\mathrm{{e}}}}={temperature:.1f}$ eV",
            )
    ax1.set_ylabel("Expected counts")
    ax1.set_xlabel("Wavelength (nm)")
    ax1.legend(ncol=2)
    ax2 = figure.add_subplot(2, 1, 2)
    with np.load(ne_npz_path, allow_pickle=False) as z:
        for index, density in enumerate(ne_values05):
            ax2.plot(
                z[f"{index}_wavelength_m"] / _NM,
                z[f"{index}_expected"],
                linewidth=0.7,
                label=rf"$n_{{\mathrm{{e}}}}={_sci_math(density)}\ \mathrm{{m^{{-3}}}}$",
            )
    ax2.set_ylabel("Expected counts")
    ax2.set_xlabel("Wavelength (nm)")
    ax2.legend(ncol=2)
    _save_plot(ar05_dir, figure)
    _write_json(
        ar05_dir / "config.json",
        {
            "case_id": "AR-05",
            "title": "Ar I 15-state CR electron temperature and electron density response",
            "te_sweep_request": WorkbenchSweepRequest(
                scientific_spec=spec05,
                parameter="electron_temperature_eV",
                values=te_values05,
                instruments=(array_instrument,),
                save_artifacts=True,
            ).model_dump(mode="json"),
            "ne_sweep_request": WorkbenchSweepRequest(
                scientific_spec=spec05,
                parameter="electron_density_m3",
                values=ne_values05,
                instruments=(array_instrument,),
                save_artifacts=True,
            ).model_dump(mode="json"),
            "authoritative_entry": "backend.virtual_sweep.run_workbench_sweep",
            "te_source_run_ids": te_runs05,
            "ne_source_run_ids": ne_runs05,
        },
    )
    te_peaks = [row[1] for row in te_rows05]
    ne_peaks = [row[1] for row in ne_rows05]
    _write_json(
        ar05_dir / "summary.json",
        {
            "case_id": "AR-05",
            "status": "executed",
            "evidence_level": "E2",
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "te_sweep_run_id": sweep05_te.run_id,
            "ne_sweep_run_id": sweep05_ne.run_id,
            "te_dataset_sha256": sweep05_te.dataset_sha256,
            "ne_dataset_sha256": sweep05_ne.dataset_sha256,
            "te_leakage_audit_passed": sweep05_te.leakage_audit.passed,
            "ne_leakage_audit_passed": sweep05_ne.leakage_audit.passed,
            "te_values_eV": list(te_values05),
            "ne_values_m3": list(ne_values05),
            "te_source_peak_ratio": max(te_peaks) / min(te_peaks),
            "ne_source_peak_ratio": max(ne_peaks) / min(ne_peaks),
            "te_source_run_ids": te_runs05,
            "ne_source_run_ids": ne_runs05,
        },
    )
    record(
        "AR-05_te_and_ne_sweeps_leakage",
        bool(sweep05_te.leakage_audit.passed and sweep05_ne.leakage_audit.passed),
        {
            "te_observations": sweep05_te.total_observations,
            "ne_observations": sweep05_ne.total_observations,
        },
    )
    record(
        "AR-05_cr_residuals_within_threshold",
        all(
            abs(float(row[3])) < 1e-11 and abs(float(row[4])) < 1e-6
            for row in te_rows05 + ne_rows05
        ),
        {
            "max_abs_residual": max(abs(float(r[3])) for r in te_rows05 + ne_rows05),
            "max_abs_column_conservation": max(abs(float(r[4])) for r in te_rows05 + ne_rows05),
            "residual_threshold": 1.0e-11,
            "column_conservation_threshold": 1.0e-6,
            "threshold_basis": "tests/test_v091_scientific_regressions.py",
        },
    )
    record(
        "AR-05_parameter_response_nonzero",
        max(te_peaks) > min(te_peaks) and max(ne_peaks) > min(ne_peaks),
        {
            "te_peak_ratio": max(te_peaks) / min(te_peaks),
            "ne_peak_ratio": max(ne_peaks) / min(ne_peaks),
        },
    )
    case_summaries.append(
        {
            "case_id": "AR-05",
            "status": "executed",
            "te_sweep_run_id": sweep05_te.run_id,
            "ne_sweep_run_id": sweep05_ne.run_id,
            "files": [
                "config.json",
                "summary.json",
                "te-conditions.csv",
                "ne-conditions.csv",
                "te-sweep-counts.csv",
                "ne-sweep-counts.csv",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-06: optically thin vs uniform-slab self-absorption.
    ar06_dir = cases_root / "AR-06"
    spec06_slab = build_preset_scientific_spec("ar_discharge_dcms")
    spec06_thin = spec06_slab.model_copy(
        update={"transfer_model": TransferModelSpec(mode="optically_thin")}
    )
    s06_slab, _, w06, i06_slab, e06_slab = _export_source_case(
        svc,
        ar06_dir / "slab",
        spec06_slab,
        case_id="AR-06",
        title="Ar DCMS with explicit 4s metastable uniform-slab self-absorption",
        label="AR-06-slab",
    )
    s06_thin, _, w06_thin, i06_thin, e06_thin = _export_source_case(
        svc,
        ar06_dir / "thin",
        spec06_thin,
        case_id="AR-06",
        title="Ar DCMS optically thin comparison",
        label="AR-06-thin",
    )
    if not np.array_equal(w06, w06_thin):
        raise ValueError("AR-06 thin/slab grids differ")
    attenuation = (i06_slab - e06_slab) / np.maximum(i06_slab, 1e-30)
    significant = i06_slab > max(float(np.max(i06_slab)) * 1e-6, 1e-30)
    max_attenuation = float(np.max(attenuation[significant])) if np.any(significant) else 0.0
    thin_emergent_vs_intrinsic = float(np.max(np.abs(e06_thin - i06_thin)))
    slab_le_intrinsic = bool(np.all(e06_slab <= i06_slab * (1.0 + 1e-12)))
    np.savez_compressed(
        ar06_dir / "spectrum.npz",
        wavelength_nm=w06,
        slab_intrinsic_W_m2_sr_nm=i06_slab,
        slab_emergent_W_m2_sr_nm=e06_slab,
        thin_intrinsic_W_m2_sr_nm=i06_thin,
        thin_emergent_W_m2_sr_nm=e06_thin,
    )
    _write_csv(
        ar06_dir / "spectrum.csv",
        ["wavelength_nm", "slab_intrinsic", "slab_emergent", "thin_intrinsic", "thin_emergent"],
        [
            [float(w), float(a), float(b), float(c), float(d)]
            for w, a, b, c, d in zip(w06, i06_slab, e06_slab, i06_thin, e06_thin, strict=True)
        ],
    )
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    mask = i06_slab > max(float(np.max(i06_slab)) * 1e-5, 1e-30)
    ax.semilogy(w06[mask], i06_slab[mask], color="#686868", linewidth=0.65, label="thin intrinsic")
    ax.semilogy(w06[mask], e06_slab[mask], color="#275D7F", linewidth=0.65, label="slab emergent")
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.legend()
    _save_plot(ar06_dir, figure)
    _write_json(
        ar06_dir / "config.json",
        {
            "case_id": "AR-06",
            "title": "Optically thin vs self-absorption comparison (Ar DCMS assumption)",
            "slab_request": ScientificSynthesisRequest(
                scientific_spec=spec06_slab,
                persistence_options=PersistenceOptions(save_artifacts=True, label="AR-06-slab"),
            ).model_dump(mode="json"),
            "thin_request": ScientificSynthesisRequest(
                scientific_spec=spec06_thin,
                persistence_options=PersistenceOptions(save_artifacts=True, label="AR-06-thin"),
            ).model_dump(mode="json"),
            "authoritative_entry": "backend.virtual_lab.VirtualLabService.synthesize_spec",
        },
    )
    _write_json(
        ar06_dir / "summary.json",
        {
            "case_id": "AR-06",
            "status": "executed",
            "slab_run_id": s06_slab["run_id"],
            "thin_run_id": s06_thin["run_id"],
            "max_line_attenuation_fraction": max_attenuation,
            "slab_emergent_leq_intrinsic": slab_le_intrinsic,
            "thin_emergent_vs_intrinsic_max_abs": thin_emergent_vs_intrinsic,
            "slab_peak_intrinsic": float(np.max(i06_slab)),
            "slab_peak_emergent": float(np.max(e06_slab)),
            "grid_points": int(w06.size),
            "slab_review_status": s06_slab["review_status"],
            "evidence_level": s06_slab["evidence_level"],
        },
    )
    record(
        "AR-06_self_absorption_attenuates_and_preserves_bounds",
        bool(slab_le_intrinsic and max_attenuation > 0.0),
        {
            "max_attenuation_fraction": max_attenuation,
            "peak_intrinsic": float(np.max(i06_slab)),
            "peak_emergent": float(np.max(e06_slab)),
        },
    )
    record(
        "AR-06_thin_limit_equals_intrinsic",
        thin_emergent_vs_intrinsic < 1e-12,
        {"max_abs_difference": thin_emergent_vs_intrinsic},
    )
    case_summaries.append(
        {
            "case_id": "AR-06",
            "status": "executed",
            "run_ids": [s06_slab["run_id"], s06_thin["run_id"]],
            "files": [
                "config.json",
                "summary.json",
                "spectrum.csv",
                "spectrum.npz",
                "spectrum.png",
                "spectrum.svg",
                "slab/summary.json",
                "thin/summary.json",
            ],
        }
    )

    # AR-07: ideal source spectrum vs virtual instrument observation.
    ar07_dir = cases_root / "AR-07"
    spec07 = build_preset_scientific_spec("ar_i")
    s07_source, _, w07, i07, e07 = _export_source_case(
        svc,
        ar07_dir / "source",
        spec07,
        case_id="AR-07",
        title="Ar I source spectrum for virtual instrument comparison",
        label="AR-07-source",
    )
    observe_request = ScientificObservationRequest(
        physics_cache_id=s07_source["physics_cache_id"],
        instrument=array_instrument,
        random_seed=20261221,
        persistence_options=PersistenceOptions(save_artifacts=True, label="AR-07-observe"),
    )
    observed = svc.observe_spec(observe_request)
    assert observed.run_id is not None
    _result_document(svc, observed.run_id)
    scan_request = ScientificObservationRequest(
        physics_cache_id=s07_source["physics_cache_id"],
        instrument=scanning_instrument,
        random_seed=20261221,
        persistence_options=PersistenceOptions(save_artifacts=True, label="AR-07-scan"),
    )
    scan_observed = svc.observe_spec(scan_request)
    assert scan_observed.run_id is not None
    _result_document(svc, scan_observed.run_id)
    obs_axis_nm = np.asarray(observed.observation_axis_nm, dtype=np.float64)
    obs_counts = np.asarray(observed.expected_observation, dtype=np.float64)
    convolved = observed.spectrum.convolved_W_m2_sr_nm
    _write_csv(
        ar07_dir / "observation.csv",
        ["channel", "wavelength_nm", "expected_counts"],
        [
            [index + 1, float(w), float(c)]
            for index, (w, c) in enumerate(zip(obs_axis_nm, obs_counts, strict=True))
        ],
    )
    observation_arrays = {
        "observation_axis_nm": obs_axis_nm,
        "expected_observation": obs_counts,
        "source_wavelength_nm": np.asarray(observed.spectrum.wavelength_nm, dtype=np.float64),
        "source_intrinsic_W_m2_sr_nm": np.asarray(
            observed.spectrum.intrinsic_W_m2_sr_nm, dtype=np.float64
        ),
        "source_emergent_W_m2_sr_nm": np.asarray(
            observed.spectrum.emergent_W_m2_sr_nm, dtype=np.float64
        ),
    }
    if convolved is not None:
        observation_arrays["source_convolved_W_m2_sr_nm"] = np.asarray(convolved, dtype=np.float64)
    np.savez_compressed(ar07_dir / "observation.npz", **observation_arrays)
    scan_axis_nm = np.asarray(scan_observed.observation_axis_nm, dtype=np.float64)
    scan_counts = np.asarray(scan_observed.expected_observation, dtype=np.float64)
    scan_convolved = scan_observed.spectrum.convolved_W_m2_sr_nm
    _write_csv(
        ar07_dir / "scanning-observation.csv",
        ["channel", "wavelength_nm", "expected_counts"],
        [
            [index + 1, float(w), float(c)]
            for index, (w, c) in enumerate(zip(scan_axis_nm, scan_counts, strict=True))
        ],
    )
    scan_arrays = {
        "observation_axis_nm": scan_axis_nm,
        "expected_observation": scan_counts,
        "source_wavelength_nm": np.asarray(scan_observed.spectrum.wavelength_nm, dtype=np.float64),
        "source_intrinsic_W_m2_sr_nm": np.asarray(
            scan_observed.spectrum.intrinsic_W_m2_sr_nm, dtype=np.float64
        ),
        "source_emergent_W_m2_sr_nm": np.asarray(
            scan_observed.spectrum.emergent_W_m2_sr_nm, dtype=np.float64
        ),
    }
    if scan_convolved is not None:
        scan_arrays["source_convolved_W_m2_sr_nm"] = np.asarray(scan_convolved, dtype=np.float64)
    np.savez_compressed(ar07_dir / "scanning-observation.npz", **scan_arrays)
    figure = plt.figure(figsize=(5.9, 5.6))
    ax1 = figure.add_subplot(3, 1, 1)
    ax1.plot(w07, e07, linewidth=0.7, color="#275D7F")
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"Source radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax2 = figure.add_subplot(3, 1, 2)
    ax2.plot(obs_axis_nm, obs_counts, linewidth=0.7, color="#A75425")
    ax2.set_xlabel("Array detector wavelength (nm)")
    ax2.set_ylabel("Expected counts")
    ax3 = figure.add_subplot(3, 1, 3)
    ax3.plot(scan_axis_nm, scan_counts, linewidth=0.7, color="#686868")
    ax3.set_xlabel("Scanning monochromator wavelength (nm)")
    ax3.set_ylabel("Expected counts")
    _save_plot(ar07_dir, figure)
    _write_json(
        ar07_dir / "config.json",
        {
            "case_id": "AR-07",
            "title": "Ideal source spectrum vs virtual array and scanning spectrometers",
            "source_request": ScientificSynthesisRequest(
                scientific_spec=spec07,
                persistence_options=PersistenceOptions(save_artifacts=True, label="AR-07-source"),
            ).model_dump(mode="json"),
            "observation_request": observe_request.model_dump(mode="json"),
            "scanning_observation_request": scan_request.model_dump(mode="json"),
            "authoritative_entry": (
                "backend.virtual_lab.VirtualLabService.synthesize_spec + observe_spec"
            ),
        },
    )
    obs_basics = _ensure_finite_nonnegative(obs_counts, "expected_observation")
    scan_basics = _ensure_finite_nonnegative(scan_counts, "scanning_expected_observation")
    obs_same_source = observed.spectrum_sha256 == s07_source["spectrum_sha256"]
    scan_same_source = scan_observed.spectrum_sha256 == s07_source["spectrum_sha256"]
    _write_json(
        ar07_dir / "summary.json",
        {
            "case_id": "AR-07",
            "status": "executed",
            "evidence_level": s07_source["evidence_level"],
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "source_run_id": s07_source["run_id"],
            "source_spectrum_sha256": s07_source["spectrum_sha256"],
            "observation_run_id": observed.run_id,
            "observation_source_spectrum_sha256": observed.spectrum_sha256,
            "observation_sha256": observed.observation_sha256,
            "config_id": observed.config_id,
            "kind": observed.kind,
            "mode": observed.mode,
            "capability_level": observed.capability_level,
            "observation_axis_nm_range": [float(obs_axis_nm[0]), float(obs_axis_nm[-1])],
            "channel_count": int(obs_axis_nm.size),
            "observation_finite_nonnegative": obs_basics,
            "scanning_observation_run_id": scan_observed.run_id,
            "scanning_observation_source_spectrum_sha256": scan_observed.spectrum_sha256,
            "scanning_observation_sha256": scan_observed.observation_sha256,
            "scanning_config_id": scan_observed.config_id,
            "scanning_kind": scan_observed.kind,
            "scanning_mode": scan_observed.mode,
            "scanning_capability_level": scan_observed.capability_level,
            "scanning_axis_nm_range": [float(scan_axis_nm[0]), float(scan_axis_nm[-1])],
            "scanning_channel_count": int(scan_axis_nm.size),
            "scanning_observation_finite_nonnegative": scan_basics,
            "calibrated_absolute_counts": observed.calibrated_absolute_counts,
        },
    )
    axis_min = float(obs_axis_nm[0])
    axis_max = float(obs_axis_nm[-1])
    scan_axis_min = float(scan_axis_nm[0])
    scan_axis_max = float(scan_axis_nm[-1])
    record(
        "AR-07_same_source_and_valid_detector_axis",
        bool(
            obs_same_source
            and scan_same_source
            and obs_basics["finite"]
            and obs_basics["nonnegative"]
            and scan_basics["finite"]
            and scan_basics["nonnegative"]
            and 745.0 <= axis_min < axis_max <= 815.0
            and np.all(np.diff(obs_axis_nm) > 0.0)
            and obs_axis_nm.size == 256
            and 748.0 <= scan_axis_min < scan_axis_max <= 815.0
            and np.all(np.diff(scan_axis_nm) > 0.0)
            and scan_axis_nm.size == 81
        ),
        {
            "same_source_array": obs_same_source,
            "axis": [axis_min, axis_max],
            "channels": int(obs_axis_nm.size),
            "same_source_scanning": scan_same_source,
            "scanning_axis": [scan_axis_min, scan_axis_max],
            "scanning_channels": int(scan_axis_nm.size),
        },
    )
    case_summaries.append(
        {
            "case_id": "AR-07",
            "status": "executed",
            "run_ids": [s07_source["run_id"], observed.run_id, scan_observed.run_id],
            "files": [
                "config.json",
                "summary.json",
                "observation.csv",
                "observation.npz",
                "scanning-observation.csv",
                "scanning-observation.npz",
                "spectrum.png",
                "spectrum.svg",
                "spectrum.pdf",
                "source/summary.json",
            ],
        }
    )

    # AR-08: Ar I pulse excitation and afterglow transient evolution.
    ar08_dir = cases_root / "AR-08"
    spec08 = build_preset_scientific_spec("transient_ar_i")
    s08, document08, w08, i08, e08 = _export_source_case(
        svc,
        ar08_dir,
        spec08,
        case_id="AR-08",
        title="Ar I pulse excitation and afterglow transient spectrum",
        label="AR-08",
    )
    assert s08["run_id"] is not None
    transient_npz = _archive_artifact(svc, s08["run_id"], "transient-spectra.npz")
    with np.load(transient_npz, allow_pickle=False) as z:
        times = np.asarray(z["time_s"], dtype=np.float64)
        wavelengths = np.asarray(z["wavelength_m"], dtype=np.float64)
        cube = np.asarray(z["intrinsic_and_emergent_density_W_m2_sr_m"], dtype=np.float64)
    integrated = np.trapezoid(cube, wavelengths, axis=1)
    peak_by_time = np.max(cube, axis=1)
    time_rows = [
        [float(time), float(integ), float(peak)]
        for time, integ, peak in zip(times, integrated, peak_by_time, strict=True)
    ]
    _write_csv(
        ar08_dir / "time-evolution.csv",
        ["time_s", "integrated_radiance_W_m2_sr", "peak_spectral_density_W_m2_sr_m"],
        time_rows,
    )
    np.savez_compressed(
        ar08_dir / "transient-evolution.npz",
        time_s=times,
        wavelength_nm=wavelengths / _NM,
        spectral_density_W_m2_sr_m=cube,
        integrated_radiance_W_m2_sr=integrated,
        peak_spectral_density_W_m2_sr_m=peak_by_time,
    )
    snapshot_time = float(s08["transient_source"]["spectrum_time_s"])
    snapshot_index = int(np.argmin(np.abs(times - snapshot_time)))
    pulse_index = int(np.argmax(integrated))
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    ax.plot(times * 1e6, integrated, color="#275D7F", linewidth=0.8, label="Integrated radiance")
    ax.axvline(
        snapshot_time * 1e6, color="#A75425", linestyle="--", linewidth=0.7, label="Snapshot time"
    )
    ax.set_xlabel(r"Time ($\mu$s)")
    ax.set_ylabel(r"Integrated radiance ($\mathrm{W\,m^{-2}\,sr^{-1}}$)")
    ax.legend()
    _save_plot(ar08_dir, figure)
    _write_json(
        ar08_dir / "verified.json",
        {
            "time_count": int(times.size),
            "time_monotonic": bool(np.all(np.diff(times) > 0.0)),
            "wavelength_monotonic": bool(np.all(np.diff(wavelengths) > 0.0)),
            "spectral_cube_finite": bool(np.all(np.isfinite(cube))),
            "spectral_cube_nonnegative": bool(np.all(cube >= 0.0)),
            "snapshot_time_s": snapshot_time,
            "snapshot_time_index": snapshot_index,
            "peak_integrated_time_s": float(times[pulse_index]),
            "peak_integrated_radiance_W_m2_sr": float(integrated[pulse_index]),
            "initial_integrated_radiance_W_m2_sr": float(integrated[0]),
            "final_integrated_radiance_W_m2_sr": float(integrated[-1]),
            "post_pulse_decay_fraction": float(integrated[-1] / integrated[pulse_index])
            if integrated[pulse_index] > 0
            else None,
            "drive_time_s": s08["transient_source"]["time_s"],
            "drive_max_electron_temperature_eV": max(
                s08["transient_source"]["electron_temperature_eV"]
            ),
            "drive_max_electron_density_m3": max(s08["transient_source"]["electron_density_m3"]),
        },
    )
    record(
        "AR-08_transient_time_grid_and_cube",
        bool(
            times.size >= 2
            and np.all(np.diff(times) > 0.0)
            and np.all(np.diff(wavelengths) > 0.0)
            and np.all(np.isfinite(cube))
            and np.all(cube >= 0.0)
        ),
        {
            "time_points": int(times.size),
            "wavelength_points": int(wavelengths.size),
            "peak_integrated_time_s": float(times[pulse_index]),
        },
    )
    record(
        "AR-08_pulse_excitation_and_afterglow_response",
        integrated[pulse_index] > max(integrated[0], integrated[-1]),
        {
            "peak_time_s": float(times[pulse_index]),
            "peak_value": float(integrated[pulse_index]),
            "initial_value": float(integrated[0]),
            "final_value": float(integrated[-1]),
        },
    )
    case_summaries.append(
        {
            "case_id": "AR-08",
            "run_id": s08["run_id"],
            "status": "executed",
            "files": [
                "config.json",
                "summary.json",
                "verified.json",
                "time-evolution.csv",
                "transient-evolution.npz",
                "spectrum.png",
                "spectrum.svg",
            ],
        }
    )

    # AR-09: HiPIMS high-density magnetron simulated condition (simulation assumption only).
    ar09_dir = cases_root / "AR-09"
    spec09 = build_preset_scientific_spec("ar_discharge_hipims")
    s09, _, w09, i09, e09 = _export_source_case(
        svc,
        ar09_dir,
        spec09,
        case_id="AR-09",
        title="Ar HiPIMS high-density simulated condition (simulation assumption)",
        label="AR-09",
    )
    basics09 = _check_spectrum_basics(w09, i09, e09, min_nm=200.0, max_nm=1100.0)
    attenuation09 = (i09 - e09) / np.maximum(i09, 1e-30)
    significant09 = i09 > max(float(np.max(i09)) * 1e-6, 1e-30)
    max_attenuation09 = (
        float(np.max(attenuation09[significant09])) if np.any(significant09) else 0.0
    )
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    mask09 = i09 > max(float(np.max(i09)) * 1e-5, 1e-30)
    ax.semilogy(w09[mask09], i09[mask09], color="#686868", linewidth=0.65, label="thin intrinsic")
    ax.semilogy(w09[mask09], e09[mask09], color="#275D7F", linewidth=0.65, label="slab emergent")
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.legend()
    _save_plot(ar09_dir, figure)
    _write_json(
        ar09_dir / "verified.json",
        {
            "spectrum_basics": basics09,
            "max_line_attenuation_fraction": max_attenuation09,
            "slab_emergent_leq_intrinsic": bool(np.all(e09 <= i09 * (1.0 + 1e-12))),
            "peak_intrinsic": float(np.max(i09)),
            "peak_emergent": float(np.max(e09)),
            "review_status": s09["review_status"],
            "evidence_level": s09["evidence_level"],
            "missing_physics": s09["missing_physics"],
            "simulation_assumption_only": s09["simulation_assumption_only"],
            "experimental_validation": s09["experimental_validation"],
        },
    )
    record(
        "AR-09_high_density_simulation_basics",
        bool(
            s09["wavelength_grid_strictly_increasing_m"]
            and basics09["wavelength_non_decreasing_nm"]
            and basics09["wavelength_in_bounds"]
            and basics09["intrinsic"]["finite"]
            and basics09["intrinsic"]["nonnegative"]
            and basics09["emergent"]["finite"]
            and basics09["emergent"]["nonnegative"]
            and s09["line_counts"] == {"Ar I": 332, "Ar II": 296}
        ),
        {
            "line_counts": s09["line_counts"],
            "grid_points": int(w09.size),
            "peak_emergent": float(np.max(e09)),
        },
    )
    record(
        "AR-09_high_density_self_absorption_bounds",
        bool(np.all(e09 <= i09 * (1.0 + 1e-12)) and max_attenuation09 > 0.0),
        {
            "max_line_attenuation_fraction": max_attenuation09,
            "peak_intrinsic": float(np.max(i09)),
            "peak_emergent": float(np.max(e09)),
        },
    )
    case_summaries.append(
        {
            "case_id": "AR-09",
            "run_id": s09["run_id"],
            "status": "executed",
            "files": [
                "config.json",
                "summary.json",
                "spectrum.csv",
                "spectrum.npz",
                "lines.csv",
                "verified.json",
                "spectrum.png",
                "spectrum.svg",
                "spectrum.pdf",
            ],
        }
    )

    for entry in case_summaries:
        case_dir = cases_root / entry["case_id"]
        entry["files"] = sorted(
            path.relative_to(case_dir).as_posix() for path in case_dir.rglob("*") if path.is_file()
        )

    manifest = {
        "schema_version": "ar-scientific-closure/1.0.0",
        "scientific_closure": "Ar Scientific Closure",
        "generated_at": "2026-12-21",
        "base_commit": _git_head(),
        "authoritative_entry_points": [
            "backend.virtual_lab.VirtualLabService.synthesize_spec",
            "backend.virtual_lab.VirtualLabService.observe_spec",
            "backend.virtual_sweep.run_workbench_sweep",
        ],
        "cases": case_summaries,
        "reproduce_command": ".venv/Scripts/python.exe -m scripts.run_ar_scientific_closure",
        "data_readiness_file": "data-readiness.json",
        "verification_file": "verification.json",
        "boundaries": {
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "reported_evidence_levels": ["E2"],
            "not_claimed": ["E4", "E5", "E6"],
            "EXP-AR-v1.0.0": "PAUSED / BLOCKED",
            "layer_D": "BLOCKED",
            "m2_eedf": "unreviewed",
            "AR_COUPLED_CR_READINESS": "blocked",
        },
    }
    verification = {
        "schema_version": "ar-scientific-closure-verification/1",
        "checks": checks,
        "passed_count": sum(1 for item in checks if item["passed"]),
        "failed_count": sum(1 for item in checks if not item["passed"]),
        "all_passed": all(item["passed"] for item in checks),
    }
    _write_json(output_directory / "verification.json", verification)
    _write_json(output_directory / "manifest.json", manifest)
    return {"manifest": manifest, "verification": verification, "output": str(output_directory)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path, nargs="?", default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    result = run_all(arguments.output_directory.resolve())
    print(
        json.dumps(
            {
                "output": result["output"],
                "cases": len(result["manifest"]["cases"]),
                "checks_passed": result["verification"]["passed_count"],
                "checks_failed": result["verification"]["failed_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
