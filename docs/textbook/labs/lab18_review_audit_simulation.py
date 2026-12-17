"""Lab 18 (Ch 18): Independent read-only review audit reproducing Cases 1-5 & merge gate."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.runs import _run_dir  # noqa: E402


def _reject_flag_like(name: str, value: str) -> str:
    """Reference flag-injection guard (historical portal_manager rule preserved for Lab 18)."""
    if value.startswith("-"):
        raise ValueError(f"parameter {name!r} must not start with '-'")
    return value


def joint_miss_probability(q1: float, q2: float, rho: float) -> float:
    """Bivariate Bernoulli joint miss probability with correlation rho."""
    cov = rho * ((q1 * (1.0 - q1) * q2 * (1.0 - q2)) ** 0.5)
    return max(0.0, min(q1, q2, q1 * q2 + cov))


def evaluate_pr_gate(critical: int, required: int, checks_passed: int, total: int = 11) -> bool:
    return critical == 0 and required == 0 and checks_passed == total


def main() -> int:
    # Case 1: CR air vs vacuum line-radiance invariance under legacy photon-energy convention
    source = SourceRecord(
        source_id="nist_demo",
        source_version="5.12",
        access_date=date(2026, 12, 7),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    levels = (
        AtomicLevel(
            level_id="ArI_1s5",
            species="Ar I",
            display_name="Ar I 1s5",
            energy_eV=11.548354,
            degeneracy=5,
            configuration="3p5.4s",
            term="2[3/2]*",
            j_value="2",
            source_id="nist_demo",
        ),
        AtomicLevel(
            level_id="ArI_2p9",
            species="Ar I",
            display_name="Ar I 2p9",
            energy_eV=13.075715,
            degeneracy=7,
            configuration="3p5.4p",
            term="2[5/2]",
            j_value="3",
            source_id="nist_demo",
        ),
    )
    transitions = (
        Transition(
            transition_id="ArI_811p5",
            upper_level_id="ArI_2p9",
            lower_level_id="ArI_1s5",
            wavelength_nm=811.5311,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=3.31e7,
            source_id="nist_demo",
        ),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="lab18_demo_snapshot",
        sources=(source,),
        levels=levels,
        transitions=transitions,
    )
    pop = {"ArI_1s5": 1.0e17, "ArI_2p9": 1.0e14}
    spec_air = atomic_cr_spectrum(
        snapshot,
        transitions,
        [811.4e-9, 811.5311e-9, 811.7e-9],
        population_by_level_m3=pop,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    spec_vac = atomic_cr_spectrum(
        snapshot,
        transitions,
        [811.6e-9, 811.7542e-9, 811.9e-9],
        population_by_level_m3=pop,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    rad_diff = abs(
        float(spec_air.integrated_line_radiance_W_m2_sr[0])
        - float(spec_vac.integrated_line_radiance_W_m2_sr[0])
    )

    # Case 2: Security boundary probes against _run_dir and _reject_flag_like
    blocked_runs = 0
    for probe in ("../../etc", "C:/Windows", "not_12_hex", "ABCDEF123456"):
        try:
            _run_dir(probe)
        except (ValueError, Exception):
            blocked_runs += 1
    blocked_flags = 0
    for bad_arg in ("--evil", "-1", "-x"):
        try:
            _reject_flag_like("demo_param", bad_arg)
        except ValueError:
            blocked_flags += 1

    # Case 3: Joint miss probability across correlation rho and PR merge gate
    q1 = q2 = 0.15
    miss_by_rho = {rho: joint_miss_probability(q1, q2, rho) for rho in (0.0, 0.3, 0.7, 0.95)}
    p_self = joint_miss_probability(q1, q2, 0.90)
    p_indep = joint_miss_probability(q1, q2, 0.10)
    ratio_self_vs_indep = p_self / p_indep
    gate_blocked = evaluate_pr_gate(critical=0, required=1, checks_passed=11)
    gate_passed = evaluate_pr_gate(critical=0, required=0, checks_passed=11)

    # Case 4: pyproject.toml must NOT disable warn_return_any
    disables_warn = "warn_return_any = false" in (REPO_ROOT / "pyproject.toml").read_text("utf-8")

    print("[Lab 18] Independent Read-Only Review & Merge-Gate Audit")
    print(f"  Case 1 CR air/vac radiance drift:  {rad_diff:.3e} W m^-2 sr^-1")
    print(f"  Case 2 blocked traversal probes:   {blocked_runs}/4 | flag probes: {blocked_flags}/3")
    miss_summary = {k: round(v, 4) for k, v in miss_by_rho.items()}
    print(f"  Joint miss prob (q=0.15):          {miss_summary}")
    print(f"  rho=0.90 vs rho=0.10 miss ratio:   {ratio_self_vs_indep:.2f}x")
    print(f"  PR gate (1 Required)={gate_blocked} | (0 Crit/0 Req)={gate_passed}")

    assert rad_diff == 0.0
    assert blocked_runs == 4 and blocked_flags == 3
    assert ratio_self_vs_indep > 3.5
    assert gate_blocked is False and gate_passed is True
    assert disables_warn is False
    print("Lab 18 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
