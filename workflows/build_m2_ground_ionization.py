"""Isolated Puech ground-ionization reference rates, without CR promotion."""

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from arspectwin.atomic.lxcat import parse_lxcat_cross_sections
from arspectwin.kinetics.ionization_average import average_ionization_maxwellian
from arspectwin.learn.m1_frozen_predictor import digest, pin
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml"


def build(output: Path) -> dict[str, Any]:
    metadata = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
    raw = ROOT / metadata["raw_artifact"]["path"]
    no_links(raw.absolute())
    if pin(raw)["sha256"] != "sha256:" + metadata["raw_artifact"]["sha256"]:
        raise ValueError("raw Puech source hash mismatch")
    dataset = parse_lxcat_cross_sections(raw.read_text(encoding="utf-8"))
    selected = [p for p in dataset.processes if p.collision_type == "IONIZATION"]
    if (
        dataset.database_name.removesuffix(" database") != "Puech"
        or len(selected) != 1
        or selected[0].target != "Ar -> +ionized Ar"
        or selected[0].metadata.get("SPECIES") != "e / Ar"
    ):
        raise ValueError("exact single Puech electron/ground-Ar ionization process required")
    process = selected[0]
    sources = [
        pin(p)
        for p in (
            SOURCE,
            raw,
            Path(__file__),
            ROOT / "src/arspectwin/atomic/lxcat.py",
            ROOT / "src/arspectwin/kinetics/ionization_average.py",
            ROOT / "tests/test_ionization_average.py",
        )
    ]
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [SOURCE, raw])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        human_review_granted=False,
        default_promoted=False,
        source_review_status=metadata["review_status"],
        rights=metadata["rights"],
    )
    path = root / "ground-ionization.manifest.json"
    atomic_json(path, m)
    try:
        rows = []
        for temperature in (1.0, 2.0, 2.5, 3.0, 4.0, 5.0):
            for policy in ("zero_onset", "clipped_table"):
                result = average_ionization_maxwellian(process, temperature, onset_policy=policy)
                m["new_rate_averages"] += 1
                rows.append(
                    dict(
                        temperature_eV=temperature,
                        **asdict(result),
                        frequency_at_ne1e16_s=result.rate_coefficient_m3_s * 1e16,
                        frequency_at_ne2e16_s=result.rate_coefficient_m3_s * 2e16,
                    )
                )
        _csv(root / "rates.csv", rows)
        atomic_json(
            root / "source-summary.json",
            dict(
                database=dataset.database_name,
                process_id=process.process_id,
                target=process.target,
                declared_threshold_eV=process.threshold_eV,
                cross_section_points=len(process.energy_eV),
                first_sample_eV=process.energy_eV[0],
                last_sample_eV=process.energy_eV[-1],
                raw_cross_sections_copied=False,
                energy_axis_shifted=False,
                ionization_recombination_inverse_inferred=False,
            ),
        )
        parallel_check(sources)
        m.update(
            status="completed",
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p != path},
        )
        m["content_sha256"] = digest(m)
        atomic_json(path, m)
        return m
    except Exception as exc:
        m.update(status="failed", error=str(exc))
        atomic_json(path, m)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
