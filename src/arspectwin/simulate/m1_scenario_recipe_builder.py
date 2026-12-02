"""Constrained, versioned synthetic recipe creation; no scientific calculation."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m1_scenario_browser import preview_recipe
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output

CONFIG = "scenario-config.json"
REGISTRATION = "platform-registration.json"
MANIFEST = "recipe.manifest.json"


class RecipeBuildRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    recipe_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    base_pipeline_config: Path
    base_pipeline_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_state: M1WidthSourceState
    velocity_sigmas_m_s: tuple[float, ...] = Field(min_length=1, max_length=4)
    random_seed: int = Field(ge=0, le=2**32 - 1)


def inspect_recipe(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).absolute()
    no_links(root)
    for artifact in root.iterdir():
        no_links(artifact)
        if not artifact.is_file() or artifact.name not in {CONFIG, REGISTRATION, MANIFEST}:
            raise ValueError("unexpected recipe artifact")
    result = read_json(root / MANIFEST)
    if result["directory"] != str(root.resolve()) or result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("recipe identity/manifest hash mismatch")
    check_sources(result["source_bindings"])
    for name, checksum in result["output_hashes"].items():
        if name not in {CONFIG, REGISTRATION}:
            raise ValueError("unexpected recipe artifact")
        no_links(root / name)
        if pin(root / name)["sha256"] != checksum:
            raise ValueError("recipe artifact hash mismatch")
    if set(result["output_hashes"]) != {CONFIG, REGISTRATION}:
        raise ValueError("complete recipe pair required")
    return result


def build_recipe(request_path: str | Path, directory: str | Path) -> Path:
    path, root = Path(request_path).absolute(), Path(directory).absolute()
    no_links(path)
    no_links(root)
    origin = pin(path)
    request = RecipeBuildRequest.model_validate(yaml.safe_load(path.read_bytes()))
    base = path.parent / request.base_pipeline_config
    no_links(base)
    base = base.resolve()
    base_pin = pin(base)
    if base_pin["sha256"] != request.base_pipeline_config_sha256:
        raise ValueError("base configuration hash mismatch")
    original = pipeline.ScenarioPipelineConfig.model_validate(yaml.safe_load(base.read_bytes()))
    parent = base.parent / original.parent_recovery_directory
    no_links(parent)
    parent = parent.resolve()
    resolved = pipeline.ScenarioPipelineConfig.model_validate(
        original.model_dump(mode="json")
        | dict(
            pipeline_id=request.recipe_id,
            parent_recovery_directory=str(parent),
            source_state=request.source_state.model_dump(mode="json"),
            velocity_sigmas_m_s=request.velocity_sigmas_m_s,
            random_seed=request.random_seed,
        )
    )
    root = root.resolve()
    safe_output(root, [base, path, parent])
    # Reuse the exact existing metadata validator without making an invalid output directory.
    # Only a newly allocated temporary config is removed; no scientific artifact is generated.
    with tempfile.TemporaryDirectory(prefix="recipe-preview-", dir=root.parent) as temporary:
        preview_path = Path(temporary) / CONFIG
        no_links(preview_path)
        atomic_json(preview_path, resolved.model_dump(mode="json"))
        preview, sources = preview_recipe(preview_path)
        sources = [r for r in sources if Path(r["path"]) != preview_path.resolve()]
    workspace = Path(__file__).resolve().parents[3]
    bindings = merge_sources(
        [
            *sources,
            origin,
            base_pin,
            pin(Path(__file__)),
            pin(workspace / "workflows/build_scenario_recipe.py"),
        ]
    )
    for record in bindings:
        no_links(Path(record["path"]))
    check_sources(bindings)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / CONFIG, resolved.model_dump(mode="json"))
    registration = dict(
        schema_version="1.0.0",
        browser_id=request.recipe_id,
        recipes=[
            dict(
                recipe_key=request.recipe_id,
                config_path=CONFIG,
                config_sha256=pin(root / CONFIG)["sha256"],
            )
        ],
        archives=[],
    )
    atomic_json(root / REGISTRATION, registration)
    manifest = dict(
        schema_version="1.0.0",
        directory=str(root),
        recipe_id=request.recipe_id,
        status="registered_not_executed",
        created_utc=now(),
        request=request.model_dump(mode="json"),
        source_bindings=bindings,
        base_config_sha256=base_pin["sha256"],
        budget=preview["budget"],
        source_points=preview["source_points"],
        observation_slots=preview["observation_slots"],
        branch_slots=preview["branch_slots"],
        scientific_calls=0,
        array_decodes=0,
        inherited_budget_ceilings_raised=False,
        physical_data_origin="explicit_synthetic_parameters__existing_physical_data_unchanged",
        output_hashes={name: pin(root / name)["sha256"] for name in (CONFIG, REGISTRATION)},
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    inspect_recipe(root)
    return root
