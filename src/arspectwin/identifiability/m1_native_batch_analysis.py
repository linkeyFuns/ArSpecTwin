"""Native-comparison adapter to unchanged saved-basis sensitivity/path algorithms."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_native_batch_comparison as comparison
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_forward import build_native_forward
from arspectwin.simulate.m1_simulation_job import _canonical

ADAPTER_METHOD = "native_dataset_comparison_to_saved_basis_analysis"
COMPARISON_OUTPUTS = frozenset(
    {
        "comparison.zh.md",
        "comparison.en.md",
        "native-instrument-comparison.png",
        "native-fit-summary-SI.csv",
    }
)


def _pin(path: Path, role: str) -> dict[str, str]:
    path = path.resolve()
    return dict(path=str(path), sha256=file_sha256(path), role=role)


def native_sources(
    config_path: Path,
    config: sensitivity.SensitivityConfig,
    *,
    pin_code: bool = True,
) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    """Use actual native provenance; never fabricate historical comparison fields."""
    root = (config_path.parent / config.comparison_directory).resolve()
    manifest = root / "comparison.manifest.json"
    payload = sensitivity._read(manifest)
    if payload.get("method") != comparison.METHOD:
        raise ValueError("saved native dataset comparison required")
    bindings = list(payload["source_bindings"])
    inputs.check_sources(bindings)
    if set(payload["output_hashes"]) != COMPARISON_OUTPUTS:
        raise ValueError("native comparison output inventory mismatch")
    pins = {str(Path(b["path"]).resolve()): b["sha256"] for b in bindings}
    tasks = payload["tasks"]
    if not tasks or len({t["task_directory"] for t in tasks}) != len(tasks):
        raise ValueError("unique nonempty native task inventory required")
    profiles = []
    for item in tasks:
        result_path = Path(item["task_directory"]).resolve() / task.RESULT
        if str(result_path) not in pins or file_sha256(result_path) != pins[str(result_path)]:
            raise ValueError("native fit result must be hash-bound by comparison")
        if any(
            item["association"][k] != payload[k] for k in ("source_physical_group", "source_split")
        ):
            raise ValueError("native analysis must remain in one physical group/split")
        if set(item["arms"]) != {"joint_shapes", "fixed_shapes"}:
            raise ValueError("exactly two declared native fit arms required")
        saved_rows = sensitivity._read(result_path)["sample_records"]
        if len(saved_rows) != 2 or len({r["arm"] for r in saved_rows}) != 2:
            raise ValueError("unique native saved fit records required")
        for row in saved_rows:
            if item["arms"][row["arm"]]["record"] != row:
                raise ValueError("native comparison fit record mismatch")
        if "source_profile_id" in saved_rows[0]:
            profiles.append(saved_rows[0]["source_profile_id"])
    if len(profiles) != len(set(profiles)):
        raise ValueError("native profiles must not repeat")
    bindings.append(_pin(manifest, "native_comparison_manifest"))
    for name, digest in payload["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("native comparison output hash mismatch")
        bindings.append(_pin(root / name, "native_comparison_output"))
    if pin_code:
        project = Path(__file__).resolve().parents[3]
        for path, role in (
            (config_path, "native_sensitivity_config"),
            (Path(__file__), "native_analysis_adapter"),
            (Path(sensitivity.__file__), "unchanged_sensitivity_implementation"),
            (Path(paths.__file__), "unchanged_path_implementation"),
            (project / "workflows/run_native_batch_analysis.py", "native_analysis_workflow"),
            (project / "tests/test_m1_native_batch_analysis.py", "native_analysis_contract_tests"),
        ):
            bindings.append(_pin(path, role))
    inputs.check_sources(bindings)
    return root, payload, bindings


def analysis_envelope(task_count: int, weak: paths.WeakPathConfig) -> dict[str, int]:
    if task_count < 1:
        raise ValueError("positive task count required")
    # Two derivative step sizes: baseline + 2*2*free_dimensions per arm.
    derivative = task_count * (25 + 17)
    finite = task_count * 2 * sum(t != 0 for t in weak.support_steps)
    return dict(
        fit_arm_slots=task_count * 2,
        finite_path_slots=task_count * 2 * len(weak.support_steps),
        maximum_sensitivity_predictions=derivative,
        maximum_path_predictions=finite,
        maximum_analysis_prediction_evaluations=derivative + finite,
        maximum_new_cpu_propagations=0,
        maximum_new_optimizer_attempts=0,
        maximum_new_noise_draws=0,
    )


def analyse_saved_arm(
    backend: Any,
    upstream: dict[str, Any],
    arm: str,
    low: Any,
    high: Any,
    exposure_s: float,
    sigma: Any,
    mask: Any,
    observed: Any,
    predicted: Any,
    config: sensitivity.SensitivityConfig,
    backend_error: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if arm not in {"joint_shapes", "fixed_shapes"}:
        raise ValueError("unknown fit arm")
    free = tuple(range(6 if arm == "joint_shapes" else 4))
    if upstream["estimated_physical"] is None or backend is None:
        return dict(
            status="fit_unavailable"
            if upstream["estimated_physical"] is None
            else "backend_unavailable",
            error=backend_error,
            metrics=None,
            free_indices=list(free),
            prediction_evaluation_count=0,
        ), {}
    try:
        baseline = np.asarray(upstream["estimated_physical"], dtype=float)
        q = sensitivity.encode_support(baseline, low, high)
        forward = sensitivity._saved_point_forward(backend, baseline, q, low, high, exposure_s)
        record, trace = sensitivity.analyse_point(
            forward,
            q,
            free,
            sigma,
            mask,
            observed,
            predicted,
            config,
        )
    except Exception as error:
        return dict(
            status="numerical_failed",
            error=dict(type=type(error).__name__, message=str(error)),
            metrics=None,
            free_indices=list(free),
            prediction_evaluation_count=0,
        ), {}
    if record["status"] == "accepted" and not np.isclose(
        record["data_chi_square"],
        upstream["data_chi_square"],
        rtol=1e-10,
        atol=1e-8,
    ):
        raise ValueError("saved native base objective mismatch")
    return record, trace


def run_native_sensitivity(config_path: str | Path, directory: str | Path) -> Path:
    path, output = Path(config_path).resolve(), Path(directory).absolute()
    config = sensitivity.SensitivityConfig.model_validate(yaml.safe_load(path.read_bytes()))
    source_root, payload, bindings = native_sources(path, config)
    sensitivity._protect_output(output, source_root, bindings)
    records: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {}
    for ti, item in enumerate(payload["tasks"]):
        root = Path(item["task_directory"])
        task.inspect_observation_task(root)
        spec = sensitivity._read(root / task.SPEC)
        request = task.ObservationTaskRequest.model_validate(spec["request"])
        if set(request.fit_arms) != set(item["arms"]):
            raise ValueError("native request/comparison arms differ")
        packet = inputs.load_observation_packet(root)
        model = task._load_instrument(request.instrument_config)
        geometry = task._geometry(request, packet, model)
        low, high = np.asarray(request.lower_parameters_SI), np.asarray(request.upper_parameters_SI)
        backend, backend_error = None, None
        try:
            if item["backend_admission"]["status"] != "admitted":
                raise ValueError("saved native backend not admitted")
            with np.load(root / "continuum-basis.npz", allow_pickle=False) as saved:
                corners = saved["corner_unit_rate_counts_s"]
            backend = build_native_forward(
                model,
                spec["physical_bindings"],
                low,
                high,
                corners_counts_s=corners,
            )
            if backend.new_cpu_corner_evaluation_count != 0:
                raise AssertionError("native analysis unexpectedly propagated CPU")
        except Exception as error:
            backend_error = dict(type=type(error).__name__, message=str(error))
            backend = None
        with np.load(root / "results.npz", allow_pickle=False) as saved_results:
            mask = saved_results["fit_mask"][0]
            predictions = saved_results["predicted_counts"].copy()
        if not np.array_equal(mask, packet.arrays["usable_mask"][0] & geometry):
            raise ValueError("native saved mask differs from observation/geometry")
        prefix = f"task{ti}"
        arrays.update(
            {
                prefix + "_pixel_centers_m": packet.arrays["pixel_centers_m"],
                prefix + "_fit_mask": mask,
                prefix + "_sigma_counts": packet.arrays["sigma_counts"][0],
                prefix + "_observed_counts": packet.arrays["observed_counts"][0],
            }
        )
        for ai, arm in enumerate(request.fit_arms):
            upstream = item["arms"][arm]["record"]
            record, trace = analyse_saved_arm(
                backend,
                upstream,
                arm,
                low,
                high,
                float(packet.arrays["exposure_s"][0]),
                packet.arrays["sigma_counts"][0],
                mask,
                packet.arrays["observed_counts"][0],
                predictions[ai, 0],
                config,
                backend_error,
            )
            ap = prefix + "_" + arm
            record.update(
                profile_id=upstream["source_profile_id"],
                observation_id=upstream["observation_id"],
                arm=arm,
                task_directory=str(root),
                source_fit_record=upstream,
                fit_pixel_count=int(mask.sum()),
                array_prefix=ap,
                evaluation_status=trace.get("evaluation_status", []),
                stencils=trace.get("stencils", [[], []]),
            )
            arrays.update(
                {
                    ap + "_weighted_jacobians": trace.get(
                        "weighted_jacobians",
                        np.full((2, mask.size, len(record["free_indices"])), np.nan),
                    ),
                    ap + "_evaluation_coordinates": np.asarray(
                        trace.get("evaluation_coordinates", []),
                    ).reshape(-1, 6),
                    ap + "_evaluation_predicted_counts": np.asarray(
                        trace.get("evaluation_predicted_counts", []),
                    ).reshape(-1, mask.size),
                }
            )
            records.append(record)
    inputs.check_sources(bindings)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    np.savez(output / sensitivity.ARRAYS, **arrays)
    result = sensitivity._nullable(
        dict(
            schema_version="1.0.0",
            method=sensitivity.METHOD,
            adapter_method=ADAPTER_METHOD,
            source_comparison_method=comparison.METHOD,
            study_id=config.study_id,
            config=config.model_dump(mode="json"),
            records=records,
            source_bindings=bindings,
            source_physical_group=payload["source_physical_group"],
            source_split=payload["source_split"],
            target_names=list(task.TARGET_NAMES),
            target_units=list(task.TARGET_UNITS),
            status_counts=dict(Counter(r["status"] for r in records)),
            fast_prediction_evaluation_count=sum(r["prediction_evaluation_count"] for r in records),
            new_cpu_propagation_count=0,
            new_optimizer_attempt_count=0,
            new_noise_draw_count=0,
            derivative_validation_policy="two_steps_on_saved_fast_model_not_CPU_derivative_validation",
            covariance_policy="not_computed_no_confidence_intervals_or_structural_identifiability_claim",
            truth_policy="no_truth_access_no_parameter_truth_scoring",
        )
    )
    sensitivity._figures(output, result)
    for lang in ("zh", "en"):
        (output / f"local-sensitivity.{lang}.md").write_text(
            sensitivity._report(result, lang == "zh"),
            encoding="utf-8",
        )
    inputs.check_sources(bindings)
    result["output_hashes"] = {p.name: file_sha256(p) for p in sorted(output.iterdir())}
    (output / sensitivity.MANIFEST).write_bytes(_canonical(result) + b"\n")
    return output
