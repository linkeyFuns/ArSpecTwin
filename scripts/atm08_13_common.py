"""Shared research-only helpers for Paper 1 ATM-08 through ATM-13.

All functions here orchestrate existing authoritative forward/inference modules.
They do not modify production formulas, defaults, gates, or frozen artifacts.
"""

from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
import math
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "outputs" / "paper01-atm08-atm13"
HISTORICAL_ATM03 = ROOT / "outputs" / "atm03-aligned-theory-full-v0.1.0" / "runs" / "5df7a0ef05d8"
REFERENCE_TE = 2.0
REFERENCE_NE = 1.0e17
REFERENCE_TOTAL_AR = 1.0e18
REFERENCE_LOS = 0.05
MODEL_TE_MIN = 1.0
MODEL_TE_MAX = 4.5
MODEL_NE_MIN = 1.0e15
MODEL_NE_MAX = 1.0e22
PIXEL_BAND_NM = (300.0, 950.0)
PIXEL_COUNT = 128
INTRINSIC_SIGMA_NM = 0.04
BAD_PIXELS = (5, 17)
READ_NOISE_DEFAULT = 2.0
DARK_RATE_DEFAULT = 0.2
FULL_WELL_DEFAULT = 1.0e9
EXPOSURE_DEFAULT = 1.0

_MODEL_CACHE: dict[str, Any] = {}


def new_run_dir(milestone: str, run_id: str | None = None) -> tuple[str, Path]:
    rid = run_id or uuid4().hex[:12]
    if len(rid) != 12 or any(ch not in "0123456789abcdef" for ch in rid):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    path = OUT_ROOT / f"{milestone.lower()}-runs" / rid
    if path.exists():
        raise FileExistsError(f"run directory already exists: {path}")
    path.mkdir(parents=True, exist_ok=False)
    return rid, path


def write_json(path: Path, payload: Any) -> None:
    if not isinstance(payload, (dict, list)):
        raise TypeError("JSON payload must be a mapping or list")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _csv_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value: {number}")
        return f"{number:.17g}"
    return str(value)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing empty CSV: {path}")
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_cell(row.get(key)) for key in columns})


def file_sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def aligned_dataset(assumptions: ATM01Assumptions | None = None) -> Any:
    key = "nominal" if assumptions is None else repr(assumptions)
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = build_atm01_dataset(assumptions)
    return _MODEL_CACHE[key]


def nominal_model() -> Any:
    """Return a cached line-vector model over the 29 Ar I witness lines."""

    if "line_model" not in _MODEL_CACHE:
        from scripts.paper01_common import LineVectorModel

        _MODEL_CACHE["line_model"] = LineVectorModel(
            n_ar=REFERENCE_TOTAL_AR, line_of_sight_m=REFERENCE_LOS,
        )
    return _MODEL_CACHE["line_model"]


def steady_for(te: float, ne: float, total_ar: float = REFERENCE_TOTAL_AR) -> Any:
    dataset = aligned_dataset()
    return solve_atm01_steady(
        dataset, electron_temperature_eV=float(te),
        electron_density_m3=float(ne), total_argon_m3=float(total_ar),
    )


def line_table_for(
    te: float, ne: float, total_ar: float = REFERENCE_TOTAL_AR,
) -> list[dict[str, Any]]:
    dataset = aligned_dataset()
    steady = steady_for(te, ne, total_ar)
    return atm01_line_table(
        dataset, steady.state_ids, steady.population_m3,
        line_of_sight_m=REFERENCE_LOS, wavelength_medium=WavelengthMedium.VACUUM,
    )


def line_vector(te: float, ne: float, total_ar: float = REFERENCE_TOTAL_AR) -> np.ndarray:
    if total_ar == REFERENCE_TOTAL_AR:
        return nominal_model().vector(float(te), float(ne))
    return _line_vector_at_total(te, ne, total_ar)


def _line_vector_at_total(te: float, ne: float, total_ar: float) -> np.ndarray:
    model = nominal_model()
    dataset = aligned_dataset()
    steady = solve_atm01_steady(
        dataset, electron_temperature_eV=float(te),
        electron_density_m3=float(ne), total_argon_m3=float(total_ar),
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3,
        line_of_sight_m=model.line_of_sight_m,
    )
    lookup = {
        str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
        for row in table
    }
    return np.asarray([lookup[item] for item in model.ids], dtype=np.float64)


