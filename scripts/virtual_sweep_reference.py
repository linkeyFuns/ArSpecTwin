"""Generate and independently replay Ar I CR virtual-instrument reference datasets."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.atomic.io import file_sha256
from arspectwin.datasets.virtual_experiment_sweep import (
    PhysicalSweepCondition,
    TransientSweepSource,
    VirtualSweepSynthesis,
)
from arspectwin.datasets.virtual_sweep_dataset import (
    VirtualSweepDefinition,
    build_virtual_sweep_dataset,
    load_virtual_sweep_dataset,
    verify_virtual_sweep_replay,
    write_virtual_sweep_dataset,
)
from arspectwin.instrument.virtual_twin import (
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
)
from arspectwin.kinetics.transient_cr import TransientPlasmaDrive
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.transient_source import TransientArSourceEngine
from arspectwin.spectra.contract_v2 import SpectrumV2
from backend.virtual_lab_results import CODE_SHA256

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_M2_REPO = M2PublicSourceRepository.for_project_root(_PROJECT_ROOT)

_STEADY = "ar_i_maxwellian_m2"
_TRANSIENT = "ar_i_transient_maxwellian_m2"
_BASE_TE_EV = 1.0
_NEUTRAL_DENSITY_M3 = 1e21
_PATH_M = 0.05
_SIGMA_PM = 20.0
_BOUNDS_NM = (744.0, 756.0)
_DRIVE_TIMES_S = (0.0, 10e-6, 18e-6, 35e-6, 80e-6)
_STEADY_NE_M3 = 2e16


def _sources() -> dict[str, str]:
    sources = _M2_REPO.load_public_inputs().source_bindings
    return {f"{binding.role}:{binding.path}": binding.sha256 for binding in sources}


def _factory(model: str) -> VirtualSweepSynthesis:
    if model == _STEADY:
        def steady(point: PhysicalSweepCondition) -> SpectrumV2:
            return _M2_REPO.synthesize_maxwellian_source(
                electron_temperature_eV=point.parameters["electron_temperature_eV"],
                electron_density_m3=_STEADY_NE_M3,
                neutral_argon_density_m3=_NEUTRAL_DENSITY_M3,
                beta_1s4=0.01,
                beta_1s2=0.1,
                onset_policy="zero_onset",
                source_bounds_m=(_BOUNDS_NM[0] * 1e-9, _BOUNDS_NM[1] * 1e-9),
                sampling_fwhm_m=0.05e-9, line_of_sight_m=_PATH_M,
                gaussian_sigma_pm=_SIGMA_PM, lorentz_hwhm_pm=0.0,
            ).emergent
        return steady

    if model != _TRANSIENT:
        raise ValueError(f"unknown reference model {model!r}")
    engine = TransientArSourceEngine(_M2_REPO)

    def transient(point: PhysicalSweepCondition) -> TransientSweepSource:
        peak_te = point.parameters["peak_electron_temperature_eV"]
        peak_ne = point.parameters["peak_electron_density_m3"]
        source = engine.solve(TransientPlasmaDrive(
            time_s=_DRIVE_TIMES_S,
            electron_temperature_eV=(_BASE_TE_EV, _BASE_TE_EV, peak_te, _BASE_TE_EV, _BASE_TE_EV),
            electron_density_m3=(1e14, 1e14, peak_ne, 5e14, 1e14),
            neutral_argon_density_m3=_NEUTRAL_DENSITY_M3, line_of_sight_m=_PATH_M,
        ), method="Radau")
        return TransientSweepSource(source.solution, source.atomic, _SIGMA_PM * 1e-12)

    return transient


def _definition(model: str, sources: dict[str, str]) -> VirtualSweepDefinition:
    presets = {preset.config_id: preset for preset in builtin_virtual_instrument_presets()}
    temperatures = (2.0, 2.4, 2.8, 3.2, 3.6, 4.0)
    if model == _STEADY:
        configs = tuple(VirtualInstrumentConfig.model_validate({
            **presets[key].model_dump(), "band_min_nm": 748.0, "band_max_nm": 754.0,
        }) for key in ("array-standard-v08", "scanning-sr430-parametric-v08"))
        settings = [{"electron_temperature_eV": value} for value in temperatures]
    else:
        configs = tuple(presets[key] for key in ("iccd-gated-v08", "pmt-mcs-transient-v08"))
        settings = [{
            "peak_electron_temperature_eV": value, "peak_electron_density_m3": 5e17,
        } for value in temperatures]
    return VirtualSweepDefinition(
        dataset_id=f"{model}-reference-1", model_id=model,
        code_sha256=CODE_SHA256, source_sha256_by_role=sources,
        model_input={
            "driver_sha256": file_sha256(Path(__file__)),
            "neutral_argon_density_m3": _NEUTRAL_DENSITY_M3,
            "line_of_sight_m": _PATH_M, "gaussian_sigma_pm": _SIGMA_PM,
            "steady_source_bounds_nm": list(_BOUNDS_NM), "steady_ne_m3": _STEADY_NE_M3,
            "transient_drive_times_s": list(_DRIVE_TIMES_S), "transient_base_te_eV": _BASE_TE_EV,
        },
        physical_conditions=tuple(PhysicalSweepCondition(
            physical_group_id=f"plasma-{idx + 1:02d}", parameters=parameters,
        ) for idx, parameters in enumerate(settings)),
        instrument_configs=configs,
        instrument_groups={cfg.config_id: cfg.kind for cfg in configs},
        split_ratios=(0.5, 1 / 6, 1 / 3), base_noise_seed=20261215,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("build")
    build.add_argument("model", choices=("steady", "transient"))
    build.add_argument("directory", type=Path)
    replay = commands.add_parser("replay")
    replay.add_argument("directory", type=Path)
    args = parser.parse_args()

    sources = _sources()
    if args.action == "build":
        definition = _definition(_STEADY if args.model == "steady" else _TRANSIENT, sources)
        dataset = build_virtual_sweep_dataset(definition, _factory(definition.model_id))
        write_virtual_sweep_dataset(dataset, args.directory)
        print(f"{dataset.manifest.dataset_sha256} · {len(dataset.manifest.records)} observations")
    else:
        saved = load_virtual_sweep_dataset(args.directory)
        definition = saved.manifest.definition
        if definition != _definition(definition.model_id, sources):
            raise ValueError("sweep inputs, sources or executing code differ from this reference")
        digest = verify_virtual_sweep_replay(args.directory, _factory(definition.model_id))
        print(f"Replayed exactly: {digest}")


if __name__ == "__main__":
    main()
