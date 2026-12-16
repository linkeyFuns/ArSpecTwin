"""Run an Ar I M2 count-space diagnostic benchmark with local immutable inputs."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from functools import partial
from itertools import combinations
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.datasets.physics_diagnostic_benchmark import (
    CountManifold,
    DiagnosticCounts,
    evaluate_physics_diagnostics,
)
from arspectwin.datasets.v08_ml_benchmark import REQUIRED_V08_SLICES, V08TrainingProvenance
from arspectwin.datasets.virtual_experiment_sweep import (
    FloatArray,
    PhysicalSweepCondition,
    audit_virtual_sweep_leakage,
)
from arspectwin.datasets.virtual_sweep_dataset import (
    VirtualSweepDataset,
    VirtualSweepDefinition,
    build_virtual_sweep_dataset,
    load_virtual_sweep_dataset,
    write_virtual_sweep_dataset,
)
from arspectwin.instrument.virtual_twin import (
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
)
from arspectwin.schemas import DatasetRole, WavelengthMedium
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.virtual_observation import observe_steady_spectrum_with_virtual_instrument
from arspectwin.spectra.contract_v2 import SpectrumV2, spectrum_v2
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.virtual_lab_results import CODE_SHA256
from scripts.virtual_sweep_reference import _sources

_M2_REPO = M2PublicSourceRepository.for_project_root(Path(__file__).resolve().parents[1])

_SOURCE_BOUNDS_NM = (744.0, 779.0)
_PATH_M = 0.05
_NE_M3 = 2e16
_ARGON_M3 = 1e21
_SIGMA_PM = 20.0
_MISMATCH_NEIGHBOR_TE_EV = 4.95
_MISMATCH_FRACTION = 0.45
_BENCHMARK_TEMPERATURES = {
    "training": tuple(np.linspace(1.8, 4.2, 13).tolist()),
    "calibration": (1.89, 2.17, 2.31, 2.54, 2.77, 3.03, 3.26, 3.48, 3.71, 3.95, 4.11),
    "in_domain_holdout": (2.08, 2.41, 2.63, 2.87, 3.14, 3.31, 3.59, 3.87, 4.04),
    "ood_extrapolation": (1.2, 1.34, 1.52, 1.68, 4.35, 4.54, 4.73, 4.89),
    "instrument_shift": (2.04, 2.36, 2.68, 2.93, 3.16, 3.45, 3.67, 3.83, 4.14),
    "model_mismatch": (1.79, 1.93, 2.07, 2.21, 2.39, 2.57, 2.73, 2.99),
}
_COHORT_ROLES = {
    "training": DatasetRole.DEVELOPMENT, "calibration": DatasetRole.VALIDATION,
    **{kind: DatasetRole.BLIND_TEST for kind in REQUIRED_V08_SLICES},
}


@dataclass
class _MixedLight:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


def _synthesize(te_eV: float) -> SpectrumV2:
    return _M2_REPO.synthesize_maxwellian_source(
        electron_temperature_eV=te_eV,
        electron_density_m3=_NE_M3,
        neutral_argon_density_m3=_ARGON_M3,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        source_bounds_m=(_SOURCE_BOUNDS_NM[0] * 1e-9, _SOURCE_BOUNDS_NM[1] * 1e-9),
        sampling_fwhm_m=0.06e-9, line_of_sight_m=_PATH_M, gaussian_sigma_pm=_SIGMA_PM,
        lorentz_hwhm_pm=0.0,
    ).emergent


def _observe_input(point: PhysicalSweepCondition, contamination: SpectrumV2 | None) -> SpectrumV2:
    source = _synthesize(point.parameters["electron_temperature_eV"])
    if contamination is None:
        return source
    same_axis = np.array_equal(source.wavelength_m, contamination.wavelength_m)
    if source.grid != contamination.grid or not same_axis:
        raise ValueError("two-region M2 benchmark requires an identical physical spectrum grid")
    density = ((1.0 - _MISMATCH_FRACTION) * source.spectral_density
               + _MISMATCH_FRACTION * contamination.spectral_density)
    return spectrum_v2(_MixedLight(
        source.wavelength_m, density, source.grid.wavelength_medium,
        source.grid.photon_energy_convention,
    ), grid=source.grid)


def _instruments() -> tuple[VirtualInstrumentConfig, ...]:
    base = next(cfg for cfg in builtin_virtual_instrument_presets()
                if cfg.config_id == "array-standard-v08")
    return tuple(VirtualInstrumentConfig.model_validate({
        **base.model_dump(), "config_id": name, "label": name,
        "band_min_nm": 746.0, "band_max_nm": 777.0, "n_channels": 112,
        "ilsf_fwhm_nm": {"value": width_nm, "unit": "nm", "source": "preset"},
        "relative_response": {
            "wavelength_nm": [740.0, 783.0], "values": [left, right],
            "source": "preset", "source_ref": "synthetic M2 diagnostic benchmark",
        },
        "full_well_counts": {"value": 4e5, "unit": "counts", "source": "preset"},
        "adc_bits": 19,
    }) for name, width_nm, left, right in (
        ("reference-flat", 0.13, 1.0, 1.0), ("reference-tilted", 0.25, 0.85, 0.60),
        ("holdout-tilted-broad", 0.50, 0.45, 1.00),
    ))


def _generate(
    directory: Path, instruments: tuple[VirtualInstrumentConfig, ...], binding: dict[str, str],
) -> dict[str, VirtualSweepDataset]:
    datasets = {}
    contamination = _synthesize(_MISMATCH_NEIGHBOR_TE_EV)
    for cohort_idx, (cohort, temperatures) in enumerate(_BENCHMARK_TEMPERATURES.items()):
        configs = instruments[2:] if cohort == "instrument_shift" else instruments[:2]
        mixture = contamination if cohort == "model_mismatch" else None
        definition = VirtualSweepDefinition(
            dataset_id=f"m2-diagnostic-{cohort}", model_id="closed_ar_i_m2_maxwellian",
            code_sha256=CODE_SHA256, source_sha256_by_role=binding,
            model_input={
                "driver_sha256": file_sha256(Path(__file__)),
                "cohort": cohort, "neutral_argon_density_m3": _ARGON_M3,
                "electron_density_m3": _NE_M3, "line_of_sight_m": _PATH_M,
                "source_bounds_nm": list(_SOURCE_BOUNDS_NM), "gaussian_sigma_pm": _SIGMA_PM,
                "secondary_temperature_eV": (
                    _MISMATCH_NEIGHBOR_TE_EV if mixture is not None else None
                ),
                "secondary_path_fraction": _MISMATCH_FRACTION if mixture is not None else None,
            },
            physical_conditions=tuple(PhysicalSweepCondition(
                physical_group_id=f"{cohort}-{idx:02d}",
                parameters={"electron_temperature_eV": temp},
            ) for idx, temp in enumerate(temperatures)),
            instrument_configs=configs, cohort_role=_COHORT_ROLES[cohort],
            base_noise_seed=20261215 + 100 * cohort_idx,
        )
        dataset = build_virtual_sweep_dataset(
            definition, partial(_observe_input, contamination=mixture),
        )
        path = write_virtual_sweep_dataset(dataset, directory / cohort)
        datasets[cohort] = load_virtual_sweep_dataset(path)
    return datasets


def _cohort_audits(datasets: dict[str, VirtualSweepDataset]) -> dict[str, object]:
    audits = {}
    for name, dataset in datasets.items():
        if {row.split for row in dataset.manifest.records} != {_COHORT_ROLES[name]}:
            raise ValueError(f"diagnostic cohort declares an incorrect split role: {name}")
    for (name_a, a), (name_b, b) in combinations(datasets.items(), 2):
        # Treat each pair as two partitions for overlap detection, even if both are blind slices.
        records_a = tuple(row.model_copy(update={"split": DatasetRole.DEVELOPMENT})
                          for row in a.manifest.records)
        records_b = tuple(row.model_copy(update={"split": DatasetRole.BLIND_TEST})
                          for row in b.manifest.records)
        report = audit_virtual_sweep_leakage(records_a + records_b)
        audits[f"{name_a}/{name_b}"] = report.model_dump(mode="json")
        if not report.passed:
            raise ValueError(f"diagnostic cohort leakage: {name_a}/{name_b}")
    return audits


def _rows(dataset: VirtualSweepDataset) -> tuple[DiagnosticCounts, ...]:
    configs = {item.config_id: item for item in dataset.manifest.definition.instrument_configs}
    rows = []
    for idx, sample in enumerate(dataset.manifest.records):
        config = configs[sample.instrument_config_id]
        counts = dataset.arrays[f"{idx}_sampled"]
        assert config.relative_response is not None
        width = config.ilsf_fwhm_nm.value
        noise = config.read_noise_std_counts.value
        assert width is not None and noise is not None and config.full_well_counts.value is not None
        if np.any(counts >= config.full_well_counts.value):
            raise ValueError("saturated sample lies outside the benchmark's linear count domain")
        rows.append(DiagnosticCounts(
            sample.physical_group_id, sample.physical_parameters["electron_temperature_eV"],
            counts, config.config_id, (width, *config.relative_response.values), noise**2,
        ))
    return tuple(rows)


def _inversion_manifolds(
    instruments: tuple[VirtualInstrumentConfig, ...],
) -> dict[str, CountManifold]:
    temperatures = np.linspace(1.05, 5.1, 42)
    reference = {cfg.config_id: [] for cfg in instruments}
    for temperature in temperatures:
        source = _synthesize(float(temperature))
        for config in instruments:
            obs = observe_steady_spectrum_with_virtual_instrument(source, config)
            reference[config.config_id].append(obs.expected_observation)
    return {
        name: CountManifold(temperatures, np.stack(values)) for name, values in reference.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--max-rmse-ratio", type=float, default=1.0)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=False)
    configs = _instruments()
    datasets = _generate(args.directory, configs, _sources())
    audits = _cohort_audits(datasets)
    rows = {name: _rows(dataset) for name, dataset in datasets.items()}
    training = V08TrainingProvenance(
        dataset_id=datasets["training"].manifest.definition.dataset_id,
        manifest_sha256=file_sha256(args.directory / "training" / "manifest.json"),
        leakage_audit_passed=True,
        missing_physics=(
            "ionization_recombination", "radiation_transport", "electron_energy_feedback",
        ),
    )
    reports = evaluate_physics_diagnostics(
        training, rows["training"], rows["calibration"],
        {kind: rows[kind] for kind in REQUIRED_V08_SLICES}, _inversion_manifolds(configs),
        max_rmse_ratio=args.max_rmse_ratio,
    )
    audit_path = args.directory / "leakage-audit.json"
    audit_path.write_text(json.dumps(audits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    payload = {
        "schema_version": "m2-physics-diagnostic-reference/1",
        "simulation_assumption_only": True, "experimental_validation": False,
        "traditional_reference": "weighted count residual on a 42-point precomputed M2 manifold",
        "max_rmse_ratio": args.max_rmse_ratio, "training": training.model_dump(mode="json"),
        "cohort_manifests": {name: dataset.manifest.dataset_sha256
                             for name, dataset in datasets.items()},
        "leakage_audit_sha256": file_sha256(audit_path),
        "reports": [asdict(report) for report in reports],
    }
    (args.directory / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8",
    )
    for report in reports:
        failures = (*report.readiness.failed_gates, *report.failed_admission_gates)
        print(f"{report.candidate}: {len(failures)} failed admission checks", flush=True)


if __name__ == "__main__":
    main()
