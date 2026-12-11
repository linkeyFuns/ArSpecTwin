"""Read-only public-input replay comparison for the three workbench forward chains."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from backend.broadband_ar_i import BroadbandArIRunRequest, BroadbandArISimulatorService
from backend.m1_simulator import M1SimulationRunRequest, M1SimulatorService
from backend.m2_simulator import M2SimulationRunRequest, M2SimulatorService


def array_digests(path: Path) -> dict[str, tuple[str, tuple[int, ...], str]]:
    with np.load(path, allow_pickle=False) as arrays:
        return {
            key: (value.dtype.str, value.shape, hashlib.sha256(value.tobytes()).hexdigest())
            for key in sorted(arrays.files)
            for value in (arrays[key],)
        }


def snapshot() -> dict[str, object]:
    result: dict[str, object] = {}
    with TemporaryDirectory(prefix="arspectwin-forward-replay-") as tmp:
        root = Path(tmp)
        m1 = M1SimulatorService(runs_root=root / "m1")
        m1_run = m1.run(M1SimulationRunRequest(source_grid_points=45001))
        m1.validate(m1_run.run_id)
        result["m1"] = array_digests(m1.artifact(m1_run.run_id, "spectrum-preview.npz"))

        m2 = M2SimulatorService(runs_root=root / "m2")
        for policy in ("zero_onset", "clipped_table"):
            request = M2SimulationRunRequest.model_validate({"onset_policy": policy})
            run = m2.run(request)
            m2.validate(run.run_id)
            result[f"m2_{policy}"] = array_digests(m2.artifact(run.run_id, "m2-cr-simulation.npz"))

        broadband = BroadbandArISimulatorService(runs_root=root / "broadband")
        cases = {
            "broadband_ar_i": BroadbandArIRunRequest(),
            "broadband_ar_i_ii": BroadbandArIRunRequest(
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
        for label, request_broadband in cases.items():
            run_broadband = broadband.run(request_broadband)
            broadband.validate(run_broadband.run_id)
            result[label] = {
                "arrays": array_digests(
                    broadband.artifact(run_broadband.run_id, "broadband-ar-i.npz")
                ),
                "line_ledger": hashlib.sha256(
                    broadband.artifact(run_broadband.run_id, "line-ledger.csv").read_bytes()
                ).hexdigest(),
                "pixel_csv": hashlib.sha256(
                    broadband.artifact(run_broadband.run_id, "pixel-spectrum.csv").read_bytes()
                ).hexdigest(),
                "emergent_radiance": run_broadband.emergent_total_radiance_W_m2_sr,
                "maximum_line_center_tau": run_broadband.max_line_center_optical_depth,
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
