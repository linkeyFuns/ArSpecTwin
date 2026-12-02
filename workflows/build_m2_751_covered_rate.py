"""Covered-table Maxwellian contribution, never a repaired or admissible total rate."""

import argparse
import math
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad
from scipy.special import gammainc, gammaincc

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import LXCatCrossSectionProcess, parse_lxcat_cross_sections
from arspectwin.kinetics.ngfsrdw_stepwise import (
    _table,
    average_ngfsrdw_maxwellian,
    map_ngfsrdw_processes,
)
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "reports/m2_751_donor_budget_20261027_v0.1.0"
VERIFICATION = ROOT / "reports/m2_751_donor_verification_20261027_v0.1.0/verification.json"
SOURCE = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml"
MANIFEST = "751-covered.manifest.json"
TEMPERATURES = (2.25, 2.5, 2.75)


def covered_contribution(
    process: LXCatCrossSectionProcess, temperature_eV: float
) -> dict[str, Any]:
    """Integrate the original interpolant only between its first and last sample."""
    energy, sigma, threshold = _table(process)
    if isinstance(temperature_eV, bool) or not math.isfinite(temperature_eV) or temperature_eV <= 0:
        raise ValueError("positive finite electron temperature required")
    if energy[0] <= threshold:
        raise ValueError("diagnostic requires an unsupported threshold interval")
    scale = float(np.max(sigma))
    values, errors = [], []
    for left, right, sl, sr in zip(energy[:-1], energy[1:], sigma[:-1], sigma[1:], strict=True):

        def kernel(e: float, left: float, right: float, sl: float, sr: float) -> float:
            cross_section = (sl + (sr - sl) * (e - left) / (right - left)) / scale
            return float(cross_section * e * math.exp(-e / temperature_eV))

        value, error = quad(
            kernel,
            float(left),
            float(right),
            args=(left, right, sl, sr),
            epsabs=1e-12,
            epsrel=1e-10,
        )
        values.append(value)
        errors.append(error)
    factor = (
        2
        / math.sqrt(math.pi)
        * math.sqrt(2 * elementary_charge / m_e)
        * scale
        / temperature_eV**1.5
    )
    contribution = factor * math.fsum(values)
    if not math.isfinite(contribution) or contribution <= 0:
        raise ValueError("invalid or underflowing covered contribution")
    return dict(
        product_kind="covered_interval_diagnostic",
        temperature_eV=temperature_eV,
        covered_contribution_m3_s=contribution,
        quadrature_absolute_error_m3_s=factor * math.fsum(errors),
        integration_min_eV=float(energy[0]),
        integration_max_eV=float(energy[-1]),
        segments_integrated=len(energy) - 1,
        nominal_threshold_eV=threshold,
        uncovered_gap_energy_probability=float(
            gammainc(1.5, energy[0] / temperature_eV) - gammainc(1.5, threshold / temperature_eV)
        ),
        uncovered_tail_energy_probability=float(gammaincc(1.5, energy[-1] / temperature_eV)),
        gap_contribution_m3_s=None,
        tail_contribution_m3_s=None,
        total_rate_coefficient_m3_s=None,
        physical_rate_error_bounded=False,
        eligible_for_temperature_rate_selection=False,
    )


