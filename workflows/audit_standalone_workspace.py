"""Verify local operation while rejecting any access to the discarded root."""

from __future__ import annotations

import builtins
import io
import json
import os
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.learn.m1_prediction_browser import PredictionBrowser
from arspectwin.platform.m1_demo_hub import DemoHub
from arspectwin.platform.m1_portal import PlatformRegistry
from arspectwin.platform.m1_scenario_browser import ScenarioBrowser
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_scenario_recipe_builder import build_recipe, inspect_recipe
from workflows import serve_migrated_workspace as entry


def learning_only() -> None:
    """Read saved model coefficients/inputs; no prediction, fitting or training."""
    root = Path(__file__).resolve().parents[1]
    evidence = root / "migrations/20261008_full_v0.1.1"
    output = evidence / "saved-learning-check.json"
    if output.exists():
        raise FileExistsError("new saved-learning check required")
    index = json.loads((evidence / "import-index.json").read_bytes())
    old = index["original_identity"].replace("\\", "/").rstrip("/").casefold()
    attempts = []

    def guard(function: Any) -> Any:
        def call(path: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(path, (str, bytes, os.PathLike)):
                normalized = os.path.abspath(os.fsdecode(path)).replace("\\", "/").casefold()
                if normalized == old or normalized.startswith(old + "/"):
                    attempts.append(normalized)
                    raise FileNotFoundError("original root intentionally unavailable")
            return function(path, *args, **kwargs)

        return call

    result: dict[str, Any] = dict(status="checking", training_or_prediction_requested=False)
    try:
        with (
            patch.object(builtins, "open", guard(builtins.open)),
            patch.object(io, "open", guard(io.open)),
            patch.object(os, "stat", guard(os.stat)),
            patch.object(os, "lstat", guard(os.lstat)),
            patch.object(os, "scandir", guard(os.scandir)),
            patch.object(os, "listdir", guard(os.listdir)),
        ):
            browser = PredictionBrowser(
                root / "configs/platform/ar_i_m1_platform_prediction_v0.1.0.yaml"
            )
            catalog = browser.catalog()
        if attempts:
            raise ValueError("saved model loading attempted original-root access")
        result.update(
            status="passed",
            observations=len(catalog["observations"]),
            available_models=sum(m["available"] for m in catalog["models"]),
            labels_used=catalog["labels_used"],
            old_root_access_attempts=attempts,
        )
    except BaseException as error:
        result.update(
            status="failed_retained",
            old_root_access_attempts=attempts,
            error=dict(type=type(error).__name__, message=str(error)),
        )
        raise
    finally:
        output.write_bytes(canonical(result) + b"\n")
    print(canonical(result).decode("utf-8"))


def main() -> None:
    if sys.argv[1:] == ["--learning-only"]:
        learning_only()
        return
    root = Path(__file__).resolve().parents[1]
    evidence = root / "migrations/20261008_full_v0.1.1"
    output = evidence / "standalone-check.json"
    if output.exists():
        raise FileExistsError("new standalone check required")
    index = json.loads((evidence / "import-index.json").read_bytes())
    old = index["original_identity"].replace("\\", "/").rstrip("/").casefold()
    forbidden_accesses: list[str] = []
    result: dict[str, Any] = dict(
        status="checking", original_root_denied=True, scientific_runs=0, listeners_started=0
    )

    def guarded(function: Any) -> Any:
        def call(path: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(path, (str, bytes, os.PathLike)):
                text = os.fsdecode(path).replace("\\", "/").casefold()
                if text == old or text.startswith(old + "/"):
                    forbidden_accesses.append(text)
                    raise FileNotFoundError("original directory intentionally unavailable")
            return function(path, *args, **kwargs)

        return call

    def no_science(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("migration must not execute science")

    try:
        with (
            patch.object(builtins, "open", guarded(builtins.open)),
            patch.object(io, "open", guarded(io.open)),
            patch.object(os, "stat", guarded(os.stat)),
            patch.object(os, "lstat", guarded(os.lstat)),
            patch.object(os, "scandir", guarded(os.scandir)),
            patch.object(os, "listdir", guarded(os.listdir)),
            patch.object(pipeline, "run_pipeline", no_science),
            patch.object(pipeline, "generate_pair", no_science),
            patch.object(pipeline, "build_runtime", no_science),
        ):
            entry.assert_local_package()
            entries = entry.local_entries()
            with patch.object(np, "load", no_science):
                with DemoHub(entries["demo"]["config_path"]) as demo:
                    result["demo"] = demo.metadata()
                browser = ScenarioBrowser(entries["scenarios"]["config_path"])
                try:
                    result["scenarios"] = dict(
                        sources=len(browser.sources),
                        recipes=len(browser.recipes),
                        archives=len(browser.archives),
                    )
                finally:
                    browser.close()
                result["platform"] = PlatformRegistry(
                    root / "configs/platform/ar_i_m1_platform_v0.1.0.yaml"
                ).metadata()
                result["imported_prepared_status"] = pipeline.inspect_pipeline(
                    root / "reports/m1_scenario_prepared_20261008_v0.1.0"
                )["status"]
                recipe = inspect_recipe(root / "reports/m1_scenario_recipe_20261008_v0.1.0")
                result["imported_recipe_status"] = recipe["status"]
                new_recipe = root / "reports/m1_local_recipe_20261008_v0.1.0"
                build_recipe(
                    root / "configs/simulate/ar_i_m1_recipe_build_stage131_v0.1.0.yaml", new_recipe
                )
                prepared = pipeline.prepare_pipeline(
                    new_recipe / "scenario-config.json",
                    root / "reports/m1_local_prepared_20261008_v0.1.0",
                )
                state = pipeline.inspect_pipeline(prepared)
                if state["status"] != "prepared" or any(state[k] for k in pipeline.COUNTERS):
                    raise ValueError("new local preparation must remain metadata-only")
                result["new_local_task"] = dict(
                    directory=str(prepared),
                    status=state["status"],
                    counters={k: state[k] for k in pipeline.COUNTERS},
                )
            # Load one saved native spectrum; this is array decoding, not simulation or fitting.
            with DemoHub(entries["demo"]["config_path"]) as demo:
                saved = demo.simulation("obs-000")
                result["saved_spectrum"] = dict(
                    pixels=len(saved["wavelength_m"]),
                    counts=len(saved["observed_counts"]),
                    new_scientific_calls=saved["new_scientific_calls"],
                )
        if forbidden_accesses:
            raise ValueError("standalone operation attempted original-root access")
        result.update(status="passed", old_root_access_attempts=[], owned_resources_closed=True)
    except BaseException as error:
        result.update(
            status="failed_retained",
            error=dict(type=type(error).__name__, message=str(error)),
            old_root_access_attempts=forbidden_accesses,
        )
        raise
    finally:
        output.write_bytes(canonical(result) + b"\n")
    print(
        canonical(
            {
                k: result[k]
                for k in (
                    "status",
                    "old_root_access_attempts",
                    "new_local_task",
                    "saved_spectrum",
                    "scientific_runs",
                )
            }
        ).decode("utf-8")
    )


if __name__ == "__main__":
    main()
