"""Assemble existing spectra, frozen predictions and concise execution-note logs."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.learn.saved_prediction import validate_saved_predictions
from arspectwin.schemas import StrictModel

MANIFEST = "demo-portal.manifest.json"
SKIP_SECTIONS = {"Completed foundation", "Awaiting real research inputs", "Verification commands"}
STEP_NOTES = {
    "M2 rate-import state binding": "bolsig_import_request_binding",
    "M2 external-run request binding": "bolsig_import_request_binding",
    "BOLSIG+ import output preservation": "bolsig_import_request_binding",
    "M2 runtime rate–topology binding": "bolsig_import_request_binding",
    "M1 line-level preview inspection": "m1_preview_line_summary",
    "M1 full-spectrum scenario comparison": "m1_scenario_comparison",
    "M1 signed scenario differences": "m1_scenario_comparison",
    "M1 scenario exposure/noise contrast": "m1_scenario_noise_exposure",
    "M1 free-brightness ablation": "m1_scenario_noise_exposure",
    "M1 shape-residual atlas": "m1_scenario_shape_atlas",
    "M1 leave-one-band-out ablation": "m1_band_ablation",
    "M1 cross-exposure band comparison": "m1_band_exposure_comparison",
    "M1 finite-scenario shape geometry": "m1_shape_confusion",
    "M1 local shape step-size audit": "m1_local_shape_steps",
    "M1 joint full-forward shape comparison": "m1_joint_shape_linearity",
    "M1 joint backend CPU-golden audit": "m1_joint_backend_audit",
    "M1 paired joint recovery": "m1_joint_recovery_bias",
    "M1 smooth detector-background ablation": "m1_background_ablation",
    "M1 source-side smooth continuum transport": "m1_source_continuum",
    "M1 source-background paired inverse": "m1_source_background_recovery",
    "M1 paired stochastic inverse": "m1_source_background_noise",
    "M1 noisy exposure screen": "m1_source_background_exposure_sweep",
    "M1 fixed-pixel resolution comparison": "m1_resolution_comparison",
    "M1 fixed-radiance pixel sampling": "m1_pixel_sampling_fixed_source",
    "M1 one-factor electronics stress": "m1_electronics_sensitivity",
    "M1 second-seed and ordered stress points": "m1_electronics_seed_sweep",
    "M1 noiseless systematic mismatch": "m1_systematic_mismatch",
    "M1 Gaussian-width identifiability": "m1_ilsf_width_identifiability",
    "M1 independent ILSF constraint gate": "m1_ilsf_width_constraint",
    "Gaussian width-decomposition kernel": "gaussian_width_decomposition",
    "M1 constrained line–continuum–width inverse": "m1_constrained_width",
    "File-backed M1 width-state report": "m1_width_ablation_report",
    "M1 width figures": "m1_width_ablation_figures",
    "Cross-module simulation index": "m1_pre_experiment_index",
    "Config-driven forward recipe": "m1_forward_recipe",
    "Detector-pilot replay recipe": "m1_detector_pilot_recipe",
    "Six-branch detector source rebuild": "m1_detector_source_recipe",
    "Automatic detector-pilot handoff": "m1_detector_pipeline",
    "Width-report handoff": "m1_width_pipeline_handoff",
    "Rebuilt width-truth branches": "m1_width_truth_source_recipe",
    "Rebuilt pipeline index": "m1_pipeline_index",
    "Per-pixel ILSF contrast": "m1_ilsf_pixel_contrast",
    "Noisy ILSF preview ensemble": "m1_ilsf_noisy_ensemble",
    "Background-aware width exposures": "m1_width_background_exposures",
    "Small-batch width fits": "m1_width_background_batch_fit",
    "Eight-draw width errors": "m1_width_batch_diagnostics",
    "Paired continuum-shape mismatch": "m1_background_shape_mismatch",
    "Paired wavelength-response tilt": "m1_response_tilt_mismatch",
    "Seven-level response-tilt sweep": "m1_response_tilt_sweep",
    "Response/background local directions": "m1_response_background_directions",
    "Finite-amplitude joint shape recovery": "m1_joint_response_background",
    "Geometry-selected background pixels": "m1_background_pixels",
    "Simulated response-prior interface": "m1_response_prior",
    "Offline simulation demo": "m1_simulation_demo",
    "New operating-scenario generation": "m1_operating_sweep",
    "New operating-scenario recovery": "m1_operating_recovery",
    "Truth-labeled learning dataset": "m1_learning_dataset",
}


class DemoPortalConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    portal_id: str = Field(min_length=1)
    saved_predictions_directory: Path
    joint_simulation_directory: Path
    progress_path: Path
    documents_directory: Path


def _read(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return result


def _source(role: str, path: Path) -> dict[str, str]:
    return dict(role=role, path=str(path.resolve()), sha256=file_sha256(path))


def _relative(path: Path, directory: Path) -> str:
    return Path(os.path.relpath(path, directory)).as_posix()


def _short(text: str, chinese: bool) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = " ".join(text.split()).strip()
    first = re.split(r"[。；]" if chinese else r"\.(?:\s|$)", text, maxsplit=1)[0]
    return (first[:180] + ("…" if len(first) > 180 else "")).replace("|", "\\|")


def _is_chinese(text: str) -> bool:
    return len(re.findall(r"[\u4e00-\u9fff]", text)) > max(1, len(text) * 0.18)


def build_execution_logs(
    progress_path: Path,
    documents_directory: Path,
    link_directory: Path,
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Extract historical records, not filesystem dates or newly inferred validation claims."""
    source_text = progress_path.read_text(encoding="utf-8")
    sections = re.split(r"^## (.+)$", source_text, flags=re.MULTILINE)
    stages = [
        (sections[i], sections[i + 1])
        for i in range(1, len(sections), 2)
        if sections[i].split(" / ")[0] not in SKIP_SECTIONS
    ]
    documents: dict[str, dict[str, Path]] = {}
    records = [_source("progress", progress_path)]
    for path in sorted(documents_directory.glob("*.??.md")):
        stem, lang, _ = path.name.rsplit(".", 2)
        if lang not in ("zh", "en") or stem in ("execution_log", "execution-log"):
            continue
        documents.setdefault(stem, {})[lang] = path
        records.append(_source(f"note:{stem}:{lang}", path))
    logs = {}
    for lang in ("zh", "en"):
        zh = lang == "zh"
        lines = [
            "# 项目简明执行日志" if zh else "# Concise project execution log",
            "",
            (
                "整理依据：progress.md 的历史记录及现存执行说明；不删除、不搬动原文件。"
                if zh
                else "Compiled from progress.md history and existing notes; "
                "original files are retained."
            ),
            "",
            (
                "顺序按历史进度记录反向排列，不使用文件修改时间推断日期。旧项只转述已有记录，"
                "本次没有逐项重跑；缺少日期的不补日期。补充索引只表示存在说明文件，不等于执行完成。"
                if zh
                else "Historical entries are reversed into forward record order, "
                "not dated from file timestamps. Earlier claims are recorded history, "
                "not rerun here. No missing dates are invented. "
                "The supplementary index identifies notes, not completed executions."
            ),
            "",
            f"[{('详细历史进度' if zh else 'Detailed progress history')}]"
            f"({_relative(progress_path, link_directory)})",
            "",
            "## 逐步记录" if zh else "## Step records",
            "",
            "| 序号 | 步骤 | 简记 | 原说明 |"
            if zh
            else "| No. | Step | Brief record | Original note |",
            "|---:|---|---|---|",
        ]
        used: set[str] = set()
        for number, (heading, body) in enumerate(reversed(stages), 1):
            parts = heading.split(" / ", 1)
            title = parts[-1] if zh else parts[0]
            if zh and title == "Pre-experiment code-preparation checkpoint":
                title = "实验前代码准备检查点"
            paragraphs = [s.strip() for s in body.split("\n\n") if s.strip()]
            candidates = [
                s
                for s in paragraphs
                if _is_chinese(s) == zh and not s.startswith(("[", "```", "|"))
            ]
            brief = (
                _short(candidates[0], zh)
                if candidates
                else ("见原进度记录" if zh else "See original progress record")
            )
            references = re.findall(r"\]\(([^)]+\.(?:zh|en)\.md)\)", body)
            if parts[0] in STEP_NOTES:
                references.append(STEP_NOTES[parts[0]] + "." + lang + ".md")
            links = []
            linked: set[str] = set()
            for ref in references:
                stem = Path(ref).name.rsplit(".", 2)[0]
                if stem in linked or stem not in documents:
                    continue
                used.add(stem)
                linked.add(stem)
                translations = documents[stem]
                translation_path = translations.get(lang) or next(iter(translations.values()))
                missing = " (translation missing)" if lang not in translations else ""
                links.append(f"[{stem}]({_relative(translation_path, link_directory)}){missing}")
            lines.append(
                f"| {number} | {title.replace('|', '/')} | {brief} | {'; '.join(links) or '—'} |"
            )
        lines += [
            "",
            "## 补充说明索引" if zh else "## Supplementary note index",
            "",
            "以下文件未在上表直接关联；按名称排序，不推断执行先后。"
            if zh
            else "Notes not directly linked above; alphabetical order does not imply "
            "execution order.",
            "",
            "| 文件 | 主题 |" if zh else "| File | Topic |",
            "|---|---|",
        ]
        for stem, translations in sorted(documents.items()):
            if stem in used:
                continue
            path = translations.get(lang) or translations.get("zh") or translations["en"]
            text = path.read_text(encoding="utf-8")
            title = next((line[2:] for line in text.splitlines() if line.startswith("# ")), stem)
            missing = " (translation missing)" if lang not in translations else ""
            lines.append(
                f"| [{stem}]({_relative(path, link_directory)}) | {_short(title, zh)}{missing} |"
            )
        lines += [
            "",
            (
                "后续约定：每完成一个可独立检查的能力，先更新 progress.md，再刷新本日志；"
                "同一步的中英文说明合为一条，不把重放检查当作新的科学成果。"
                if zh
                else "Maintenance: update progress.md after each independently reviewable "
                "capability, then refresh this log. Bilingual versions share one entry; "
                "replay checks are not new scientific results."
            ),
            "",
        ]
        logs[lang] = "\n".join(lines)
    return logs, records