def figure(root: Path, rows: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for policy, color in (("zero_onset", "#365972"), ("clipped_table", "#C8903E")):
        selected = [r for r in rows if r["baseline_onset_policy"] == policy]
        for ax, field in zip(
            axes,
            ("covered_over_stepwise_reference", "covered_over_all_incoming_reference"),
            strict=True,
        ):
            ax.plot(TEMPERATURES, [r[field] for r in selected], "o-", label=policy, color=color)
            ax.set(xlabel="Te / eV", xticks=TEMPERATURES)
            ax.grid(alpha=0.2)
            ax.legend(fontsize=8)
    axes[0].axhline(1, color="gray", ls="--", lw=0.8)
    axes[0].set(
        title="Relative to included stepwise supply", ylabel="Covered contribution / reference"
    )
    axes[1].set(title="Relative to all modeled supply", ylabel="Covered contribution / reference")
    fig.suptitle("1s4 -> 2p5: original covered interval only; saved populations fixed")
    for extension in ("png", "svg"):
        fig.savefig(root / f"covered-comparison.{extension}", dpi=180)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT, SOURCE])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("new independent output required")
    _, sources = checked_parent(PARENT, "751-donors.manifest.json")
    verification = read_json(VERIFICATION)
    if (
        verification["status"] != "passed"
        or verification["manifest_sha256"] != pin(PARENT / "751-donors.manifest.json")["sha256"]
    ):
        raise ValueError("verified donor reference required")
    gap = read_json(PARENT / "gap.json")
    provenance = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
    entry = next(e for e in provenance["files"] if e["initial_state"] == "1s4")
    raw = ROOT / entry["path"]
    if pin(raw)["sha256"] != entry["sha256"] or provenance["human_review_granted"]:
        raise ValueError("original unreviewed source bytes required")
    processes = parse_lxcat_cross_sections(raw.read_text(encoding="utf-8")).processes
    target = [p for p in processes if p.process_id == gap["existing_gap"]["process_id"]]
    if len(target) != 1:
        raise ValueError("one exact raw process required")
    process = target[0]
    atomic_path = Path(gap["fixed_conditions"]["atomic_path"])
    mapped = map_ngfsrdw_processes((process,), load_atomic_snapshot(atomic_path).snapshot)[0]
    if (mapped.lower_paschen, mapped.upper_paschen, mapped.threshold_interval_supported) != (
        "1s4",
        "2p5",
        False,
    ):
        raise ValueError("exact unsupported 1s4->2p5 identity required")
    sources = merge_sources(
        [
            *sources,
            *(
                pin(p)
                for p in (
                    SOURCE,
                    raw,
                    atomic_path,
                    VERIFICATION,
                    Path(__file__),
                    ROOT / "tests/test_751_covered_rate.py",
                )
            ),
        ]
    )
    parallel_check(sources)
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        started_at=now(),
        source_bindings=sources,
        covered_integrals_attempted=0,
        covered_integrals_completed=0,
        strict_average_rejections=0,
        complete_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        fits=0,
        quality_gates_changed=False,
        default_promoted=False,
        human_review_granted=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        atomic_json(
            root / "request.snapshot.json",
            dict(
                process_id=process.process_id,
                lower_level_id=mapped.lower_level_id,
                upper_level_id=mapped.upper_level_id,
                lower_J="1",
                upper_J="0",
                atomic_gap_eV=mapped.atomic_gap_eV,
                nominal_threshold_eV=process.threshold_eV,
                first_sample_eV=process.energy_eV[0],
                last_sample_eV=process.energy_eV[-1],
                sample_count=len(process.energy_eV),
                temperatures_eV=TEMPERATURES,
                source_review_status="unreviewed",
                threshold_interval_supported=False,
                interpolation="original piecewise linear",
                integration_scope="first sample to last sample only; no fill/extrapolation",
                raw_arrays_copied=False,
            ),
        )
        diagnostics: list[dict[str, Any]] = []
        rejected = []
        for temperature in TEMPERATURES:
            for policy in ("zero_onset", "clipped_table"):
                try:
                    average_ngfsrdw_maxwellian(process, temperature, onset_policy=policy)
                except ValueError as error:
                    if "missing threshold interval" not in str(error):
                        raise
                    rejected.append(
                        dict(
                            temperature_eV=temperature,
                            onset_policy=policy,
                            status="rejected_missing_threshold_interval",
                            message=str(error),
                        )
                    )
                    m["strict_average_rejections"] += 1
                else:
                    raise ValueError("original full-rate guard unexpectedly accepted this table")
            m["covered_integrals_attempted"] += 1
            diagnostics.append(covered_contribution(process, temperature))
            m["covered_integrals_completed"] += 1
            atomic_json(root / MANIFEST, m)
        comparisons = []
        for saved in read_json(PARENT / "summary.json")["cases"]:
            diagnostic = next(
                d for d in diagnostics if d["temperature_eV"] == saved["temperature_eV"]
            )
            coefficient = diagnostic["covered_contribution_m3_s"]
            comparisons.append(
                dict(
                    temperature_eV=saved["temperature_eV"],
                    baseline_onset_policy=saved["onset_policy"],
                    covered_contribution_m3_s=coefficient,
                    k_equal_modeled_stepwise_m3_s=saved["k_equal_modeled_stepwise_m3_s"],
                    k_equal_all_modeled_incoming_m3_s=saved["k_equal_all_modeled_incoming_m3_s"],
                    covered_over_stepwise_reference=coefficient
                    / saved["k_equal_modeled_stepwise_m3_s"],
                    covered_over_all_incoming_reference=coefficient
                    / saved["k_equal_all_modeled_incoming_m3_s"],
                    fixed_population_covered_flux_s=coefficient
                    * saved["missing_donor_density_factor_m3"],
                    feedback_solved=False,
                    total_rate_coefficient_m3_s=None,
                )
            )
        atomic_json(root / "covered.json", dict(diagnostics=diagnostics))
        atomic_json(root / "strict-rejections.json", dict(checks=rejected))
        atomic_json(root / "comparisons.json", dict(records=comparisons))
        _csv(root / "covered.csv", diagnostics)
        _csv(root / "comparisons.csv", comparisons)
        figure(root, comparisons)
        parallel_check(sources)
        m.update(status="completed", completed_at=now(), comparison_rows=len(comparisons))
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        m["elapsed_s"] = perf_counter() - start
        m["output_hashes"] = {
            p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST
        }
        m["content_sha256"] = digest({k: v for k, v in m.items() if k != "content_sha256"})
        atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    m = build(parser.parse_args().output)
    print(
        {k: m[k] for k in ("status", "covered_integrals_completed", "comparison_rows", "elapsed_s")}
    )
