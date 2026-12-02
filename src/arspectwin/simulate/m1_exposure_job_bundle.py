"""Convert every planning row into a queued saved-mean task or an explicit retained block."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_planned_exposure_job import (
    PlannedExposureJobRequest,
    inspect_planned_exposure_job,
    load_bound_plan,
    safe_output,
    submit_planned_exposure_job,
)

MANIFEST = "exposure-jobs.manifest.json"


class ExposureJobBundleConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    bundle_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
    plan_directory: Path
    plan_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_exposure_directory: Path
    random_seed: int = Field(ge=0, le=2**32 - 1)
    noisy_replicates: int = Field(ge=0, le=8)
    noise_mode: Literal["shot_only", "shot_read"]
    plot_wavelength_bounds_m: tuple[float, float]
    focus_wavelength_bounds_m: tuple[float, float]


def prepare_exposure_job_bundle(config_path: str | Path, directory: str | Path) -> Path:
    """Preparation is not execution; reject source drift before creating a bundle."""
    path, root = Path(config_path).resolve(), Path(directory).resolve()
    cfg = ExposureJobBundleConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    cfg = cfg.model_copy(
        update={
            key: (path.parent / getattr(cfg, key)).resolve()
            for key in ("plan_directory", "source_exposure_directory")
        }
    )
    safe_output(root, [cfg.plan_directory, cfg.source_exposure_directory])
    parent = load_bound_plan(cfg.plan_directory, cfg.plan_manifest_sha256)
    # Validate time/window declarations before creating any files, even for all-blocked plans.
    PlannedExposureJobRequest.model_validate(
        dict(
            **cfg.model_dump(mode="json", exclude={"bundle_id"}),
            job_id=cfg.bundle_id,
            backend="saved_linear_cpu_mean_detector",
            plan_row_index=0,
            exposure_s=1,
        )
    )
    (root / "requests").mkdir(parents=True, exist_ok=False)
    (root / "jobs").mkdir()
    rows: list[dict[str, Any]] = []
    for i, plan in enumerate(parent["rows"]):
        row: dict[str, Any] = dict(
            plan_row_index=i,
            policy_id=plan["policy_id"],
            point_index=plan["point_index"],
            mean_index=plan["mean_index"],
            plan_status=plan["status"],
            status="plan_blocked",
            job_directory=None,
            request_file=None,
            error=None,
        )
        if plan["status"] != "ready" or plan["plan"] is None or plan["error"] is not None:
            row["error"] = dict(type="PlanningBlock", message=plan["status"])
        else:
            request = root / "requests" / f"row-{i:03d}.json"
            target = root / "jobs" / f"row-{i:03d}"
            row.update(request_file=str(request), job_directory=str(target))
            try:
                payload = PlannedExposureJobRequest.model_validate(
                    dict(
                        **cfg.model_dump(mode="json", exclude={"bundle_id"}),
                        job_id=f"{cfg.bundle_id}-row-{i:03d}",
                        backend="saved_linear_cpu_mean_detector",
                        plan_row_index=i,
                        exposure_s=plan["plan"]["selected_exposure_s"],
                    )
                )
                request.write_bytes(canonical(payload.model_dump(mode="json")))
                submit_planned_exposure_job(request, target)
                if inspect_planned_exposure_job(target)["status"] != "queued":
                    raise RuntimeError("preparation must leave a queued task")
                row.update(status="queued", error=None)
            except Exception as error:
                row.update(
                    status="submit_failed",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
        rows.append(row)
        atomic_json(
            root / MANIFEST,
            dict(
                schema_version="1.0.0",
                bundle_id=cfg.bundle_id,
                created_utc=now(),
                config=cfg.model_dump(mode="json"),
                config_origin=pin(path),
                status="preparing"
                if len(rows) < len(parent["rows"])
                else "prepared"
                if all(r["status"] == "queued" for r in rows)
                else "prepared_with_retained_blocks",
                requested_plan_count=len(parent["rows"]),
                prepared_row_count=len(rows),
                rows=rows,
                automatic_execution=False,
                CPU_propagations=0,
                noise_draws=0,
                fits=0,
                training=0,
                immutable_request_files=[
                    pin(p) for p in sorted((root / "requests").glob("*.json"))
                ],
                job_states_are_mutable_after_explicit_run=True,
            ),
        )
    return root