def _context(config_path: Path, link_directory: Path) -> dict[str, Any]:
    config = DemoPortalConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )

    def resolve(path: Path) -> Path:
        return (config_path.parent / path).resolve()

    prediction_root, joint_root = (
        resolve(config.saved_predictions_directory),
        resolve(config.joint_simulation_directory),
    )
    validate_saved_predictions(prediction_root)
    prediction_path = prediction_root / "saved-predictions.manifest.json"
    joint_path = joint_root / "m1-operating-sweep.manifest.json"
    p, joint = _read(prediction_path), _read(joint_path)
    input_path = Path(next(r["path"] for r in p["source_records"] if r["role"] == "input_manifest"))
    dataset = _read(input_path)
    bound = next(r for r in dataset["source_records"] if r["role"] == "joint_observation_manifest")
    if file_sha256(joint_path) != bound["sha256"]:
        raise ValueError("portal spectrum/prediction joint source identity mismatch")
    logs, notes = build_execution_logs(
        resolve(config.progress_path), resolve(config.documents_directory), link_directory
    )
    copies = {
        "assets/operating-overview.png": joint_root / "operating-overview.png",
        "assets/operating-detail.png": joint_root / "operating-detail.png",
        "assets/predictions.csv": prediction_root / "predictions.csv",
        "assets/predictions.npz": prediction_root / "saved-predictions.npz",
        "predictions.zh.html": prediction_root / "index.zh.html",
        "predictions.en.html": prediction_root / "index.en.html",
    }
    for target, path in copies.items():
        manifest = joint if "operating-" in target else p
        if file_sha256(path) != manifest["output_hashes"][path.name]:
            raise ValueError("portal asset source hash mismatch: " + target)
    sample_count = joint["sample_count"]
    if any(len(p["records"][name]) != sample_count for name in p["model_order"]):
        raise ValueError("portal sample-slot mismatch")
    summary = dict(
        schema_version="1.0.0",
        portal_id=config.portal_id,
        config=config.model_dump(mode="json"),
        sample_count=sample_count,
        case_count=len(joint["case_records"]),
        model_count=len(p["model_order"]),
        model_order=p["model_order"],
        resolved_arms=p["resolved_arms"],
        model_status_counts={
            name: dict(sorted(Counter(r["status"] for r in p["records"][name]).items()))
            for name in p["model_order"]
        },
        case_status_counts=dict(
            sorted(Counter(r["status"] for r in joint["case_records"]).items())
        ),
        plot_wavelength_bounds_m=joint["config"]["plot_wavelength_bounds_m"],
        execution_step_count=sum(
            1 for line in logs["zh"].splitlines() if re.match(r"\| \d+ \|", line)
        ),
        execution_note_pair_count=len(
            {r["role"].rsplit(":", 1)[0] for r in notes if r["role"] != "progress"}
        ),
        new_training_fit_count=0,
        new_physical_simulation_count=0,
        new_noise_draw_count=0,
    )
    sources = [
        _source("config", config_path),
        _source("algorithm", Path(__file__)),
        _source("prediction_manifest", prediction_path),
        _source("joint_manifest", joint_path),
        *[_source("asset:" + name, path) for name, path in copies.items()],
        *notes,
    ]
    return dict(summary=summary, logs=logs, copies=copies, sources=sources)


