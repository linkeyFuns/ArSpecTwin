"""Read-only compatibility replay for frozen, differently batched ridge predictions.

The original runner remains hash-bound and unchanged. Its terminal exact comparison
can reject harmless BLAS batch-shape roundoff. This adapter preserves that failure,
replays selection in the original validation batch, and checks the cross-batch
prediction/metric differences with the already recorded normalized tolerance.
It never skips an unrelated original integrity error and never trains a model.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_common_ridge_run as runner
from arspectwin.learn.m1_ridge import group_metrics
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "common-ridge-replay.manifest.json"
LEGACY_ERROR = "selected validation metric mismatch"


def metric_roundoff(
    left: dict[str, Any], right: dict[str, Any], scale: numerical.FloatArray
) -> float:
    """Compare SI errors in train-scale units; dimensionless scores in native units.

    R² uses max(1, |left|, |right|) normalization because tiny target variance can
    produce arbitrarily large negative R². Null semantics and sample/group counts
    must agree exactly. This is a replay tolerance, not a model-accuracy threshold.
    """
    keys = {"sample_count", "group_count", "mae_SI", "rmse_SI", "normalized_rmse", "r2", "score"}
    if (
        set(left) != keys
        or set(right) != keys
        or scale.shape != (6,)
        or not np.isfinite(scale).all()
        or (scale <= 0).any()
        or any(left[k] != right[k] for k in ("sample_count", "group_count"))
    ):
        raise ValueError("validation metric inventory/count/scale mismatch")
    differences: list[float] = []
    for key in ("mae_SI", "rmse_SI", "normalized_rmse", "r2", "score"):
        a, b = ([left[key]], [right[key]]) if key == "score" else (left[key], right[key])
        if len(a) != len(b) or len(a) != (1 if key == "score" else 6):
            raise ValueError("validation metric inventory mismatch")
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if x is None or y is None:
                if x is not None or y is not None:
                    raise ValueError("validation metric null semantics mismatch")
                continue
            if not np.isfinite([x, y]).all():
                raise ValueError("nonfinite validation replay metric")
            divisor = (
                scale[i]
                if key in {"mae_SI", "rmse_SI"}
                else max(1.0, abs(x), abs(y)) if key == "r2" else 1.0
            )
            differences.append(float(abs(x - y) / divisor))
    maximum = max(differences, default=0.0)
    if maximum > numerical.REPLAY_NORMALIZED_ATOL:
        raise ValueError("validation metric difference exceeds recorded roundoff tolerance")
    return maximum


def check_common_ridge_batches(directory: str | Path) -> dict[str, Any]:
    """Run original integrity replay, then check original selection-batch semantics."""
    root = Path(directory).resolve()
    legacy: dict[str, Any] = dict(status="passed", error=None)
    try:
        runner.validate_common_ridge(root)
    except ValueError as error:
        if str(error) != LEGACY_ERROR:
            raise
        # The frozen validator reaches this comparison only AFTER source, input,
        # transform, stationarity, prediction, metric and row-status checks pass.
        # Bilingual report checks lie after it and are explicitly repeated below.
        legacy = dict(
            status="exact_batch_metric_comparison_failed",
            error=dict(type=type(error).__name__, message=str(error)),
        )
    payload = _read(root / runner.MANIFEST)
    config_path = Path(payload["config_path"])
    data, _ = runner._load(config_path, runner._config(config_path))
    validation = data.batch("validation")
    mask = data.arrays["eligible_for_model"] & (data.arrays["frozen_split"] == "validation")
    models: dict[str, Any] = {}
    with np.load(root / "predictions.npz", allow_pickle=False) as saved_predictions:
        for index, mode in enumerate(payload["config"]["instrument_modes"]):
            chosen = payload["selected_models"][mode]
            if chosen is None:
                models[mode] = dict(status="model_failed")
                continue
            with np.load(root / chosen["path"], allow_pickle=False) as saved:
                model = numerical.GroupedRidgeModel.from_arrays({k: saved[k] for k in saved.files})
            prediction = model.predict(*validation[:3])
            actual = group_metrics(
                validation[3], prediction, model.target_scale_SI, validation[4]
            )
            trial = next(
                r for r in payload["validation_candidates"][mode] if r["alpha"] == model.alpha
            )
            if actual != trial["validation_metrics"]:
                raise ValueError("original selection-batch metric replay mismatch")
            delta = float(
                np.max(
                    np.abs(prediction - saved_predictions["predictions_SI"][index, mask])
                    / model.target_scale_SI
                )
            )
            if not np.isfinite(delta) or delta > numerical.REPLAY_NORMALIZED_ATOL:
                raise ValueError("cross-batch prediction difference exceeds recorded tolerance")
            metric_delta = metric_roundoff(
                trial["validation_metrics"],
                payload["metrics"][mode]["validation"]["ridge"],
                model.target_scale_SI,
            )
            models[mode] = dict(
                status="passed",
                alpha=model.alpha,
                selection_batch_exact_replay=True,
                prediction_normalized_max_delta=delta,
                metric_scaled_max_delta=metric_delta,
                validation_metrics_selection_batch=actual,
                validation_metrics_combined_batch=payload["metrics"][mode]["validation"]["ridge"],
            )
    for lang in ("zh", "en"):
        if (root / f"common-ridge.{lang}.md").read_text("utf-8") != runner._report(payload, lang):
            raise ValueError("baseline bilingual report replay mismatch")
    native._check_sources(payload["source_bindings"])
    runner.inspect_common_ridge(root)
    return dict(
        status="passed",
        checked_at=_now(),
        baseline_directory=str(root),
        baseline_manifest_sha256=file_sha256(root / runner.MANIFEST),
        legacy_validator=legacy,
        compatibility_rule="original_selection_batch_exact_and_cross_batch_normalized_tolerance",
        normalized_tolerance=numerical.REPLAY_NORMALIZED_ATOL,
        scaling_fit_split="train",
        new_training_fit_count=0,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        models=models,
    )


def _report(payload: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    title = (
        "共同波段基线：只读批次兼容回放" if zh else "Common-band baseline: read-only batch replay"
    )
    note = (
        "原始模型、选参和预测文件保持不变；原检查状态保留如下。兼容检查按原验证批次重放选参指标，"
        "并用原已记录的训练尺度归一化容差比较跨批次结果。它不表示模型精度通过。"
        if zh else
        "Original models, selection and predictions are unchanged; the original check status is "
        "retained below. Replay reproduces the original validation batch and compares cross-batch "
        "results with the pre-recorded train-scale tolerance. This is not model-accuracy approval."
    )
    lines = [
        f"# {title}", "", note, "",
        f"- Result: `{payload['status']}`",
        f"- Legacy validator: `{payload['legacy_validator']['status']}`",
        f"- Legacy error: `{payload['legacy_validator']['error']}`",
        f"- Frozen baseline manifest: `{payload['baseline_manifest_sha256']}`",
        f"- Normalized tolerance: `{payload['normalized_tolerance']}`",
        "- New training fits / CPU propagation / noise draws: `0 / 0 / 0`", "",
        "| Mode | α | Exact selection-batch replay "
        "| Max normalized prediction Δ | Max scaled metric Δ |",
        "|---|---:|---|---:|---:|",
    ]
    for mode, result in payload["models"].items():
        if result["status"] == "model_failed":
            lines.append(f"| {mode} | — | model_failed (retained) | — | — |")
        else:
            lines.append(
                f"| {mode} | {result['alpha']} | {result['selection_batch_exact_replay']} "
                f"| {result['prediction_normalized_max_delta']:.6g} "
                f"| {result['metric_scaled_max_delta']:.6g} |"
            )
    return "\n".join(lines) + "\n"


def write_replay_report(directory: str | Path, output: str | Path) -> Path:
    """Write a separate provenance-bound compatibility receipt, never into inputs."""
    root, target = Path(directory).resolve(), Path(output).resolve()
    p = _read(root / runner.MANIFEST)
    sources = list(p["source_bindings"])
    paths = [f for f in root.rglob("*") if f.is_file()]
    paths += [
        Path(__file__).resolve(),
        Path(__file__).resolve().parents[3] / "workflows/replay_common_band_baseline.py",
    ]
    sources += [dict(path=str(f.resolve()), sha256=file_sha256(f)) for f in paths]
    bindings = list({r["path"]: r for r in sources}.values())
    forbidden = [root] + [
        Path(d).resolve()
        for key in ("dataset_directories", "source_plan_directories")
        for d in p["cohort"][key]
    ]
    if (
        any(target.is_relative_to(d) or d.is_relative_to(target) for d in forbidden)
        or any(Path(r["path"]).is_relative_to(target) for r in bindings)
    ):
        raise ValueError("replay output overlaps a frozen input")
    if target.exists():
        raise FileExistsError(target)
    native._check_sources(bindings)
    receipt = check_common_ridge_batches(root)
    receipt["source_bindings"] = bindings
    native._check_sources(bindings)
    target.mkdir(parents=True)
    for lang in ("zh", "en"):
        (target / f"common-ridge-replay.{lang}.md").write_text(
            _report(receipt, lang), encoding="utf-8"
        )
    receipt["output_hashes"] = {
        f.name: file_sha256(f) for f in sorted(target.iterdir()) if f.is_file()
    }
    native._check_sources(bindings)
    receipt["content_sha256"] = native._digest(receipt)
    (target / MANIFEST).write_bytes(_canonical(receipt) + b"\n")
    return target
