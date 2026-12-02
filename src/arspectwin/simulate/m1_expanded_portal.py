"""Offline multi-batch spectrum browser and saved-model comparison, with no new fits."""

from __future__ import annotations

import html
import json
import os
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.learn.m1_expanded_comparison import validate_expanded_comparison
from arspectwin.schemas import StrictModel

MANIFEST = "expanded-portal.manifest.json"
TEMPLATES = Path(__file__).parent / "templates"


class ExpandedPortalConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    portal_id: str = Field(min_length=1)
    comparison_directory: Path
    documents_directory: Path


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(role: str, path: Path) -> dict[str, str]:
    return dict(role=role, path=str(path.resolve()), sha256=file_sha256(path))


def check_linked_identities(
    prediction: dict[str, Any],
    dataset: dict[str, Any],
    comparison: dict[str, Any],
    prediction_root: Path,
    dataset_root: Path,
) -> None:
    bound = {r["role"]: r for r in comparison["source_records"]}
    for role, path in (
        ("prediction_manifest", prediction_root / "saved-predictions.manifest.json"),
        ("merged_manifest", dataset_root / "m1-learning-dataset.manifest.json"),
    ):
        if bound[role] != _source(role, path):
            raise ValueError("portal comparison/dataset/prediction identity mismatch")
    if prediction["source_sample_records"] != dataset["sample_records"]:
        raise ValueError("portal source sample order mismatch")
    if comparison["model_order"] != prediction["model_order"]:
        raise ValueError("portal model order mismatch")
    n = dataset["sample_count"]
    if any(len(prediction["records"][name]) != n for name in prediction["model_order"]):
        raise ValueError("portal prediction sample-slot mismatch")


def _nullable(values: Any) -> Any:
    if isinstance(values, list):
        return [_nullable(v) for v in values]
    return None if isinstance(values, float) and not np.isfinite(values) else values


def build_browser_data(
    prediction: dict[str, Any],
    dataset: dict[str, Any],
    arrays: dict[str, Any],
    predicted: Any,
) -> dict[str, Any]:
    """Serialize stored selected pixels exactly; missing numbers remain null, not zero."""
    names = prediction["model_order"]
    n = dataset["sample_count"]
    if np.shape(predicted) != (n, len(names), 6):
        raise ValueError("browser prediction axis mismatch")
    rows = []
    for i, sample in enumerate(dataset["sample_records"]):
        rows.append(
            dict(
                sample_index=sample["sample_index"],
                case_id=sample["case_id"],
                parent_index=sample["parent_index"],
                parent_case_id=sample["parent_case_id"],
                split=sample["split"],
                draw_index=sample["draw_index"],
                noise_mode=sample["noise_mode"],
                sample_status=sample["sample_status"],
                eligibility_reason=sample["eligibility_reason"],
                exposure_s=float(arrays["exposure_s"][i]),
                counts=_nullable(arrays["spectra_counts"][i].tolist()),
                feature_mask=arrays["feature_mask"][i].tolist(),
                saturated_mask=arrays["saturated_mask"][i].tolist(),
                bad_pixel_mask=arrays["bad_pixel_mask"].tolist(),
                truth_SI=_nullable(arrays["targets_SI"][i].tolist()),
                predictions_SI=_nullable(predicted[i].tolist()),
                statuses=[prediction["records"][name][i]["status"] for name in names],
                warnings=[prediction["records"][name][i]["warnings"] for name in names],
            )
        )
    return dict(
        wavelength_m=arrays["feature_wavelength_m"].tolist(),
        pixel_indices=arrays["feature_pixel_indices"].tolist(),
        target_names=dataset["target_names"],
        target_units=dataset["target_units"],
        model_order=names,
        resolved_arms=prediction["resolved_arms"],
        rows=rows,
    )


