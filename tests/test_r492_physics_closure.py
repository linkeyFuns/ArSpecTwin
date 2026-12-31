"""Asset-free regression tests for R4.9.2 Rydberg scaling, Puech mapping, and guards."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.r46_convergence_reassessment import write_exclusive_payload
from scripts.r47_ce_excitation_calibration import TE_GRID
from scripts.r492_keyline_puech_audit import (
    coronal_ground_only_dataset,
    match_akd82_by_e1_fingerprint,
    parse_puech_excitations,
)
from scripts.r492_rydberg_truncation_repair import (
    EXPECTED_R491_SHA256,
    verify_rydberg_n_scaling,
)


def test_verify_rydberg_n_scaling_accepts_smooth_and_rejects_anomalies() -> None:
    smooth = {n: 1.0e7 * (n ** -3.0) for n in range(11, 21)}
    report = verify_rydberg_n_scaling(smooth, label="synthetic_smooth")
    assert report["passed"] is True
    assert report["endpoint_log_slope"] == pytest.approx(-3.0, abs=1e-6)
    assert report["max_step_increase_ratio"] < 1.0

    # Legacy 19d->4p spike must fail
    spiked_19d = dict(smooth)
    spiked_19d[19] = 4.72e7
    with pytest.raises(ValueError, match="Rydberg radiative anomaly"):
        verify_rydberg_n_scaling(spiked_19d, label="legacy_19d")

    # Legacy 11s->4p spike leaves positive slope or huge step ratio / slope outside [-5, -1]
    spiked_11s = {
        11: 1.82e7, 12: 7.89e4, 13: 1.13e4, 14: 6.37e4, 15: 1.16e5,
        16: 1.75e5, 17: 2.58e5, 18: 3.99e5, 19: 7.22e5, 20: 1.91e6,
    }
    with pytest.raises(ValueError, match="Rydberg radiative anomaly"):
        verify_rydberg_n_scaling(spiked_11s, label="legacy_11s")


def test_puech_parser_rejects_nonmonotonic_and_negative(tmp_path: Path) -> None:
    bad_grid = tmp_path / "bad_grid.txt"
    blocks = []
    for i in range(40):
        e2 = 14.0 if i > 0 else 13.0
        blocks.append(
            f"EXCITATION\nAr -> State {i}\n13.5\n-----\n13.5 0.0\n{e2} 1e-22\n-----\n"
        )
    bad_grid.write_text("\n".join(blocks), encoding="utf-8")
    with pytest.raises(ValueError, match="non-monotonic"):
        parse_puech_excitations(bad_grid)

    bad_neg = tmp_path / "bad_neg.txt"
    blocks_neg = [
        f"EXCITATION\nAr -> State {i}\n13.5\n-----\n13.5 -1e-22\n14.0 1e-22\n-----\n"
        for i in range(40)
    ]
    bad_neg.write_text("\n".join(blocks_neg), encoding="utf-8")
    with pytest.raises(ValueError, match="negative Puech datum"):
        parse_puech_excitations(bad_neg)


def test_e1_fingerprint_bijection_resolves_energy_swapped_j2_states() -> None:
    # Mimic F028 (14.263 eV, decays to T14) and F029 (14.330 eV, decays to T12)
    levels = [
        SimpleNamespace(
            level_id="ArI:AKD82_F028", configuration="3p5.3d1", degeneracy=5, energy_eV=14.2634,
        ),
        SimpleNamespace(
            level_id="ArI:AKD82_F029", configuration="3p5.3d1", degeneracy=5, energy_eV=14.3299,
        ),
    ]
    transitions = [
        SimpleNamespace(
            upper_level_id="ArI:AKD82_F028", lower_level_id="ArI:T14", einstein_a_s=1.5e7,
        ),
        SimpleNamespace(
            upper_level_id="ArI:AKD82_F029", lower_level_id="ArI:T12", einstein_a_s=2.1e7,
        ),
    ]
    # Add dummy unique states for other PUECH_SPEC entries not tested directly
    from scripts.r492_keyline_puech_audit import PUECH_SPEC

    for entry in PUECH_SPEC.values():
        for cfg, two_j, e_nist, _ in entry[3]:
            if cfg == "3p5.3d1" and two_j == 4 and abs(e_nist - 14.21367) < 0.002:
                continue
            if cfg == "3p5.3d1" and two_j == 4 and abs(e_nist - 14.23402) < 0.002:
                continue
            if cfg == "3p5.3d1" and two_j == 4:
                sid = f"ArI:AKD82_F_d2_{e_nist:.3f}"
                levels.append(SimpleNamespace(
                    level_id=sid, configuration=cfg, degeneracy=two_j + 1, energy_eV=e_nist,
                ))
                transitions.append(SimpleNamespace(
                    upper_level_id=sid, lower_level_id="ArI:T06", einstein_a_s=1.0e7,
                ))
            else:
                sid = f"ArI:AKD82_F_{cfg}_{two_j}_{e_nist:.3f}"
                levels.append(SimpleNamespace(
                    level_id=sid, configuration=cfg, degeneracy=two_j + 1, energy_eV=e_nist,
                ))
    dataset = SimpleNamespace(snapshot=SimpleNamespace(levels=levels, transitions=transitions))
    nist_branches = {
        ("3p5.3d1", 4, 14.21367): {"ArI:T12": 1.3e7},  # 3d'[5/2]2 -> T12 -> must match F029!
        ("3p5.3d1", 4, 14.23402): {"ArI:T14": 6.2e6},  # 3d'[3/2]2 -> T14 -> must match F028!
        ("3p5.3d1", 4, 13.90345): {"ArI:T06": 4.9e6},
        ("3p5.3d1", 4, 14.06303): {"ArI:T06": 7.3e6},
    }
    matches, _ = match_akd82_by_e1_fingerprint(dataset, nist_branches)
    assert matches[("3p5.3d1", 4, 14.21367)]["state_id"] == "ArI:AKD82_F029"
    assert matches[("3p5.3d1", 4, 14.23402)]["state_id"] == "ArI:AKD82_F028"
    assert matches[("3p5.3d1", 4, 14.21367)]["e1_cosine_vs_nist"] == pytest.approx(1.0)


def test_detailed_balance_precision_and_exclusive_write(tmp_path: Path) -> None:
    te = np.asarray(TE_GRID, dtype=np.float64)
    k_exc = np.full_like(te, 1.5e-21)
    k_de = detailed_balance_deexcitation_rate(
        k_exc, te, gap_eV=14.09257, lower_degeneracy=1, upper_degeneracy=9,
    )
    ref = (1.0 / 9.0) * np.exp(14.09257 / te) * k_exc
    assert np.max(np.abs(k_de / ref - 1.0)) < 1.0e-12

    target = tmp_path / "artifact.json"
    write_exclusive_payload(target, '{"ok": true}\n')
    write_exclusive_payload(target, '{"ok": true}\n')
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_exclusive_payload(target, '{"ok": false}\n')
    assert len(EXPECTED_R491_SHA256) == 64


def test_coronal_ground_only_and_saha_tbr_balance() -> None:
    levels = [
        SimpleNamespace(level_id="ArI:T01", species="ArI", degeneracy=1, energy_eV=0.0),
        SimpleNamespace(level_id="ArI:T02", species="ArI", degeneracy=5, energy_eV=11.54835),
        SimpleNamespace(level_id="ArI:T15", species="ArI", degeneracy=1, energy_eV=13.47989),
        SimpleNamespace(level_id="ArII:T01", species="ArII", degeneracy=4, energy_eV=0.0),
    ]
    procs = (
        SimpleNamespace(
            process_id="ion_g", kind="ionization", from_level_id="ArI:T01", to_level_id="ArII:T01"
        ),
        SimpleNamespace(
            process_id="rec_g", kind="recombination",
            from_level_id="ArII:T01", to_level_id="ArI:T01",
        ),
        SimpleNamespace(
            process_id="rec_4s", kind="recombination",
            from_level_id="ArII:T01", to_level_id="ArI:T02",
        ),
        SimpleNamespace(
            process_id="rec_4p", kind="recombination",
            from_level_id="ArII:T01", to_level_id="ArI:T15",
        ),
        SimpleNamespace(
            process_id="exc_4s_4p", kind="excitation",
            from_level_id="ArI:T02", to_level_id="ArI:T15",
        ),
        SimpleNamespace(
            process_id="ion_4s", kind="ionization",
            from_level_id="ArI:T02", to_level_id="ArII:T01",
        ),
        SimpleNamespace(
            process_id="exc_g_4p", kind="excitation",
            from_level_id="ArI:T01", to_level_id="ArI:T15",
        ),
        SimpleNamespace(
            process_id="deexc_4s_g", kind="deexcitation",
            from_level_id="ArI:T02", to_level_id="ArI:T01",
        ),
    )

    class _FakeModel:
        def __init__(self, snapshot: object, processes: tuple[object, ...]) -> None:
            self.snapshot = snapshot
            self.processes = processes

        def model_copy(self, *, update: dict[str, object]) -> _FakeModel:
            return _FakeModel(self.snapshot, update["processes"])  # type: ignore[arg-type]

    fake = _FakeModel(SimpleNamespace(levels=levels), procs)
    filtered = coronal_ground_only_dataset(fake)  # type: ignore[arg-type]
    kept_ids = [p.process_id for p in filtered.processes]
    assert kept_ids == ["ion_g", "rec_g", "exc_g_4p", "deexc_4s_g"]

    # Explicit Saha three-body recombination identity check (SI units)
    from scipy.constants import elementary_charge, h, m_e

    te_eV = 1.5
    gap_eV = 15.7596119
    g_lo, g_ion = 1, 4
    k_ci = 1.23e-18
    lambda_db3 = (h**2 / (2.0 * np.pi * m_e * te_eV * elementary_charge)) ** 1.5
    saha_eq = 2.0 * (g_ion / g_lo) * np.exp(-gap_eV / te_eV) / lambda_db3
    expected_tbr = k_ci / saha_eq
    actual_tbr = three_body_from_ionization(
        k_ci,
        te_eV,
        ionization_energy_eV=gap_eV,
        neutral_statistical_weight=g_lo,
        ion_statistical_weight=g_ion,
    )
    assert actual_tbr == pytest.approx(expected_tbr, rel=1.0e-12, abs=0.0)
