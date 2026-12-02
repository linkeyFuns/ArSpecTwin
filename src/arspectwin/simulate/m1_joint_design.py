"""SI joint-domain designs driving the existing status-preserving CPU workflow."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import matplotlib.pyplot as plt
import numpy as np
import scipy
import yaml
from matplotlib.ticker import MaxNLocator
from pydantic import Field, model_validator
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.infer.m1_joint_response_background import _canonical
from arspectwin.schemas import StrictModel
from arspectwin.simulate.design import ParameterDesign, ParameterRange, sample_parameter_design
from arspectwin.simulate.m1_operating_sweep import (
    MANIFEST_NAME,
    BuiltM1OperatingSweep,
    M1OperatingScenario,
    M1OperatingSweepConfig,
    build_m1_operating_sweep_from_config,
    validate_m1_operating_sweep,
)
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST

DESIGN_NAMES = (*TARGET_NAMES, "exposure_s")
DESIGN_UNITS = (*TARGET_UNITS, "s")


class JointParameterRange(StrictModel):
    name: str
    lower: float
    upper: float
    scale: Literal["linear", "log"]

    @model_validator(mode="after")
    def valid_range(self) -> JointParameterRange:
        ParameterRange(self.name, self.lower, self.upper, self.scale)
        return self


class M1JointDesignConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    design_id: str = Field(min_length=1)
    source_demo_directory: Path
    source_case_id: str = Field(min_length=1)
    sample_count: int = Field(ge=3, le=256)
    design_method: Literal["sobol", "lhs"]
    design_seed: int = Field(ge=0, le=2**32 - 1)
    noise_seed: int = Field(ge=0, le=2**32 - 1)
    partition_seed: int = Field(ge=0, le=2**32 - 1)
    train_count: int = Field(ge=1)
    validation_count: int = Field(ge=1)
    test_count: int = Field(ge=1)
    noisy_replicates: int = Field(ge=1, le=8)
    grid_relative_tolerance: float = Field(gt=0, le=1e-3)
    plot_wavelength_bounds_m: tuple[float, float]
    focus_wavelength_bounds_m: tuple[float, float]
    parameter_ranges: tuple[JointParameterRange, ...] = Field(min_length=7, max_length=7)

    @model_validator(mode="after")
    def contract(self) -> M1JointDesignConfig:
        if tuple(r.name for r in self.parameter_ranges) != DESIGN_NAMES:
            raise ValueError("joint parameter order must be six SI targets then exposure_s")
        if self.train_count + self.validation_count + self.test_count != self.sample_count:
            raise ValueError("partition counts must cover the exact joint design")
        if self.design_method == "sobol" and self.sample_count & (self.sample_count - 1):
            raise ValueError("Sobol sample_count must be a power of two")
        for i, bounds in enumerate(self.parameter_ranges):
            if i in (4, 5):
                if bounds.scale != "linear" or bounds.lower <= -1 or bounds.upper >= 1:
                    raise ValueError(
                        "shape fractions require linear scale and bounds inside (-1,1)"
                    )
            elif bounds.lower <= 0:
                raise ValueError(
                    "temperature, column, width, background and exposure must be positive"
                )
        lo, hi = self.plot_wavelength_bounds_m
        a, b = self.focus_wavelength_bounds_m
        if not np.isfinite([lo, hi, a, b, self.grid_relative_tolerance]).all():
            raise ValueError("wavelength bounds and tolerance must be finite")
        if not 0 < lo <= a < b <= hi:
            raise ValueError("focus window must lie inside the positive plot window")
        return self


def sample_m1_joint_design(config: M1JointDesignConfig) -> ParameterDesign:
    """Independent interval mapping; no claim of a physically measured joint distribution."""
    return sample_parameter_design(
        tuple(ParameterRange(r.name, r.lower, r.upper, r.scale) for r in config.parameter_ranges),
        config.sample_count,
        method=config.design_method,
        seed=config.design_seed,
    )


def make_joint_operating_config(
    config: M1JointDesignConfig,
    design: ParameterDesign,
    base_physical: list[float],
    base_exposure_s: float,
) -> tuple[M1OperatingSweepConfig, dict[str, Any]]:
    """Freeze case assignments before observing numerical or detector outcomes."""
    expected = sample_m1_joint_design(config)
    if (
        design.parameters != expected.parameters
        or design.method != expected.method
        or design.seed != expected.seed
        or not np.array_equal(design.values, expected.values)
        or not np.array_equal(design.unit_samples, expected.unit_samples)
    ):
        raise ValueError("joint design does not match its declared configuration")
    base = np.asarray(base_physical, dtype=float)
    if (
        base.shape != (6,)
        or not np.isfinite(base).all()
        or np.any(base[:4] <= 0)
        or np.any(np.abs(base[4:]) >= 1)
        or not np.isfinite(base_exposure_s)
        or base_exposure_s <= 0
    ):
        raise ValueError("joint design requires a positive reference background and valid baseline")
    physical = design.values[:, :6].copy()
    physical[:, 0] *= Boltzmann / elementary_charge
    if not np.isfinite(physical).all() or np.any(physical[:, :4] <= 0):
        raise ValueError("joint design conversion underflow/overflow")
    scenarios = [M1OperatingScenario(scenario_id="reference", group="reference")]
    for i, values in enumerate(physical):
        scenarios.append(
            M1OperatingScenario(
                scenario_id=f"joint-{i:04d}",
                group="joint",
                temperature_factor=values[0] / base[0],
                column_density_factor=values[1] / base[1],
                width_factor=values[2] / base[2],
                background_amplitude_factor=values[3] / base[3],
                response_tilt_fraction=values[4],
                background_slope_fraction=values[5],
                exposure_factor=design.values[i, 6] / base_exposure_s,
            )
        )
    permutation = np.random.default_rng(config.partition_seed).permutation(config.sample_count)
    splits = {"reference": "train"}
    offset = 0
    for name in ("train", "validation", "test"):
        count = getattr(config, f"{name}_count")
        for index in permutation[offset : offset + count]:
            splits[f"joint-{index:04d}"] = name
        offset += count
    # Exact source parameters define groups; no rounding or exposure/noise dependence.
    occupied: dict[str, str] = {}
    for case, values in zip(scenarios, np.vstack([base, physical]), strict=True):
        key = hashlib.sha256(_canonical({"physical": values.tolist()})).hexdigest()
        split = splits[case.scenario_id]
        if key in occupied and occupied[key] != split:
            raise ValueError("identical physical group crosses joint partitions")
        occupied[key] = split
    operating = M1OperatingSweepConfig(
        schema_version="1.0.0",
        sweep_id=config.design_id,
        source_demo_directory=config.source_demo_directory,
        source_case_id=config.source_case_id,
        scenarios=tuple(scenarios),
        random_seed=config.noise_seed,
        noisy_replicates=config.noisy_replicates,
        grid_relative_tolerance=config.grid_relative_tolerance,
        plot_wavelength_bounds_m=config.plot_wavelength_bounds_m,
        focus_wavelength_bounds_m=config.focus_wavelength_bounds_m,
    )
    metadata = dict(
        schema_version="1.0.0",
        config=config.model_dump(mode="json"),
        parameter_order=list(DESIGN_NAMES),
        parameter_units=list(DESIGN_UNITS),
        unit_samples=design.unit_samples.tolist(),
        values_SI=design.values.tolist(),
        case_splits=splits,
        partition_permutation=permutation.tolist(),
        reference_policy="separate fixed reference assigned to train; not a Sobol/LHS point",
        partition_policy="frozen before evaluation; all exposure/noise aliases stay together",
        sampling_assumption="independent interval mapping, not a measured physical distribution",
        temperature_conversion=dict(
            Boltzmann_J_K=Boltzmann,
            elementary_charge_C=elementary_charge,
            scipy_version=scipy.__version__,
            method="T_exc_eV=T_exc_K*Boltzmann/elementary_charge",
        ),
        model_training_performed=False,
    )
    return operating, metadata


def build_m1_joint_design(config_path: str | Path) -> BuiltM1OperatingSweep:
    path = Path(config_path).resolve()
    config = M1JointDesignConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    source = (path.parent / config.source_demo_directory / DEMO_MANIFEST).resolve()
    source_hash = file_sha256(source)
    parent = json.loads(source.read_text(encoding="utf-8"))
    matches = [r for r in parent["case_records"] if r["case_id"] == config.source_case_id]
    if len(matches) != 1 or matches[0]["status"] != "ready":
        raise ValueError("joint source reference must be uniquely ready")
    # The existing builder validates the entire demo and its bound physical inputs before CPU use.
    inputs = {r["role"]: r for r in parent["source_records"]}
    from arspectwin.instrument import load_general_spectrometer_config

    model = load_general_spectrometer_config(inputs["instrument_config"]["path"]).model
    operating, metadata = make_joint_operating_config(
        config,
        sample_m1_joint_design(config),
        matches[0]["truth_physical"],
        model.exposure_s,
    )
    built = build_m1_operating_sweep_from_config(operating, path)
    if file_sha256(source) != source_hash:
        raise ValueError("source manifest changed during joint generation")
    built.payload["joint_design"] = metadata
    return built


def validate_m1_joint_design(directory: str | Path) -> None:
    """Validate stored design and partitions without regenerating spectra/noise or fitting."""
    p = json.loads((Path(directory) / MANIFEST_NAME).read_text(encoding="utf-8"))
    if "joint_design" not in p:
        raise ValueError("joint design metadata missing")
    config = M1JointDesignConfig.model_validate(p["joint_design"]["config"])
    operating, metadata = make_joint_operating_config(
        config,
        sample_m1_joint_design(config),
        p["base_physical"],
        p["base_exposure_s"],
    )
    if p["config"] != operating.model_dump(mode="json") or p["joint_design"] != metadata:
        raise ValueError("joint design or partition metadata mismatch")
    validate_m1_operating_sweep(directory)


def plot_joint_design(built: BuiltM1OperatingSweep, root: Path) -> None:
    """Show design coverage (including failures) and a clearly limited spectral preview."""
    p, arrays = built.payload, built.arrays
    joint = p["joint_design"]
    values = np.asarray(joint["values_SI"])
    fig, axes = plt.subplots(2, 4, figsize=(15, 7), constrained_layout=True)
    for i, ax in enumerate(axes.flat):
        if i == 7:
            ax.axis("off")
            states = Counter(r["status"] for r in p["case_records"])
            ax.text(
                0.02,
                0.9,
                "All declared cases retained\n" + "\n".join(f"{k}: {v}" for k, v in states.items()),
                va="top",
            )
            continue
        spec = joint["config"]["parameter_ranges"][i]
        x = values[:, i]
        for split, color in (("train", "#137a6f"), ("validation", "#b97312"), ("test", "#17324d")):
            select = [joint["case_splits"][f"joint-{j:04d}"] == split for j in range(len(x))]
            y = np.arange(len(x))[select]
            ax.scatter(x[select], y, s=20, color=color, label=split)
        if spec["scale"] == "log":
            ax.set_xscale("log")
        else:
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4))
        ax.set_xlim(spec["lower"], spec["upper"])
        ax.set_title(DESIGN_NAMES[i].replace("_", " "), fontsize=9)
        ax.set_xlabel(DESIGN_UNITS[i])
        ax.set_ylabel("Design index")
        ax.grid(alpha=0.15)
        if i == 0:
            ax.legend(fontsize=8)
    fig.suptitle("M1 joint SI domain | all design points, not recovery accuracy")
    fig.savefig(root / "operating-overview.png", dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(2, 1, figsize=(13, 8), constrained_layout=True)
    wavelength = arrays["pixel_centers_m"] * 1e9
    ready = [
        i for i, r in enumerate(p["case_records"]) if r["status"] in {"ready", "saturation_limited"}
    ]
    displayed = ready[:8]
    for ax, detail in zip(axes, (False, True), strict=True):
        for ci in displayed:
            case = p["case_records"][ci]
            ax.plot(wavelength, arrays["cpu_expected_counts"][ci], lw=1, label=case["case_id"])
        bounds = p["config"]["focus_wavelength_bounds_m" if detail else "plot_wavelength_bounds_m"]
        ax.set_xlim(np.asarray(bounds) * 1e9)
        if not detail:
            ax.set_yscale("symlog", linthresh=10)
            ax.set_ylim(bottom=0)
        elif displayed:
            selected = (wavelength >= bounds[0] * 1e9) & (wavelength <= bounds[1] * 1e9)
            maximum = float(np.max(arrays["cpu_expected_counts"][displayed][:, selected]))
            ax.set_ylim(0, maximum * 1.12 + 1)
        ax.set_xlabel("Wavelength / nm")
        ax.set_ylabel("Expected detector counts")
        ax.grid(alpha=0.15)
        if displayed:
            ax.legend(fontsize=8, ncol=4)
    fig.suptitle(
        f"M1 CPU spectra | first {len(displayed)} usable cases only | all states in manifest"
    )
    fig.savefig(root / "operating-detail.png", dpi=150)
    plt.close(fig)