def _context(config_path: Path, root: Path) -> dict[str, Any]:
    config = ExpandedPortalConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    comparison_root = (config_path.parent / config.comparison_directory).resolve()
    # One scientific gate already replays predictions, merged data and parent physics.
    validate_expanded_comparison(comparison_root)
    comparison_path = comparison_root / "expanded-comparison.manifest.json"
    comparison = _read(comparison_path)
    bound = {r["role"]: r for r in comparison["source_records"]}
    prediction_root = Path(bound["prediction_manifest"]["path"]).parent
    dataset_root = Path(bound["merged_manifest"]["path"]).parent
    prediction = _read(prediction_root / "saved-predictions.manifest.json")
    dataset = _read(dataset_root / "m1-learning-dataset.manifest.json")
    check_linked_identities(prediction, dataset, comparison, prediction_root, dataset_root)
    with np.load(dataset_root / "m1-learning-dataset.npz", allow_pickle=False) as a:
        arrays = {key: a[key].copy() for key in a.files}
    with np.load(prediction_root / "saved-predictions.npz", allow_pickle=False) as a:
        browser = build_browser_data(prediction, dataset, arrays, a["predictions_SI"])
    copies: dict[str, Path] = {}
    for folder, directory, payload, manifest_name in (
        ("predictions", prediction_root, prediction, "saved-predictions.manifest.json"),
        ("comparison", comparison_root, comparison, "expanded-comparison.manifest.json"),
        ("dataset", dataset_root, dataset, "m1-learning-dataset.manifest.json"),
    ):
        for name, digest in payload["output_hashes"].items():
            if Path(name).name != name or file_sha256(directory / name) != digest:
                raise ValueError("portal asset inventory/hash mismatch")
            copies[f"{folder}/{name}"] = directory / name
        copies[f"{folder}/{manifest_name}"] = directory / manifest_name
    sources = [_source("config", config_path), _source("algorithm", Path(__file__))]
    batches = []
    for i, _parent in enumerate(dataset["config"]["parent_directories"]):
        # Parent identities are already bound in the validated merged manifest.
        record = next(r for r in dataset["source_records"] if r["role"] == f"parent{i}_manifest")
        parent_manifest = Path(record["path"])
        parent_payload = _read(parent_manifest)
        joint_record = next(
            r for r in parent_payload["source_records"] if r["role"] == "joint_observation_manifest"
        )
        joint_path = Path(joint_record["path"])
        joint = _read(joint_path)
        if file_sha256(joint_path) != joint_record["sha256"]:
            raise ValueError("portal parent joint source hash mismatch")
        for label in ("detail", "overview"):
            image_path = joint_path.parent / f"operating-{label}.png"
            if file_sha256(image_path) != joint["output_hashes"][image_path.name]:
                raise ValueError("portal spectrum image hash mismatch")
            copies[f"assets/batch{i}-{label}.png"] = image_path
        batches.append(
            dict(
                parent_index=i,
                stored_rows=parent_payload["sample_count"],
                stored_cases=len(joint["case_records"]),
                display_bounds_m=joint["config"]["plot_wavelength_bounds_m"],
            )
        )
        sources.extend(
            (
                _source(f"parent{i}_manifest", parent_manifest),
                _source(f"parent{i}_joint_manifest", joint_path),
            )
        )
    browser["focus_bounds_m"] = joint["config"]["focus_wavelength_bounds_m"]
    docs = (config_path.parent / config.documents_directory).resolve()
    # Live documentation links deliberately do not invalidate frozen numerical snapshots.
    links = {
        lang: Path(os.path.relpath(docs / f"execution_log.{lang}.md", root)).as_posix()
        for lang in ("zh", "en")
    }
    for name in ("m1_expanded_portal.html", "m1_expanded_portal.css", "m1_expanded_portal.js"):
        path = TEMPLATES / name
        sources.append(_source("template:" + name, path))
        if not name.endswith(".html"):
            copies["assets/" + name] = path
    sources.extend(_source("asset:" + name, path) for name, path in copies.items())
    summary = dict(
        schema_version="1.0.0",
        portal_id=config.portal_id,
        config=config.model_dump(mode="json"),
        sample_count=dataset["sample_count"],
        physical_group_count=dataset["unique_physical_group_count"],
        stored_case_count=len(dataset["case_records"]),
        model_version_count=len(prediction["model_order"]),
        feature_pixel_count=dataset["feature_pixel_count"],
        model_order=prediction["model_order"],
        model_status_counts={
            n: dict(Counter(r["status"] for r in prediction["records"][n]))
            for n in prediction["model_order"]
        },
        resolved_arms=prediction["resolved_arms"],
        split_summary=dataset["split_summary"],
        statistics=comparison["statistics"],
        batches=batches,
        documentation_links=links,
        new_training_fit_count=0,
        new_physical_simulation_count=0,
        new_noise_draw_count=0,
        scope="saved selected pixels and development diagnosis; not blind/experimental validation",
    )
    return dict(summary=summary, browser=browser, copies=copies, sources=sources)


def _table(headers: list[str], rows: Any) -> str:
    return (
        "<table><thead><tr>"
        + "".join(f"<th>{html.escape(h)}</th>" for h in headers)
        + (
            "</tr></thead><tbody>"
            + "".join(
                "<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>"
                for row in rows
            )
            + "</tbody></table>"
        )
    )


