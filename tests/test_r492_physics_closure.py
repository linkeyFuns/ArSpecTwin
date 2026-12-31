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
    audit_frozen_5p_3d_transitions,
    coronal_line_coefficients,
    match_akd82_by_e1_fingerprint,
    parse_puech_excitations,
)
from scripts.r492_rydberg_truncation_repair import (
    EXPECTED_R491_SHA256,
    IP_EV,
    audit_ci_rates,
    tbr_balance_residual,
    validate_rydberg_mapping,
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


def test_coronal_limit_keeps_ground_excitation_and_radiative_branching_only() -> None:
    ground, low, upper, high = ("ArI:T01", "ArI:T02", "ArI:T03", "ArI:T04")
    levels = [
        SimpleNamespace(level_id=sid, species="ArI", energy_eV=energy)
        for energy, sid in enumerate((ground, low, upper, high))
    ]
    processes = [
        SimpleNamespace(from_level_id=src, to_level_id=dst, kind=kind,
                        grid_eV=(1.0,), values=(value,))
        for src, dst, kind, value in (
            (ground, upper, "excitation", 8.0),
            (ground, high, "excitation", 6.0),
            (low, high, "excitation", 1000.0),
            (upper, low, "deexcitation", 2000.0),
            ("ArII:T01", high, "recombination", 3000.0),
        )
    ]
    transitions = [
        SimpleNamespace(transition_id=name, upper_level_id=src,
                        lower_level_id=dst, einstein_a_s=value)
        for name, src, dst, value in (
            ("cascade", high, upper, 1.0),
            ("competing_high", high, ground, 2.0),
            ("line", upper, low, 3.0),
            ("competing_upper", upper, ground, 1.0),
        )
    ]
    model = SimpleNamespace(
        snapshot=SimpleNamespace(levels=levels, transitions=transitions), processes=processes,
    )
    result = coronal_line_coefficients(model, 1.0)  # type: ignore[arg-type]
    assert result["cascade"]["effective_coeff_m3_s"] == pytest.approx(2.0)
    assert result["line"] == pytest.approx({
        "effective_coeff_m3_s": 7.5, "direct_photon_coeff_m3_s": 6.0, "branching_fraction": 0.75,
    })


def test_rydberg_ci_source_and_candidate_thresholds() -> None:
    neutral, ion = "ArI:CRV13_11s_tj4_r0", "ArII:T01"
    target_gap = 0.25
    fac_levels = {
        3: {"energy_eV": IP_EV - target_gap, "configuration": "3p5.11s1", "two_j": 4,
            "parity": "odd"},
        8: {"energy_eV": IP_EV, "configuration": "3p5", "two_j": 3, "parity": "odd"},
    }
    levels = {
        neutral: SimpleNamespace(energy_eV=IP_EV - target_gap, species="ArI",
                                 configuration="3p5.11s1", degeneracy=5),
        ion: SimpleNamespace(energy_eV=0.0, species="ArII", configuration="3s2.3p5", degeneracy=4),
    }
    cal = {
        "energies_by_fac_index": {"3": IP_EV - target_gap, "8": IP_EV},
        "fac_index_to_level_id": {"3": neutral, "8": ion},
    }
    mapping = validate_rydberg_mapping(levels, fac_levels, cal)  # type: ignore[arg-type]
    wrong_parity = fac_levels | {3: fac_levels[3] | {"parity": "even"}}
    with pytest.raises(ValueError, match="mapped level identity mismatch"):
        validate_rydberg_mapping(levels, wrong_parity, cal)  # type: ignore[arg-type]
    block = {"lower_index": 3, "upper_index": 8, "lower_two_j": 4, "upper_two_j": 3,
             "threshold_eV": target_gap, "rows": [[te, 1.0, 1.0] for te in TE_GRID]}
    rates, report = audit_ci_rates([block], fac_levels, mapping, levels)  # type: ignore[arg-type]
    assert rates[(neutral, ion)] == pytest.approx([1e-16] * len(TE_GRID))
    assert report["candidate_threshold_mismatches"] == []
    with pytest.raises(ValueError, match="duplicate FAC CI"):
        audit_ci_rates([block, block], fac_levels, mapping, levels)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="source threshold mismatch"):
        audit_ci_rates(  # type: ignore[arg-type]
            [block | {"threshold_eV": 0.26}], fac_levels, mapping, levels,
        )
    biased_table = fac_levels | {8: fac_levels[8] | {"energy_eV": IP_EV + 0.01}}
    rates, report = audit_ci_rates(  # type: ignore[arg-type]
        [block | {"threshold_eV": 0.26}], biased_table, mapping, levels,
    )
    assert rates == {}
    assert len(report["candidate_threshold_mismatches"]) == 1


def test_tbr_balance_residual_detects_mismatched_and_missing_rates() -> None:
    te_eV, gap_eV = 1.5, 15.7596119
    g_lo, g_ion = 1, 4
    k_ci = 1.23e-18
    k_tbr = three_body_from_ionization(
        k_ci, te_eV, ionization_energy_eV=gap_eV,
        neutral_statistical_weight=g_lo, ion_statistical_weight=g_ion,
    )
    conditions = (te_eV, gap_eV, g_lo, g_ion, k_ci)
    assert tbr_balance_residual(*conditions, k_tbr) < 1.0e-12
    assert tbr_balance_residual(*conditions, k_tbr * 0.8) == pytest.approx(0.2)
    assert tbr_balance_residual(*conditions, 0.0) == 1.0


def test_nist_audit_retains_provenance_and_uncertain_identity() -> None:
    upper, lower = "ArI:AKD82_F060", "ArI:T05"
    state = ("3p5.5p1", 0, 14.73812)
    levels = (
        SimpleNamespace(level_id=upper, configuration="3p5.5p1", energy_eV=14.95),
        SimpleNamespace(level_id=lower, configuration="3p5.4s1", energy_eV=11.83),
    )
    line = SimpleNamespace(
        upper_level_id=upper, lower_level_id=lower, einstein_a_s=115e6, wavelength_nm=396.2,
        source_id="nist-radiative", transition_id=f"fac82_rad:{upper}->{lower}",
    )
    dataset = SimpleNamespace(snapshot=SimpleNamespace(levels=levels, transitions=(line,)))
    raw = {"conf_i": "3p5.4s", "conf_k": "3p5.5p", "tsv_line": 40}
    matches = {state: {"state_id": upper, "e1_cosine_vs_nist": 0.6, "label": "5p0"}}
    rows = audit_frozen_5p_3d_transitions(
        dataset, matches, {state: {lower: 3.98e6}}, {state: {lower: [raw]}},
    )
    assert rows[0]["nist_raw_rows"] == [raw]
    assert rows[0]["status"] == "unresolved"
    assert rows[0]["needs_source_review"] == [
        "fac_rate_exported_under_nist_label", "low_upper_level_fingerprint_confidence",
    ]
