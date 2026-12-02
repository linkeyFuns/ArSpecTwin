"""Cross-job comparison contracts; fixtures are software-only, not physical data."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from test_m1_workbench import _app, _call, _server

from arspectwin.simulate import m1_scan_comparison as comparison


def _bundles():
    result = {}
    x = np.linspace(749e-9, 752e-9, 31)
    for axis in comparison.AXES:
        factors = [1, *comparison.scans.PRESETS[axis]["values"]]
        cases = [
            dict(case_id=name, case_index=i, status="ready", exposure_s=0.1)
            for i, name in enumerate(["reference", "case_001", "case_002"])
        ]
        y = np.ones((3, len(x)))
        if axis == "exposure":
            for i, f in enumerate(factors):
                cases[i]["exposure_s"] *= f
                y[i] *= f
        elif axis == "column_density":
            for i, f in enumerate(factors):
                y[i] *= f
        exposure = np.array([c["exposure_s"] for c in cases])
        windows = comparison.scans.window_response(
            x, y, np.ones_like(y, bool), exposure, np.array([750.5e-9])
        )
        rows = [
            dict(
                kind="cpu_ideal",
                record_index=i,
                case_index=i,
                case_id=c["case_id"],
                upstream_status="ready",
                line_index=0,
                transition_id="software-line",
                wavelength_m=750.5e-9,
                exposure_s=c["exposure_s"],
                reference_rate_ratio=w[0]["rate_counts_s"] / windows[0][0]["rate_counts_s"],
                **w[0],
            )
            for i, (c, w) in enumerate(zip(cases, windows, strict=True))
        ]
        core = dict(
            base_physical=[1.5, 1e10, 2e-11, 3e4, 0, 0.2],
            base_exposure_s=0.1,
            parameter_order=["software-t", "software-column", "software-sigma"],
            dark_rate_counts_s=0.1,
            read_noise_std_counts=1.0,
            full_well_counts=1e4,
            adc_bits=16,
            source_records=[dict(role="instrument_config", sha256="software")],
            config=dict(
                source_case_id="control",
                plot_wavelength_bounds_m=[650e-9, 950e-9],
                focus_wavelength_bounds_m=[749.5e-9, 752.5e-9],
            ),
            case_records=cases,
            sample_records=[],
            atomic_sources=[],
            selection_review_status="pending",
        )
        response = dict(
            wavelength_medium="air",
            core_half_width_m=4.5e-10,
            line_count=1,
            case_records=cases,
            sample_records=[],
            records=rows,
        )
        result[axis] = comparison.ScanBundle(
            axis=axis,
            job_directory=Path("software-" + axis),
            core=core,
            response=response,
            arrays=dict(
                pixel_centers_m=x.copy(),
                cpu_expected_counts=y,
                bad_pixel_mask=np.zeros(len(x), bool),
            ),
            source_bindings=[],
        )
    return result


def test_four_axes_keep_exposure_rates_and_case_provenance():
    p = comparison.assemble_comparison(_bundles())
    assert p["case_count"] == 12 and p["window_count"] == 12
    assert p["new_cpu_propagation_count"] == p["new_noise_draw_count"] == 0
    exposure = p["scans"][0]
    assert exposure["axis"] == "exposure"
    np.testing.assert_allclose([r["reference_rate_ratio"] for r in exposure["records"]], 1)
    assert [c["factor"] for c in exposure["case_records"]] == [1, 0.6, 1.4]
    assert exposure["components_status"] == "not_requested"
    assert p["reference_comparison"]["status"] == "ready"


@pytest.mark.parametrize("mismatch", ["instrument", "base", "pixels", "lines", "reference"])
def test_incompatible_contexts_are_not_combined(mismatch):
    b = _bundles()
    target = b["width"]
    if mismatch == "instrument":
        target.core["source_records"][0]["sha256"] = "other-instrument"
    elif mismatch == "base":
        target.core["base_physical"][0] *= 1.1
    elif mismatch == "pixels":
        target.arrays["pixel_centers_m"][0] -= 1e-12
    elif mismatch == "lines":
        target.response["records"][0]["transition_id"] = "other-line"
    else:
        target.arrays["cpu_expected_counts"][0] *= 1.01
    with pytest.raises(ValueError, match="context|geometry|line|reference"):
        comparison.assemble_comparison(b)


def test_failed_cases_and_nonfinite_values_are_retained_without_ratios():
    b = _bundles()
    b["width"].core["case_records"][2]["status"] = "numerical_failed"
    b["width"].arrays["cpu_expected_counts"][2] = np.nan
    p = comparison.assemble_comparison(b)
    row = p["scans"][3]["records"][2]
    assert row["status"] == "upstream_failed"
    assert row["reference_rate_ratio"] is None and row["sum_counts"] is None
    assert p["scans"][3]["cpu_expected_counts"][2] == [None] * 31
    assert p["case_status_counts"]["numerical_failed"] == 1


def test_zero_reference_never_becomes_a_fabricated_ratio():
    b = _bundles()
    for v in b.values():
        v.arrays["cpu_expected_counts"][:] = 0
        for r in v.response["records"]:
            r.update(sum_counts=0, rate_counts_s=0, reference_rate_ratio=None)
    p = comparison.assemble_comparison(b)
    assert all(r["reference_rate_ratio"] is None for s in p["scans"] for r in s["records"])


def test_saturation_keeps_linear_expectation_and_explicit_case_warning():
    b = _bundles()
    b["width"].core["case_records"][1]["status"] = "saturation_limited"
    p = comparison.assemble_comparison(b)
    assert p["case_status_counts"]["saturation_limited"] == 1
    assert p["scans"][3]["records"][1]["reference_rate_ratio"] == 1
    assert p["scans"][3]["case_records"][1]["status"] == "saturation_limited"


def test_optional_failure_retains_error_without_recomputing_components():
    b = _bundles()
    b["width"].components = dict(status="failed", error={"message": "software failure"})
    p = comparison.assemble_comparison(b)
    assert p["scans"][3]["components_status"] == "failed"
    assert p["scans"][3]["optional_errors"]["components"]["message"] == "software failure"
    assert all(r["component_line_reference_ratio"] is None for r in p["scans"][3]["records"])


def test_original_source_hash_is_checked_before_accepting_a_new_binding(tmp_path):
    path = tmp_path / "software-source.txt"
    path.write_text("software source version one", encoding="utf-8")
    record = comparison._source(path)
    path.write_text("software source version two", encoding="utf-8")
    with pytest.raises(ValueError, match="source hash changed"):
        comparison._check_sources([record])


def test_optional_components_are_separate_from_background_containing_total():
    b = _bundles()
    b["column_density"].components = dict(
        case_records=[dict(status="ready") for _ in range(3)],
        window_records=[
            dict(
                case_index=i,
                line_index=0,
                status="ready",
                line_counts_per_s=10 * f,
                source_background_counts_per_s=2,
                dark_counts_per_s=0.1,
            )
            for i, f in enumerate([1, 0.5, 1.5])
        ],
    )
    p = comparison.assemble_comparison(b)
    rows = p["scans"][2]["records"]
    assert [r["component_line_reference_ratio"] for r in rows] == [1, 0.5, 1.5]
    assert all(r["component_background_rate_counts_s"] == 2 for r in rows)


def test_export_is_independent_read_once_and_hash_checked(tmp_path, monkeypatch):
    config = tmp_path / "comparison.yaml"
    config.write_text(
        "schema_version: '1.0.0'\nscans:\n"
        + "".join(f"  {axis}: software-{axis}\n" for axis in comparison.AXES),
        encoding="utf-8",
    )
    monkeypatch.setattr(comparison, "load_scan_bundle", lambda axis, job: _bundles()[axis])
    root = tmp_path / "comparison"
    state = comparison.build_saved_scan_comparison(config, root)
    assert state["status"] == "completed"
    payload = comparison.read_scan_comparison(root)
    assert payload["case_count"] == 12
    assert (root / "index.zh.html").is_file() and (root / "index.en.html").is_file()
    with pytest.raises(FileExistsError):
        comparison.build_saved_scan_comparison(config, root)
    with (root / "comparison-data.json").open("ab") as out:
        out.write(b" ")
    with pytest.raises(ValueError, match="hash"):
        comparison.read_scan_comparison(root)


def test_build_failure_is_preserved_not_deleted(tmp_path, monkeypatch):
    config = tmp_path / "comparison.yaml"
    config.write_text(
        "schema_version: '1.0.0'\nscans:\n"
        + "".join(f"  {axis}: software-{axis}\n" for axis in comparison.AXES),
        encoding="utf-8",
    )

    def fail(axis, job):
        raise ValueError("software source drift")

    monkeypatch.setattr(comparison, "load_scan_bundle", fail)
    root = tmp_path / "failed"
    state = comparison.build_saved_scan_comparison(config, root)
    assert state["status"] == "failed" and "drift" in state["error"]["message"]
    assert comparison.inspect_scan_comparison(root)["status"] == "failed"
    assert (root / comparison.STATE).exists()


def test_workbench_comparison_is_read_only_and_bounded(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert _call(server, "/scan-comparison/index.zh.html")[0] == 404
        root = server.app.jobs_directory / comparison.DIRECTORY
        root.mkdir()
        (root / "private.txt").write_text("software fixture", encoding="utf-8")
        monkeypatch.setattr(
            comparison,
            "inspect_scan_comparison",
            lambda p: dict(status="completed", artifacts={"index.zh.html": "software"}, result={}),
        )
        (root / "index.zh.html").write_text("software comparison", encoding="utf-8")
        assert _call(server, "/scan-comparison/index.zh.html")[0] == 200
        assert _call(server, "/scan-comparison/private.txt")[0] == 404
        assert _call(server, "/scan-comparison/../request.yaml")[0] == 404
        assert _call(server, "/api/scan-comparison")[0] == 200
        assert _call(server, "/api/scan-comparison", method="POST", payload={})[0] == 404
        assert not list(server.app.jobs_directory.glob("web-*"))


def test_pure_preset_binding_rejects_axis_swap_and_other_factor_drift():
    admission = dict(
        scan_request=comparison.scans.M1ScanRequest(axis="width").model_dump(),
        parameters=comparison.scans.scan_batch(comparison.scans.M1ScanRequest(axis="width")),
    )
    with pytest.raises(ValueError, match="axis"):
        comparison.check_preset_binding("exposure", admission)
    broken = deepcopy(admission)
    broken["parameters"]["cases"][0]["temperature_factor"] = 1.1
    with pytest.raises(ValueError, match="preset"):
        comparison.check_preset_binding("width", broken)
