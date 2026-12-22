"""Run AR-01..AR-09 Ar scientific closure cases through authoritative services.

This script performs orchestration, CSV/NPZ export, plotting, and independent
validation bookkeeping only. All physics comes from VirtualLabService and the
existing sweep/dataset services; no parallel physics implementation is added.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import subprocess
import time
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from scipy.constants import c as speed_of_light
from scipy.constants import elementary_charge
from scipy.constants import h as planck_constant
from scipy.signal import fftconvolve
from scipy.special import voigt_profile as scipy_voigt_profile

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.scientific_spec import (
    BoltzmannUpperColumnPopulationSpec,
    PersistenceOptions,
    RadiationStructureSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
    build_preset_scientific_spec,
)
from arspectwin.simulate.transient_source import TransientArSourceEngine
from arspectwin.spectra.atomic import atomic_m1_line_radiance
from arspectwin.spectra.coordinates import convert_wavelength_medium
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.lines import voigt_profile as repository_voigt_profile
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.transfer import propagate_uniform_slab
from backend.virtual_lab import ScientificObservationRequest, VirtualLabService
from backend.virtual_sweep import WorkbenchSweepRequest, run_workbench_sweep

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "reports" / "ar-application-readiness-20261222"
_NM = 1.0e-9
_INSTRUMENT_ID = "array-standard-v08"
_SCANNING_INSTRUMENT_ID = "scanning-sr430-parametric-v08"
_DIGEST_RE = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")
_STANDARD_REQUIRED_MANIFESTS: tuple[tuple[str, str], ...] = (
    ("ar_i_full_vacuum", "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"),
    ("ar_ii_full_vacuum", "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"),
    ("ar_i_4p4s_650_950", "data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml"),
    ("ar_ii_broadband", "data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml"),
    ("lxcat_puech_ar", "data/manifests/lxcat_puech_ar_complete_20260911.yaml"),
)
_MULTIFILE_REQUIRED_MANIFESTS: tuple[tuple[str, str], ...] = (
    (
        "ngfsrdw_stepwise_stage157",
        "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml",
    ),
    (
        "ngfsrdw_4s_mixing_stage158",
        "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml",
    ),
)
_M2_ATOMIC_SNAPSHOT_REL = "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
_M2_ATOMIC_MANIFEST_REL = (
    "reports/m2_radiative_coverage_20261021_v0.1.0/radiative-coverage.manifest.json"
)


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
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        values = []
        for cell in row:
            if isinstance(cell, (float, np.floating)):
                values.append(f"{float(cell):.17g}")
            else:
                values.append(cell)
        writer.writerow(values)
    _write_text(path, buffer.getvalue())


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _nm_coordinate_text(wavelength_m: float) -> str:
    """Convert metres to nanometres without collapsing sub-ULP grid intervals."""
    with localcontext() as context:
        context.prec = 50
        value = Decimal(str(float(wavelength_m))) / Decimal("1e-9")
        text = format(value, ".15f").rstrip("0").rstrip(".")
    return text or "0"


def _git_head() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _git_dirty() -> bool | None:
    try:
        output = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return bool(output.strip())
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


def _transition_rows_for_spec(svc: VirtualLabService, spec: Any) -> list[dict[str, Any]]:
    """Return the real atomic/CR transition metadata actually used by the source model."""
    species_names = tuple(spec.species_composition.species)
    preset = spec.preset_id
    snapshots: list[tuple[str, Any, str]] = []
    if preset in ("m2_cr", "m2_eedf", "transient_ar_i"):
        repository = M2PublicSourceRepository.for_project_root(ROOT)
        atomic = repository.load_public_inputs().atomic_loaded.snapshot
        provider_states = set(TransientArSourceEngine(repository).get_provider()[1].state_ids)
        transitions = [
            item for item in atomic.transitions if item.upper_level_id in provider_states
        ]
        return [
            {
                "transition_id": item.transition_id,
                "species": "Ar I",
                "upper_level_id": item.upper_level_id,
                "lower_level_id": item.lower_level_id,
                "wavelength_nm": item.wavelength_nm,
                "wavelength_medium": item.wavelength_medium.value,
                "wavelength_kind": item.wavelength_kind.value,
                "observed_wavelength_nm": item.observed_wavelength_nm,
                "ritz_wavelength_nm": item.ritz_wavelength_nm,
                "einstein_a_s": item.einstein_a_s,
                "relative_intensity": item.relative_intensity,
                "accuracy_code": item.einstein_a_accuracy_code,
                "probability_reference": item.transition_probability_reference,
                "line_reference": item.line_reference,
                "source_id": item.source_id,
                "source_snapshot_id": atomic.snapshot_id,
            }
            for item in sorted(transitions, key=lambda entry: entry.wavelength_nm)
        ]
    for species in species_names:
        if spec.spectral_representation.wavelength_medium == WavelengthMedium.AIR:
            snapshot, manifest_sha, raw_sha = svc._load_air_nist_snapshot(species)
            source_label = f"air_nist:{species}:manifest={manifest_sha}:raw={raw_sha}"
        elif species == "Ar I":
            source = load_nist_line_source(
                ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
                ROOT,
                "Ar I",
            )
            snapshot = source.snapshot
            source_label = "vacuum_nist:Ar I"
        elif species == "Ar II":
            source = load_nist_line_source(
                ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
                ROOT,
                "Ar II",
            )
            snapshot = source.snapshot
            source_label = "vacuum_nist:Ar II"
        else:
            continue
        if snapshot is None:
            continue
        snapshots.append((species, snapshot, source_label))
    rows: list[dict[str, Any]] = []
    min_nm = float(spec.spectral_representation.source_min_nm)
    max_nm = float(spec.spectral_representation.source_max_nm)
    for species, snapshot, source_label in snapshots:
        for item in snapshot.transitions:
            if item.einstein_a_s <= 0.0:
                continue
            if not (min_nm <= item.wavelength_nm <= max_nm):
                continue
            rows.append(
                {
                    "transition_id": item.transition_id,
                    "species": species,
                    "upper_level_id": item.upper_level_id,
                    "lower_level_id": item.lower_level_id,
                    "wavelength_nm": item.wavelength_nm,
                    "wavelength_medium": item.wavelength_medium.value,
                    "wavelength_kind": item.wavelength_kind.value,
                    "observed_wavelength_nm": item.observed_wavelength_nm,
                    "ritz_wavelength_nm": item.ritz_wavelength_nm,
                    "einstein_a_s": item.einstein_a_s,
                    "relative_intensity": item.relative_intensity,
                    "accuracy_code": item.einstein_a_accuracy_code,
                    "probability_reference": item.transition_probability_reference,
                    "line_reference": item.line_reference,
                    "source_id": item.source_id,
                    "source_snapshot_id": snapshot.snapshot_id,
                    "source_label": source_label,
                }
            )
    rows.sort(key=lambda entry: (entry["species"], entry["wavelength_nm"], entry["transition_id"]))
    return rows


def _write_transition_table(path: Path, rows: list[dict[str, Any]]) -> None:
    columns = [
        "table_type",
        "transition_id",
        "species",
        "upper_level_id",
        "lower_level_id",
        "wavelength_nm",
        "wavelength_medium",
        "wavelength_kind",
        "observed_wavelength_nm",
        "ritz_wavelength_nm",
        "einstein_a_s",
        "relative_intensity",
        "accuracy_code",
        "probability_reference",
        "line_reference",
        "source_id",
        "source_snapshot_id",
        "source_label",
    ]
    _write_csv(
        path,
        columns,
        [
            [
                "atomic_database_transition" if column == "table_type" else row.get(column)
                for column in columns
            ]
            for row in rows
        ],
    )


def _write_m1_computed_line_intensities(
    svc: VirtualLabService,
    spec: Any,
    case_dir: Path,
) -> None:
    """Write authoritative per-line integrated radiances for Boltzmann upper-column specs."""
    if spec.preset_id not in ("ar_i", "ar_i_ar_ii"):
        return
    if not isinstance(spec.population_model, BoltzmannUpperColumnPopulationSpec):
        return
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    min_nm, max_nm = float(rep.source_min_nm), float(rep.source_max_nm)
    rows: list[list[Any]] = []
    for species in spec.species_composition.species:
        if species == "Ar I":
            snapshot = load_nist_line_source(
                ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
                ROOT,
                "Ar I",
            ).snapshot
            temperature = float(pop.excitation_temperature_eV)
            column = float(pop.total_upper_column_density_m2)
        elif species == "Ar II":
            snapshot = load_nist_line_source(
                ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
                ROOT,
                "Ar II",
            ).snapshot
            if pop.ar_ii_to_ar_i_upper_column_ratio is None:
                continue
            temperature = float(pop.ar_ii_excitation_temperature_eV)
            column = float(pop.total_upper_column_density_m2) * float(
                pop.ar_ii_to_ar_i_upper_column_ratio
            )
        else:
            continue
        if snapshot is None:
            continue
        transitions = tuple(
            item
            for item in snapshot.transitions
            if item.einstein_a_s > 0.0 and min_nm <= item.wavelength_nm <= max_nm
        )
        if not transitions:
            continue
        result = atomic_m1_line_radiance(
            snapshot,
            transitions,
            total_upper_column_density_m2=column,
            excitation_temperature_eV=temperature,
            photon_energy_convention=PhotonEnergyConvention(rad.photon_energy_convention),
        )
        radiance_by_id = dict(
            zip(result.transition_ids, result.integrated_line_radiance_W_m2_sr, strict=True)
        )
        for transition in transitions:
            rows.append(
                [
                    "computed_line_integrated_radiance",
                    "boltzmann_upper_column",
                    species,
                    transition.transition_id,
                    transition.wavelength_nm,
                    transition.wavelength_medium.value,
                    transition.upper_level_id,
                    transition.lower_level_id,
                    float(radiance_by_id[transition.transition_id]),
                    PhotonEnergyConvention(rad.photon_energy_convention).value,
                    snapshot.snapshot_id,
                ]
            )
    _write_csv(
        case_dir / "computed_line_intensities.csv",
        [
            "table_type",
            "family",
            "species",
            "transition_id",
            "wavelength_nm",
            "wavelength_medium",
            "upper_level_id",
            "lower_level_id",
            "integrated_radiance_W_m2_sr",
            "photon_energy_convention",
            "source_snapshot_id",
        ],
        rows,
    )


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
        [
            float(wm),
            _nm_coordinate_text(float(wm)),
            float(i),
            float(e),
        ]
        for wm, i, e in zip(wavelength_m, intrinsic_nm, emergent_nm, strict=True)
    ]
    _write_csv(
        case_dir / "spectrum.csv",
        ["wavelength_m", "wavelength_nm", "intrinsic_W_m2_sr_nm", "emergent_W_m2_sr_nm"],
        rows,
    )
    peaks = _top_peaks(wavelength_nm, emergent_nm)
    _write_csv(
        case_dir / "sampled_peaks.csv",
        ["rank", "wavelength_nm", "spectral_density_W_m2_sr_nm", "table_type"],
        [
            [
                rank + 1,
                item["wavelength_nm"],
                item["spectral_density_W_m2_sr_nm"],
                "sampled_grid_peak",
            ]
            for rank, item in enumerate(peaks)
        ],
    )
    transition_rows = _transition_rows_for_spec(svc, spec)
    _write_transition_table(case_dir / "atomic_transitions.csv", transition_rows)
    _write_m1_computed_line_intensities(svc, spec, case_dir)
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
        "review_status_explicit": response.review_status is not None,
        "data_review_status_note": (
            "Source manifests are machine parsed pending human review; "
            "model output is simulation-assumption-only and not experimentally validated."
        ),
        "evidence_level": response.evidence_level,
        "simulation_assumption_only": response.simulation_assumption_only,
        "experimental_validation": response.experimental_validation,
        "transition_table_row_count": len(transition_rows),
        "sampled_peak_table_row_count": len(peaks),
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


def _normalize_manifest_digest(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not _DIGEST_RE.fullmatch(text):
        return None
    return text if text.startswith("sha256:") else "sha256:" + text


def _resolve_project_file(project_root: Path, relative: Any) -> tuple[Path | None, str | None]:
    if not isinstance(relative, str) or not relative.strip():
        return None, "missing_relative_path"
    if "\\" in relative or "\x00" in relative:
        return None, "invalid_path_separator"
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or "." in pure.parts:
        return None, "path_escape"
    root_resolved = project_root.resolve()
    candidate = project_root.joinpath(*pure.parts)
    try:
        resolved = candidate.resolve()
    except OSError:
        return None, "path_resolution_error"
    if not resolved.is_relative_to(root_resolved):
        return None, "path_escape"
    if candidate.is_symlink():
        return None, "linked_path_rejected"
    return resolved, None


def _verify_referenced_file(
    project_root: Path,
    *,
    role: str,
    relative: Any,
    expected_digest_raw: Any,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "role": role,
        "path": relative if isinstance(relative, str) else None,
        "verified": False,
        "errors": [],
    }
    expected = _normalize_manifest_digest(expected_digest_raw)
    if expected is None:
        result["errors"].append("invalid_sha256_format")
    else:
        result["expected_sha256"] = expected
    resolved, path_error = _resolve_project_file(project_root, relative)
    if path_error is not None:
        result["errors"].append(path_error)
        return result
    assert resolved is not None
    result["exists"] = resolved.is_file()
    if not resolved.is_file():
        result["errors"].append("file_missing")
        return result
    actual = file_sha256(resolved)
    result["actual_sha256"] = actual
    if expected is None:
        return result
    if actual != expected:
        result["errors"].append("sha256_mismatch")
        return result
    result["verified"] = not result["errors"]
    return result


def _verify_standard_manifest(
    project_root: Path,
    name: str,
    relative: str,
) -> dict[str, Any]:
    manifest_path = project_root / relative
    entry: dict[str, Any] = {
        "name": name,
        "kind": "standard_manifest",
        "manifest_path": relative,
        "exists": manifest_path.is_file(),
        "verified": False,
        "errors": [],
        "files": [],
    }
    if not manifest_path.is_file():
        entry["errors"].append("manifest_missing")
        entry["required_file_count"] = 1
        entry["verified_file_count"] = 0
        return entry
    entry["manifest_sha256"] = file_sha256(manifest_path)
    try:
        content = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        entry["errors"].append("manifest_parse_error")
        entry["parse_error"] = str(error)
        entry["required_file_count"] = 1
        entry["verified_file_count"] = 0
        return entry
    if not isinstance(content, dict) or not content:
        entry["errors"].append("manifest_not_mapping")
        entry["required_file_count"] = 1
        entry["verified_file_count"] = 0
        return entry
    entry["review_status"] = content.get("review_status")
    entry["human_review_granted"] = content.get("human_review_granted")
    source = content.get("source")
    if isinstance(source, dict):
        entry["source_name"] = source.get("name")
        entry["source_version"] = source.get("version") or source.get("database_version")
        entry["rights_status"] = source.get("rights_status")
    rights = content.get("rights")
    if isinstance(rights, dict):
        entry["rights"] = rights
    counts = content.get("counts") or content.get("parsed_counts")
    if isinstance(counts, dict):
        entry["counts"] = counts
    raw = content.get("raw_artifact")
    if not isinstance(raw, dict):
        entry["errors"].append("missing_raw_artifact")
        entry["required_file_count"] = 1
        entry["verified_file_count"] = 0
        return entry
    file_check = _verify_referenced_file(
        project_root,
        role="raw_artifact",
        relative=raw.get("path"),
        expected_digest_raw=raw.get("sha256"),
    )
    entry["files"].append(file_check)
    processed = content.get("processed_artifact")
    if isinstance(processed, dict):
        entry["files"].append(
            _verify_referenced_file(
                project_root,
                role="processed_artifact",
                relative=processed.get("path"),
                expected_digest_raw=processed.get("sha256"),
            )
        )
    entry["required_file_count"] = len(entry["files"])
    entry["verified_file_count"] = sum(1 for item in entry["files"] if item["verified"])
    entry["verified"] = (
        entry["verified_file_count"] == entry["required_file_count"]
        and entry["required_file_count"] > 0
        and not entry["errors"]
    )
    return entry


def _verify_multifile_manifest(
    project_root: Path,
    name: str,
    relative: str,
) -> dict[str, Any]:
    manifest_path = project_root / relative
    entry: dict[str, Any] = {
        "name": name,
        "kind": "lxcat_multifile_manifest",
        "manifest_path": relative,
        "exists": manifest_path.is_file(),
        "verified": False,
        "errors": [],
        "files": [],
    }
    if not manifest_path.is_file():
        entry["errors"].append("manifest_missing")
        entry["required_file_count"] = 0
        entry["verified_file_count"] = 0
        return entry
    entry["manifest_sha256"] = file_sha256(manifest_path)
    try:
        content = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        entry["errors"].append("manifest_parse_error")
        entry["parse_error"] = str(error)
        entry["required_file_count"] = 0
        entry["verified_file_count"] = 0
        return entry
    if not isinstance(content, dict) or not content:
        entry["errors"].append("manifest_not_mapping")
        entry["required_file_count"] = 0
        entry["verified_file_count"] = 0
        return entry
    entry["review_status"] = content.get("review_status")
    entry["human_review_granted"] = content.get("human_review_granted")
    entry["threshold_model_physically_validated"] = content.get(
        "threshold_model_physically_validated"
    )
    entry["redistribution_allowed"] = content.get("redistribution_allowed")
    entry["commercial_use_allowed"] = content.get("commercial_use_allowed")
    files = content.get("files")
    if not isinstance(files, list) or not files:
        entry["errors"].append("missing_files_list")
        entry["required_file_count"] = 0
        entry["verified_file_count"] = 0
        return entry
    for index, record in enumerate(files):
        if not isinstance(record, dict):
            entry["errors"].append(f"invalid_file_entry:{index}")
            entry["files"].append(
                {
                    "role": f"file[{index}]",
                    "path": None,
                    "verified": False,
                    "errors": ["invalid_file_entry"],
                }
            )
            continue
        entry["files"].append(
            _verify_referenced_file(
                project_root,
                role=f"file[{index}]:{record.get('initial_state', 'unknown')}",
                relative=record.get("path"),
                expected_digest_raw=record.get("sha256"),
            )
        )
    entry["required_file_count"] = len(files)
    entry["verified_file_count"] = sum(1 for item in entry["files"] if item["verified"])
    entry["verified"] = (
        entry["verified_file_count"] == entry["required_file_count"]
        and entry["required_file_count"] > 0
        and not entry["errors"]
    )
    return entry


def _verify_m2_atomic_snapshot(project_root: Path) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": "m2_atomic_snapshot",
        "kind": "auxiliary_snapshot",
        "manifest_path": _M2_ATOMIC_SNAPSHOT_REL,
        "exists": (project_root / _M2_ATOMIC_SNAPSHOT_REL).is_file(),
        "verified": False,
        "errors": [],
        "files": [],
        "required_file_count": 1,
        "verified_file_count": 0,
    }
    companion = project_root / _M2_ATOMIC_MANIFEST_REL
    expected_digest: str | None = None
    if not companion.is_file():
        entry["errors"].append("binding_manifest_missing")
    else:
        entry["binding_manifest_path"] = _M2_ATOMIC_MANIFEST_REL
        try:
            binding = _strict_json(companion)
            hashes = binding.get("output_hashes") if isinstance(binding, dict) else None
            expected_digest = (
                (hashes or {}).get("candidate-atomic.yaml") if isinstance(hashes, dict) else None
            )
        except (OSError, ValueError):
            entry["errors"].append("binding_manifest_invalid")
    file_check = _verify_referenced_file(
        project_root,
        role="candidate-atomic.yaml",
        relative=_M2_ATOMIC_SNAPSHOT_REL,
        expected_digest_raw=expected_digest,
    )
    entry["files"].append(file_check)
    entry["verified_file_count"] = int(file_check["verified"])
    entry["verified"] = bool(file_check["verified"] and not entry["errors"])
    return entry


def _check_required_data(project_root: Path) -> dict[str, Any]:
    manifests = [
        _verify_standard_manifest(project_root, name, relative)
        for name, relative in _STANDARD_REQUIRED_MANIFESTS
    ]
    manifests.extend(
        _verify_multifile_manifest(project_root, name, relative)
        for name, relative in _MULTIFILE_REQUIRED_MANIFESTS
    )
    manifests.append(_verify_m2_atomic_snapshot(project_root))
    required_manifest_count = len(manifests)
    verified_manifest_count = sum(1 for entry in manifests if entry["verified"])
    required_raw_file_count = sum(int(entry["required_file_count"]) for entry in manifests)
    verified_raw_file_count = sum(int(entry["verified_file_count"]) for entry in manifests)
    failed = [entry["name"] for entry in manifests if not entry["verified"]]
    all_verified = bool(
        verified_manifest_count == required_manifest_count
        and verified_raw_file_count == required_raw_file_count
        and verified_raw_file_count > 0
        and not failed
    )
    return {
        "schema_version": "ar-scientific-closure-readiness/2",
        "required_manifest_count": required_manifest_count,
        "verified_manifest_count": verified_manifest_count,
        "required_raw_file_count": required_raw_file_count,
        "verified_raw_file_count": verified_raw_file_count,
        "failed_manifest_names": failed,
        "manifests": manifests,
        "all_manifest_raw_hashes_verified": all_verified,
        "review_status_by_source": {
            entry["name"]: entry.get("review_status") for entry in manifests
        },
        "review_boundary_note": (
            "All source manifests are machine parsed and pending human review unless "
            "explicitly stated otherwise; none are approved as human-reviewed physical data."
        ),
    }


def _plot_masked_spectrum(
    ax: Any,
    wavelength_nm: np.ndarray,
    values: np.ndarray,
    *,
    threshold: float,
    gap_nm: float,
    label: str | None = None,
    **style: Any,
) -> dict[str, Any]:
    """Plot only contiguous above-threshold spectral segments, never bridging blanks."""
    x = np.asarray(wavelength_nm, dtype=np.float64)
    y = np.asarray(values, dtype=np.float64)
    mask = np.isfinite(x) & np.isfinite(y) & (y > threshold)
    x_plot: list[float] = []
    y_plot: list[float] = []
    segments = 0
    max_gap = 0.0
    previous_valid_index: int | None = None
    for index in range(x.size):
        if not mask[index]:
            x_plot.append(float(x[index]))
            y_plot.append(float("nan"))
            previous_valid_index = None
            continue
        if previous_valid_index is not None:
            delta = float(x[index] - x[previous_valid_index])
            if delta > gap_nm:
                x_plot.append(0.5 * float(x[index] + x[previous_valid_index]))
                y_plot.append(float("nan"))
                segments += 1
            else:
                max_gap = max(max_gap, delta)
        else:
            segments += 1
        x_plot.append(float(x[index]))
        y_plot.append(float(y[index]))
        previous_valid_index = index
    ax.semilogy(
        np.asarray(x_plot, dtype=np.float64),
        np.asarray(y_plot, dtype=np.float64),
        label=label,
        **style,
    )
    return {
        "threshold": threshold,
        "gap_limit_nm": gap_nm,
        "max_connected_gap_nm": max_gap,
        "segments": segments,
        "full_points": int(x.size),
        "plotted_above_threshold_points": int(np.count_nonzero(mask)),
        "no_connected_point_exceeds_gap_limit": bool(max_gap <= gap_nm + 1e-12),
    }


def _readiness(svc: VirtualLabService, project_root: Path = ROOT) -> dict[str, Any]:
    data = _check_required_data(project_root)
    presets = svc.presets()
    m2_loader: dict[str, Any] = {"attempted": False, "verified": False}
    if data["all_manifest_raw_hashes_verified"]:
        try:
            repository = M2PublicSourceRepository.for_project_root(project_root)
            loaded = repository.load_public_inputs()
            m2_loader = {
                "attempted": True,
                "verified": True,
                "source_binding_count": len(loaded.source_bindings),
                "source_bindings": [
                    {"role": binding.role, "path": binding.path, "sha256": binding.sha256}
                    for binding in loaded.source_bindings
                ],
            }
        except Exception as error:  # noqa: BLE001 - preserve verification report on failure
            m2_loader = {
                "attempted": True,
                "verified": False,
                "error": f"{type(error).__name__}: {error}",
            }
    data.update(
        {
            "base_commit": _git_head(),
            "git_dirty": _git_dirty(),
            "m2_public_inputs_verification": m2_loader,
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
    )
    return data


def _instrument_config(svc: VirtualLabService, config_id: str = _INSTRUMENT_ID) -> Any:
    presets = svc.presets().builtin_presets
    for config in presets:
        if config.config_id == config_id:
            return config
    raise ValueError(f"missing builtin instrument {config_id}")


_SCIENTIFIC_VALIDATION_STANDARDS: dict[str, float] = {
    "cr_steady_population_max_relative_difference": 1.0e-8,
    "cr_steady_svd_relative_residual": 1.0e-11,
    "cr_steady_column_conservation_error": 1.0e-6,
    "branching_sum_deviation": 1.0e-12,
    "shared_upper_intensity_ratio_relative_difference": 1.0e-8,
    "grid_convergence_max_relative_integral_difference": 1.0e-4,
    "uniform_slab_max_relative_difference": 1.0e-12,
    "transient_steady_limit_max_relative_difference": 1.0e-6,
    "transient_steady_limit_svd_relative_residual": 1.0e-11,
    "array_total_counts_relative_difference": 2.0e-3,
    "array_channel_max_relative_difference": 5.0e-2,
    "scanning_total_counts_relative_difference": 1.0e-3,
    "scanning_channel_max_relative_difference": 1.0e-3,
    "plot_max_connected_gap_nm": 1.0,
}


def _independent_cr_steady_reference(spec: Any) -> dict[str, Any]:
    """Reassemble the 15-state rate matrix and solve its null space independently."""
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
    state_ids = system.state_ids
    index = {state_id: position for position, state_id in enumerate(state_ids)}
    matrix = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    for process in native.network.active_processes:
        source_index = index[process.from_state]
        matrix[source_index, source_index] -= process.rate_s
        if process.to_state is not None:
            target_index = index[process.to_state]
            matrix[target_index, source_index] += process.rate_s
    authoritative_matrix = np.asarray(system.matrix_s, dtype=np.float64)
    matrix_difference = float(np.max(np.abs(matrix - authoritative_matrix)))
    _, singular_values, right_vectors = np.linalg.svd(matrix)
    reference = right_vectors[-1]
    if float(np.sum(reference)) < 0.0:
        reference = -reference
    total_density = float(pop.neutral_argon_density_m3)
    reference = reference / float(np.sum(reference)) * total_density
    production_population = np.asarray(native.solution.population_m3, dtype=np.float64)
    residual = matrix @ reference
    scale = max(
        float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(reference)),
        float(np.finfo(np.float64).tiny),
    )
    relative_residual = float(np.linalg.norm(residual) / scale)
    column_error = float(np.max(np.abs(matrix.sum(axis=0))))
    max_relative_difference = float(
        np.max(
            np.abs(reference - production_population)
            / np.maximum(np.abs(production_population), 1.0e-30)
        )
    )
    return {
        "state_count": int(reference.size),
        "matrix_shape": [int(matrix.shape[0]), int(matrix.shape[1])],
        "solver": "numpy_svd_nullspace_with_density_normalization",
        "matrix_source": "reassembled_from_authoritative_active_rate_processes",
        "matrix_matches_authoritative_max_abs": matrix_difference,
        "smallest_singular_values": [float(item) for item in singular_values[-3:]],
        "reference_population_finite_nonnegative": bool(
            np.all(np.isfinite(reference)) and np.all(reference >= 0.0)
        ),
        "svd_relative_residual": relative_residual,
        "column_conservation_error": column_error,
        "max_relative_population_difference_vs_production": max_relative_difference,
        "relative_total_density_difference": abs(float(np.sum(reference)) - total_density)
        / total_density,
        "standards": {
            "max_relative_population_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "cr_steady_population_max_relative_difference"
            ],
            "svd_relative_residual": _SCIENTIFIC_VALIDATION_STANDARDS[
                "cr_steady_svd_relative_residual"
            ],
            "column_conservation_error": _SCIENTIFIC_VALIDATION_STANDARDS[
                "cr_steady_column_conservation_error"
            ],
        },
    }


def _shared_upper_branching_reference(
    snapshot: Any,
    wavelength_nm: np.ndarray,
    density_nm: np.ndarray,
) -> dict[str, Any]:
    """Compare isolated shared-upper-level line intensity ratios with Einstein-A ratios."""
    levels = {level.level_id: level for level in snapshot.levels}
    all_transitions = [
        item
        for item in snapshot.transitions
        if 200.0 <= item.wavelength_nm <= 1100.0 and item.einstein_a_s > 0.0
    ]
    by_upper: dict[str, list[Any]] = defaultdict(list)
    for transition in all_transitions:
        by_upper[transition.upper_level_id].append(transition)

    def isolated(transition: Any, candidates: list[Any]) -> bool:
        for other in all_transitions:
            if other.transition_id == transition.transition_id:
                continue
            if abs(other.wavelength_nm - transition.wavelength_nm) < 0.5:
                return False
        return True

    def integrate_window(center_nm: float, half_nm: float = 0.15) -> float:
        mask = (wavelength_nm >= center_nm - half_nm) & (wavelength_nm <= center_nm + half_nm)
        if int(np.count_nonzero(mask)) < 2:
            return 0.0
        return float(np.trapezoid(density_nm[mask], wavelength_nm[mask]))

    candidates: list[dict[str, Any]] = []
    for upper_id, transitions in by_upper.items():
        branches = sorted(transitions, key=lambda item: item.wavelength_nm)
        isolated_branches = [item for item in branches if isolated(item, branches)]
        if len(isolated_branches) < 2:
            continue
        for first_index in range(len(isolated_branches)):
            for second_index in range(first_index + 1, len(isolated_branches)):
                first = isolated_branches[first_index]
                second = isolated_branches[second_index]
                separation = abs(second.wavelength_nm - first.wavelength_nm)
                if separation < 2.0:
                    continue
                candidates.append(
                    {
                        "upper_level_id": upper_id,
                        "isolated_branch_count": len(isolated_branches),
                        "separation_nm": separation,
                        "first": first,
                        "second": second,
                        "branches": branches,
                    }
                )
    if not candidates:
        raise ValueError("no isolated shared-upper-level Ar I branches found")
    selected = sorted(
        candidates,
        key=lambda item: (
            -item["isolated_branch_count"],
            -item["separation_nm"],
            item["upper_level_id"],
        ),
    )[0]
    first = selected["first"]
    second = selected["second"]
    branches = selected["branches"]
    a_sum = float(sum(item.einstein_a_s for item in branches))
    branching_fractions = [float(item.einstein_a_s / a_sum) for item in branches]
    branching_deviation = abs(sum(branching_fractions) - 1.0)
    energies = [
        (levels[item.upper_level_id].energy_eV - levels[item.lower_level_id].energy_eV)
        * elementary_charge
        for item in (first, second)
    ]
    analytic_ratio = float(first.einstein_a_s * energies[0] / (second.einstein_a_s * energies[1]))
    integrated_first = integrate_window(first.wavelength_nm)
    integrated_second = integrate_window(second.wavelength_nm)
    measured_ratio = integrated_first / integrated_second
    relative_difference = abs(measured_ratio - analytic_ratio) / analytic_ratio
    return {
        "upper_level_id": selected["upper_level_id"],
        "branch_count_in_window": len(branches),
        "branch_wavelengths_nm": [float(item.wavelength_nm) for item in branches],
        "branch_einstein_a_s": [float(item.einstein_a_s) for item in branches],
        "branching_fractions": branching_fractions,
        "branching_sum_deviation": branching_deviation,
        "selected_pair_nm": [float(first.wavelength_nm), float(second.wavelength_nm)],
        "integration_window_half_nm": 0.15,
        "isolation_window_nm": 0.5,
        "analytic_integrated_intensity_ratio": analytic_ratio,
        "spectrum_integrated_intensity_ratio": measured_ratio,
        "relative_difference": relative_difference,
        "standards": {
            "branching_sum_deviation": _SCIENTIFIC_VALIDATION_STANDARDS["branching_sum_deviation"],
            "intensity_ratio_relative_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "shared_upper_intensity_ratio_relative_difference"
            ],
        },
    }


def _grid_convergence_reference(svc: VirtualLabService) -> dict[str, Any]:
    base = build_preset_scientific_spec("ar_i")
    rows: list[dict[str, Any]] = []
    for sampling_nm in (0.05, 0.1, 0.2):
        spec = base.model_copy(
            update={
                "spectral_representation": base.spectral_representation.model_copy(
                    update={"source_sampling_fwhm_nm": sampling_nm}
                )
            }
        )
        spectrum, _ = svc.synthesize_steady_spec(spec)
        integral = float(np.trapezoid(spectrum.spectral_density, spectrum.wavelength_m))
        rows.append(
            {
                "sampling_fwhm_nm": sampling_nm,
                "grid_points": int(spectrum.wavelength_m.size),
                "integrated_radiance_W_m2_sr": integral,
            }
        )
    finest = rows[0]
    differences = {
        f"{row['sampling_fwhm_nm']}_vs_{finest['sampling_fwhm_nm']}": abs(
            row["integrated_radiance_W_m2_sr"] - finest["integrated_radiance_W_m2_sr"]
        )
        / finest["integrated_radiance_W_m2_sr"]
        for row in rows[1:]
    }
    max_difference = max(differences.values())
    return {
        "case": "Ar I 740-820 nm, excitation_temperature_eV=1.0",
        "conditions": rows,
        "relative_integral_differences": differences,
        "max_relative_integral_difference": max_difference,
        "grid_points_increase_with_finer_sampling": bool(
            rows[0]["grid_points"] >= rows[1]["grid_points"] >= rows[2]["grid_points"]
        ),
        "standard": _SCIENTIFIC_VALIDATION_STANDARDS[
            "grid_convergence_max_relative_integral_difference"
        ],
    }


def _uniform_slab_analytic_reference() -> dict[str, Any]:
    thin = np.array([0.0, 0.5, 1.0, 2.0, 5.0], dtype=np.float64)
    optical_depth = np.array([0.0, 1.0e-12, 1.0e-6, 0.1, 1.0, 5.0, 50.0], dtype=np.float64)
    incident = np.array([0.25, 0.25, 0.25, 0.25, 0.25, 0.25, 0.25], dtype=np.float64)
    thin = np.resize(thin, optical_depth.shape)

    quadrature_nodes, quadrature_weights = np.polynomial.legendre.leggauss(64)
    depth_points = 0.5 * (quadrature_nodes + 1.0)
    depth_weights = 0.5 * quadrature_weights

    def depth_integral(tau: float) -> float:
        if tau == 0.0:
            return 1.0
        return float(np.sum(depth_weights * np.exp(-tau * depth_points)))

    analytic = incident * np.exp(-optical_depth) + thin * np.asarray(
        [depth_integral(float(item)) for item in optical_depth], dtype=np.float64
    )
    computed = propagate_uniform_slab(thin, optical_depth, incident_spectral_radiance=incident)
    absolute = np.abs(computed - analytic)
    relative = absolute / np.maximum(np.abs(analytic), 1.0e-30)
    return {
        "samples": int(optical_depth.size),
        "optical_depths": optical_depth.tolist(),
        "max_absolute_difference": float(np.max(absolute)),
        "max_relative_difference": float(np.max(relative)),
        "standard": _SCIENTIFIC_VALIDATION_STANDARDS["uniform_slab_max_relative_difference"],
    }


def _transient_steady_reference(svc: VirtualLabService) -> dict[str, Any]:
    repo = M2PublicSourceRepository.for_project_root(ROOT)
    engine = TransientArSourceEngine(repo)
    _, provider, _ = engine.get_provider()
    matrix = np.asarray(provider.rate_matrix_s(2.5, 1.0e16), dtype=np.float64)
    _, singular_values, right_vectors = np.linalg.svd(matrix)
    reference = right_vectors[-1]
    if float(np.sum(reference)) < 0.0:
        reference = -reference
    reference = reference / float(np.sum(reference)) * 1.0e21
    transient_spec = ScientificModelSpec(
        preset_id="transient_ar_i",
        temporal_regime="transient",
        species_composition=SpeciesCompositionSpec(species=("Ar I",)),
        population_model=ReducedCRTransientPopulationSpec(
            time_s=(0.0, 2.0e-3),
            electron_temperature_eV=(2.5, 2.5),
            electron_density_m3=(1.0e16, 1.0e16),
            neutral_argon_density_m3=1.0e21,
            line_of_sight_m=0.10,
            method="Radau",
        ),
        radiation_structure=RadiationStructureSpec(
            broadening_mode="manual",
            gaussian_sigma_m=20.0e-12,
            lorentz_hwhm_m=0.0,
            photon_energy_convention="hc_over_tabulated_wavelength",
        ),
        transfer_model=TransferModelSpec(mode="optically_thin"),
        spectral_representation=SpectralRepresentationSpec(
            wavelength_medium=WavelengthMedium.VACUUM,
            source_min_nm=740.0,
            source_max_nm=820.0,
            source_sampling_fwhm_nm=0.05,
        ),
    )
    response = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=transient_spec))
    transient = response.transient_source
    assert transient is not None
    final_populations = np.asarray(
        [transient.population_by_state_m3[state_id][-1] for state_id in provider.state_ids],
        dtype=np.float64,
    )
    relative = np.abs(final_populations - reference) / np.maximum(np.abs(reference), 1.0e-30)
    residual = matrix @ reference
    scale = max(
        float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(reference)),
        float(np.finfo(np.float64).tiny),
    )
    return {
        "constant_drive": {
            "electron_temperature_eV": 2.5,
            "electron_density_m3": 1.0e16,
            "neutral_argon_density_m3": 1.0e21,
            "final_time_s": 2.0e-3,
        },
        "state_count": int(final_populations.size),
        "solver": "numpy_svd_nullspace_on_transient_provider_matrix",
        "smallest_singular_values": [float(item) for item in singular_values[-3:]],
        "svd_relative_residual": float(np.linalg.norm(residual) / scale),
        "max_relative_population_difference": float(np.max(relative)),
        "final_population_min_m3": float(np.min(final_populations)),
        "standards": {
            "max_relative_population_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "transient_steady_limit_max_relative_difference"
            ],
            "svd_relative_residual": _SCIENTIFIC_VALIDATION_STANDARDS[
                "transient_steady_limit_svd_relative_residual"
            ],
        },
    }


def _instrument_count_reference(
    array_config: Any,
    scanning_config: Any,
    ar07_dir: Path,
) -> dict[str, Any]:
    source = np.load(ar07_dir / "source" / "spectrum.npz", allow_pickle=False)
    wavelength_m = np.asarray(source["wavelength_m"], dtype=np.float64)
    radiance_per_nm = np.asarray(source["emergent_W_m2_sr_nm"], dtype=np.float64)
    radiance_per_m = radiance_per_nm * 1.0e9
    source.close()

    dx = 0.001e-9
    grid = np.arange(740.0e-9, 820.0e-9 + dx / 2.0, dx)
    interpolated = np.interp(grid, wavelength_m, radiance_per_m)
    array_fwhm = float(array_config.ilsf_fwhm_nm.value) * 1.0e-9
    sigma = array_fwhm / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    half = int(math.ceil(8.0 * sigma / dx))
    kernel_x = np.arange(-half, half + 1) * dx
    kernel = np.exp(-0.5 * (kernel_x / sigma) ** 2) / (math.sqrt(2.0 * math.pi) * sigma) * dx
    convolved = fftconvolve(interpolated, kernel, mode="same")
    edges = np.linspace(
        float(array_config.band_min_nm) * 1.0e-9,
        float(array_config.band_max_nm) * 1.0e-9,
        int(array_config.n_channels) + 1,
    )
    array_counts = []
    for lower, upper in zip(edges[:-1], edges[1:], strict=True):
        mask = (grid >= lower) & (grid <= upper)
        x_pixel = np.concatenate(([lower], grid[mask], [upper]))
        y_pixel = np.interp(x_pixel, grid, convolved)
        integral = float(np.trapezoid(y_pixel, x_pixel))
        array_counts.append(
            integral
            * float(array_config.exposure_s.value)
            * float(array_config.conversion_counts_m2_sr_per_joule.value)
            + float(array_config.dark_rate_counts_s.value) * float(array_config.exposure_s.value)
        )
    array_reference = np.asarray(array_counts, dtype=np.float64)
    with (ar07_dir / "observation.csv").open(encoding="utf-8", newline="") as stream:
        array_expected = np.asarray(
            [float(row["expected_counts"]) for row in csv.DictReader(stream)], dtype=np.float64
        )
    array_relative = np.abs(array_reference - array_expected) / np.maximum(
        np.abs(array_expected), 1.0e-30
    )

    centers = np.linspace(
        float(scanning_config.band_min_nm) * 1.0e-9,
        float(scanning_config.band_max_nm) * 1.0e-9,
        int(scanning_config.n_channels),
    )
    passband = float(scanning_config.ilsf_fwhm_nm.value) * 1.0e-9
    qe_curve = scanning_config.quantum_efficiency
    qe_wavelength_m = np.asarray(qe_curve.wavelength_nm, dtype=np.float64) * 1.0e-9
    qe_values = np.asarray(qe_curve.values, dtype=np.float64)
    live_time = (
        int(scanning_config.acquired_windows)
        * int(scanning_config.bin_count)
        * float(scanning_config.bin_width_s.value)
    )
    scan_counts = []
    for center in centers:
        lower = center - passband / 2.0
        upper = center + passband / 2.0
        x_pass = np.linspace(lower, upper, 2001)
        energy = np.interp(x_pass, wavelength_m, radiance_per_m)
        qe = np.interp(x_pass, qe_wavelength_m, qe_values)
        photons = energy * x_pass / (planck_constant * speed_of_light) * qe
        integral_photons = float(np.trapezoid(photons, x_pass))
        rate = float(scanning_config.collection_etendue_m2_sr.value) * float(
            scanning_config.optical_transmission.value
        ) * integral_photons + float(scanning_config.dark_rate_counts_s.value)
        scan_counts.append(rate * live_time)
    scan_reference = np.asarray(scan_counts, dtype=np.float64)
    with (ar07_dir / "scanning-observation.csv").open(encoding="utf-8", newline="") as stream:
        scan_expected = np.asarray(
            [float(row["expected_counts"]) for row in csv.DictReader(stream)], dtype=np.float64
        )
    scan_relative = np.abs(scan_reference - scan_expected) / np.maximum(
        np.abs(scan_expected), 1.0e-30
    )
    return {
        "array": {
            "total_reference_counts": float(np.sum(array_reference)),
            "total_expected_counts": float(np.sum(array_expected)),
            "total_relative_difference": abs(float(np.sum(array_reference - array_expected)))
            / float(np.sum(array_expected)),
            "max_channel_relative_difference": float(np.max(array_relative)),
            "max_channel_absolute_difference": float(
                np.max(np.abs(array_reference - array_expected))
            ),
        },
        "scanning": {
            "total_reference_counts": float(np.sum(scan_reference)),
            "total_expected_counts": float(np.sum(scan_expected)),
            "total_relative_difference": abs(float(np.sum(scan_reference - scan_expected)))
            / float(np.sum(scan_expected)),
            "max_channel_relative_difference": float(np.max(scan_relative)),
            "max_channel_absolute_difference": float(
                np.max(np.abs(scan_reference - scan_expected))
            ),
        },
        "standards": {
            "array_total_counts_relative_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "array_total_counts_relative_difference"
            ],
            "array_channel_max_relative_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "array_channel_max_relative_difference"
            ],
            "scanning_total_counts_relative_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "scanning_total_counts_relative_difference"
            ],
            "scanning_channel_max_relative_difference": _SCIENTIFIC_VALIDATION_STANDARDS[
                "scanning_channel_max_relative_difference"
            ],
        },
    }


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _snapshot_transition_table(
    snapshot: Any,
    *,
    total_upper_column_m2: float,
    excitation_temperature_eV: float,
    min_nm: float = 200.0,
    max_nm: float = 1100.0,
    overlap_threshold_nm: float = 0.2,
) -> dict[str, dict[str, Any]]:
    levels = {level.level_id: level for level in snapshot.levels}
    transitions = tuple(
        item
        for item in snapshot.transitions
        if item.einstein_a_s > 0.0 and min_nm <= item.wavelength_nm <= max_nm
    )
    radiance = atomic_m1_line_radiance(
        snapshot,
        transitions,
        total_upper_column_density_m2=total_upper_column_m2,
        excitation_temperature_eV=excitation_temperature_eV,
        photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    radiance_by_id = dict(
        zip(radiance.transition_ids, radiance.integrated_line_radiance_W_m2_sr, strict=True)
    )
    rows: dict[str, dict[str, Any]] = {}
    for transition in transitions:
        overlaps = [
            other
            for other in transitions
            if other.transition_id != transition.transition_id
            and abs(other.wavelength_nm - transition.wavelength_nm) < overlap_threshold_nm
        ]
        upper = levels[transition.upper_level_id]
        lower = levels[transition.lower_level_id]
        wavelength_m = float(transition.wavelength_nm) * 1.0e-9
        vacuum_nm = air_nm = None
        if 185.0 <= transition.wavelength_nm <= 1700.0:
            vacuum_nm = float(
                convert_wavelength_medium(
                    np.asarray([wavelength_m]),
                    source=transition.wavelength_medium,
                    target=WavelengthMedium.VACUUM,
                )[0]
                / 1.0e-9
            )
            air_nm = float(
                convert_wavelength_medium(
                    np.asarray([wavelength_m]),
                    source=transition.wavelength_medium,
                    target=WavelengthMedium.AIR,
                )[0]
                / 1.0e-9
            )
        rows[transition.transition_id] = {
            "transition": transition,
            "upper_energy_eV": float(upper.energy_eV),
            "lower_energy_eV": float(lower.energy_eV),
            "upper_degeneracy": int(upper.degeneracy),
            "einstein_a_s": float(transition.einstein_a_s),
            "wavelength_nm": float(transition.wavelength_nm),
            "wavelength_m": wavelength_m,
            "wavelength_nm_vacuum": vacuum_nm,
            "wavelength_nm_air": air_nm,
            "wavelength_medium": transition.wavelength_medium.value,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "integrated_radiance_W_m2_sr": float(radiance_by_id[transition.transition_id]),
            "overlap_count": len(overlaps),
            "isolated": len(overlaps) == 0,
            "source_snapshot_id": snapshot.snapshot_id,
        }
    return rows


def _m1_line_radiances_at_temperature(
    snapshot: Any,
    transition_ids: tuple[str, ...],
    *,
    total_upper_column_m2: float,
    excitation_temperature_eV: float,
    min_nm: float = 200.0,
    max_nm: float = 1100.0,
) -> dict[str, float]:
    transitions = tuple(
        item
        for item in snapshot.transitions
        if item.einstein_a_s > 0.0 and min_nm <= item.wavelength_nm <= max_nm
    )
    result = atomic_m1_line_radiance(
        snapshot,
        transitions,
        total_upper_column_density_m2=total_upper_column_m2,
        excitation_temperature_eV=excitation_temperature_eV,
        photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    radiance_by_id = dict(
        zip(result.transition_ids, result.integrated_line_radiance_W_m2_sr, strict=True)
    )
    return {transition_id: float(radiance_by_id[transition_id]) for transition_id in transition_ids}


def _choose_isolated_ratio_pair(
    rows: dict[str, dict[str, Any]],
    *,
    top_n: int = 12,
) -> tuple[dict[str, Any], dict[str, Any]]:
    isolated = sorted(
        (row for row in rows.values() if row["isolated"]),
        key=lambda row: row["integrated_radiance_W_m2_sr"],
        reverse=True,
    )[:top_n]
    if len(isolated) < 2:
        raise ValueError("insufficient isolated lines for ratio selection")
    best_pair: tuple[dict[str, Any], dict[str, Any]] | None = None
    best_score = -1.0
    for first_index, first in enumerate(isolated):
        for second in isolated[first_index + 1 :]:
            score = abs(first["upper_energy_eV"] - second["upper_energy_eV"])
            if score > best_score:
                best_score = score
                best_pair = (first, second)
    assert best_pair is not None
    first, second = best_pair
    if first["wavelength_nm"] > second["wavelength_nm"]:
        first, second = second, first
    return first, second


def _cr_line_rows(
    snapshot: Any,
    transitions: tuple[Any, ...],
    population_by_state_m3: dict[str, float],
    *,
    line_of_sight_m: float,
    photon_energy_convention: str,
    overlap_threshold_nm: float = 0.2,
    external_overlaps: list[tuple[float, str, str]] | None = None,
) -> dict[str, dict[str, Any]]:
    levels = {level.level_id: level for level in snapshot.levels}
    spectrum = atomic_cr_spectrum(
        snapshot,
        transitions,
        np.linspace(740.0e-9, 820.0e-9, 2),
        population_by_level_m3=population_by_state_m3,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=20.0e-12,
        lorentz_hwhm_m=0.0,
        photon_energy_convention=photon_energy_convention,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    radiance_by_id = dict(
        zip(spectrum.transition_ids, spectrum.integrated_line_radiance_W_m2_sr, strict=True)
    )
    rows: dict[str, dict[str, Any]] = {}
    external_overlaps = external_overlaps or []
    for transition in transitions:
        overlaps = [
            other
            for other in transitions
            if other.transition_id != transition.transition_id
            and abs(other.wavelength_nm - transition.wavelength_nm) < overlap_threshold_nm
        ]
        for external_wavelength, external_upper, external_lower in external_overlaps:
            if (external_upper, external_lower) == (
                transition.upper_level_id,
                transition.lower_level_id,
            ):
                continue
            if abs(external_wavelength - transition.wavelength_nm) < overlap_threshold_nm:
                overlaps.append(None)
        upper = levels.get(transition.upper_level_id)
        lower = levels.get(transition.lower_level_id)
        wavelength_m = float(transition.wavelength_nm) * 1.0e-9
        vacuum_nm = air_nm = None
        if 185.0 <= transition.wavelength_nm <= 1700.0:
            vacuum_nm = float(
                convert_wavelength_medium(
                    np.asarray([wavelength_m]),
                    source=transition.wavelength_medium,
                    target=WavelengthMedium.VACUUM,
                )[0]
                / 1.0e-9
            )
            air_nm = float(
                convert_wavelength_medium(
                    np.asarray([wavelength_m]),
                    source=transition.wavelength_medium,
                    target=WavelengthMedium.AIR,
                )[0]
                / 1.0e-9
            )
        rows[transition.transition_id] = {
            "transition": transition,
            "upper_energy_eV": float(upper.energy_eV) if upper is not None else None,
            "lower_energy_eV": float(lower.energy_eV) if lower is not None else None,
            "upper_degeneracy": int(upper.degeneracy) if upper is not None else None,
            "einstein_a_s": float(transition.einstein_a_s),
            "wavelength_nm": float(transition.wavelength_nm),
            "wavelength_m": wavelength_m,
            "wavelength_nm_vacuum": vacuum_nm,
            "wavelength_nm_air": air_nm,
            "wavelength_medium": transition.wavelength_medium.value,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "integrated_radiance_W_m2_sr": float(radiance_by_id[transition.transition_id]),
            "overlap_count": len(overlaps),
            "isolated": len(overlaps) == 0,
            "source_snapshot_id": snapshot.snapshot_id,
        }
    return rows


def _cr_line_radiances(
    snapshot: Any,
    transitions: tuple[Any, ...],
    population_by_state_m3: dict[str, float],
    *,
    line_of_sight_m: float,
    photon_energy_convention: str,
    transition_ids: tuple[str, ...],
) -> dict[str, float]:
    spectrum = atomic_cr_spectrum(
        snapshot,
        transitions,
        np.linspace(740.0e-9, 820.0e-9, 2),
        population_by_level_m3=population_by_state_m3,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=20.0e-12,
        lorentz_hwhm_m=0.0,
        photon_energy_convention=photon_energy_convention,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    radiance_by_id = dict(
        zip(spectrum.transition_ids, spectrum.integrated_line_radiance_W_m2_sr, strict=True)
    )
    return {transition_id: float(radiance_by_id[transition_id]) for transition_id in transition_ids}


def _integrate_window(
    wavelength_nm: np.ndarray, values: np.ndarray, center_nm: float, half_nm: float
) -> float:
    mask = (wavelength_nm >= center_nm - half_nm) & (wavelength_nm <= center_nm + half_nm)
    if int(np.count_nonzero(mask)) < 2:
        return 0.0
    return float(np.trapezoid(values[mask], wavelength_nm[mask]))


def _run_characteristic_line_analysis(
    output_directory: Path,
    cases_root: Path,
    svc: VirtualLabService,
    snapshot_i: Any,
    snapshot_ii: Any,
) -> dict[str, Any]:
    case_dir = cases_root / "AR-LINE-01"
    case_dir.mkdir(parents=True, exist_ok=True)
    ar_i_rows = _snapshot_transition_table(
        snapshot_i, total_upper_column_m2=1.0e15, excitation_temperature_eV=1.0
    )
    ar_ii_rows = _snapshot_transition_table(
        snapshot_ii, total_upper_column_m2=1.0e15 * 0.05, excitation_temperature_eV=1.8
    )
    # Full per-line computed integrated radiance tables.
    computed_rows: list[list[Any]] = []
    for family, species, rows in (
        ("ar_i_boltzmann_ar01", "Ar I", ar_i_rows),
        ("ar_ii_independent_ar02", "Ar II", ar_ii_rows),
    ):
        for row in sorted(rows.values(), key=lambda item: item["wavelength_nm"]):
            computed_rows.append(
                [
                    "computed_line_integrated_radiance",
                    family,
                    species,
                    row["transition"].transition_id,
                    row["wavelength_nm"],
                    row["wavelength_m"],
                    row["wavelength_medium"],
                    row["upper_level_id"],
                    row["lower_level_id"],
                    row["integrated_radiance_W_m2_sr"],
                    "level_energy_difference",
                    row["source_snapshot_id"],
                ]
            )
    # Characteristic isolated lines: top 15 per family from atomic-data model intensities.
    characteristic_rows: list[list[Any]] = []
    for family, species, rows in (
        ("ar_i_boltzmann", "Ar I", ar_i_rows),
        ("ar_ii_independent", "Ar II", ar_ii_rows),
    ):
        ranked = sorted(
            rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
        )
        for row in ranked[:15]:
            characteristic_rows.append(
                [
                    family,
                    species,
                    row["transition"].transition_id,
                    row["wavelength_nm"],
                    row["wavelength_m"],
                    row["wavelength_medium"],
                    row["wavelength_nm_vacuum"],
                    row["wavelength_nm_air"],
                    row["upper_level_id"],
                    row["lower_level_id"],
                    row["upper_energy_eV"],
                    row["lower_energy_eV"],
                    row["upper_degeneracy"],
                    row["einstein_a_s"],
                    row["integrated_radiance_W_m2_sr"],
                    "isolated" if row["isolated"] else "blended",
                    row["overlap_count"],
                    0.2,
                    "atomic_database_transition",
                    row["source_snapshot_id"],
                ]
            )
    # CR lines: 29 transitions and AR-03 populations.
    repository = M2PublicSourceRepository.for_project_root(ROOT)
    loaded = repository.load_public_inputs()
    cr_snapshot = loaded.atomic_loaded.snapshot
    _, provider, _ = TransientArSourceEngine(repository).get_provider()
    cr_state_ids = set(provider.state_ids)
    cr_transitions = tuple(
        item for item in cr_snapshot.transitions if item.upper_level_id in cr_state_ids
    )
    ar03_summary = json.loads((cases_root / "AR-03" / "summary.json").read_text(encoding="utf-8"))
    cr_populations = ar03_summary["kinetics_diagnostics"]["population_by_state_m3"]
    nist_outside_cr = [
        item
        for item in snapshot_i.transitions
        if item.einstein_a_s > 0.0 and 185.0 <= item.wavelength_nm <= 1700.0
    ]
    nist_outside_air = (
        convert_wavelength_medium(
            np.asarray([item.wavelength_nm for item in nist_outside_cr], dtype=np.float64) * 1.0e-9,
            source=WavelengthMedium.VACUUM,
            target=WavelengthMedium.AIR,
        )
        * 1.0e9
    )
    external_cr_overlaps = [
        (float(wavelength_nm), item.upper_level_id, item.lower_level_id)
        for wavelength_nm, item in zip(nist_outside_air, nist_outside_cr, strict=True)
    ]
    cr_rows = _cr_line_rows(
        cr_snapshot,
        cr_transitions,
        cr_populations,
        line_of_sight_m=0.1,
        photon_energy_convention="hc_over_tabulated_wavelength",
        overlap_threshold_nm=0.2,
        external_overlaps=external_cr_overlaps,
    )
    for row in sorted(cr_rows.values(), key=lambda item: item["wavelength_nm"]):
        computed_rows.append(
            [
                "computed_line_integrated_radiance",
                "ar_i_cr_ar03",
                "Ar I",
                row["transition"].transition_id,
                row["wavelength_nm"],
                row["wavelength_m"],
                row["wavelength_medium"],
                row["upper_level_id"],
                row["lower_level_id"],
                row["integrated_radiance_W_m2_sr"],
                "hc_over_tabulated_wavelength",
                row["source_snapshot_id"],
            ]
        )
    for row in sorted(
        cr_rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
    )[:15]:
        characteristic_rows.append(
            [
                "ar_i_cr",
                "Ar I",
                row["transition"].transition_id,
                row["wavelength_nm"],
                row["wavelength_m"],
                row["wavelength_medium"],
                row["wavelength_nm_vacuum"],
                row["wavelength_nm_air"],
                row["upper_level_id"],
                row["lower_level_id"],
                row["upper_energy_eV"],
                row["lower_energy_eV"],
                row["upper_degeneracy"],
                row["einstein_a_s"],
                row["integrated_radiance_W_m2_sr"],
                "isolated" if row["isolated"] else "blended",
                row["overlap_count"],
                0.2,
                "atomic_database_transition",
                row["source_snapshot_id"],
            ]
        )
    _write_csv(
        case_dir / "characteristic_lines.csv",
        [
            "family",
            "species",
            "transition_id",
            "wavelength_nm",
            "wavelength_m",
            "wavelength_medium",
            "wavelength_nm_vacuum",
            "wavelength_nm_air",
            "upper_level_id",
            "lower_level_id",
            "upper_energy_eV",
            "lower_energy_eV",
            "upper_degeneracy",
            "einstein_a_s",
            "integrated_radiance_W_m2_sr",
            "blend_status",
            "overlap_count",
            "overlap_window_nm",
            "identity_source",
            "source_snapshot_id",
        ],
        characteristic_rows,
    )
    _write_csv(
        case_dir / "computed_line_intensities.csv",
        [
            "table_type",
            "family",
            "species",
            "transition_id",
            "wavelength_nm",
            "wavelength_m",
            "wavelength_medium",
            "upper_level_id",
            "lower_level_id",
            "integrated_radiance_W_m2_sr",
            "photon_energy_convention",
            "source_snapshot_id",
        ],
        computed_rows,
    )

    # Excitation-temperature sensitivity for Ar I/Ar II isolated characteristic lines.
    ar_i_pair = _choose_isolated_ratio_pair(ar_i_rows)
    ar_ii_pair = _choose_isolated_ratio_pair(ar_ii_rows)
    ar_i_t_values = (0.8, 1.0, 1.2, 1.4)
    ar_ii_t_values = (1.4, 1.8, 2.2, 2.6)
    ratio_rows: list[list[Any]] = []
    sensitivity_rows: list[list[Any]] = []
    ar_i_sweep: dict[float, dict[str, float]] = {}
    ar_ii_sweep: dict[float, dict[str, float]] = {}
    ar_i_tracked = tuple(
        row["transition"].transition_id
        for row in sorted(
            ar_i_rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
        )[:8]
    )
    ar_ii_tracked = tuple(
        row["transition"].transition_id
        for row in sorted(
            ar_ii_rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
        )[:8]
    )
    ar_i_query = tuple(
        dict.fromkeys(
            (
                *ar_i_tracked,
                ar_i_pair[0]["transition"].transition_id,
                ar_i_pair[1]["transition"].transition_id,
            )
        )
    )
    ar_ii_query = tuple(
        dict.fromkeys(
            (
                *ar_ii_tracked,
                ar_ii_pair[0]["transition"].transition_id,
                ar_ii_pair[1]["transition"].transition_id,
            )
        )
    )
    for temperature in ar_i_t_values:
        ar_i_sweep[temperature] = _m1_line_radiances_at_temperature(
            snapshot_i,
            ar_i_query,
            total_upper_column_m2=1.0e15,
            excitation_temperature_eV=temperature,
        )
    for temperature in ar_ii_t_values:
        ar_ii_sweep[temperature] = _m1_line_radiances_at_temperature(
            snapshot_ii,
            ar_ii_query,
            total_upper_column_m2=1.0e15 * 0.05,
            excitation_temperature_eV=temperature,
        )
    for family, sweep, tracked, temperatures, pair in (
        ("ar_i_boltzmann", ar_i_sweep, ar_i_tracked, ar_i_t_values, ar_i_pair),
        ("ar_ii_independent", ar_ii_sweep, ar_ii_tracked, ar_ii_t_values, ar_ii_pair),
    ):
        first_id = pair[0]["transition"].transition_id
        second_id = pair[1]["transition"].transition_id
        ref_temp = temperatures[1]
        ref_ratio = sweep[ref_temp][first_id] / sweep[ref_temp][second_id]
        for temperature in temperatures:
            ratio = sweep[temperature][first_id] / sweep[temperature][second_id]
            ratio_rows.append(
                [
                    "line_intensity_ratio",
                    family,
                    f"{first_id}/{second_id}",
                    pair[0]["wavelength_nm"],
                    pair[1]["wavelength_nm"],
                    pair[0]["wavelength_m"],
                    pair[1]["wavelength_m"],
                    pair[0]["wavelength_medium"],
                    pair[1]["wavelength_medium"],
                    "excitation_temperature_eV",
                    temperature,
                    ratio,
                    ratio / ref_ratio,
                    "level_energy_difference",
                ]
            )
        ratio_log_sensitivity = math.log(
            (sweep[temperatures[3]][first_id] / sweep[temperatures[3]][second_id])
            / (sweep[temperatures[0]][first_id] / sweep[temperatures[0]][second_id])
        ) / math.log(temperatures[3] / temperatures[0])
        sensitivity_rows.append(
            [
                "line_ratio_log_sensitivity",
                family,
                first_id,
                pair[0]["wavelength_nm"],
                "excitation_temperature_eV",
                ratio_log_sensitivity,
                pair[1]["transition"].transition_id,
                pair[1]["wavelength_nm"],
            ]
        )
        for transition_id in tracked:
            row = next(
                item
                for item in (ar_i_rows if family == "ar_i_boltzmann" else ar_ii_rows).values()
                if item["transition"].transition_id == transition_id
            )
            line_sens = math.log(
                sweep[temperatures[3]][transition_id] / sweep[temperatures[0]][transition_id]
            ) / math.log(temperatures[3] / temperatures[0])
            sensitivity_rows.append(
                [
                    "line_log_sensitivity",
                    family,
                    transition_id,
                    row["wavelength_nm"],
                    "excitation_temperature_eV",
                    line_sens,
                    None,
                    None,
                ]
            )
    # CR Te/ne sensitivity using AR-05 condition archives.
    cr_pair = _choose_isolated_ratio_pair(cr_rows, top_n=8)
    cr_pair_ids = (
        cr_pair[0]["transition"].transition_id,
        cr_pair[1]["transition"].transition_id,
    )
    cr_tracked = tuple(
        row["transition"].transition_id
        for row in sorted(
            cr_rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
        )[:8]
    )
    ar05_dir = cases_root / "AR-05"
    te_values = (1.5, 2.0, 2.5, 3.0)
    ne_values = (1.0e15, 3.0e15, 1.0e16, 3.0e16)
    te_sweep: dict[float, dict[str, float]] = {}
    ne_sweep: dict[float, dict[str, float]] = {}
    for temperature in te_values:
        summary = json.loads(
            (ar05_dir / f"te-{temperature:.2f}" / "summary.json").read_text(encoding="utf-8")
        )
        te_sweep[temperature] = _cr_line_radiances(
            cr_snapshot,
            cr_transitions,
            summary["kinetics_diagnostics"]["population_by_state_m3"],
            line_of_sight_m=0.1,
            photon_energy_convention="hc_over_tabulated_wavelength",
            transition_ids=tuple(dict.fromkeys((*cr_tracked, *cr_pair_ids))),
        )
    for density in ne_values:
        summary = json.loads(
            (ar05_dir / f"ne-{density:.2e}" / "summary.json").read_text(encoding="utf-8")
        )
        ne_sweep[density] = _cr_line_radiances(
            cr_snapshot,
            cr_transitions,
            summary["kinetics_diagnostics"]["population_by_state_m3"],
            line_of_sight_m=0.1,
            photon_energy_convention="hc_over_tabulated_wavelength",
            transition_ids=tuple(dict.fromkeys((*cr_tracked, *cr_pair_ids))),
        )
    for axis_name, sweep, values in (
        ("electron_temperature_eV", te_sweep, te_values),
        ("electron_density_m3", ne_sweep, ne_values),
    ):
        first_id, second_id = cr_pair_ids
        ref_value = values[2]
        ref_ratio = sweep[ref_value][first_id] / sweep[ref_value][second_id]
        for parameter_value in values:
            ratio = sweep[parameter_value][first_id] / sweep[parameter_value][second_id]
            ratio_rows.append(
                [
                    "line_intensity_ratio",
                    "ar_i_cr",
                    f"{first_id}/{second_id}",
                    cr_pair[0]["wavelength_nm"],
                    cr_pair[1]["wavelength_nm"],
                    cr_pair[0]["wavelength_m"],
                    cr_pair[1]["wavelength_m"],
                    cr_pair[0]["wavelength_medium"],
                    cr_pair[1]["wavelength_medium"],
                    axis_name,
                    parameter_value,
                    ratio,
                    ratio / ref_ratio,
                    "hc_over_tabulated_wavelength",
                ]
            )
        ratio_log_sensitivity = math.log(
            (sweep[values[3]][first_id] / sweep[values[3]][second_id])
            / (sweep[values[0]][first_id] / sweep[values[0]][second_id])
        ) / math.log(values[3] / values[0])
        sensitivity_rows.append(
            [
                "line_ratio_log_sensitivity",
                "ar_i_cr",
                first_id,
                cr_pair[0]["wavelength_nm"],
                axis_name,
                ratio_log_sensitivity,
                second_id,
                cr_pair[1]["wavelength_nm"],
            ]
        )
        for transition_id in cr_tracked:
            row = next(
                item
                for item in cr_rows.values()
                if item["transition"].transition_id == transition_id
            )
            line_sens = math.log(
                sweep[values[3]][transition_id] / sweep[values[0]][transition_id]
            ) / math.log(values[3] / values[0])
            sensitivity_rows.append(
                [
                    "line_log_sensitivity",
                    "ar_i_cr",
                    transition_id,
                    row["wavelength_nm"],
                    axis_name,
                    line_sens,
                    None,
                    None,
                ]
            )
    # Self-absorption impact from AR-06 and HiPIMS attenuation from AR-09.
    with np.load(cases_root / "AR-06" / "spectrum.npz", allow_pickle=False) as data:
        w06 = np.asarray(data["wavelength_nm"], dtype=np.float64)
        slab_intrinsic = np.asarray(data["slab_intrinsic_W_m2_sr_nm"], dtype=np.float64)
        slab_emergent = np.asarray(data["slab_emergent_W_m2_sr_nm"], dtype=np.float64)
    air_transitions = _read_csv_rows(cases_root / "AR-06" / "slab" / "atomic_transitions.csv")
    air_rows = [row for row in air_transitions if row["species"] == "Ar I"]
    attenuation_candidates = []
    for index, row in enumerate(air_rows):
        center = float(row["wavelength_nm"])
        overlaps = sum(
            abs(float(other["wavelength_nm"]) - center) < 0.1
            for other_index, other in enumerate(air_rows)
            if other_index != index
        )
        if overlaps:
            continue
        intrinsic_integral = _integrate_window(w06, slab_intrinsic, center, 0.15)
        emergent_integral = _integrate_window(w06, slab_emergent, center, 0.15)
        if intrinsic_integral <= 0.0:
            continue
        attenuation_candidates.append(
            {
                "transition_id": row["transition_id"],
                "wavelength_nm": center,
                "intrinsic_integral_W_m2_sr": intrinsic_integral,
                "emergent_integral_W_m2_sr": emergent_integral,
                "attenuation_fraction": 1.0 - emergent_integral / intrinsic_integral,
            }
        )
    attenuation_candidates.sort(key=lambda item: item["intrinsic_integral_W_m2_sr"], reverse=True)
    self_absorption_rows = [
        [
            "self_absorption_line",
            "AR-06_DCMS_uniform_slab",
            item["transition_id"],
            item["wavelength_nm"],
            item["intrinsic_integral_W_m2_sr"],
            item["emergent_integral_W_m2_sr"],
            item["attenuation_fraction"],
        ]
        for item in attenuation_candidates[:5]
    ]
    # Instrument resolution/response effect on selected Ar I line ratio (AR-07).
    with np.load(cases_root / "AR-07" / "source" / "spectrum.npz", allow_pickle=False) as data:
        source_wl_nm = np.asarray(data["wavelength_nm"], dtype=np.float64)
        source_radiance_nm = np.asarray(data["emergent_W_m2_sr_nm"], dtype=np.float64)
    with np.load(cases_root / "AR-07" / "observation.npz", allow_pickle=False) as data:
        array_wl_nm = np.asarray(data["observation_axis_nm"], dtype=np.float64)
        array_counts = np.asarray(data["expected_observation"], dtype=np.float64)
    with np.load(cases_root / "AR-07" / "scanning-observation.npz", allow_pickle=False) as data:
        scan_wl_nm = np.asarray(data["observation_axis_nm"], dtype=np.float64)
        scan_counts = np.asarray(data["expected_observation"], dtype=np.float64)
    ar07_rows = _snapshot_transition_table(
        snapshot_i,
        total_upper_column_m2=1.0e15,
        excitation_temperature_eV=1.0,
        min_nm=740.0,
        max_nm=820.0,
        overlap_threshold_nm=0.5,
    )
    ar07_iso = sorted(
        (
            row
            for row in ar07_rows.values()
            if row["isolated"] and 748.5 <= row["wavelength_nm"] <= 810.5
        ),
        key=lambda item: item["integrated_radiance_W_m2_sr"],
        reverse=True,
    )
    if len(ar07_iso) < 2:
        raise ValueError("insufficient isolated Ar I lines in AR-07 instrument band")
    instrument_pair = (ar07_iso[0], ar07_iso[1])
    inst_centers = (instrument_pair[0]["wavelength_nm"], instrument_pair[1]["wavelength_nm"])
    instrument_window_half_nm = 1.0
    source_ratio = _integrate_window(
        source_wl_nm, source_radiance_nm, inst_centers[0], instrument_window_half_nm
    ) / _integrate_window(
        source_wl_nm, source_radiance_nm, inst_centers[1], instrument_window_half_nm
    )
    array_ratio = _integrate_window(
        array_wl_nm, array_counts, inst_centers[0], instrument_window_half_nm
    ) / _integrate_window(array_wl_nm, array_counts, inst_centers[1], instrument_window_half_nm)
    scan_ratio = _integrate_window(
        scan_wl_nm, scan_counts, inst_centers[0], instrument_window_half_nm
    ) / _integrate_window(scan_wl_nm, scan_counts, inst_centers[1], instrument_window_half_nm)
    instrument_rows = [
        [
            "instrument_resolution_ratio",
            "AR-07_source_ideal",
            source_ratio,
            None,
            inst_centers[0],
            inst_centers[1],
        ],
        [
            "instrument_resolution_ratio",
            "AR-07_array_standard_v08",
            array_ratio,
            (array_ratio / source_ratio) - 1.0,
            inst_centers[0],
            inst_centers[1],
        ],
        [
            "instrument_resolution_ratio",
            "AR-07_scanning_sr430",
            scan_ratio,
            (scan_ratio / source_ratio) - 1.0,
            inst_centers[0],
            inst_centers[1],
        ],
    ]
    _write_csv(
        case_dir / "line_ratios.csv",
        [
            "table_type",
            "family",
            "ratio_id",
            "line1_wavelength_nm",
            "line2_wavelength_nm",
            "line1_wavelength_m",
            "line2_wavelength_m",
            "line1_wavelength_medium",
            "line2_wavelength_medium",
            "parameter",
            "parameter_value",
            "ratio",
            "normalized_to_reference",
            "photon_energy_convention",
        ],
        ratio_rows,
    )
    _write_csv(
        case_dir / "sensitivity.csv",
        [
            "table_type",
            "family",
            "line1_transition_id",
            "line1_wavelength_nm",
            "parameter",
            "log_sensitivity",
            "line2_transition_id",
            "line2_wavelength_nm",
        ],
        sensitivity_rows,
    )
    _write_csv(
        case_dir / "self_absorption_instrument.csv",
        [
            "table_type",
            "condition",
            "transition_id",
            "wavelength_nm",
            "intrinsic_integral_W_m2_sr",
            "emergent_integral_W_m2_sr",
            "attenuation_fraction",
        ],
        self_absorption_rows,
    )
    # Write a clean separate instrument effect file to keep table schemas unambiguous.
    _write_csv(
        case_dir / "instrument_peak_ratio_effects.csv",
        [
            "table_type",
            "condition",
            "ratio",
            "ratio_relative_change_vs_source",
            "line1_wavelength_nm",
            "line2_wavelength_nm",
        ],
        instrument_rows,
    )
    _write_json(
        case_dir / "config.json",
        {
            "case_id": "AR-LINE-01",
            "title": "Ar I/Ar II characteristic line analysis and diagnostic sensitivity",
            "identity_source": "atomic_database_transitions_only",
            "sampled_peak_attribution_used": False,
            "coordinate_medium_handling": (
                "Authoritative tabulated wavelengths and metre coordinates retained; "
                "cross-dataset overlap checks convert vacuum/air using the core "
                "standard-air dispersion helper and do not match by nearest sampled peak."
            ),
            "selection_rule": (
                "Rank actual NIST/CR transitions by authoritative computed integrated "
                "line radiance; mark 0.2 nm atomic overlaps as blended; ratio pairs use "
                "top isolated lines with maximum upper-energy separation."
            ),
            "assumptions": [
                "Ar I effective excitation temperature Boltzmann upper-column model",
                "Ar II independent prescribed upper-column population "
                "(not self-consistent ionization)",
                "15-state Maxwellian CR model for AR-03/AR-05",
                "All calculations are simulation-assumption / E2, not E4-E6",
            ],
            "sources": [
                "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
                "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
                "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml",
                "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml",
                "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
            ],
        },
    )
    summary = {
        "case_id": "AR-LINE-01",
        "status": "executed",
        "identity_source": "atomic_database_transitions_only",
        "sampled_peak_attribution_used": False,
        "characteristic_line_counts": {"Ar I": 15, "Ar II": 15, "Ar I CR": 15},
        "computed_line_table_rows": len(computed_rows),
        "ar_i_ratio_pair": {
            "line1_nm": ar_i_pair[0]["wavelength_nm"],
            "line2_nm": ar_i_pair[1]["wavelength_nm"],
            "line1_transition_id": ar_i_pair[0]["transition"].transition_id,
            "line2_transition_id": ar_i_pair[1]["transition"].transition_id,
            "ratio_at_1eV": ar_i_sweep[1.0][ar_i_pair[0]["transition"].transition_id]
            / ar_i_sweep[1.0][ar_i_pair[1]["transition"].transition_id],
            "temperatures_eV": list(ar_i_t_values),
        },
        "ar_ii_ratio_pair": {
            "line1_nm": ar_ii_pair[0]["wavelength_nm"],
            "line2_nm": ar_ii_pair[1]["wavelength_nm"],
            "line1_transition_id": ar_ii_pair[0]["transition"].transition_id,
            "line2_transition_id": ar_ii_pair[1]["transition"].transition_id,
            "ratio_at_1p8eV": ar_ii_sweep[1.8][ar_ii_pair[0]["transition"].transition_id]
            / ar_ii_sweep[1.8][ar_ii_pair[1]["transition"].transition_id],
            "temperatures_eV": list(ar_ii_t_values),
        },
        "cr_ratio_pair": {
            "line1_nm": cr_pair[0]["wavelength_nm"],
            "line2_nm": cr_pair[1]["wavelength_nm"],
            "line1_transition_id": cr_pair[0]["transition"].transition_id,
            "line2_transition_id": cr_pair[1]["transition"].transition_id,
            "ratio_at_te_2p5_ne_1e16": te_sweep[2.5][cr_pair[0]["transition"].transition_id]
            / te_sweep[2.5][cr_pair[1]["transition"].transition_id],
            "electron_temperatures_eV": list(te_values),
            "electron_densities_m3": list(ne_values),
        },
        "self_absorption": {
            "selected_lines": attenuation_candidates[:5],
            "dcms_max_line_attenuation_fraction": json.loads(
                (cases_root / "AR-06" / "summary.json").read_text(encoding="utf-8")
            )["max_line_attenuation_fraction"],
            "hipims_max_line_attenuation_fraction": json.loads(
                (cases_root / "AR-09" / "verified.json").read_text(encoding="utf-8")
            )["max_line_attenuation_fraction"],
            "metastable_density_assumption_dcms_m3": 5.0e16,
            "metastable_density_assumption_hipims_m3": 1.5e17,
        },
        "instrument_effect": {
            "line_pair_nm": list(inst_centers),
            "source_ratio": source_ratio,
            "array_ratio": array_ratio,
            "scanning_ratio": scan_ratio,
            "array_relative_change": (array_ratio / source_ratio) - 1.0,
            "scanning_relative_change": (scan_ratio / source_ratio) - 1.0,
        },
        "identifiability_conclusions": [
            (
                "Independent single-line intensity is degenerate between upper column "
                "density and excitation temperature; isolated line ratios with separated "
                "upper energies provide sensitivity to excitation temperature."
            ),
            (
                "Ar I CR line ratios respond to both electron temperature and electron "
                "density; multi-line/multi-condition analysis is required because the two "
                "parameters are correlated in single-ratio diagnostics."
            ),
            (
                "Ar II independent prescribed populations have no self-consistent Te/ne "
                "response; Ar II lines cannot identify ionization equilibrium or Te/ne "
                "without licensed Ar II kinetics."
            ),
            (
                "Metastable density and uniform-slab self-absorption suppress strong "
                "4s-related lines differently; optically thin assumptions bias line ratios "
                "and inferred populations."
            ),
            (
                "Instrument ILSF and coarse scanning sampling alter observed peak and "
                "line-ratio values; isolated lines and response-aware integration are "
                "required for diagnostic comparison."
            ),
        ],
        "evidence_boundary": {
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "evidence_level": "E2",
            "scientific_validation": "not_validated",
        },
    }
    _write_json(case_dir / "summary.json", summary)
    # Figure: characteristic line intensities and ratio sensitivity.
    figure = plt.figure(figsize=(5.9, 4.6))
    ax1 = figure.add_subplot(2, 1, 1)
    for family, rows in (
        ("Ar I Boltzmann", ar_i_rows),
        ("Ar II independent", ar_ii_rows),
        ("Ar I CR", cr_rows),
    ):
        values = sorted(rows.values(), key=lambda item: item["wavelength_nm"])
        ax1.semilogy(
            [item["wavelength_nm"] for item in values],
            [item["integrated_radiance_W_m2_sr"] for item in values],
            marker="o",
            markersize=2.5,
            linestyle="none",
            label=family,
        )
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"Integrated line radiance ($\mathrm{W\,m^{-2}\,sr^{-1}}$)")
    ax1.legend(fontsize=7)
    ax2 = figure.add_subplot(2, 1, 2)
    for family_prefix, sweep, temperatures, pair in (
        ("Ar I", ar_i_sweep, ar_i_t_values, ar_i_pair),
        ("Ar II", ar_ii_sweep, ar_ii_t_values, ar_ii_pair),
    ):
        first_id = pair[0]["transition"].transition_id
        second_id = pair[1]["transition"].transition_id
        family = f"{family_prefix} {pair[0]['wavelength_nm']:.1f}/{pair[1]['wavelength_nm']:.1f} nm"
        ax2.plot(
            temperatures,
            [sweep[item][first_id] / sweep[item][second_id] for item in temperatures],
            marker="o",
            markersize=3,
            linewidth=0.7,
            label=family,
        )
    ax2.set_xlabel(r"Excitation temperature $T_{\mathrm{exc}}$ (eV)")
    ax2.set_ylabel("Line intensity ratio")
    ax2.legend(fontsize=7)
    _save_plot(case_dir, figure, "characteristic_lines")
    known_transition_ids = {
        item.transition_id
        for snapshot in (snapshot_i, snapshot_ii, cr_snapshot)
        for item in snapshot.transitions
    }
    characteristic_transition_ids = {row[2] for row in characteristic_rows}
    verified = {
        "characteristic_lines_all_from_atomic_data": bool(
            characteristic_transition_ids <= known_transition_ids
            and {row[18] for row in characteristic_rows} == {"atomic_database_transition"}
        ),
        "sampled_peak_attribution_used": False,
        "computed_line_table_finite_positive": bool(
            all(
                math.isfinite(row["integrated_radiance_W_m2_sr"])
                and row["integrated_radiance_W_m2_sr"] > 0.0
                for rows in (ar_i_rows, ar_ii_rows, cr_rows)
                for row in rows.values()
            )
        ),
        "ratio_pairs_isolated": bool(
            ar_i_pair[0]["isolated"]
            and ar_i_pair[1]["isolated"]
            and ar_ii_pair[0]["isolated"]
            and ar_ii_pair[1]["isolated"]
            and cr_pair[0]["isolated"]
            and cr_pair[1]["isolated"]
        ),
        "line_ratio_rows": len(ratio_rows),
        "sensitivity_rows": len(sensitivity_rows),
        "self_absorption_lines": len(attenuation_candidates[:5]),
        "instrument_effect_ratio_finite": bool(
            all(math.isfinite(value) for value in (source_ratio, array_ratio, scan_ratio))
        ),
        "evidence_boundary": summary["evidence_boundary"],
    }
    _write_json(case_dir / "verified.json", verified)
    return {
        "case_id": "AR-LINE-01",
        "status": "executed",
        "files": sorted(
            path.relative_to(case_dir).as_posix() for path in case_dir.rglob("*") if path.is_file()
        ),
    }


def _write_atomic_review_checklist(
    output_directory: Path,
    snapshot_ii: Any,
) -> dict[str, Any]:
    repository = M2PublicSourceRepository.for_project_root(ROOT)
    loaded = repository.load_public_inputs()
    snapshot = loaded.atomic_loaded.snapshot
    _, provider, _ = TransientArSourceEngine(repository).get_provider()
    state_ids = provider.state_ids
    levels_by_id = {level.level_id: level for level in snapshot.levels}
    network_states = []
    for state_id in state_ids:
        if state_id == "ar-i-ground":
            network_states.append(
                {
                    "state_id": state_id,
                    "role": "model_ground_state",
                    "display_name": "Ar I ground state",
                    "energy_eV": 0.0,
                    "degeneracy": 1,
                    "in_atomic_snapshot": False,
                }
            )
        else:
            level = levels_by_id.get(state_id)
            network_states.append(
                {
                    "state_id": state_id,
                    "role": "atomic_level",
                    "display_name": None if level is None else level.display_name,
                    "energy_eV": None if level is None else float(level.energy_eV),
                    "degeneracy": None if level is None else int(level.degeneracy),
                    "in_atomic_snapshot": level is not None,
                }
            )
    state_set = set(state_ids)
    cr_lines = []
    for transition in sorted(
        (item for item in snapshot.transitions if item.upper_level_id in state_set),
        key=lambda item: item.wavelength_nm,
    ):
        cr_lines.append(
            {
                "transition_id": transition.transition_id,
                "upper_level_id": transition.upper_level_id,
                "lower_level_id": transition.lower_level_id,
                "wavelength_nm": transition.wavelength_nm,
                "wavelength_medium": transition.wavelength_medium.value,
                "einstein_a_s": transition.einstein_a_s,
                "probability_reference": transition.transition_probability_reference,
                "line_reference": transition.line_reference,
                "source_id": transition.source_id,
                "mapping_status": "machine_matched_to_15_state_network_pending_human_review",
            }
        )
    ar_ii_rows = _snapshot_transition_table(
        snapshot_ii,
        total_upper_column_m2=1.0e15 * 0.05,
        excitation_temperature_eV=1.8,
    )
    core_ar_ii = []
    for row in sorted(
        ar_ii_rows.values(), key=lambda item: item["integrated_radiance_W_m2_sr"], reverse=True
    )[:20]:
        core_ar_ii.append(
            {
                "transition_id": row["transition"].transition_id,
                "wavelength_nm": row["wavelength_nm"],
                "wavelength_medium": row["wavelength_medium"],
                "upper_level_id": row["upper_level_id"],
                "lower_level_id": row["lower_level_id"],
                "einstein_a_s": row["einstein_a_s"],
                "integrated_radiance_W_m2_sr": row["integrated_radiance_W_m2_sr"],
                "isolated": row["isolated"],
                "overlap_count": row["overlap_count"],
                "source_id": row["transition"].source_id,
                "source_snapshot_id": row["source_snapshot_id"],
            }
        )
    puech_processes = []
    for item in loaded.ground_mapped:
        puech_processes.append(
            {
                "process_id": item.process_id,
                "target": item.lxcat_target,
                "threshold_eV": float(item.threshold_eV),
                "mapped_atomic_level_id": item.atomic_level_id,
                "energy_points": len(item.energy_eV),
                "cross_section_points": len(item.cross_section_m2),
                "process_group": item.process_group,
            }
        )
    stepwise_processes = []
    for item in loaded.stepwise_mapped:
        process = item.process
        stepwise_processes.append(
            {
                "process_id": process.process_id,
                "target": process.target,
                "threshold_eV": float(process.threshold_eV),
                "lower_level_id": item.lower_level_id,
                "upper_level_id": item.upper_level_id,
                "lower_paschen": item.lower_paschen,
                "upper_paschen": item.upper_paschen,
                "atomic_gap_eV": float(item.atomic_gap_eV),
                "threshold_minus_atomic_gap_eV": float(item.threshold_minus_atomic_gap_eV),
                "threshold_interval_supported": bool(item.threshold_interval_supported),
                "energy_points": len(process.energy_eV),
                "cross_section_points": len(process.cross_section_m2),
            }
        )
    mixing_processes = []
    for item in loaded.mixing_mapped:
        process = item.process
        mixing_processes.append(
            {
                "process_id": process.process_id,
                "target": process.target,
                "threshold_eV": float(process.threshold_eV),
                "lower_level_id": item.lower_level_id,
                "upper_level_id": item.upper_level_id,
                "lower_paschen": item.lower_paschen,
                "upper_paschen": item.upper_paschen,
                "atomic_gap_eV": float(item.atomic_gap_eV),
                "threshold_minus_atomic_gap_eV": float(item.threshold_minus_atomic_gap_eV),
                "threshold_interval_supported": bool(item.threshold_interval_supported),
                "energy_points": len(process.energy_eV),
                "cross_section_points": len(process.cross_section_m2),
            }
        )
    payload = {
        "schema_version": "ar-atomic-data-review-checklist/1",
        "protocol_id": "AR-CORE-ATOMIC-REVIEW-01",
        "overall_review_status": "HUMAN_SCIENTIFIC_REVIEW_PENDING",
        "non_upgrade_rule": (
            "Machine integrity checks and mapping records do not constitute human "
            "scientific approval; no dataset is automatically upgraded to approved status."
        ),
        "review_dimensions": {
            "data_integrity": {
                "status": "verified_by_sha256_and_manifest_schema",
                "human_review_required": False,
            },
            "units_and_values": {
                "status": "pending_human_review",
                "human_review_required": True,
            },
            "level_and_process_mapping": {
                "status": "machine_mapping_pending_human_review",
                "human_review_required": True,
            },
            "scientific_applicability": {
                "status": "pending_human_review",
                "human_review_required": True,
            },
            "human_scientific_approval": {
                "status": "not_granted",
                "human_review_required": True,
            },
        },
        "fifteen_state_network": {
            "state_count": len(state_ids),
            "atomic_snapshot_level_count": len(snapshot.levels),
            "states": network_states,
            "review_status": "mapping_pending_human_review",
        },
        "cr_29_line_inventory": {
            "line_count": len(cr_lines),
            "lines": cr_lines,
            "review_status": "atomic_identity_checked_mapping_pending_human_review",
        },
        "core_ar_ii_lines": {
            "selection_rule": (
                "Top 20 Ar II transitions by authoritative integrated radiance at the "
                "AR-02 independent-prescribed reference condition (1.8 eV, 5e13 m^-2)."
            ),
            "line_count": len(core_ar_ii),
            "lines": core_ar_ii,
            "review_status": "machine_ranked_pending_human_review",
        },
        "puech_ground_excitation": {
            "mapped_process_count": len(puech_processes),
            "processes": puech_processes,
            "review_status": "downloaded_parsed_mapping_pending_human_review",
        },
        "ngfsrdw_stage157_stepwise": {
            "mapped_process_count": len(stepwise_processes),
            "processes": stepwise_processes,
            "review_status": "unreviewed",
            "human_review_granted": False,
            "threshold_model_physically_validated": False,
        },
        "ngfsrdw_stage158_mixing": {
            "mapped_process_count": len(mixing_processes),
            "processes": mixing_processes,
            "review_status": "unreviewed",
            "human_review_granted": False,
            "threshold_model_physically_validated": False,
        },
        "source_bindings": [
            {"role": binding.role, "path": binding.path, "sha256": binding.sha256}
            for binding in loaded.source_bindings
        ],
        "signoff": {
            "data_integrity_verified": True,
            "units_and_values_status": "pending_human_review",
            "level_process_mapping_status": "machine_mapping_pending_human_review",
            "scientific_applicability_status": "pending_human_review",
            "human_scientific_approval": "not_granted",
        },
        "signoff_template": {
            "reviewer_name": None,
            "review_date": None,
            "units_and_values_decision": None,
            "level_process_mapping_decision": None,
            "scientific_applicability_decision": None,
            "human_scientific_approval": "not_granted",
            "notes": None,
        },
    }
    _write_json(output_directory / "atomic-data-review-checklist.json", payload)
    return payload


def _experimental_preparation_status() -> dict[str, Any]:
    candidate_paths: list[str] = []
    markers = ("spectro", "experiment", "exp_ar", "exp-ar", "hipims", "dcms")
    for relative_root in ("data/raw", "data/processed", "data/calibration"):
        root = ROOT / relative_root
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            name = path.name.lower()
            if any(marker in name for marker in markers):
                candidate_paths.append(path.relative_to(ROOT).as_posix())
    found = bool(candidate_paths)
    return {
        "schema_version": "ar-exp-01-preparation/1",
        "protocol_id": "AR-EXP-01",
        "status": "BLOCKED_MISSING_EXPERIMENTAL_DATA"
        if not found
        else "CANDIDATE_DATA_NEEDS_INTAKE_REVIEW",
        "local_real_experimental_data_found": found,
        "candidate_local_paths": candidate_paths,
        "planned_band_nm": [745.0, 815.0],
        "planned_comparison_band_reason": (
            "Ar I 4p-4s isolated lines in the 745-815 nm array/scanning window "
            "(AR-01/AR-07/AR-LINE-01); replace with the actual experimental band when provided."
        ),
        "comparison_metrics": [
            "wavelength residual",
            "relative intensity",
            "isolated line intensity ratio",
            "theoretical-observational residual",
        ],
        "preparation_workflow_entrypoints": [
            "src/arspectwin/simulate/research_preparation.py::load_research_preparation_package",
            "src/arspectwin/simulate/research_workflow.py::run_research_workflow",
            "GET /api/experiment/status (read-only intake boundary)",
            "POST /api/experiment/inspect-intake (read-only intake boundary)",
        ],
        "required_inputs": [
            "raw pure-Ar spectrum with original acquisition metadata and hash",
            "wavelength calibration and uncertainty",
            "relative response and instrument configuration",
            "background/dark and exposure/time-window record",
            "discharge operating conditions and provenance",
            "license/use-rights review by responsible researcher",
        ],
        "reuse_plan": [
            "spectro-acq: retain raw acquisition and instrument metadata",
            "spectra-platform: standardized read-only spectrum and provenance",
            "ArSpecTwin research_preparation.load_research_preparation_package",
            "ArSpecTwin research_workflow.run_research_workflow with explicit blocking",
        ],
        "acceptance_boundary": (
            "Experimental comparison is blocked until authorized real data and calibration "
            "are provided; no fabricated experimental result is produced."
        ),
        "EXP-AR-v1.0.0": "PAUSED / BLOCKED",
        "experimental_validation": False,
        "scientific_validation": "not_validated",
    }


def _build_atlas(
    output_directory: Path,
    cases_root: Path,
    plot_gap_checks: list[dict[str, Any]],
) -> dict[str, Any]:
    atlas_dir = output_directory / "atlas"
    atlas_dir.mkdir(parents=True, exist_ok=True)
    figures: list[dict[str, Any]] = []

    def save_atlas_figure(
        stem: str,
        figure: Any,
        *,
        title: str,
        caption: str,
        units: str,
        sources: list[str],
    ) -> None:
        axis_labels = [
            {"xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel()}
            for ax in figure.axes
            if ax.get_xlabel() or ax.get_ylabel()
        ]
        files = _save_plot(atlas_dir, figure, stem)
        figures.append(
            {
                "id": stem,
                "title": title,
                "caption": caption,
                "units": units,
                "sources": sources,
                "axis_labels": axis_labels,
                "files": files,
                "reproduce_command": (
                    ".venv/Scripts/python.exe -m scripts.run_ar_scientific_closure <new_output_dir>"
                ),
            }
        )

    def load_spectrum(case_id: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        with np.load(cases_root / case_id / "spectrum.npz", allow_pickle=False) as data:
            if "wavelength_m" in data:
                wavelength_nm = np.asarray(data["wavelength_m"], dtype=np.float64) * 1.0e9
            else:
                wavelength_nm = np.asarray(data["wavelength_nm"], dtype=np.float64)
            intrinsic = np.asarray(data["intrinsic_W_m2_sr_nm"], dtype=np.float64)
            emergent = np.asarray(data["emergent_W_m2_sr_nm"], dtype=np.float64)
        return wavelength_nm, intrinsic, emergent

    # 1. Ar I / Ar II line attribution.
    w01, _, e01 = load_spectrum("AR-01")
    w02, _, e02 = load_spectrum("AR-02")
    characteristic_rows = _read_csv_rows(cases_root / "AR-LINE-01" / "characteristic_lines.csv")
    figure = plt.figure(figsize=(5.9, 4.4))
    ax1 = figure.add_subplot(2, 1, 1)
    plot_gap_checks.append(
        {
            "plot": "atlas/01_ar_i_spectrum",
            **_plot_masked_spectrum(
                ax1, w01, e01, threshold=1e-6, gap_nm=0.5, color="#275D7F", linewidth=0.65
            ),
        }
    )
    ax1.set_xlim(200.0, 1100.0)
    ax1.set_ylabel(r"Ar I radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax1.set_xlabel("Wavelength (nm)")
    ax2 = figure.add_subplot(2, 1, 2)
    plot_gap_checks.append(
        {
            "plot": "atlas/01_ar_i_ar_ii_spectrum",
            **_plot_masked_spectrum(
                ax2, w02, e02, threshold=1e-6, gap_nm=0.5, color="#275D7F", linewidth=0.65
            ),
        }
    )
    atomic_candidates = sorted(
        (
            row
            for row in characteristic_rows
            if row["blend_status"] == "isolated"
            and row["family"] in ("ar_i_boltzmann", "ar_ii_independent")
        ),
        key=lambda row: float(row["integrated_radiance_W_m2_sr"]),
        reverse=True,
    )
    annotation_rows: list[tuple[float, str]] = []
    for row in atomic_candidates:
        center = float(row["wavelength_nm"])
        if any(abs(center - existing[0]) < 35.0 for existing in annotation_rows):
            continue
        annotation_rows.append((center, row["species"]))
        if len(annotation_rows) >= 4:
            break
    for index, (center, species) in enumerate(annotation_rows):
        window = np.abs(w02 - center) <= 0.1
        height = float(np.max(e02[window])) if np.any(window) else float(np.max(e02))
        x_text = min(max((center - 200.0) / 900.0 - 0.03, 0.03), 0.80)
        y_text = 0.92 if index % 2 == 0 else 0.78
        ax2.annotate(
            f"{species} {center:.1f} nm",
            xy=(center, height),
            xytext=(x_text, y_text),
            textcoords="axes fraction",
            fontsize=7,
            arrowprops={"arrowstyle": "-", "linewidth": 0.4, "color": "#686868"},
        )
    ax2.set_xlim(200.0, 1100.0)
    ax2.set_xlabel("Wavelength (nm)")
    ax2.set_ylabel(r"Ar I + Ar II radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    save_atlas_figure(
        "01_ar_i_ar_ii_line_attribution",
        figure,
        title="Ar I / Ar II 谱线归属",
        caption=(
            "Upper: AR-01 Ar I 200-1100 nm vacuum source. Lower: AR-02 independent Ar I + Ar II "
            "superposition; labels come from isolated atomic NIST transitions in "
            "AR-LINE-01/characteristic_lines.csv, not from nearest sampled-peak attribution; "
            "these are simulation-assumption spectra, not experimental validation."
        ),
        units="W m^-2 sr^-1 nm^-1 (wavelength in nm)",
        sources=[
            "cases/AR-01/spectrum.npz",
            "cases/AR-02/spectrum.npz",
            "cases/AR-02/atomic_transitions.csv",
            "cases/AR-LINE-01/characteristic_lines.csv",
        ],
    )

    # 2. Parameter sensitivity.
    ar04 = _read_csv_rows(cases_root / "AR-04" / "conditions.csv")
    ar05_te = _read_csv_rows(cases_root / "AR-05" / "te-conditions.csv")
    ar05_ne = _read_csv_rows(cases_root / "AR-05" / "ne-conditions.csv")
    figure = plt.figure(figsize=(5.9, 6.4))
    ax1 = figure.add_subplot(3, 1, 1)
    ax1.plot(
        [float(row["excitation_temperature_eV"]) for row in ar04],
        [float(row["source_peak_W_m2_sr_nm"]) for row in ar04],
        marker="o",
        markersize=3,
        color="#275D7F",
    )
    ax1.set_xlabel(r"Excitation temperature $T_{\mathrm{exc}}$ (eV)")
    ax1.set_ylabel(r"Peak radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax2 = figure.add_subplot(3, 1, 2)
    ax2.plot(
        [float(row["electron_temperature_eV"]) for row in ar05_te],
        [float(row["source_peak_W_m2_sr_nm"]) for row in ar05_te],
        marker="o",
        markersize=3,
        color="#A75425",
    )
    ax2.set_xlabel(r"Electron temperature $T_{\mathrm{e}}$ (eV)")
    ax2.set_ylabel(r"Peak radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax3 = figure.add_subplot(3, 1, 3)
    ax3.semilogx(
        [float(row["electron_density_m3"]) for row in ar05_ne],
        [float(row["source_peak_W_m2_sr_nm"]) for row in ar05_ne],
        marker="o",
        markersize=3,
        color="#686868",
    )
    ax3.set_xlabel(r"Electron density $n_{\mathrm{e}}$ ($\mathrm{m^{-3}}$)")
    ax3.set_ylabel(r"Peak radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    figure.subplots_adjust(hspace=0.62)
    save_atlas_figure(
        "02_parameter_sensitivity",
        figure,
        title="激发温度、电子温度与电子密度灵敏度",
        caption=(
            "Top: AR-04 Ar I excitation-temperature sweep. Middle/bottom: AR-05 15-state "
            "Maxwellian CR source peak versus electron temperature and density; sweeps are "
            "synthetic virtual-instrument datasets with leakage audits passed."
        ),
        units="Peak radiance W m^-2 sr^-1 nm^-1; temperatures eV; density m^-3",
        sources=[
            "cases/AR-04/conditions.csv",
            "cases/AR-05/te-conditions.csv",
            "cases/AR-05/ne-conditions.csv",
        ],
    )

    # 3. 15-state CR population.
    ar03_summary = json.loads((cases_root / "AR-03" / "summary.json").read_text(encoding="utf-8"))
    populations = ar03_summary["kinetics_diagnostics"]["population_by_state_m3"]
    atomic_levels = {
        level.level_id: level
        for level in M2PublicSourceRepository.for_project_root(ROOT)
        .load_public_inputs()
        .atomic_loaded.snapshot.levels
    }
    state_labels = []
    state_values = []
    for state_id, value in populations.items():
        state_values.append(float(value))
        if state_id == "ar-i-ground":
            state_labels.append("ground")
        else:
            level = atomic_levels.get(state_id)
            if level is None:
                state_labels.append(state_id.rsplit("-", 1)[-1])
            else:
                orbital = "4s" if "4s" in (level.display_name or "") else "4p"
                term = getattr(level, "term", "") or ""
                j_value = getattr(level, "j_value", "") or ""
                state_labels.append(f"{orbital} {term} J={j_value}".strip())
    figure = plt.figure(figsize=(5.9, 3.4))
    ax = figure.add_subplot(1, 1, 1)
    indices = np.arange(len(state_values))
    ax.bar(indices, state_values, color="#275D7F", width=0.65)
    ax.set_yscale("log")
    ax.set_xticks(indices, state_labels, rotation=55, ha="right", fontsize=7)
    ax.set_ylabel(r"Population density ($\mathrm{m^{-3}}$)")
    ax.set_xlabel("Ar I state")
    save_atlas_figure(
        "03_cr_population",
        figure,
        title="15 态 Ar I CR 稳态布居",
        caption=(
            "AR-03 15-state Maxwellian steady CR population at Te=2.5 eV, ne=1e16 m^-3, "
            "n_Ar=1e21 m^-3; state labels from the local M2 candidate atomic snapshot; "
            "simulation-assumption-only E2 result."
        ),
        units="Population density m^-3 (log scale)",
        sources=[
            "cases/AR-03/summary.json",
            "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml",
        ],
    )

    # 4. Broadening / self-absorption.
    with np.load(cases_root / "AR-06" / "spectrum.npz", allow_pickle=False) as data:
        w06 = np.asarray(data["wavelength_nm"], dtype=np.float64)
        i06 = np.asarray(data["slab_intrinsic_W_m2_sr_nm"], dtype=np.float64)
        e06 = np.asarray(data["slab_emergent_W_m2_sr_nm"], dtype=np.float64)
    attenuation = np.where(
        i06 > max(float(np.max(i06)) * 1e-3, 1e-30),
        1.0 - e06 / np.maximum(i06, 1e-30),
        np.nan,
    )
    figure = plt.figure(figsize=(5.9, 4.4))
    ax1 = figure.add_subplot(2, 1, 1)
    for name, values, color, line_label in (
        ("atlas/04_slab_intrinsic", i06, "#686868", "thin intrinsic"),
        ("atlas/04_slab_emergent", e06, "#275D7F", "slab emergent"),
    ):
        plot_gap_checks.append(
            {
                "plot": name,
                **_plot_masked_spectrum(
                    ax1,
                    w06,
                    values,
                    threshold=max(float(np.max(i06)) * 1e-5, 1e-30),
                    gap_nm=0.5,
                    label=line_label,
                    color=color,
                    linewidth=0.65,
                ),
            }
        )
    ax1.set_xlim(200.0, 1100.0)
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax1.legend()
    ax2 = figure.add_subplot(2, 1, 2)
    y_attenuation = np.where(np.isfinite(attenuation), attenuation, np.nan)
    ax2.plot(w06, y_attenuation, color="#A75425", linewidth=0.55)
    ax2.set_xlim(200.0, 1100.0)
    ax2.set_ylim(-0.02, max(0.05, float(np.nanmax(attenuation)) * 1.05))
    ax2.set_xlabel("Wavelength (nm)")
    ax2.set_ylabel("Line attenuation fraction")
    save_atlas_figure(
        "04_broadening_self_absorption",
        figure,
        title="展宽与均匀平板自吸收",
        caption=(
            "AR-06 DCMS simulation-assumption uniform-slab model with explicit 4s metastable "
            "override versus optically thin intrinsic spectrum; lower panel shows fractional "
            "attenuation where intrinsic signal exceeds 1e-3 of peak."
        ),
        units="W m^-2 sr^-1 nm^-1; attenuation dimensionless",
        sources=[
            "cases/AR-06/spectrum.npz",
            "cases/AR-06/slab/summary.json",
            "cases/AR-06/thin/summary.json",
        ],
    )

    # 5. DCMS / HiPIMS conditions.
    w09, i09, e09 = load_spectrum("AR-09")
    figure = plt.figure(figsize=(5.9, 4.4))
    ax1 = figure.add_subplot(2, 1, 1)
    plot_gap_checks.append(
        {
            "plot": "atlas/05_dcms",
            **_plot_masked_spectrum(
                ax1,
                w06,
                e06,
                threshold=max(float(np.max(i06)) * 1e-5, 1e-30),
                gap_nm=0.5,
                color="#275D7F",
                linewidth=0.65,
            ),
        }
    )
    ax1.set_xlim(200.0, 1100.0)
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"DCMS emergent ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax2 = figure.add_subplot(2, 1, 2)
    plot_gap_checks.append(
        {
            "plot": "atlas/05_hipims",
            **_plot_masked_spectrum(
                ax2,
                w09,
                e09,
                threshold=max(float(np.max(i09)) * 1e-5, 1e-30),
                gap_nm=0.5,
                color="#A75425",
                linewidth=0.65,
            ),
        }
    )
    ax2.set_xlim(200.0, 1100.0)
    ax2.set_xlabel("Wavelength (nm)")
    ax2.set_ylabel(r"HiPIMS emergent ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    save_atlas_figure(
        "05_dcms_hipims_conditions",
        figure,
        title="DCMS 与 HiPIMS 模拟工况",
        caption=(
            "AR-06 DCMS and AR-09 HiPIMS 200-1100 nm air-medium simulated conditions with "
            "uniform-slab self-absorption assumptions; both are simulation-assumption-only "
            "and do not represent calibrated discharge predictions."
        ),
        units="W m^-2 sr^-1 nm^-1",
        sources=["cases/AR-06/spectrum.npz", "cases/AR-09/spectrum.npz"],
    )

    # 6. Time-resolved spectra.
    with np.load(cases_root / "AR-08" / "transient-evolution.npz", allow_pickle=False) as data:
        times = np.asarray(data["time_s"], dtype=np.float64)
        wavelength_nm = np.asarray(data["wavelength_nm"], dtype=np.float64)
        cube = np.asarray(data["spectral_density_W_m2_sr_m"], dtype=np.float64)
        integrated = np.asarray(data["integrated_radiance_W_m2_sr"], dtype=np.float64)
    cube_per_nm = cube * 1.0e-9
    figure = plt.figure(figsize=(5.9, 4.6))
    ax1 = figure.add_subplot(2, 1, 1)
    mesh = ax1.pcolormesh(
        wavelength_nm,
        times * 1.0e6,
        np.log10(np.maximum(cube_per_nm, 1.0e-12)),
        shading="auto",
        cmap="viridis",
        rasterized=True,
    )
    colorbar = figure.colorbar(mesh, ax=ax1, pad=0.02)
    colorbar.set_label(r"$\log_{10}$ radiance (W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)")
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"Time ($\mu$s)")
    ax2 = figure.add_subplot(2, 1, 2)
    ax2.plot(times * 1.0e6, integrated, color="#275D7F", linewidth=0.8)
    ax2.axvline(18.0, color="#A75425", linestyle="--", linewidth=0.7)
    ax2.set_xlabel(r"Time ($\mu$s)")
    ax2.set_ylabel(r"Integrated radiance ($\mathrm{W\,m^{-2}\,sr^{-1}}$)")
    save_atlas_figure(
        "06_time_resolved_spectra",
        figure,
        title="脉冲激发与余辉时间分辨光谱",
        caption=(
            "AR-08 15-state transient CR 744-756 nm spectrum cube (top) and integrated "
            "radiance time trace with 18 us pulse marker (bottom); ground-initialized "
            "simulation-assumption calculation, missing wall/quenching and coupled Ar II kinetics."
        ),
        units="W m^-2 sr^-1 nm^-1; time us; integrated radiance W m^-2 sr^-1",
        sources=["cases/AR-08/transient-evolution.npz", "cases/AR-08/summary.json"],
    )

    readme_lines = [
        "# Ar 科研计算图集（Ar Scientific Closure II）",
        "",
        "本图集由 `scripts/run_ar_scientific_closure.py` 基于 AR-01–AR-09 权威运行产物生成；"
        "所有数据为模拟假设/本阶段数值验证，不是实验验证（E4–E6 未宣称）。",
        "",
        "复现命令（选择尚不存在的新输出目录）：",
        "",
        "```powershell",
        ".venv/Scripts/python.exe -m scripts.run_ar_scientific_closure <新输出目录>",
        "```",
        "",
    ]
    for entry in figures:
        readme_lines.extend(
            [
                f"## {entry['id']} — {entry['title']}",
                "",
                f"- 图注：{entry['caption']}",
                f"- 单位：{entry['units']}",
                f"- 来源：{', '.join(f'`{item}`' for item in entry['sources'])}",
                f"- 文件：{', '.join(f'`atlas/{name}`' for name in entry['files'])}",
                f"- 复现：`{entry['reproduce_command']}`",
                "",
            ]
        )
    _write_text(atlas_dir / "README.md", "\n".join(readme_lines))
    spacing_nm = np.diff(wavelength_nm)
    source_paths = [source for entry in figures for source in entry["sources"]]
    sources_exist = all(
        (output_directory / source).is_file() or (ROOT / source).is_file()
        for source in source_paths
    )
    atlas_verification = {
        "ar08_time_resolved_physical_coordinate": {
            "wavelength_min_nm": float(wavelength_nm[0]),
            "wavelength_max_nm": float(wavelength_nm[-1]),
            "spacing_min_nm": float(np.min(spacing_nm)),
            "spacing_max_nm": float(np.max(spacing_nm)),
            "spacing_max_over_min": float(np.max(spacing_nm) / np.min(spacing_nm)),
            "nonuniform_grid": True,
            "plot_method": "pcolormesh_with_physical_wavelength_coordinates_rasterized",
        },
        "line_attribution_source": "atomic_database_transitions_only",
        "line_attribution_rows_from_atomic_characteristic_file": len(characteristic_rows),
        "line_attribution_all_atomic_database": all(
            row.get("identity_source") == "atomic_database_transition"
            for row in characteristic_rows
        ),
        "nearest_sampled_peak_attribution_used": False,
        "units_declared_for_all_figures": all(bool(entry["units"]) for entry in figures),
        "all_figures_have_x_and_y_axis_labels": all(
            any(item["xlabel"] for item in entry["axis_labels"])
            and any(item["ylabel"] for item in entry["axis_labels"])
            for entry in figures
        ),
        "captions_declared_for_all_figures": all(bool(entry["caption"]) for entry in figures),
        "all_declared_sources_exist": sources_exist,
        "figure_count": len(figures),
    }
    atlas_manifest = {
        "schema_version": "ar-scientific-closure-atlas/2",
        "figures": figures,
        "verification": atlas_verification,
        "readme": "atlas/README.md",
    }
    _write_json(atlas_dir / "atlas.json", atlas_manifest)
    return atlas_manifest


def _run_all_impl(output_directory: Path) -> dict[str, Any]:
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
    plot_gap_checks: list[dict[str, Any]] = []
    case_summaries: list[dict[str, Any]] = []
    started_at = datetime.now(UTC)
    started_perf = time.perf_counter()

    def record(name: str, passed: bool, details: dict[str, Any]) -> None:
        checks.append({"name": name, "passed": bool(passed), "details": details})

    readiness = _readiness(svc)
    _write_json(output_directory / "data-readiness.json", readiness)
    record(
        "data_readiness_local_ar_manifests",
        bool(
            readiness["all_manifest_raw_hashes_verified"]
            and readiness.get("m2_public_inputs_verification", {}).get("verified")
        ),
        {
            "required_manifest_count": readiness["required_manifest_count"],
            "verified_manifest_count": readiness["verified_manifest_count"],
            "required_raw_file_count": readiness["required_raw_file_count"],
            "verified_raw_file_count": readiness["verified_raw_file_count"],
            "failed_manifest_names": readiness["failed_manifest_names"],
            "m2_public_inputs_verification": readiness.get("m2_public_inputs_verification"),
            "ngfsrdw_included": [
                entry["name"]
                for entry in readiness["manifests"]
                if entry["name"].startswith("ngfsrdw_")
            ],
        },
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
    plot_gap_checks.append(
        {
            "plot": "AR-01/spectrum",
            **_plot_masked_spectrum(
                ax, w01, e01, threshold=1e-6, gap_nm=0.5, color="#275D7F", linewidth=0.65
            ),
        }
    )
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
    plot_gap_checks.append(
        {
            "plot": "AR-02/spectrum",
            **_plot_masked_spectrum(
                ax, w02, e02, threshold=1e-6, gap_nm=0.5, color="#275D7F", linewidth=0.65
            ),
        }
    )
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
    independent03 = _independent_cr_steady_reference(spec03)
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    plot_gap_checks.append(
        {
            "plot": "AR-03/spectrum",
            **_plot_masked_spectrum(
                ax, w03, e03, threshold=1e-6, gap_nm=0.25, color="#275D7F", linewidth=0.65
            ),
        }
    )
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel(r"Spectral radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax.set_xlim(650.0, 950.0)
    _save_plot(ar03_dir, figure)
    _write_json(
        ar03_dir / "verified.json",
        {
            "spectrum_basics": basics03,
            "kinetics_diagnostics": kinetics03,
            "independent_cr_steady_reference": independent03,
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
        "AR-03_independent_cr_steady_population_reference",
        bool(
            independent03["reference_population_finite_nonnegative"]
            and independent03["state_count"] == 15
            and independent03["matrix_matches_authoritative_max_abs"] < 1.0e-12
            and independent03["svd_relative_residual"] < 1.0e-11
            and independent03["column_conservation_error"] < 1.0e-6
            and independent03["max_relative_population_difference_vs_production"] < 1.0e-8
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
                    [
                        index,
                        temperature,
                        f"{float(wl):.17g}",
                        _nm_coordinate_text(float(wl)),
                        f"{float(val):.17g}",
                    ]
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
                    writer.writerow(
                        [
                            index,
                            value,
                            f"{float(x):.17g}",
                            _nm_coordinate_text(float(x)),
                            f"{float(y):.17g}",
                        ]
                    )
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
        wavelength_m=w06 * _NM,
        wavelength_nm=w06,
        slab_intrinsic_W_m2_sr_nm=i06_slab,
        slab_emergent_W_m2_sr_nm=e06_slab,
        thin_intrinsic_W_m2_sr_nm=i06_thin,
        thin_emergent_W_m2_sr_nm=e06_thin,
    )
    _write_csv(
        ar06_dir / "spectrum.csv",
        [
            "wavelength_m",
            "wavelength_nm",
            "slab_intrinsic",
            "slab_emergent",
            "thin_intrinsic",
            "thin_emergent",
        ],
        [
            [
                float(w) * _NM,
                _nm_coordinate_text(float(w) * _NM),
                float(a),
                float(b),
                float(c),
                float(d),
            ]
            for w, a, b, c, d in zip(w06, i06_slab, e06_slab, i06_thin, e06_thin, strict=True)
        ],
    )
    figure = plt.figure(figsize=(5.9, 3.2))
    ax = figure.add_subplot(1, 1, 1)
    threshold06 = max(float(np.max(i06_slab)) * 1e-5, 1e-30)
    for name, values, color, line_label in (
        ("AR-06/intrinsic", i06_slab, "#686868", "thin intrinsic"),
        ("AR-06/emergent", e06_slab, "#275D7F", "slab emergent"),
    ):
        plot_gap_checks.append(
            {
                "plot": name,
                **_plot_masked_spectrum(
                    ax,
                    w06,
                    values,
                    threshold=threshold06,
                    gap_nm=0.5,
                    label=line_label,
                    color=color,
                    linewidth=0.65,
                ),
            }
        )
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
            "evidence_level": s06_slab["evidence_level"],
            "simulation_assumption_only": True,
            "experimental_validation": False,
            "slab_run_id": s06_slab["run_id"],
            "thin_run_id": s06_thin["run_id"],
            "max_line_attenuation_fraction": max_attenuation,
            "slab_emergent_leq_intrinsic": slab_le_intrinsic,
            "thin_emergent_vs_intrinsic_max_abs": thin_emergent_vs_intrinsic,
            "slab_peak_intrinsic": float(np.max(i06_slab)),
            "slab_peak_emergent": float(np.max(e06_slab)),
            "grid_points": int(w06.size),
            "slab_review_status": s06_slab["review_status"],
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
        ["channel", "wavelength_m", "wavelength_nm", "expected_counts"],
        [
            [
                index + 1,
                float(w) * _NM,
                _nm_coordinate_text(float(w) * _NM),
                float(c),
            ]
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
        ["channel", "wavelength_m", "wavelength_nm", "expected_counts"],
        [
            [
                index + 1,
                float(w) * _NM,
                _nm_coordinate_text(float(w) * _NM),
                float(c),
            ]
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
    instrument_peak_rows: list[list[Any]] = []
    for table_label, axis_nm, count_values, config_id in (
        ("array_expected_counts", obs_axis_nm, obs_counts, observed.config_id),
        ("scanning_expected_counts", scan_axis_nm, scan_counts, scan_observed.config_id),
    ):
        order = np.argsort(count_values)[::-1]
        selected_order: list[int] = []
        for index in order:
            if any(
                abs(float(axis_nm[index]) - float(axis_nm[item])) < 1.0 for item in selected_order
            ):
                continue
            selected_order.append(int(index))
            if len(selected_order) >= 10:
                break
        for rank, index in enumerate(selected_order, start=1):
            instrument_peak_rows.append(
                [
                    "instrument_observation_peak",
                    table_label,
                    config_id,
                    rank,
                    index + 1,
                    _nm_coordinate_text(float(axis_nm[index]) * _NM),
                    f"{float(count_values[index]):.17g}",
                ]
            )
    _write_csv(
        ar07_dir / "instrument_peaks.csv",
        [
            "table_type",
            "observation_table",
            "instrument_config_id",
            "peak_rank",
            "channel",
            "wavelength_nm",
            "expected_counts",
        ],
        instrument_peak_rows,
    )
    figure = plt.figure(figsize=(5.9, 5.6))
    ax1 = figure.add_subplot(3, 1, 1)
    plot_gap_checks.append(
        {
            "plot": "AR-07/source",
            **_plot_masked_spectrum(
                ax1, w07, e07, threshold=1e-6, gap_nm=0.5, color="#275D7F", linewidth=0.7
            ),
        }
    )
    observed_gap_limit = _SCIENTIFIC_VALIDATION_STANDARDS["plot_max_connected_gap_nm"]
    plot_gap_checks.append(
        {
            "plot": "AR-07/array_observation",
            "gap_limit_nm": observed_gap_limit,
            "max_connected_gap_nm": float(np.max(np.diff(obs_axis_nm))),
            "no_connected_point_exceeds_gap_limit": bool(
                np.all(np.diff(obs_axis_nm) <= observed_gap_limit + 1e-12)
            ),
        }
    )
    ax1.set_xlabel("Wavelength (nm)")
    ax1.set_ylabel(r"Source radiance ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax2 = figure.add_subplot(3, 1, 2)
    ax2.plot(obs_axis_nm, obs_counts, linewidth=0.7, color="#A75425")
    ax2.set_xlabel("Array detector wavelength (nm)")
    ax2.set_ylabel("Expected counts")
    ax3 = figure.add_subplot(3, 1, 3)
    plot_gap_checks.append(
        {
            "plot": "AR-07/scanning_observation",
            "gap_limit_nm": observed_gap_limit,
            "max_connected_gap_nm": float(np.max(np.diff(scan_axis_nm))),
            "no_connected_point_exceeds_gap_limit": bool(
                np.all(np.diff(scan_axis_nm) <= observed_gap_limit + 1e-12)
            ),
        }
    )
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
    threshold09 = max(float(np.max(i09)) * 1e-5, 1e-30)
    for name, values, color, line_label in (
        ("AR-09/intrinsic", i09, "#686868", "thin intrinsic"),
        ("AR-09/emergent", e09, "#275D7F", "slab emergent"),
    ):
        plot_gap_checks.append(
            {
                "plot": name,
                **_plot_masked_spectrum(
                    ax,
                    w09,
                    values,
                    threshold=threshold09,
                    gap_nm=0.5,
                    label=line_label,
                    color=color,
                    linewidth=0.65,
                ),
            }
        )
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

    line_analysis_summary = _run_characteristic_line_analysis(
        output_directory, cases_root, svc, snapshot_i, snapshot_ii
    )
    line_analysis_verified = json.loads(
        (cases_root / "AR-LINE-01" / "verified.json").read_text(encoding="utf-8")
    )
    case_summaries.append(line_analysis_summary)
    record(
        "AR-LINE-01_characteristic_line_analysis",
        bool(
            line_analysis_verified["characteristic_lines_all_from_atomic_data"]
            and not line_analysis_verified["sampled_peak_attribution_used"]
            and line_analysis_verified["computed_line_table_finite_positive"]
            and line_analysis_verified["ratio_pairs_isolated"]
            and line_analysis_verified["instrument_effect_ratio_finite"]
        ),
        line_analysis_verified,
    )

    # Independent scientific verification references (no production physics changes).
    independent_validation: dict[str, Any] = {}
    branching_reference = _shared_upper_branching_reference(snapshot_i, w01, e01)
    independent_validation["shared_upper_branching_and_intensity"] = branching_reference
    record(
        "AR-01_shared_upper_branching_and_integrated_intensity_reference",
        bool(
            branching_reference["branching_sum_deviation"] < 1.0e-12
            and branching_reference["relative_difference"] < 1.0e-8
        ),
        branching_reference,
    )
    grid_reference = _grid_convergence_reference(svc)
    independent_validation["grid_convergence"] = grid_reference
    record(
        "spectral_sampling_grid_convergence_reference",
        bool(
            grid_reference["max_relative_integral_difference"] < 1.0e-4
            and grid_reference["grid_points_increase_with_finer_sampling"]
        ),
        grid_reference,
    )
    slab_reference = _uniform_slab_analytic_reference()
    independent_validation["uniform_slab_analytic"] = slab_reference
    record(
        "uniform_slab_analytic_transfer_reference",
        slab_reference["max_relative_difference"] < 1.0e-12,
        slab_reference,
    )
    transient_reference = _transient_steady_reference(svc)
    independent_validation["transient_steady_limit"] = transient_reference
    record(
        "transient_cr_steady_limit_independent_reference",
        bool(
            transient_reference["max_relative_population_difference"] < 1.0e-6
            and transient_reference["svd_relative_residual"] < 1.0e-11
            and transient_reference["final_population_min_m3"] >= 0.0
        ),
        transient_reference,
    )
    instrument_reference = _instrument_count_reference(
        array_instrument, scanning_instrument, ar07_dir
    )
    independent_validation["instrument_count_integration"] = instrument_reference
    record(
        "AR-07_array_and_scanning_count_integration_reference",
        bool(
            instrument_reference["array"]["total_relative_difference"] < 2.0e-3
            and instrument_reference["array"]["max_channel_relative_difference"] < 5.0e-2
            and instrument_reference["scanning"]["total_relative_difference"] < 1.0e-3
            and instrument_reference["scanning"]["max_channel_relative_difference"] < 1.0e-3
        ),
        instrument_reference,
    )
    _write_json(
        output_directory / "independent-validation.json",
        {
            "schema_version": "ar-scientific-closure-independent-validation/1",
            "standards": _SCIENTIFIC_VALIDATION_STANDARDS,
            "results": independent_validation,
        },
    )
    atlas_manifest = _build_atlas(output_directory, cases_root, plot_gap_checks)
    atlas_verification = atlas_manifest["verification"]
    record(
        "atlas_physical_coordinates_units_attribution_sources_verified",
        bool(
            atlas_verification["ar08_time_resolved_physical_coordinate"]["nonuniform_grid"]
            and atlas_verification["ar08_time_resolved_physical_coordinate"]["spacing_max_over_min"]
            > 1.0
            and not atlas_verification["nearest_sampled_peak_attribution_used"]
            and atlas_verification["line_attribution_all_atomic_database"]
            and atlas_verification["units_declared_for_all_figures"]
            and atlas_verification["all_figures_have_x_and_y_axis_labels"]
            and atlas_verification["captions_declared_for_all_figures"]
            and atlas_verification["all_declared_sources_exist"]
        ),
        atlas_verification,
    )
    _write_json(output_directory / "plot-gap-checks.json", {"checks": plot_gap_checks})
    record(
        "scientific_spectrum_plots_no_cross_gap_connections",
        bool(
            plot_gap_checks
            and all(
                item.get("no_connected_point_exceeds_gap_limit", False) for item in plot_gap_checks
            )
        ),
        {
            "plot_count": len(plot_gap_checks),
            "max_connected_gap_nm": max(
                float(item.get("max_connected_gap_nm", 0.0)) for item in plot_gap_checks
            ),
            "checks": plot_gap_checks,
        },
    )

    for entry in case_summaries:
        case_dir = cases_root / entry["case_id"]
        entry["files"] = sorted(
            path.relative_to(case_dir).as_posix() for path in case_dir.rglob("*") if path.is_file()
        )

    experimental_preparation = _experimental_preparation_status()
    _write_json(output_directory / "experiment-preparation.json", experimental_preparation)
    record(
        "ar_exp_01_experimental_preparation_gap_explicit",
        bool(
            not experimental_preparation["local_real_experimental_data_found"]
            and experimental_preparation["status"] == "BLOCKED_MISSING_EXPERIMENTAL_DATA"
            and experimental_preparation["experimental_validation"] is False
        ),
        {
            "protocol_id": experimental_preparation["protocol_id"],
            "status": experimental_preparation["status"],
            "candidate_local_paths": experimental_preparation["candidate_local_paths"],
        },
    )

    atomic_review_checklist = _write_atomic_review_checklist(output_directory, snapshot_ii)
    record(
        "core_atomic_data_review_checklist_generated_not_approved",
        bool(
            atomic_review_checklist["fifteen_state_network"]["state_count"] == 15
            and atomic_review_checklist["cr_29_line_inventory"]["line_count"] == 29
            and atomic_review_checklist["signoff"]["data_integrity_verified"]
            and atomic_review_checklist["signoff"]["human_scientific_approval"] == "not_granted"
        ),
        {
            "fifteen_state_count": atomic_review_checklist["fifteen_state_network"]["state_count"],
            "cr_line_count": atomic_review_checklist["cr_29_line_inventory"]["line_count"],
            "core_ar_ii_lines": atomic_review_checklist["core_ar_ii_lines"]["line_count"],
            "puech_mapped": atomic_review_checklist["puech_ground_excitation"][
                "mapped_process_count"
            ],
            "stepwise_mapped": atomic_review_checklist["ngfsrdw_stage157_stepwise"][
                "mapped_process_count"
            ],
            "mixing_mapped": atomic_review_checklist["ngfsrdw_stage158_mixing"][
                "mapped_process_count"
            ],
            "human_scientific_approval": atomic_review_checklist["signoff"][
                "human_scientific_approval"
            ],
        },
    )

    finished_at = datetime.now(UTC)
    elapsed_seconds = time.perf_counter() - started_perf
    manifest = {
        "schema_version": "ar-scientific-closure/1.1.0",
        "scientific_closure": "Ar Scientific Closure II",
        "generated_at": finished_at.date().isoformat(),
        "run_metadata": {
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": finished_at.isoformat(),
            "elapsed_seconds": round(elapsed_seconds, 6),
            "git_commit": _git_head(),
            "git_dirty": _git_dirty(),
        },
        "authoritative_entry_points": [
            "backend.virtual_lab.VirtualLabService.synthesize_spec",
            "backend.virtual_lab.VirtualLabService.observe_spec",
            "backend.virtual_sweep.run_workbench_sweep",
        ],
        "cases": case_summaries,
        "reproduce_command": (
            ".venv/Scripts/python.exe -m scripts.run_ar_scientific_closure <new_output_directory>"
        ),
        "data_readiness_file": "data-readiness.json",
        "verification_file": "verification.json",
        "independent_validation_file": "independent-validation.json",
        "plot_gap_checks_file": "plot-gap-checks.json",
        "atlas_manifest_file": "atlas/atlas.json",
        "experiment_preparation_file": "experiment-preparation.json",
        "atomic_review_checklist_file": "atomic-data-review-checklist.json",
        "atlas_figure_count": len(atlas_manifest["figures"]),
        "validation_standards": _SCIENTIFIC_VALIDATION_STANDARDS,
        "data_review_status": {
            "nist_asd": "machine_parsed_pending_human_review",
            "ngfsrdw": "unreviewed / human_review_granted=false",
            "lxcat_puech": "downloaded_parsed_mapping_pending_human_review",
            "note": "No source manifest is human-reviewed; all results are simulation assumptions.",
        },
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
        "schema_version": "ar-scientific-closure-verification/2",
        "validation_standards": _SCIENTIFIC_VALIDATION_STANDARDS,
        "checks": checks,
        "passed_count": sum(1 for item in checks if item["passed"]),
        "failed_count": sum(1 for item in checks if not item["passed"]),
        "all_passed": all(item["passed"] for item in checks),
    }
    _write_json(output_directory / "verification.json", verification)
    _write_json(output_directory / "manifest.json", manifest)
    return {"manifest": manifest, "verification": verification, "output": str(output_directory)}


def run_all(output_directory: Path) -> dict[str, Any]:
    """Run closure and preserve a failure verification report when execution aborts."""
    existed_before = output_directory.exists()
    try:
        return _run_all_impl(output_directory)
    except Exception as error:
        if not existed_before and output_directory.is_dir():
            verification_path = output_directory / "verification.json"
            manifest_path = output_directory / "manifest.json"
            if not verification_path.exists():
                _write_json(
                    verification_path,
                    {
                        "schema_version": "ar-scientific-closure-verification/2",
                        "validation_standards": _SCIENTIFIC_VALIDATION_STANDARDS,
                        "checks": [
                            {
                                "name": "run_aborted_before_completion",
                                "passed": False,
                                "details": {
                                    "error_type": type(error).__name__,
                                    "error": str(error),
                                },
                            }
                        ],
                        "passed_count": 0,
                        "failed_count": 1,
                        "all_passed": False,
                    },
                )
            if not manifest_path.exists():
                _write_json(
                    manifest_path,
                    {
                        "schema_version": "ar-scientific-closure/1.1.0",
                        "status": "aborted",
                        "failed_count": 1,
                    },
                )
        raise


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
    if result["verification"]["failed_count"] > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