def extended_line_vector(te: float, ne: float) -> np.ndarray:
    """29 Ar I lines + 3 synthetic Ar II visible lines, returned in extended-ID order."""

    ids = list(extended_line_ids())
    table = line_table_for(te, ne)
    lookup = {
        str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
        for row in table
    }
    return np.asarray([lookup[item] for item in ids], dtype=np.float64)


def extended_line_ids() -> tuple[str, ...]:
    model = nominal_model()
    ar2 = ("ArII:4p1->4s1", "ArII:4p2->4s2", "ArII:4p3->4s3")
    return tuple(model.ids) + ar2


def extended_log_jacobian(
    te: float, ne: float, step: float = 1.0e-4,
) -> tuple[np.ndarray, np.ndarray]:
    vec = extended_line_vector(te, ne)
    te_p = extended_line_vector(te * math.exp(step), ne)
    te_m = extended_line_vector(te * math.exp(-step), ne)
    ne_p = extended_line_vector(te, ne * math.exp(step))
    ne_m = extended_line_vector(te, ne * math.exp(-step))
    jac = np.column_stack(((te_p - te_m) / (2 * step), (ne_p - ne_m) / (2 * step)))
    return vec, jac


def _load_historical(split: str) -> list[dict[str, Any]]:
    if split not in ("train", "validation", "blind"):
        raise ValueError(f"unsupported historical split: {split}")
    rows = list(csv.DictReader((HISTORICAL_ATM03 / "sample_index.csv").open(encoding="utf-8")))
    selected = [row for row in rows if row["split"] == split]
    line_rows = list(
        csv.DictReader((HISTORICAL_ATM03 / "line_radiances.csv").open(encoding="utf-8"))
    )
    by_sample: dict[str, list[dict[str, str]]] = {}
    for row in line_rows:
        if row["split"] == split:
            by_sample.setdefault(row["sample_id"], []).append(row)
    model = nominal_model()
    result = []
    for row in selected:
        raw = by_sample.get(row["sample_id"], [])
        if row["layer"] == "eedf_shape_public_ar1":
            # Historical EEDF rows use M2 transition ids; sort by wavelength to align with 29 lines.
            if len(raw) != len(model.ids):
                raise ValueError(f"expected 29 EEDF lines for {row['sample_id']}; got {len(raw)}")
            ordered = sorted(raw, key=lambda item: float(item["wavelength_nm"]))
            vector = np.asarray(
                [float(item["integrated_line_radiance_W_m2_sr"]) for item in ordered],
                dtype=np.float64,
            )
            if not np.allclose(
                np.asarray([float(item["wavelength_nm"]) for item in ordered]),
                model.wavelengths_nm, atol=0.6,
            ):
                raise ValueError(f"EEDF line wavelength order mismatch for {row['sample_id']}")
        else:
            lookup = {
                item["transition_id"]: float(item["integrated_line_radiance_W_m2_sr"])
                for item in raw
            }
            if not all(item in lookup for item in model.ids):
                raise ValueError(f"missing 29-line vector entries for {row['sample_id']}")
            vector = np.asarray([lookup[item] for item in model.ids], dtype=np.float64)
        result.append({
            "sample_id": row["sample_id"],
            "split": split,
            "layer": row["layer"],
            "model_family": row["model_family"],
            "distribution_family": row["distribution_family"],
            "energy_gap_convention": row["energy_gap_convention"],
            "reference_temperature_eV": (
                float(row["reference_temperature_eV"])
                if row["reference_temperature_eV"].strip() else None
            ),
            "truth_temperature_eV": float(row["electron_temperature_eV"]),
            "truth_density_m3": float(row["electron_density_m3"]),
            "total_argon_m3": float(row["total_argon_m3"]),
            "truth_vector": vector,
        })
    return result


def historical_cases(split: str) -> list[dict[str, Any]]:
    key = f"historical_{split}"
    if key not in _MODEL_CACHE:
        _MODEL_CACHE[key] = _load_historical(split)
    return list(_MODEL_CACHE[key])


# ---------------------------------------------------------------------------
# Pixel instrument model and linear line-to-pixel transfer matrix
# ---------------------------------------------------------------------------

