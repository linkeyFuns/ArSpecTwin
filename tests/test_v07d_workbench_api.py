"""V07-D06 backend API tests for Transient CR, N2 SPS Molecular, and Ar/N2 Workbench."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import create_app


def test_workbench_v07_status_n2_mixed_and_transient() -> None:
    app = create_app()
    client = TestClient(app)

    # 1. Status endpoint returns 200 with explicit synthetic/missing-physics metadata.
    st = client.get("/api/workbench-v07/status")
    assert st.status_code == 200
    s_body = st.json()
    assert s_body["n2_catalog_available"] is True
    assert s_body["simulation_assumption_only"] is True
    assert s_body["experimental_validation"] is False
    assert "n2_sps_exact_3pi_triplet_reference" in s_body["capabilities"]

    # 2. N2 SPS molecular band + exact triplet overlay + T_rot diagnostic.
    n2_resp = client.post(
        "/api/workbench-v07/n2-sps",
        json={
            "rotational_temperature_K": 650.0,
            "ilsf_fwhm_nm": 0.25,
            "wavelength_medium": "air",
            "band_ids": ["n2-sps-0-0", "n2-sps-0-1"],
            "compare_triplet_reference": True,
            "run_trot_diagnostic": True,
            "noise_relative_std": 0.01,
        },
    )
    assert n2_resp.status_code == 200
    n2_body = n2_resp.json()
    assert n2_body["simulation_assumption_only"] is True
    assert n2_body["experimental_validation"] is False
    assert n2_body["triplet_radiance_W_m2_sr_m"] is not None
    assert n2_body["triplet_relative_l2_diff"] < 0.05
    assert n2_body["trot_diagnostic"]["status"] == "converged"
    assert abs(n2_body["trot_diagnostic"]["relative_bias"]) < 0.08

    # 2b. High-T_rot (2500 K) and fine-FWHM (0.08 nm) valid requests succeed without 422.
    n2_hi = client.post(
        "/api/workbench-v07/n2-sps",
        json={
            "rotational_temperature_K": 2500.0,
            "ilsf_fwhm_nm": 0.08,
            "wavelength_medium": "air",
            "band_ids": ["n2-sps-0-0", "n2-sps-0-1", "n2-sps-0-2"],
            "compare_triplet_reference": False,
            "run_trot_diagnostic": False,
        },
    )
    assert n2_hi.status_code == 200

    # 2c. peak_te_eV < base_te_eV rejected with HTTP 422.
    bad_te = client.post(
        "/api/workbench-v07/transient-hipims",
        json={"base_te_eV": 2.5, "peak_te_eV": 1.5},
    )
    assert bad_te.status_code == 422

    # 3. Ar I + N2 SPS mixed spectrum superposition & blend ledger.
    mix_resp = client.post(
        "/api/workbench-v07/ar-n2-mixed",
        json={
            "n2_rotational_temperature_K": 650.0,
            "ilsf_fwhm_nm": 0.15,
            "wavelength_medium": "air",
        },
    )
    assert mix_resp.status_code == 200
    mix_body = mix_resp.json()
    assert mix_body["coupling_regime"] == "independent_prescribed_populations_superposition"
    assert any(b["ar_transition_id"] == "ar-i-357.66nm" for b in mix_body["blended_features"])

    # 4. EEDF transient request explicitly rejected (unapproved non-Maxwellian transient kinetics).
    eedf_bad = client.post(
        "/api/workbench-v07/transient-hipims",
        json={"kinetics_model": "eedf_steady_state_notice"},
    )
    assert eedf_bad.status_code == 422
    assert "not scientifically approved" in eedf_bad.json()["detail"]

    # 5. HiPIMS transient CR + 2-D gated SR430 (runs when local M2 data are present).
    if s_body["transient_m2_available"]:
        tr_resp = client.post(
            "/api/workbench-v07/transient-hipims",
            json={
                "kinetics_model": "maxwellian_m2_cr",
                "method": "Radau",
                "pulse_width_us": 20.0,
                "peak_te_eV": 3.5,
                "peak_ne_m3": 3.0e17,
                "gate_width_us": 5.0,
                "bin_count": 10,
                "trigger_delay_us": 2.0,
                "trigger_jitter_std_us": 0.8,
                "acquired_windows": 100,
            },
        )
        assert tr_resp.status_code == 200
        tr_body = tr_resp.json()
        assert tr_body["simulation_assumption_only"] is True
        assert tr_body["experimental_validation"] is False
        assert tr_body["max_conservation_error"] < 1e-7
        assert len(tr_body["expected_counts_2d"]) == len(tr_body["setpoints_nm"])
        assert len(tr_body["expected_counts_2d"][0]) == 10
        assert tr_body["peak_instantaneous_rate_counts_s"] > 0.0
