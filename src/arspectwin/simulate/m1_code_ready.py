"""Thin local-use entry: inspect saved examples or explicitly run the existing pipeline.

No new numerical model. Checks/status do not decode arrays or start scientific work.
"""

from __future__ import annotations

import platform
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.infer import m1_dual_width_run as widths
from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as scenario
from arspectwin.simulate.m1_planned_exposure_job import safe_output

Kind = Literal["scenario", "dual_width"]
Language = Literal["zh", "en"]
DEFAULT_CONFIG = (
    Path(__file__).resolve().parents[3] / "configs/simulate/ar_i_m1_code_ready_v0.1.0.yaml"
)


class CodeReadyConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    scenario_config: Path
    scenario_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    saved_scenario_directory: Path
    saved_scenario_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    saved_width_directory: Path
    saved_width_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


def _path(value: str | Path) -> Path:
    raw = Path(value).absolute()
    no_links(raw)
    return raw.resolve()


def load_config(path: str | Path) -> tuple[Path, CodeReadyConfig]:
    origin = _path(path)
    return origin, CodeReadyConfig.model_validate(yaml.safe_load(origin.read_bytes()))


def scenario_config(origin: Path, cfg: CodeReadyConfig) -> Path:
    path = _path(origin.parent / cfg.scenario_config)
    if pin(path)["sha256"] != cfg.scenario_config_sha256:
        raise ValueError(
            "scenario config identity mismatch; copy/version deliberately, do not rebind"
        )
    return path


def saved_status(
    directory: str | Path, *, kind: Kind = "scenario", language: Language = "zh"
) -> dict[str, Any]:
    """Validate saved output inventory; counter values are historical, not new work."""
    root = _path(directory)
    if language not in {"zh", "en"}:
        raise ValueError("language must be zh or en")
    keys: tuple[str, ...]
    try:
        if kind == "scenario":
            state, keys = scenario.inspect_pipeline(root), scenario.COUNTERS
            report = root / f"review/index.{language}.html"
        elif kind == "dual_width":
            state, keys = widths.inspect(root), widths.COUNTERS
            report = root / f"results.{language}.md"
        else:
            raise ValueError("kind must be scenario or dual_width")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(
            f"malformed saved {kind} state/input structure: {type(error).__name__}"
        ) from error
    return dict(
        status=state["status"],
        kind=kind,
        directory=str(root),
        read_only=True,
        new_scientific_calls=0,
        saved_counters={key: state[key] for key in keys},
        budget=state["budget"],
        duration_s=state.get("duration_s"),
        error=state.get("error"),
        selected_report=str(report) if report.is_file() else None,
        validation_scope="saved state/input/output seals, not scientific replay",
    )


def inspect_code_ready(
    config: str | Path = DEFAULT_CONFIG, *, language: Language = "zh"
) -> dict[str, Any]:
    """Read-only prerequisite check; preparation still validates support and full budgets."""
    origin, cfg = load_config(config)
    path = scenario_config(origin, cfg)
    model = scenario.ScenarioPipelineConfig.model_validate(yaml.safe_load(path.read_bytes()))
    parent = _path(path.parent / model.parent_recovery_directory)
    if pin(parent / "width-law-recovery.manifest.json")["sha256"] != model.parent_manifest_sha256:
        raise ValueError("scenario parent manifest identity mismatch")
    context = scenario.load_context(parent)
    if not (3, 12) <= sys.version_info[:2] < (3, 14):
        raise ValueError("Python >=3.12,<3.14 required")
    runtime = dict(
        python=platform.python_version(),
        executable=sys.executable,
        packages={
            name: version(name)
            for name in (
                "arspectwin",
                "numpy",
                "scipy",
                "matplotlib",
                "pydantic",
                "PyYAML",
                "typer",
            )
        },
    )
    examples = {}
    saved_examples: tuple[tuple[Kind, Path, str, str], ...] = (
        ("scenario", cfg.saved_scenario_directory, scenario.STATE, cfg.saved_scenario_state_sha256),
        ("dual_width", cfg.saved_width_directory, widths.STATE, cfg.saved_width_state_sha256),
    )
    for kind, relative, state_name, expected in saved_examples:
        directory = _path(origin.parent / relative)
        if pin(directory / state_name)["sha256"] != expected:
            raise ValueError(f"saved {kind} identity mismatch")
        example = saved_status(directory, kind=kind, language=language)
        if (
            not example["status"].startswith("completed")
            or example["error"] is not None
            or example["selected_report"] is None
        ):
            raise ValueError(f"completed saved {kind} example and selected report required")
        examples[kind] = example
    return dict(
        status="ready_for_local_use",
        read_only=True,
        new_scientific_calls=0,
        config=str(origin),
        scenario_config=str(path),
        runtime_environment=runtime,
        parent_source_binding_count=len(context["source_bindings"]),
        declared_limits={
            key: getattr(model, key)
            for key in (
                "maximum_cpu_propagations",
                "maximum_optimizer_attempts",
                "maximum_optimization_forward_calls",
            )
        },
        saved_examples=examples,
        validation_scope=(
            "configuration identities, parent context, runtime versions and saved output seals; "
            "execution preparation additionally validates source support and full budgets"
        ),
        physical_validation_claimed=False,
    )


def execute_code_ready(
    config: str | Path, directory: str | Path, *, language: Language = "zh"
) -> dict[str, Any]:
    """Explicit one-shot existing pipeline; saved demonstration assets are not dependencies."""
    root = _path(directory)
    if root.exists():
        raise FileExistsError("output exists; choose a new directory, no overwrite/resume/retry")
    if language not in {"zh", "en"}:
        raise ValueError("language must be zh or en")
    origin, cfg = load_config(config)
    path = scenario_config(origin, cfg)
    # Path-only protection: execution does not require demonstration assets to exist.
    safe_output(
        root,
        [
            _path(origin.parent / cfg.saved_scenario_directory),
            _path(origin.parent / cfg.saved_width_directory),
        ],
    )
    scenario.prepare_pipeline(path, root)
    scenario.run_pipeline(root)
    result = saved_status(root, kind="scenario", language=language)
    result.update(read_only=False)
    # Do not label inherited counters as new work on read-only calls. Only this call executes.
    result["new_scientific_calls"] = sum(result["saved_counters"].values())
    return result
