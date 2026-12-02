"""Export twelve saved examples to a self-contained bilingual gallery; zero new forwards."""

import argparse
import csv
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform import m2_example_gallery as gallery
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_configured_jobs import verified_result
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.run_m2_noninteger_node import write_rows

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = {
    "zero_onset": (
        "reports/m2_one_factor_controls_20261028_v0.1.0",
        "one-factor.manifest.json",
        "sha256:2f96ac6b36bccaf92309291b4b372712704d35ddc1fec592c0db948109912253",
    ),
    "clipped_table": (
        "reports/m2_onset_controls_20261028_v0.1.0",
        "onset-controls.manifest.json",
        "sha256:7824cd5adc2e4149edbd70c3cd444c235096e81f21a6d18e1235839234e5d8a5",
    ),
}
CHANGES = {
    "ne_x2": ("electron_density_m3", 2e16),
    "beta4_x2": ("beta_1s4", 0.02),
    "beta2_x2": ("beta_1s2", 0.2),
}


def normalized_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        field = "radiance_W_m2_sr" if "radiance_W_m2_sr" in row else "line_radiance_W_m2_sr"
        result.append(
            dict(
                transition_id=row["transition_id"],
                wavelength_nm=float(row["wavelength_nm"]),
                radiance_W_m2_sr=float(row[field]),
            )
        )
    return result


def load_catalog() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    nodes = SavedTemperatureNodes()
    sources = [*nodes.sources, *(pin(p) for p in nodes.artifacts.values())]
    cases = []
    center_request = read_json(nodes.artifacts["center--request.snapshot.json"])
    ids = center_request["resonance_state_ids"]
    spectrum = center_request["spectrum_request"]
    instrument = spectrum["instrument"]
    dark = instrument["exposure_s"] * instrument["dark_rate_counts_s"]
    axis = nodes.views["2.5", "zero_onset"]["wavelength_nm"]
    for policy, (relative, manifest_name, identity) in CONTROLS.items():
        parent = ROOT / relative
        manifest, bound = checked_parent(parent, manifest_name)
        if manifest["content_sha256"] != identity:
            raise ValueError("registered completed control report required")
        sources.extend(bound)
        reference = nodes.views["2.5", policy]
        baseline = dict(
            schema_version="1.0.0",
            temperature_eV=2.5,
            electron_density_m3=float(center_request["electron_density_m3"]),
            beta_1s4=float(center_request["escape_factors"][ids["1s4"]]),
            beta_1s2=float(center_request["escape_factors"][ids["1s2"]]),
            onset_policy=policy,
        )
        for key, temperature in (("base", "2.5"), ("te_low", "2.25"), ("te_high", "2.75")):
            view = nodes.views[temperature, policy]
            request = view["request"]
            if request["spectrum_request"] != spectrum or any(
                (
                    request["electron_density_m3"] != baseline["electron_density_m3"],
                    request["escape_factors"][ids["1s4"]] != baseline["beta_1s4"],
                    request["escape_factors"][ids["1s2"]] != baseline["beta_1s2"],
                )
            ):
                raise ValueError("same baseline density, beta and instrument required")
            archive = nodes.artifacts[
                view["report"] + ("--spectra.npz" if view["report"] == "center" else "--nodes.npz")
            ]
            cases.append(
                gallery.make_case(
                    key,
                    dict(baseline, temperature_eV=float(temperature)),
                    baseline,
                    view["wavelength_nm"],
                    axis,
                    view["counts"],
                    reference["counts"],
                    dark=dark,
                    lines=normalized_lines(view["lines"]),
                    provenance=dict(
                        artifact=str(archive.relative_to(ROOT)),
                        artifact_sha256=pin(archive)["sha256"],
                        parent_identity=nodes.identities[view["report"]],
                    ),
                )
            )
        for key, (field, value) in CHANGES.items():
            child = parent / key
            saved = verified_result(child)
            snapshot = read_json(child / "request.snapshot.json")
            expected = dict(baseline, **{field: value})
            if (
                snapshot["config"] != expected
                or saved["coordinates"] != expected
                or snapshot["spectrum_request"] != spectrum
            ):
                raise ValueError("matching registered single-coordinate control required")
            sources.extend(
                [*saved["source_bindings"], pin(child / "configured-node.manifest.json")]
            )
            with np.load(child / "spectra.npz", allow_pickle=False) as arrays:
                if not np.array_equal(arrays["pixel_centers_m"] * 1e9, axis):
                    raise ValueError("same detector pixels required")
                with (child / "lines.csv").open(encoding="utf-8", newline="") as stream:
                    lines = normalized_lines(list(csv.DictReader(stream)))
                cases.append(
                    gallery.make_case(
                        key,
                        expected,
                        baseline,
                        axis,
                        axis,
                        arrays["expected_linear_counts"],
                        reference["counts"],
                        dark=dark,
                        lines=lines,
                        provenance=dict(
                            artifact=str((child / "spectra.npz").relative_to(ROOT)),
                            artifact_sha256=pin(child / "spectra.npz")["sha256"],
                            parent_identity=saved["content_sha256"],
                        ),
                    )
                )
    sources = merge_sources(
        [
            *sources,
            pin(Path(__file__)),
            pin(Path(gallery.__file__)),
            pin(ROOT / "workflows/build_m2_te2p5_holdout.py"),
            pin(ROOT / "workflows/run_m2_noninteger_node.py"),
            pin(ROOT / "src/arspectwin/identifiability/single_factor_response.py"),
        ]
    )
    parallel_check(sources)
    return dict(
        schema_version="1.0.0",
        wavelength_medium="air",
        wavelength_nm=axis,
        dark_counts=dark,
        spectrum_request=spectrum,
        cases=cases,
        source_review_status="unreviewed",
        human_review_granted=False,
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
    ), sources


def build(output: Path) -> dict[str, Any]:
    data, sources = load_catalog()
    root = output.resolve()
    no_links(output.absolute())
    safe_output(root, [Path(record["path"]) for record in sources])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("export inside frozen artifacts forbidden")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        cases=len(data["cases"]),
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        human_review_granted=False,
        source_review_status="unreviewed",
        default_promoted=False,
    )
    try:
        atomic_json(root / "cases.json", data)
        write_rows(
            root / "case-summary.csv",
            [dict(case_id=c["case_id"], **c["config"], **c["metrics"]) for c in data["cases"]],
        )
        write_rows(
            root / "case-lines.csv",
            [dict(case_id=c["case_id"], **line) for c in data["cases"] for line in c["lines"]],
        )
        for language in ("zh", "en"):
            (root / f"index.{language}.html").write_text(
                gallery.render(data, language), encoding="utf-8"
            )
        parallel_check(sources)
        manifest.update(
            status="completed", output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()}
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "examples.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(result["status"], result["cases"], "saved examples; 0 new forwards")


if __name__ == "__main__":
    main()