def _texts(context: dict[str, Any]) -> dict[str, str]:
    p = context["summary"]
    texts = {}
    for lang in ("zh", "en"):
        zh = lang == "zh"
        title = "ArSpecTwin 模拟与预测演示" if zh else "ArSpecTwin simulation and prediction demo"
        note = (
            "现有模拟域科研原型；激发温度不是电子温度。谱图仅展示部分工况，"
            "不是全部波段的原子发射库。质量告警不是置信区间，模型排名仍属暂定。"
            if zh
            else "Existing simulation-domain research prototype; excitation temperature is not "
            "electron temperature. Plots show selected conditions, "
            "not a complete atomic emission library. "
            "QC warnings are not confidence intervals; model ranking remains provisional."
        )
        intro = (
            f"{p['case_count']} 个工况 · {p['sample_count']} 条观测 · {p['model_count']} 类保存模型"
            if zh
            else f"{p['case_count']} conditions · {p['sample_count']} observations · "
            f"{p['model_count']} frozen model families"
        )
        labels = (
            ["模型", "普通预测", "告警预测", "排除", "失败", "非物理解"]
            if zh
            else ["Model", "Predicted", "With warnings", "Excluded", "Failed", "Nonphysical"]
        )
        table_rows = []
        for name in p["model_order"]:
            states = p["model_status_counts"][name]
            table_rows.append(
                [
                    name,
                    states.get("predicted", 0),
                    states.get("predicted_with_warnings", 0),
                    states.get("excluded_source", 0),
                    sum(v for k, v in states.items() if k.startswith("failed_")),
                    states.get("predicted_nonphysical", 0),
                ]
            )
        table = (
            "<table><thead><tr>" + "".join(f"<th>{v}</th>" for v in labels) + "</tr></thead><tbody>"
        )
        table += "".join(
            "<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>"
            for row in table_rows
        )
        table += "</tbody></table>"
        figure_title = "模拟谱图与工况覆盖" if zh else "Spectra and operating-domain coverage"
        plot_bounds = "–".join(f"{v * 1e9:.0f}" for v in p["plot_wavelength_bounds_m"])
        caption = (
            f"既有 CPU 期望计数，展示波段 {plot_bounds} nm；图片按原字节复用，未重新计算。"
            if zh
            else f"Existing CPU expected counts, display range {plot_bounds} nm; "
            "images reused byte-for-byte, no new computation."
        )
        log_label = "简明执行日志" if zh else "Concise execution log"
        pred_label = "逐条参数与质量报告" if zh else "Per-row parameters and QC"
        nav = (
            f'<a href="predictions.{lang}.html">{pred_label}</a> '
            '<a href="assets/predictions.csv">CSV</a> <a href="assets/predictions.npz">NPZ</a> '
            f'<a href="execution-log.{lang}.md">{log_label}</a>'
        )
        texts[f"index.{lang}.html"] = (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{title}</title><style>"
            "body{font:16px system-ui;color:#17293b;background:#f3f6f9;margin:0}"
            "main{max-width:1180px;margin:auto;padding:28px}"
            "section{background:white;border:1px solid #d6dfe7;"
            "border-radius:8px;padding:20px;margin:20px 0}h1{font-size:28px}h2{font-size:21px}"
            "a{color:#195782;margin-right:16px}p{line-height:1.7}img{max-width:100%;height:auto}"
            "table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}"
            "th,td{border-bottom:1px solid #d6dfe7;padding:10px;text-align:left}"
            "th{background:#edf2f7}"
            "small{color:#455c6f}</style><main>"
            f"<h1>{title}</h1><p>{intro}</p><p>{html.escape(note)}</p><nav>{nav}</nav>"
            f"<section><h2>{pred_label}</h2>{table}"
            "<p>New fits / simulations / noise draws: 0 / 0 / 0.</p>"
            f"<p>{'默认支线组' if zh else 'Default branching arm'}: "
            f"{html.escape(str(p['resolved_arms']))}</p></section>"
            f"<section><h2>{figure_title}</h2>"
            '<img src="assets/operating-detail.png" alt="CPU spectral preview">'
            f"<p><small>{caption}</small></p>"
            '<img src="assets/operating-overview.png" alt="Joint parameter coverage"></section>'
            f"<section><h2>{log_label}</h2><p>{p['execution_step_count']} "
            f"{'条历史步骤，' if zh else 'historical steps; '}{p['execution_note_pair_count']} "
            f"{'组说明文件，原文件保留。' if zh else 'note families; originals retained.'}</p>"
            f'<a href="execution-log.{lang}.md">{log_label}</a></section></main></html>'
        )
        texts[f"execution-log.{lang}.md"] = context["logs"][lang]
        texts[f"demo-portal.{lang}.md"] = "\n".join(
            [
                f"# {title}",
                "",
                intro,
                "",
                note,
                "",
                "| " + " | ".join(labels) + " |",
                "|" + "---|" * len(labels),
                *["| " + " | ".join(str(v) for v in row) + " |" for row in table_rows],
                "",
                "New fits / simulations / noise draws: 0 / 0 / 0.",
                "",
                f"[{log_label}](execution-log.{lang}.md) · [{pred_label}](predictions.{lang}.html)",
                "",
            ]
        )
    return texts


