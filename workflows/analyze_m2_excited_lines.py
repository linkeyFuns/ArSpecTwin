"""Compare saved excited-return cases without running the forward model."""

import csv
import json
from pathlib import Path

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent

BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")
OLD = Path("reports/m2_multipatch_20261116_v0.1.0")
NEW = Path("reports/m2_excited_return_20261116_v0.1.0")
OUT = Path("reports/m2_excited_line_analysis_20261119_v0.1.0")


def compare(transitions, old, new, policy):
    ids = [str(x) for x in old["state_ids"]]
    if ids != [str(x) for x in new["state_ids"]] or len(ids) != len(set(ids)):
        raise ValueError("population state order mismatch")
    if len(transitions) != len(old["line_radiance"]) or len(transitions) != len(
        new["line_radiance"]
    ):
        raise ValueError("line count mismatch")
    rows = []
    for i, transition in enumerate(transitions):
        j = ids.index(transition.upper_level_id)
        b, n = float(old["line_radiance"][i]), float(new["line_radiance"][i])
        pb, pn = float(old["population_m3"][j]), float(new["population_m3"][j])
        if not np.all(np.isfinite([b, n, pb, pn])) or min(b, n, pb, pn) < 0:
            raise ValueError("invalid radiance or population")
        if not np.isclose(n * pb, b * pn, rtol=1e-11, atol=0):
            raise ValueError("line and upper population change disagree")
        rows.append(
            dict(
                policy=policy,
                transition_id=transition.transition_id,
                wavelength_nm=transition.wavelength_nm,
                upper_level_id=transition.upper_level_id,
                baseline_radiance=b,
                modified_radiance=n,
                delta_radiance=n - b,
                relative_change=(n - b) / b if b else None,
                baseline_population_m3=pb,
                modified_population_m3=pn,
            )
        )
    return sorted(rows, key=lambda x: abs(x["delta_radiance"]), reverse=True)


def main():
    sources = []
    for parent, manifest in (
        (BASE, "te2p5.manifest.json"),
        (OLD, "manifest.json"),
        (NEW, "manifest.json"),
    ):
        _, bindings = checked_parent(parent, manifest)
        sources.extend(bindings)
    spec = read_json(BASE / "request.snapshot.json")
    atomic_path = Path(spec["atomic_path"])
    sources = merge_sources([*sources, pin(atomic_path), pin(Path(__file__))])
    atomic = load_atomic_snapshot(atomic_path).snapshot
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        with (
            np.load(OLD / f"{policy}.npz", allow_pickle=False) as old,
            np.load(NEW / f"{policy}.npz", allow_pickle=False) as new,
        ):
            rows.extend(compare(atomic.transitions, old, new, policy))
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / "lines.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    payload = dict(
        source_bindings=sources,
        outputs=[pin(OUT / "lines.csv")],
        rows=len(rows),
        population_solves=0,
        spectrum_forwards=0,
        rate_averages=0,
    )
    (OUT / "manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for policy in ("zero_onset", "clipped_table"):
        print(
            policy,
            [
                (r["wavelength_nm"], r["delta_radiance"], r["relative_change"], r["upper_level_id"])
                for r in rows
                if r["policy"] == policy
            ][:5],
        )


if __name__ == "__main__":
    main()