def _build_pixel_instrument(
    *,
    exposure_s: float = EXPOSURE_DEFAULT,
    dark_rate_counts_s: float = DARK_RATE_DEFAULT,
    read_noise_std_counts: float = READ_NOISE_DEFAULT,
    full_well_counts: float = FULL_WELL_DEFAULT,
    band_nm: tuple[float, float] = PIXEL_BAND_NM,
    pixel_count: int = PIXEL_COUNT,
    fwhm_nm: float = 0.15,
    bad_pixels: tuple[int, ...] = BAD_PIXELS,
) -> GeneralSpectrometerModel:
    base = build_generic_silicon_oes_model(
        exposure_s=float(exposure_s),
        conversion_counts_m2_sr_per_joule=1.0e6,
        ilsf_fwhm_m=float(fwhm_nm) * 1e-9,
        dark_rate_counts_s=float(dark_rate_counts_s),
        read_noise_std_counts=float(read_noise_std_counts),
        full_well_counts=float(full_well_counts),
        wavelength_min_m=float(band_nm[0]) * 1e-9,
        wavelength_max_m=float(band_nm[1]) * 1e-9,
        pixel_count=int(pixel_count),
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    if bad_pixels:
        try:
            return dataclasses.replace(base, bad_pixel_indices=tuple(int(i) for i in bad_pixels))
        except Exception:
            from arspectwin.instrument.general import GeneralSpectrometerModel

            payload = {
                field: getattr(base, field) for field in base.__dataclass_fields__
            }
            payload["bad_pixel_indices"] = tuple(int(i) for i in bad_pixels)
            return GeneralSpectrometerModel(**payload)
    return base


def pixel_transfer_matrix(
    instrument: GeneralSpectrometerModel | None = None,
) -> np.ndarray:
    """Linear transfer matrix mapping 29 integrated line radiances to pixel signal counts.

    Uses the existing general spectrometer simulation on normalized Gaussian line
    profiles (intrinsic sigma 0.04 nm); validated against the full model elsewhere.
    """

    if instrument is None:
        instrument = _build_pixel_instrument(
            exposure_s=1.0, dark_rate_counts_s=0.0, read_noise_std_counts=0.0,
            full_well_counts=1.0e12, bad_pixels=(),
        )
    model = nominal_model()
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    wavelength = np.linspace(float(edges[0]), float(edges[-1]), 12001)
    sigma = INTRINSIC_SIGMA_NM * 1e-9
    matrix = np.zeros((edges.size - 1, len(model.ids)), dtype=np.float64)
    for index, line_wavelength_nm in enumerate(model.wavelengths_nm):
        center = float(line_wavelength_nm) * 1e-9
        if center < float(edges[0]) or center > float(edges[-1]):
            continue
        density = np.exp(-0.5 * ((wavelength - center) / sigma) ** 2) / (
            sigma * math.sqrt(2.0 * math.pi)
        )
        # Ensure unit integrated radiance on this grid.
        integral = float(np.trapezoid(density, wavelength))
        if integral <= 0.0:
            raise ValueError("zero normalized line profile")
        density = density / integral
        if np.max(density) == 0.0:
            continue
        obs = simulate_general_spectrometer(
            wavelength, density, instrument, wavelength_medium=WavelengthMedium.VACUUM,
        )
        linear = np.asarray(obs.expected_linear_counts, dtype=np.float64)
        dark_total = instrument.dark_rate_counts_s * instrument.exposure_s
        signal = (linear - dark_total) / instrument.exposure_s
        matrix[:, index] = signal
    return matrix


def pixel_expected_counts(
    line_radiances: np.ndarray,
    matrix: np.ndarray,
    instrument: GeneralSpectrometerModel,
) -> tuple[np.ndarray, np.ndarray]:
    signal_rate = matrix @ np.asarray(line_radiances, dtype=np.float64)
    signal = signal_rate * instrument.exposure_s
    dark = instrument.dark_rate_counts_s * instrument.exposure_s
    total = signal + dark
    return total, signal


def simulate_pixel_observation(
    line_radiances: np.ndarray,
    matrix: np.ndarray,
    instrument: GeneralSpectrometerModel,
    *,
    seed: int,
) -> dict[str, Any]:
    total, signal = pixel_expected_counts(line_radiances, matrix, instrument)
    saturated = total > instrument.full_well_counts
    bad_mask = np.zeros(total.shape, dtype=bool)
    for index in instrument.bad_pixel_indices:
        bad_mask[int(index)] = True
    valid = (~saturated) & (~bad_mask)
    rng = np.random.default_rng(int(seed))
    sampled = rng.poisson(np.maximum(total, 0.0)).astype(np.float64)
    sampled += rng.normal(0.0, instrument.read_noise_std_counts, size=total.shape)
    sampled = np.maximum(sampled, 0.0)
    oracle_variance = np.maximum(total, 0.0) + instrument.read_noise_std_counts ** 2
    observed_variance = np.maximum(sampled, 0.0) + instrument.read_noise_std_counts ** 2
    return {
        "total_mean": total,
        "signal_mean": signal,
        "sampled": sampled,
        "valid_mask": valid,
        "saturated_mask": saturated,
        "bad_pixel_mask": bad_mask,
        "oracle_variance": oracle_variance,
        "observed_variance": observed_variance,
        "seed": int(seed),
    }


def model_variance(predicted_total: np.ndarray, instrument: GeneralSpectrometerModel) -> np.ndarray:
    return np.maximum(predicted_total, 0.0) + instrument.read_noise_std_counts ** 2


def default_pixel_model() -> tuple[GeneralSpectrometerModel, np.ndarray]:
    key = "pixel_default"
    if key not in _MODEL_CACHE:
        instrument = _build_pixel_instrument()
        matrix = pixel_transfer_matrix(
            _build_pixel_instrument(
                exposure_s=1.0, dark_rate_counts_s=0.0, read_noise_std_counts=0.0,
                full_well_counts=1.0e12, bad_pixels=(),
            )
        )
        _MODEL_CACHE[key] = (instrument, matrix)
    return _MODEL_CACHE[key]


def exposure_for_target_snr(
    peak_signal_rate: float, dark_rate: float, read_noise_std: float, target_snr: float,
) -> float:
    if peak_signal_rate <= 0.0 or target_snr <= 0.0:
        raise ValueError("peak signal rate and target SNR must be positive")
    a = peak_signal_rate ** 2
    b = target_snr ** 2 * (peak_signal_rate + dark_rate)
    c = target_snr ** 2 * read_noise_std ** 2
    return float((b + math.sqrt(b * b + 4.0 * a * c)) / (2.0 * a))


def instrument_audit(
    instrument: GeneralSpectrometerModel, matrix: np.ndarray, model: Any,
) -> dict[str, Any]:
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    centers = np.asarray(instrument.pixel_centers_m, dtype=np.float64)
    if edges.size != centers.size + 1 or np.any(np.diff(edges) <= 0.0):
        raise ValueError("invalid pixel edges/centers")
    if not np.allclose(centers, 0.5 * (edges[:-1] + edges[1:]), rtol=0.0, atol=1e-18):
        raise ValueError("pixel centers are not edge midpoints")
    if matrix.shape != (centers.size, len(model.ids)):
        raise ValueError("transfer matrix shape does not match pixels/lines")
    if not np.all(np.isfinite(matrix)) or np.any(matrix < 0.0):
        raise ValueError("transfer matrix must be finite and nonnegative")
    hash_payload = {
        "edges": edges.tolist(),
        "centers": centers.tolist(),
        "fwhm": np.asarray(instrument.ilsf_fwhm_m).tolist(),
        "response": np.asarray(instrument.response).tolist(),
        "exposure_s": instrument.exposure_s,
        "conversion": instrument.conversion_counts_m2_sr_per_joule,
        "dark_rate": instrument.dark_rate_counts_s,
        "read_noise": instrument.read_noise_std_counts,
        "full_well": instrument.full_well_counts,
        "adc_bits": instrument.adc_bits,
        "bad_pixels": list(instrument.bad_pixel_indices),
    }
    identity = "sha256:" + hashlib.sha256(
        json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "instrument_model_id": instrument.model_id,
        "instrument_identity_sha256": identity,
        "pixel_count": int(centers.size),
        "pixel_width_min_m": float(np.min(np.diff(edges))),
        "pixel_width_max_m": float(np.max(np.diff(edges))),
        "pixel_centers_strictly_increasing": bool(np.all(np.diff(centers) > 0.0)),
        "pixel_edges_strictly_increasing": bool(np.all(np.diff(edges) > 0.0)),
        "bad_pixel_indices": list(instrument.bad_pixel_indices),
        "read_noise_std_counts": instrument.read_noise_std_counts,
        "dark_rate_counts_s": instrument.dark_rate_counts_s,
        "exposure_s": instrument.exposure_s,
        "full_well_counts": instrument.full_well_counts,
        "transfer_matrix_shape": list(matrix.shape),
        "transfer_matrix_nonnegative": True,
    }


def truth_vector_from_case(case: dict[str, Any]) -> np.ndarray:
    return np.asarray(case["truth_vector"], dtype=np.float64)


def model_identity() -> str:
    return atm01_model_identity(aligned_dataset())


def m2_repository() -> M2PublicSourceRepository:
    return M2PublicSourceRepository.for_project_root(ROOT)


# ---------------------------------------------------------------------------
# Style-v2 figure helpers (research figures; no page renderer required)
# ---------------------------------------------------------------------------

def configure_figure_style() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Microsoft YaHei"],
        "mathtext.fontset": "custom",
        "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic",
        "mathtext.bf": "Times New Roman:bold",
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.edgecolor": "#686868",
        "axes.linewidth": 0.65,
        "xtick.color": "#202020",
        "ytick.color": "#202020",
        "text.color": "#202020",
        "axes.labelcolor": "#202020",
        "axes.facecolor": "#FFFFFF",
        "figure.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "lines.linewidth": 0.75,
        "axes.grid": False,
    })