def run_demo_portal(config_path: str | Path, output_directory: str | Path) -> Path:
    root, config_path = Path(output_directory).resolve(), Path(config_path).resolve()
    if root.exists():
        raise ValueError("output directory exists; refusing overwrite")
    context = _context(config_path, root)
    for source in context["sources"]:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("portal source changed during assembly")
    root.mkdir(parents=True)
    for name, source_path in context["copies"].items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, target)
    texts = _texts(context)
    for name, content in texts.items():
        (root / name).write_text(content, encoding="utf-8", newline="\n")
    p = {
        **context["summary"],
        "created_utc": datetime.now(UTC).isoformat(),
        "source_records": context["sources"],
        "output_hashes": {name: file_sha256(root / name) for name in [*context["copies"], *texts]},
    }
    (root / MANIFEST).write_text(
        json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def validate_demo_portal(output_directory: str | Path) -> None:
    root = Path(output_directory).resolve()
    p = _read(root / MANIFEST)
    for source in p["source_records"]:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("portal source hash mismatch: " + source["role"])
    config_path = Path(next(r["path"] for r in p["source_records"] if r["role"] == "config"))
    context = _context(config_path, root)
    if p["source_records"] != context["sources"] or any(
        p[k] != v for k, v in context["summary"].items()
    ):
        raise ValueError("portal metadata replay mismatch")
    texts = _texts(context)
    if set(p["output_hashes"]) != set(context["copies"]) | set(texts):
        raise ValueError("portal output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("portal output hash mismatch: " + name)
    for name, source_path in context["copies"].items():
        if file_sha256(root / name) != file_sha256(source_path):
            raise ValueError("portal copied asset replay mismatch: " + name)
    for name, content in texts.items():
        if (root / name).read_text(encoding="utf-8") != content:
            raise ValueError("portal page/log replay mismatch: " + name)
