"""Core-only public-input replay comparison for the 5 frozen v03 forward reference benchmarks."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import yaml

from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardInput,
    BroadbandForwardParameters,
    calculate_broadband_forward,
)
from arspectwin.simulate.forward import M1ForwardInput, execute_forward
from arspectwin.simulate.m2_forward import M2ForwardInput, calculate_m2_forward
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.simulate.preview import (
    load_m1_simulation_preview_config,
    write_m1_simulation_preview,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_INSTRUMENT_PATH = PROJECT_ROOT / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
_M1_ATOMIC = PROJECT_ROOT / "data" / "processed" / "ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
_M1_SELECTION = PROJECT_ROOT / "configs" / "models" / "ar_i_m0_line_selection_v0.1.0.yaml"
_M1_TEMPLATE = (
    PROJECT_ROOT
    / "configs"
    / "simulate"
    / "ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml"
)
_AR_I_RAW = PROJECT_ROOT / "data" / "raw" / "nist_asd_ArI_nist_export_20260911.txt"
_AR_I_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "ar_i_4p4s_650_950_v0.1.0.yaml"
_AR_II_RAW = PROJECT_ROOT / "data" / "raw" / "nist_asd_ArII_nist_export_20261207.txt"
_AR_II_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "ar_ii_broadband_200_1100_v0.1.0.yaml"


def _outer_subshell(configuration: str | None) -> str:
    text = (configuration or "").strip()
    return text.split(".")[-1].strip() if "." in text else text


def classify_transition_family(
    upper_configuration: str | None,
    lower_configuration: str | None,
    *,
    species: str = "Ar I",
) -> str:
    upper = _outer_subshell(upper_configuration)
    lower = _outer_subshell(lower_configuration)
    prefix = f"{species} " if species != "Ar I" else ""
    if lower == "4s":
        if upper == "4p":
            return f"{prefix}4p -> 4s"
        if upper == "5p":
            return f"{prefix}5p -> 4s"
        if upper.endswith("p"):
            return f"{prefix}np(n>=6) -> 4s"
    if lower == "4p":
        if upper.endswith("d"):
            return f"{prefix}nd -> 4p"
        if upper.endswith("s"):
            return f"{prefix}ns -> 4p"
    return f"{prefix}{upper} -> {lower}"


def array_digests(path: Path) -> dict[str, tuple[str, tuple[int, ...], str]]:
    with np.load(path, allow_pickle=False) as arrays:
        return {
            key: (value.dtype.str, value.shape, hashlib.sha256(value.tobytes()).hexdigest())
            for key in sorted(arrays.files)
            for value in (arrays[key],)
        }


def _dict_digests(arrays: dict[str, np.ndarray]) -> dict[str, tuple[str, tuple[int, ...], str]]:
    return {
        key: (value.dtype.str, value.shape, hashlib.sha256(value.tobytes()).hexdigest())
        for key, value in sorted(arrays.items())
    }


def _load_nist_air(manifest_path: Path, raw_path: Path, species: str):
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    raw_meta = data.get("raw_artifact") if isinstance(data.get("raw_artifact"), dict) else data
    expected = str(raw_meta.get("sha256", "")).strip() or None
    access = data.get("access_date")
    access_dt = (
        access if isinstance(access, date) else date.fromisoformat(str(access or "2026-09-11"))
    )
    version = str(data.get("source_version", "5.12"))
    return snapshot_from_nist_asd_tsv(
        raw_path,
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=access_dt,
        source_version=version,
        expected_sha256=expected,
        species=species,
    )


def snapshot() -> dict[str, object]:
    result: dict[str, object] = {}
    instrument_loaded = load_general_spectrometer_config(_INSTRUMENT_PATH)
    instrument_cfg = instrument_loaded.config

    with TemporaryDirectory(prefix="arspectwin-forward-replay-") as tmp:
        root = Path(tmp)

        # 1. M1 forward preview
        tpl = load_m1_simulation_preview_config(_M1_TEMPLATE).config
        preview_payload = {
            **tpl.model_dump(mode="json"),
            "source_grid_points": 45001,
        }
        preview_cfg_path = root / "preview-config.yaml"
        preview_cfg_path.write_text(
            yaml.safe_dump(preview_payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
            newline="\n",
        )
        m1_preview = execute_forward(
            M1ForwardInput(preview_cfg_path, _M1_ATOMIC, _M1_SELECTION, _INSTRUMENT_PATH)
        )
        written = write_m1_simulation_preview(m1_preview, root / "m1-out")
        result["m1"] = array_digests(written.output_directory / "spectrum-preview.npz")

        # 2 & 3. M2 steady CR (zero_onset + clipped_table)
        repo = M2PublicSourceRepository.for_project_root(PROJECT_ROOT)
        loaded = repo.load_public_inputs()
        atomic = loaded.atomic_loaded.snapshot
        for policy in ("zero_onset", "clipped_table"):
            m2_res = calculate_m2_forward(
                M2ForwardInput(
                    atomic=atomic,
                    resonance=loaded.resonance,
                    resonance_1s4_id=loaded.resonance_1s4_id,
                    resonance_1s2_id=loaded.resonance_1s2_id,
                    ground_mapped=loaded.ground_mapped,
                    stepwise_mapped=loaded.stepwise_mapped,
                    mixing_mapped=loaded.mixing_mapped,
                    instrument=instrument_cfg,
                    electron_temperature_eV=2.5,
                    electron_density_m3=1.0e16,
                    neutral_argon_density_m3=1.0e21,
                    line_of_sight_m=0.05,
                    beta_1s4=0.01,
                    beta_1s2=0.1,
                    onset_policy=policy,
                    intrinsic_gaussian_sigma_pm=20.0,
                    intrinsic_lorentz_hwhm_pm=0.0,
                    source_grid_points=25001,
                )
            )
            result[f"m2_{policy}"] = _dict_digests({
                "source_wavelength_m": m2_res.intrinsic.wavelength_m,
                "intrinsic_spectral_density_W_m2_sr_m": m2_res.intrinsic.spectral_density_W_m2_sr_m,
                "line_wavelength_m": np.array([t.wavelength_nm * 1e-9 for t in atomic.transitions]),
                "integrated_line_radiance_W_m2_sr": (
                    m2_res.intrinsic.integrated_line_radiance_W_m2_sr
                ),
                "state_population_m3": m2_res.solution.population_m3,
                "pixel_centers_m": m2_res.detector.pixel_centers_m,
                "expected_linear_counts": m2_res.detector.expected_linear_counts,
                "detector_counts": m2_res.detector.counts,
                "saturated_mask": m2_res.detector.saturated_mask,
                "bad_pixel_mask": m2_res.detector.bad_pixel_mask,
                "cosmic_ray_mask": m2_res.detector.cosmic_ray_mask,
            })

        # 4 & 5. Broadband Ar I and Ar I + Ar II HiPIMS
        ar_i_snap = _load_nist_air(_AR_I_MANIFEST, _AR_I_RAW, "Ar I")
        ar_ii_snap = _load_nist_air(_AR_II_MANIFEST, _AR_II_RAW, "Ar II")
        cases = {
            "broadband_ar_i": BroadbandForwardParameters(),
            "broadband_ar_i_ii": BroadbandForwardParameters(
                excitation_temperature_eV=1.35,
                neutral_argon_density_m3=5e19,
                broadening_mode="physical_plasma",
                gas_temperature_K=700.0,
                electron_density_m3=1.5e19,
                electron_temperature_eV=3.5,
                self_absorption_mode="explicit_4s_metastable_override",
                metastable_4s_density_m3=1.5e17,
                include_ar_ii=True,
                ar_ii_ion_fraction=0.10,
                ar_ii_excitation_temperature_eV=2.2,
                include_continuum=True,
                include_detector_noise=True,
                random_seed=42,
            ),
        }
        for label, params in cases.items():
            computed = calculate_broadband_forward(
                BroadbandForwardInput(
                    parameters=params,
                    neutral_snapshot=ar_i_snap,
                    ion_snapshot=ar_ii_snap if params.include_ar_ii else None,
                    instrument=instrument_cfg.to_model(),
                )
            )
            detector = computed.detector
            pixel_centers_nm = detector.pixel_centers_m * 1.0e9
            levels_by_id = {lvl.level_id: lvl for lvl in ar_i_snap.levels}
            if params.include_ar_ii:
                levels_by_id.update({lvl.level_id: lvl for lvl in ar_ii_snap.levels})

            total_line_rad = float(computed.radiance.line_total_W_m2_sr)
            line_rows = []
            for tr, sp_name, rad, sig_m, gam_m, t0, tr_val in zip(
                computed.lines.transitions,
                computed.lines.species,
                computed.lines.radiance_W_m2_sr,
                computed.lines.gaussian_sigma_m,
                computed.lines.lorentz_hwhm_m,
                computed.lines.center_optical_depth,
                computed.lines.center_transmission,
                strict=True,
            ):
                up = levels_by_id[tr.upper_level_id]
                lo = levels_by_id[tr.lower_level_id]
                fam = classify_transition_family(
                    up.configuration, lo.configuration, species=sp_name
                )
                in_band = computed.detector_min_nm <= tr.wavelength_nm <= computed.detector_max_nm
                frac = float(rad) / total_line_rad if total_line_rad > 0.0 else 0.0
                line_rows.append((
                    tr.transition_id, sp_name, tr.wavelength_nm, tr.wavelength_kind.value, fam,
                    up.configuration or "", up.term or "", up.j_value or "",
                    lo.configuration or "", lo.term or "", lo.j_value or "",
                    up.energy_eV, up.degeneracy, tr.einstein_a_s,
                    float(sig_m * 1e12), float(gam_m * 1e12), float(rad), frac,
                    float(t0), float(tr_val), in_band,
                ))
            line_rows.sort(key=lambda r: (-r[16], r[2]))

            pixel_buf = io.StringIO()
            pw = csv.writer(pixel_buf, lineterminator="\n")
            pw.writerow([
                "pixel_index", "wavelength_nm", "expected_linear_counts",
                "detector_counts", "saturated", "bad_pixel",
            ])
            for idx, (wl_nm, exp_c, det_c, sat, bad) in enumerate(
                zip(
                    pixel_centers_nm, detector.expected_linear_counts, detector.counts,
                    detector.saturated_mask, detector.bad_pixel_mask, strict=True,
                )
            ):
                pw.writerow([idx, f"{float(wl_nm):.6f}", f"{float(exp_c):.6e}",
                             f"{float(det_c):.6f}", bool(sat), bool(bad)])

            ledger_buf = io.StringIO()
            lw = csv.writer(ledger_buf, lineterminator="\n")
            lw.writerow([
                "transition_id", "species", "wavelength_nm", "wavelength_kind", "family",
                "upper_configuration", "upper_term", "upper_j",
                "lower_configuration", "lower_term", "lower_j",
                "upper_energy_eV", "upper_degeneracy", "einstein_a_s",
                "gaussian_sigma_pm", "lorentz_hwhm_pm", "integrated_radiance_W_m2_sr",
                "radiance_fraction", "line_center_optical_depth", "line_center_transmission",
                "within_detector_band",
            ])
            for r in line_rows:
                lw.writerow([
                    r[0], r[1], f"{r[2]:.6f}", r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10],
                    f"{r[11]:.8f}", r[12], f"{r[13]:.6e}", f"{r[14]:.6f}", f"{r[15]:.6f}",
                    f"{r[16]:.6e}", f"{r[17]:.6e}", f"{r[18]:.6e}", f"{r[19]:.6f}", r[20],
                ])

            result[label] = {
                "arrays": _dict_digests({
                    "source_wavelength_m": computed.source_wavelength_m,
                    "intrinsic_spectral_density_W_m2_sr_m": (
                        computed.radiance.emergent_density_W_m2_sr_m
                    ),
                    "thin_spectral_density_W_m2_sr_m": computed.radiance.thin_density_W_m2_sr_m,
                    "line_wavelength_nm": np.array([r[2] for r in line_rows], dtype=np.float64),
                    "line_integrated_radiance_W_m2_sr": np.array(
                        [r[16] for r in line_rows], dtype=np.float64
                    ),
                    "line_gaussian_sigma_pm": np.array(
                        [r[14] for r in line_rows], dtype=np.float64
                    ),
                    "line_lorentz_hwhm_pm": np.array([r[15] for r in line_rows], dtype=np.float64),
                    "line_center_optical_depth": np.array(
                        [r[18] for r in line_rows], dtype=np.float64
                    ),
                    "pixel_centers_nm": pixel_centers_nm,
                    "expected_linear_counts": detector.expected_linear_counts,
                    "detector_counts": detector.counts,
                    "saturated_mask": detector.saturated_mask,
                    "bad_pixel_mask": detector.bad_pixel_mask,
                }),
                "line_ledger": hashlib.sha256(ledger_buf.getvalue().encode("utf-8")).hexdigest(),
                "pixel_csv": hashlib.sha256(pixel_buf.getvalue().encode("utf-8")).hexdigest(),
                "emergent_radiance": float(computed.radiance.emergent_total_W_m2_sr),
                "maximum_line_center_tau": float(computed.lines.maximum_center_optical_depth),
            }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, help="Compare with a prior stdout JSON snapshot.")
    args = parser.parse_args()
    current = json.dumps(snapshot(), indent=2, sort_keys=True) + "\n"
    if args.compare is None:
        print(current, end="")
        return
    expected = json.loads(args.compare.read_text(encoding="utf-8-sig"))
    actual = json.loads(current)
    different = sorted(
        key for key in expected.keys() | actual.keys() if expected.get(key) != actual.get(key)
    )
    if different:
        parser.exit(1, f"Replay differences: {', '.join(different)}\n")
    print(f"{len(actual)} cases matched exactly.")


if __name__ == "__main__":
    main()
