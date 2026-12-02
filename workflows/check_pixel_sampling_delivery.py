"""Finite saved-file audit, without forward models, optimization or figure regeneration."""

import argparse
import json
from pathlib import Path

import numpy as np

from arspectwin.infer import m1_saved_mean_robustness as seals
from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.simulate import m1_pixel_sampling_scan as study
from arspectwin.simulate import m1_velocity_instrument_scan_v2 as parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory.resolve()
    spec, state = read_json(root / study.INPUTS), study.inspect(root)
    result = read_json(root / study.RESULT)
    seals.check_seal(result)
    seals.check_sources(spec["source_bindings"])
    assert state["status"] == result["status"] == "completed"
    assert len(result["rows"]) == 32
    assert len(result["diagnostics"]) == 64
    assert len(result["line_records"]) == 384
    controls, reused = 0, 0
    refs = {r["point_index"]: r for r in spec["baseline_records"]}
    with np.load(root / study.ARRAYS, allow_pickle=False) as new, np.load(
        Path(spec["config"]["parent_directory"]) / parent.ARRAYS,
        allow_pickle=False,
    ) as old:
        for key in new.files:
            assert np.isfinite(new[key]).all(), key
        for row in result["rows"]:
            prefix = f"case_{row['condition_index']:03d}_"
            n, gi = row["pixel_count"], row["geometry_index"]
            assert new[prefix + "line_counts"].shape == (n,)
            assert new[prefix + "raw_jacobians"].shape == (2, n, 2)
            assert new[prefix + "raw_amplitudes"].shape == (n, 12)
            assert new[f"geometry_{gi:03d}_pixel_edges_m"].shape == (n + 1,)
            if row["reuse_baseline"]:
                ri = refs[row["point_index"]]["condition_index"]
                assert np.array_equal(new[prefix + "line_counts"], old["line_counts"][ri])
                assert np.array_equal(new[prefix + "CPU_counts"], old[f"CPU_condition_{ri:03d}"])
                reused += 1
            if prefix + "CPU_counts" in new.files:
                controls += 1
        fields = len(new.files)
    assert reused == 2 and controls == 9
    assert all(0 <= r["fraction_from_left_edge"] < 1 for r in result["line_records"])
    print(json.dumps(dict(status=state["status"], artifact_count=len(state["output_hashes"]) + 1,
        array_fields=fields, source_bindings_matched=len(spec["source_bindings"]),
        exact_reused_baselines=reused, numerical_controls=controls, scientific_replay=0,
        archive_opens_in_delivery_check=2, counters=result["counters"],
        artifact_hashes=state["output_hashes"] | {study.STATE: pin(root / study.STATE)["sha256"]}),
        indent=2))


if __name__ == "__main__":
    main()