def _texts(context: dict[str, Any]) -> dict[str, str]:
    p = context["summary"]
    template = (TEMPLATES / "m1_expanded_portal.html").read_text(encoding="utf-8")
    texts = {}
    for lang in ("zh", "en"):
        chinese = lang == "zh"
        qc = _table(
            ["模型版本", "有限预测", "含告警", "排除", "失败", "非物理解"]
            if chinese
            else ["Version", "Finite", "Warnings", "Excluded", "Failed", "Nonphysical"],
            [
                [
                    name,
                    sum(v for k, v in counts.items() if k.startswith("predicted")),
                    counts.get("predicted_with_warnings", 0),
                    counts.get("excluded_source", 0),
                    sum(v for k, v in counts.items() if k.startswith("failed_")),
                    counts.get("predicted_nonphysical", 0),
                ]
                for name, counts in p["model_status_counts"].items()
            ],
        )
        scores = _table(
            ["模型版本", "验证误差", "开发测试误差", "消融臂"]
            if chinese
            else ["Version", "Validation score", "Development test score", "Arm"],
            [
                [
                    name,
                    *[
                        f"{p['statistics'][s]['metrics'][name]['score']:.6f}"
                        if name in p["statistics"][s]["metrics"]
                        else "—"
                        for s in ("validation", "test")
                    ],
                    p["resolved_arms"][name] or "—",
                ]
                for name in p["model_order"]
            ],
        )
        partitions = _table(
            ["分区", "保存行", "可用行", "物理组"]
            if chinese
            else ["Split", "Stored rows", "Eligible rows", "Physical groups"],
            [
                [s, v["stored_row_count"], v["eligible_row_count"], v["physical_group_count"]]
                for s, v in p["split_summary"].items()
            ],
        )
        gallery = "".join(
            f"<details><summary>{'批次' if chinese else 'Batch'} {b['parent_index']}: "
            f"{b['stored_cases']} cases, {b['stored_rows']} rows"
            f'</summary><img src="assets/batch{b["parent_index"]}-detail.png" '
            'alt="Saved CPU spectra">'
            f'<img src="assets/batch{b["parent_index"]}-overview.png" alt="Saved design coverage">'
            "</details>"
            for b in p["batches"]
        )
        mapping = dict(
            LANG=lang,
            OTHER="en" if chinese else "zh",
            QC=qc,
            SCORES=scores,
            PARTITIONS=partitions,
            GALLERY=gallery,
            SAMPLE_COUNT=str(p["sample_count"]),
            GROUP_COUNT=str(p["physical_group_count"]),
            MODEL_COUNT=str(p["model_version_count"]),
            LOG=html.escape(p["documentation_links"][lang], quote=True),
        )
        text = template
        for key, value in mapping.items():
            text = text.replace("{{" + key + "}}", value)
        texts[f"index.{lang}.html"] = text
    serialized = json.dumps(
        context["browser"], ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    serialized = serialized.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    serialized = serialized.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    texts["assets/spectra-data.js"] = "window.AR_SPEC_DATA=" + serialized + ";\n"
    return texts


def run_expanded_portal(config_path: str | Path, output_directory: str | Path) -> Path:
    root = Path(output_directory).resolve()
    if root.exists():
        raise ValueError("portal output exists; refusing overwrite")
    context = _context(Path(config_path).resolve(), root)
    texts = _texts(context)
    for source in context["sources"]:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("portal source changed during assembly")
    root.mkdir(parents=True)
    for name, path in context["copies"].items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for name, content in texts.items():
        (root / name).write_text(content, encoding="utf-8", newline="\n")
    payload = dict(
        **context["summary"],
        created_utc=datetime.now(UTC).isoformat(),
        source_records=context["sources"],
        output_hashes={name: file_sha256(root / name) for name in [*context["copies"], *texts]},
    )
    (root / MANIFEST).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def validate_expanded_portal(output_directory: str | Path) -> None:
    root = Path(output_directory).resolve()
    payload = _read(root / MANIFEST)
    for record in payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("portal source hash mismatch: " + record["role"])
    config = next(r for r in payload["source_records"] if r["role"] == "config")
    context = _context(Path(config["path"]), root)
    if payload["source_records"] != context["sources"] or any(
        payload[k] != v for k, v in context["summary"].items()
    ):
        raise ValueError("portal metadata replay mismatch")
    texts = _texts(context)
    if set(payload["output_hashes"]) != {*context["copies"], *texts}:
        raise ValueError("portal output inventory mismatch")
    for name, digest in payload["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("portal output hash mismatch")
    for name, path in context["copies"].items():
        if file_sha256(root / name) != file_sha256(path):
            raise ValueError("portal copied asset replay mismatch")
    for name, content in texts.items():
        if (root / name).read_text(encoding="utf-8") != content:
            raise ValueError("portal page/data replay mismatch")
