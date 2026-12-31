"""Asset-free tests for R4.7 FAC RR parsing, low-tail gates and identity helpers."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.data_hub.fac_backend import parse_fac_rr_table, rr_maxwellian_rates
from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.r47_candidate_and_convergence import (
    require_rr_grid_convergence,
    verify_parent_dataset_hash,
)
from scripts.r47_ce_excitation_calibration import enforce_ce_calibration_gates
from scripts.r47_cross_charge_closure import (
    cosine_similarity,
    mcelroy_config_to_fac,
    parse_expanded_mixing,
    resolved_admitted_states,
)
from scripts.r47_fac_rr_convergence import compare_rates


def _write_rr(path: Path, qk_mode: int, first_energy: float) -> None:
    lines = [
        "FAC 1.1.5",
        "NELE\t= 18",
        "NTRANS\t= 1",
        f"QKMODE\t= {qk_mode}",
        "NPARAMS\t= 4" if qk_mode == 2 else "NPARAMS\t= 0",
        "",
        "     0          3     1          1  1.0000E+00   4000",
    ]
    if qk_mode == 2:
        lines.append("    1.0000E-01  2.0000E+00  3.0000E+00  4.0000E+00")
    for index in range(3):
        energy = first_energy * (index + 1)
        lines.append(f"{energy:12.5E} {1.0 / (index + 1):12.5E} 1.0E+00 1.0E+00")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_rr_parser_preserves_first_data_row_for_qk_interpolate(tmp_path: Path) -> None:
    path = tmp_path / "rr.rr"
    _write_rr(path, qk_mode=1, first_energy=1.0e-5)
    blocks = parse_fac_rr_table(path)
    assert len(blocks) == 1
    assert blocks[0]["qk_mode"] == 1
    assert len(blocks[0]["rows"]) == 3
    assert blocks[0]["rows"][0][0] == pytest.approx(1.0e-5)


def test_rr_parser_skips_fit_line_for_qk_fit(tmp_path: Path) -> None:
    path = tmp_path / "rr.rr"
    _write_rr(path, qk_mode=2, first_energy=1.0e-5)
    blocks = parse_fac_rr_table(path)
    assert len(blocks) == 1
    assert blocks[0]["qk_mode"] == 2
    assert len(blocks[0]["rows"]) == 3
    assert blocks[0]["rows"][0][0] == pytest.approx(1.0e-5)


def test_rr_low_energy_coverage_gate_rejects_grid_starting_above_physical_zero() -> None:
    charge = 1.602176634e-19
    mass = 9.1093837015e-31
    constant_sv = 1.5e-15
    energies = np.geomspace(0.4355, 40.0, 60)
    sigma_printed = []
    for energy in energies:
        velocity = math.sqrt(2.0 * energy * charge / mass)
        sigma_printed.append((constant_sv / velocity) / 1.0e-24)
    block = {
        "lower_index": 0,
        "upper_index": 1,
        "threshold_eV": 8.76,
        "rows": [
            [float(energy), float(sigma), float(sigma), 1.0]
            for energy, sigma in zip(energies, sigma_printed, strict=True)
        ],
    }
    result = rr_maxwellian_rates([block], [1.0])[0]
    assert result["quality"]["integration_quality_passed"] is False
    assert result["quality"]["low_energy_grid_coverage_ok"] is False
    diag = result["quality"]["temperatures"][0]
    assert diag["low_tail_fraction_bound"] > 1.0e-4
    assert diag["low_energy_grid_coverage_ok"] is False
    # The unproven constant-sigma bound is explicitly not used as an acceptance gate.
    assert "not an acceptance gate" in result["quality"]["low_tail_bound_scope"]


def test_cross_charge_identity_helpers() -> None:
    assert mcelroy_config_to_fac("3s23p43d(2P)") == "3p4.3d1"
    assert mcelroy_config_to_fac("3s23p44p(2F)") == "3p4.4p1"
    assert cosine_similarity({0: 1.0, 1: 3.0}, {0: 1.0, 1: 3.0}) == pytest.approx(1.0)
    assert cosine_similarity({0: 1.0}, {1: 1.0}) == 0.0


def test_parse_expanded_mixing_reads_component_weights(tmp_path: Path) -> None:
    path = tmp_path / "sample.mix"
    rows = [
        "============Basis Table===========================",
        "# 2 0 1 2",
        "2 0 1 0 1 0 0 3*7 3p4.3d1 3p+2(4)4.3d+1(5)1",
        "2 0 1 1 2 0 0 3*6.4*1 3p4.4p1 3p+2(4)4.4p+1(3)1",
        "============Mixing Coefficients===================",
        "# 1 2 0 1 2 1.90000000E+01 1.00000E+00",
        "1 2 0 1 0 0 1 0 0 -8.00000000E-01 6.40000000E-01",
        "1 2 0 1 1 1 1 0 8 6.00000000E-01 1.00000E+00",
    ]
    path.write_text(chr(10).join(rows) + chr(10), encoding="utf-8")
    eigen = parse_expanded_mixing(path)
    components = eigen[1]["components"]
    assert components["3p43d1|3p+2(4)4.3d+1(5)1"] == pytest.approx(-0.8)
    assert components["3p44p1|3p+2(4)4.4p+1(3)1"] == pytest.approx(0.6)


def test_compare_rates_reports_maximum_relative_difference() -> None:
    reference = {"rates_by_key": {
        "1,2": {"rates_m3_s": [1.0, 2.0]},
        "1,3": {"rates_m3_s": [3.0, 4.0]},
    }}
    other = {"rates_by_key": {
        "1,2": {"rates_m3_s": [1.1, 2.0]},
        "1,3": {"rates_m3_s": [2.7, 4.0]},
    }}
    summary = compare_rates(reference, other)
    assert summary["channel_set_complete"] is True
    assert summary["zero_value_mismatch_count"] == 0
    assert summary["max_relative_difference"] == pytest.approx(0.1 / 0.9)
    assert summary["worst_case"]["channel"] == "1,3"


def test_compare_rates_flags_missing_channels_and_zero_value_changes() -> None:
    reference = {"rates_by_key": {
        "1,2": {"rates_m3_s": [1.0, 0.0]},
        "1,3": {"rates_m3_s": [3.0, 4.0]},
    }}
    other = {"rates_by_key": {
        "1,2": {"rates_m3_s": [1.0, 2.0]},
        "1,4": {"rates_m3_s": [5.0, 6.0]},
    }}
    summary = compare_rates(reference, other)
    assert summary["channel_set_complete"] is False
    assert summary["missing_channels_in_other"] == ["1,3"]
    assert summary["extra_channels_in_other"] == ["1,4"]
    assert summary["zero_value_mismatch_count"] == 1
    assert summary["zero_value_mismatches"][0]["temperature_eV"] == 1.25


def test_candidate_requires_rr_grid_convergence_gate() -> None:
    with pytest.raises(ValueError, match="grid convergence gate"):
        require_rr_grid_convergence({"grid_converged_research_rates": False})
    with pytest.raises(ValueError, match="grid convergence gate"):
        require_rr_grid_convergence({})
    good = {
        "grid_converged_research_rates": True,
        "comparisons_vs_internal64": {
            "internal48": {
                "channel_set_complete": True, "zero_value_mismatch_count": 0,
            },
            "radial1800_internal64": {
                "channel_set_complete": True, "zero_value_mismatch_count": 0,
            },
        },
    }
    require_rr_grid_convergence(good)
    incomplete = {
        **good,
        "comparisons_vs_internal64": {
            **good["comparisons_vs_internal64"],
            "internal48": {"channel_set_complete": False, "zero_value_mismatch_count": 0},
        },
    }
    with pytest.raises(ValueError, match="internal48 is incomplete"):
        require_rr_grid_convergence(incomplete)


def test_parent_dataset_hash_is_verified_against_manifest(tmp_path: Path) -> None:
    dataset = tmp_path / "dataset.json"
    dataset.write_text("candidate-parent\n", encoding="utf-8")
    actual = sha256_file(dataset)
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"dataset_sha256": "bad"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_parent_dataset_hash(dataset, manifest)
    manifest.write_text('{"dataset_sha256": "' + actual + '"}\n', encoding="utf-8")
    assert verify_parent_dataset_hash(dataset, manifest) == actual
    manifest.write_text('{"model_id": "no-hash"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="no dataset_sha256"):
        verify_parent_dataset_hash(dataset, manifest)
    manifest.unlink()
    assert verify_parent_dataset_hash(dataset, manifest) == actual


def test_admitted_state_mapping_single_source_of_truth() -> None:
    rows = [
        {
            "state_id": "ArII:MC2024:L017",
            "identity_status": "admitted_research_identity",
            "admitted_fac_index": 16,
        },
        {
            "state_id": "ArII:MC2024:L018",
            "identity_status": "unresolved_ambiguous_candidates",
            "admitted_fac_index": None,
        },
    ]
    assert resolved_admitted_states(rows) == {16: "ArII:MC2024:L017"}
    duplicate = rows[0]
    with pytest.raises(ValueError, match="duplicate admitted FAC index"):
        resolved_admitted_states([duplicate, duplicate])


def test_ce_calibration_energy_and_threshold_gates_are_mandatory() -> None:
    enforce_ce_calibration_gates(1.0e-6, 1.0e-6)
    with pytest.raises(ValueError, match="level energy error"):
        enforce_ce_calibration_gates(1.0, 0.0)
    with pytest.raises(ValueError, match="threshold error"):
        enforce_ce_calibration_gates(0.0, 1.0)
