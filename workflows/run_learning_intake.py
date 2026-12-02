"""Frozen run-once incremental feature intake; saved history is never reprojected."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_learning_intake as intake
from arspectwin.datasets import m1_local_lines as local
from arspectwin.identifiability import m1_analysis_pipeline as files
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_feature_inputs import FeatureInputs
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now

METHOD = "incremental_saved_simulation_learning_feature_intake"
PLAN = "intake.plan.json"
STATE = "intake.state.json"
CLAIM = "intake.runner.claim.json"
MANIFEST = "intake.manifest.json"
ARRAYS = "learning-inputs.npz"
ZERO_COUNTS = dict(
    new_cpu_propagation_count=0,
    new_noise_draw_count=0,
    new_inverse_optimizer_attempt_count=0,
    new_model_training_attempt_count=0,
)


class CommonExport(StrictModel):
    alias: str = Field(pattern=r"^common-[A-Za-z0-9-]{1,40}$")
    config: Path


class IntakeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    existing_common_directories: tuple[Path, ...] = Field(min_length=1)
    existing_local_directory: Path
    new_common_exports: tuple[CommonExport, ...] = Field(min_length=1)
    new_local_config: Path
    expected_sample_count: int = Field(gt=0, strict=True)
    expected_physical_group_count: int = Field(gt=0, strict=True)
    expected_common_feature_count: int = Field(gt=0, strict=True)
    expected_local_feature_count: int = Field(gt=0, strict=True)
    partition_policy: Literal["preserve_source_train_validation_test"]
    duplicate_policy: Literal["retain_and_mark_existing_realizations"]
    label_policy: Literal["source_simulation_truth_only"]
    training_policy: Literal["not_run_in_intake"]


def pin(path: Path) -> dict[str, str]:
    return dict(
        path=str(files._resolve(path)), sha256=file_sha256(path), role="learning_intake_source"
    )


def write(path: Path, value: Any) -> None:
    path.write_bytes(_canonical(value) + b"\n")


def protocol(config_path: str | Path, directory: str | Path) -> dict[str, Any]:
    """Configuration-only description, deliberately not an executable frozen plan."""
    path = files._resolve(Path(config_path).absolute())
    c = IntakeConfig.model_validate(yaml.safe_load(path.read_bytes()))
    root = files._resolve(Path(directory).absolute())
    aliases = [e.alias for e in c.new_common_exports]
    if len(set(aliases)) != len(aliases):
        raise ValueError("unique new common export aliases required")
    new = [
        dict(
            alias=e.alias,
            config=str(files._resolve(path.parent / e.config)),
            directory=str(root / e.alias),
        )
        for e in c.new_common_exports
    ]
    local_cfg = files._resolve(path.parent / c.new_local_config)
    local_settings = local._config(local_cfg)
    if list(local_settings.source_common_band_directories) != [Path(e["directory"]) for e in new]:
        raise ValueError("new local config must point exactly at declared new common destinations")
    return dict(
        method=METHOD,
        config_path=str(path),
        directory=str(root),
        config=c.model_dump(mode="json"),
        existing_common_directories=[
            str(files._resolve(path.parent / p)) for p in c.existing_common_directories
        ],
        existing_local_directory=str(files._resolve(path.parent / c.existing_local_directory)),
        new_common_exports=new,
        new_local_config=str(local_cfg),
        stages=[*aliases, "local-new", "learning-inputs"],
        model_training_performed=False,
        source_binding="not_inspected_protocol_only",
    )


def _tree(root: Path) -> list[Path]:
    paths = []
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("source tree path escape forbidden")
        if p.is_file():
            paths.append(p)
    return paths


def prepare(config_path: str | Path, directory: str | Path) -> dict[str, Any]:
    p = protocol(config_path, directory)
    root = Path(p["directory"])
    if root.exists():
        raise FileExistsError("intake requires a fresh directory")
    old_local = intake.saved_payload(Path(p["existing_local_directory"]), "local")
    old_roots = [Path(r) for r in p["existing_common_directories"]]
    if [str(Path(r).resolve()) for r in old_local["config"]["source_common_band_directories"]] != [
        str(r) for r in old_roots
    ]:
        raise ValueError(
            "old local feature source mapping differs from declared saved common order"
        )
    old_common = [intake.saved_payload(r, "common") for r in old_roots]
    if (
        any(c["feature_count"] != p["config"]["expected_common_feature_count"] for c in old_common)
        or old_local["feature_count"] != p["config"]["expected_local_feature_count"]
    ):
        raise ValueError("declared feature dimensions differ from saved protocol")
    local_config = local._config(Path(p["new_local_config"]))
    if any(getattr(local_config, k) != old_local["config"][k] for k in intake.LOCAL_PROTOCOL_KEYS):
        raise ValueError("new local protocol must remain identical to saved history")
    bindings = [
        *old_local["source_bindings"],
        *(r for d in old_common for r in d["source_bindings"]),
    ]
    paths = [
        Path(p["config_path"]),
        Path(p["new_local_config"]),
        Path(__file__),
        Path(intake.__file__),
        Path(__file__).resolve().parents[1] / "tests/test_m1_learning_intake.py",
    ]
    paths.extend(f for r in [*old_roots, Path(p["existing_local_directory"])] for f in _tree(r))
    protected = [*old_roots, Path(p["existing_local_directory"])]
    sample_rows = [r for d in old_common for r in d["sample_records"]]
    contexts = []
    for d in old_common:
        plan = files._read(Path(d["config"]["source_plan_directory"]) / shared.MANIFEST)
        contexts.append(plan["source_context_id"])
    for entry in p["new_common_exports"]:
        cfg = Path(entry["config"])
        c = common._config(cfg)
        source = c.source_plan_directory
        if shared.validate_shared_design(source)["status"] not in {
            "completed",
            "completed_with_failures",
        }:
            raise ValueError("finished native simulation source required")
        plan = files._read(source / shared.MANIFEST)
        native = files._read(source / "dataset" / "instrument-dataset.manifest.json")
        partitions = files._read(source / shared.PARTITIONS)
        split_map = {r["sample_index"]: r["split"] for r in partitions["rows"]}
        sample_rows.extend(
            dict(r, frozen_split=split_map[r["sample_index"]]) for r in native["sample_records"]
        )
        for key in (
            "band_edges_m",
            "wavelength_medium",
            "projection_mode",
            "write_whole_pixel_ablation",
            "pixel_covariance_policy",
        ):
            current = list(c.band_edges_m) if key == "band_edges_m" else getattr(c, key)
            if current != old_common[0]["config"][key]:
                raise ValueError("new common-band protocol differs from saved history")
        if local._line_catalog(plan, local_config.wavelength_medium) != old_local["catalog"]:
            raise ValueError("new selected-line catalog differs from saved history")
        contexts.append(plan["source_context_id"])
        bindings.extend(plan["source_bindings"])
        paths.extend([cfg, *_tree(source)])
        protected.append(source)
    groups: dict[str, str] = {}
    for r in sample_rows:
        group, split = r["source_physical_group"], r["frozen_split"]
        if split not in intake.SPLITS or group in groups and groups[group] != split:
            raise ValueError("physical group crosses original partitions")
        groups[group] = split
    if (
        len(sample_rows) != p["config"]["expected_sample_count"]
        or len(groups) != p["config"]["expected_physical_group_count"]
        or len(set(contexts)) != 1
    ):
        raise ValueError("declared row/group/source-context inventory mismatch")
    bindings.extend(pin(f) for f in paths)
    bound = files._bindings(bindings)
    project = Path(__file__).resolve().parents[1]
    protected.extend(project / q for q in ("src", "tests", "workflows", "configs", "data"))
    if any(root.is_relative_to(r) or r.is_relative_to(root) for r in protected) or any(
        Path(r["path"]).is_relative_to(root) for r in bound
    ):
        raise ValueError("intake destination overlaps frozen inputs")
    p.update(
        source_bindings=bound,
        source_binding="verified_frozen_source_hashes",
        source_context_ids=contexts,
        frozen_group_partitions=groups,
        source_sample_count=len(sample_rows),
        historical_local_row_count=old_local["sample_count"],
    )
    return p


def _report(view: FeatureInputs, zh: bool) -> str:
    return "\n".join(
        [
            "# " + ("扩充模拟学习输入" if zh else "Expanded simulation learning inputs"),
            "",
            (
                "本包接入保存模拟真值与观测特征，不包含新训练模型或拟合标签。"
                if zh
                else "Source simulation labels and observed features only; "
                "no new trained model or inverse-estimate labels."
            ),
            "",
            "```mermaid",
            "flowchart LR",
            " A[132 saved feature rows] --> C[Source/group/partition join]",
            " B[60 new feature rows] --> C",
            " C --> D[30 common / 60 local / 90 combined]",
            " D --> E[Separate train / validation / test batches]",
            "```",
            "",
            "```json",
            json.dumps(view.payload, ensure_ascii=False, indent=2),
            "```",
            "",
            (
                "无噪声行、失败和重复槽全部保留；模型资格显式标记。训练组按物理组平衡，不拟合标准化。"
                "计数率包含仪器响应、ILSF、背景与暗计数，不是谱辐亮度或纯谱线强度。"
                "激发温度不是电子温度；柱密度不是电子密度。test 不参与调参。"
                if zh
                else "Noise-off, failed and duplicate slots remain with explicit eligibility. "
                "Training weights balance physical groups; no normalization is fitted. "
                "Count rates include response, ILSF, background and dark counts, "
                "not radiance or isolated line strength. Excitation temperature is not electron "
                "temperature; column density is not electron density. No test-based tuning."
            ),
            "",
            "[Row inventory](learning-row-index.csv) / [NPZ](learning-inputs.npz) / "
            "[Manifest](intake.manifest.json)",
            "",
        ]
    )


def execute_stage(plan: dict[str, Any], name: str) -> dict[str, Any]:
    root = Path(plan["directory"])
    entry = next((e for e in plan["new_common_exports"] if e["alias"] == name), None)
    if entry:
        common.export_common_bands(entry["config"], entry["directory"])
        p = intake.saved_payload(Path(entry["directory"]), "common")
        return dict(sample_count=p["sample_count"], eligible_row_count=p["eligible_row_count"])
    if name == "local-new":
        local.export_local_lines(plan["new_local_config"], root / "local-new")
        p = intake.saved_payload(root / "local-new", "local")
        return dict(sample_count=p["sample_count"], eligible_row_count=p["eligible_row_count"])
    if name != "learning-inputs":
        raise ValueError("unknown frozen intake stage")
    common_roots = [Path(r) for r in plan["existing_common_directories"]] + [
        Path(e["directory"]) for e in plan["new_common_exports"]
    ]
    common_data = [intake.load_saved_common(r) for r in common_roots]
    parents = [
        intake.load_saved_local(plan["existing_local_directory"]),
        intake.load_saved_local(root / "local-new"),
    ]
    view = intake.join_learning_inputs(
        common_data, common_roots, plan["source_context_ids"], parents
    )
    if (
        view.payload["sample_count"] != plan["config"]["expected_sample_count"]
        or view.payload["physical_group_count"] != plan["config"]["expected_physical_group_count"]
    ):
        raise ValueError("learning join lost declared slots/groups")
    observed_contract = {r["source_physical_group"]: r["frozen_split"] for r in view.rows}
    if observed_contract != plan["frozen_group_partitions"]:
        raise ValueError("learning join changed predeclared group partitions")
    np.savez_compressed(root / ARRAYS, **view.arrays)
    write(
        root / "learning-input-schema.json",
        dict(
            payload=view.payload,
            input_array_keys=list(view.arrays),
            label_array="targets_SI",
            observable_arrays=[k for k in view.arrays if k.endswith("_rate_counts_s")],
            covariance_unit="counts^2/s^2",
            covariance_scope=(
                "conditional stored-sigma independent-pixel; excludes calibration/model uncertainty"
            ),
            label_policy="source_bound_simulation_truth_not_inverse_estimates",
        ),
    )
    write(root / "learning-row-index.json", dict(records=view.rows))
    with (root / "learning-row-index.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(view.rows[0]))
        writer.writeheader()
        for r in view.rows:
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                    for k, v in r.items()
                }
            )
    for lang in ("zh", "en"):
        (root / f"learning-intake.{lang}.md").write_text(
            _report(view, lang == "zh"), encoding="utf-8"
        )
    return view.payload


def inventory(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): file_sha256(p)
        for p in _tree(root)
        if p not in {root / STATE, root / MANIFEST}
    }


def run(directory: str | Path) -> dict[str, Any]:
    root = files._resolve(Path(directory).absolute())
    plan = files._read(root / PLAN)
    if plan["method"] != METHOD or plan["directory"] != str(root) or not plan["source_bindings"]:
        raise ValueError("verified frozen intake plan required")
    check_sources(plan["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as f:
        f.write(json.dumps(dict(claimed_at_utc=_now(), no_auto_resume=True)))
    state: dict[str, Any] = dict(
        method=METHOD,
        status="running",
        started_at_utc=_now(),
        completed_stages=[],
        remaining_stages=list(plan["stages"]),
        stage_results={},
        counts=ZERO_COUNTS,
    )
    write(root / STATE, state)
    start = perf_counter()
    try:
        for name in plan["stages"]:
            check_sources(plan["source_bindings"])
            state["active_stage"] = name
            write(root / STATE, state)
            stage_start = perf_counter()
            result = execute_stage(plan, name)
            state["stage_results"][name] = dict(
                result=result, duration_s=perf_counter() - stage_start
            )
            state["completed_stages"].append(name)
            state["remaining_stages"].remove(name)
            write(root / STATE, state)
        check_sources(plan["source_bindings"])
        state.update(
            status="completed",
            active_stage=None,
            completed_at_utc=_now(),
            duration_s=perf_counter() - start,
        )
        write(root / STATE, state)
        generated_bindings = intake.saved_payload(root / "local-new", "local")["source_bindings"]
        manifest = dict(
            method=METHOD,
            status="completed",
            counts=ZERO_COUNTS,
            source_bindings=files._bindings([*plan["source_bindings"], *generated_bindings]),
            output_hashes=inventory(root),
            state_sha256=file_sha256(root / STATE),
            summary=state["stage_results"]["learning-inputs"]["result"],
            source_audit_policy="historical instrumentation limitations not retroactively repaired",
        )
        write(root / MANIFEST, manifest)
    except BaseException as error:
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - start,
        )
        write(root / STATE, state)
        raise
    return state


def freeze(config: str | Path, directory: str | Path) -> Path:
    plan = prepare(config, directory)
    root = Path(plan["directory"])
    root.mkdir(parents=True, exist_ok=False)
    write(root / PLAN, plan)
    return root


def load_learning_inputs(directory: str | Path) -> FeatureInputs:
    """Hash/metadata-only saved load; no feature reprojection, normalization or training."""
    root = files._resolve(Path(directory).absolute())
    p = files._read(root / MANIFEST)
    if (
        p["method"] != METHOD
        or p["status"] != "completed"
        or p["output_hashes"] != inventory(root)
        or p["state_sha256"] != file_sha256(root / STATE)
    ):
        raise ValueError("saved intake identity/inventory mismatch")
    check_sources(p["source_bindings"])
    schema = files._read(root / "learning-input-schema.json")
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        if set(saved.files) != set(schema["input_array_keys"]):
            raise ValueError("saved input array inventory mismatch")
        arrays = {k: saved[k].copy() for k in schema["input_array_keys"]}
    rows = files._read(root / "learning-row-index.json")["records"]
    if len(rows) != schema["payload"]["sample_count"] or any(
        r["global_sample_index"] != i for i, r in enumerate(rows)
    ):
        raise ValueError("saved learning row identity mismatch")
    return FeatureInputs(arrays, rows, schema["payload"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "status", "verify"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "prepare":
        if not args.directory:
            parser.error("prepare needs config and new output directory")
        print(freeze(args.input, args.directory))
    elif args.command == "run":
        print(json.dumps(run(args.input), ensure_ascii=False, indent=2))
    elif args.command == "verify":
        print(json.dumps(load_learning_inputs(args.input).payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(files._read(Path(args.input) / STATE), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