def save_figure(fig: Any, directory: Path, name: str, caption: str) -> dict[str, Any]:
    import re

    import matplotlib.pyplot as plt
    from matplotlib.text import Text
    from PIL import Image

    width_mm = 150.0
    directory.mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fw, fh = float(fig.bbox.width), float(fig.bbox.height)
    out_of_view_ticks: set[int] = set()
    for ax in fig.axes:
        x0, x1 = sorted(float(v) for v in ax.get_xlim())
        y0, y1 = sorted(float(v) for v in ax.get_ylim())
        for ticks, lo, hi in (
            (ax.xaxis.get_major_ticks(), x0, x1),
            (ax.yaxis.get_major_ticks(), y0, y1),
        ):
            for tick in ticks:
                loc = float(tick.get_loc())
                if loc < lo or loc > hi:
                    out_of_view_ticks.add(id(tick.label1))
                    out_of_view_ticks.add(id(tick.label2))
    overflow = []
    checked = 0
    for artist in fig.findobj(Text):
        if (
            artist.get_visible()
            and artist.get_text().strip()
            and id(artist) not in out_of_view_ticks
        ):
            checked += 1
            bb = artist.get_window_extent(renderer)
            if bb.x0 < -2.0 or bb.y0 < -2.0 or bb.x1 > fw + 2.0 or bb.y1 > fh + 2.0:
                overflow.append((artist.get_text()[:30], round(bb.x0, 1), round(bb.y0, 1)))
    if overflow:
        raise ValueError(f"{name} has text outside canvas bounds: {overflow[:4]}")
    paths: dict[str, Path] = {}
    for suffix in ("svg", "pdf", "png"):
        path = directory / f"{name}.{suffix}"
        fig.savefig(path, dpi=300 if suffix == "png" else None)
        paths[suffix] = path
    plt.close(fig)
    pdf_bytes = paths["pdf"].read_bytes()
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", pdf_bytes)
    if box is None:
        raise ValueError(f"PDF MediaBox missing for {name}")
    actual_width = float(box.group(1)) * 25.4 / 72.0
    if abs(actual_width - width_mm) > 0.05:
        raise ValueError(f"{name} width {actual_width:.3f} mm != 150 mm")
    if b"STIXGeneral" in pdf_bytes:
        raise ValueError(f"{name} PDF contains STIXGeneral math font")
    with Image.open(paths["png"]) as image:
        png_size = list(image.size)
    return {
        "name": name,
        "caption": caption,
        "pdf_width_mm": actual_width,
        "png_pixel_size": png_size,
        "pdf_embeds_times_new_roman": b"TimesNewRoman" in pdf_bytes,
        "text_artists_inside_canvas_count": checked,
        "files": {suffix: path.relative_to(ROOT).as_posix() for suffix, path in paths.items()},
        "sha256": {
            suffix: hashlib.sha256(path.read_bytes()).hexdigest()
            for suffix, path in paths.items()
        },
    }
