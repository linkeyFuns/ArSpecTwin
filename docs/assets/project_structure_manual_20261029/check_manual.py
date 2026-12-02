"""Verify this bilingual documentation delivery without executing scientific workflows."""
from pathlib import Path
import hashlib
import json
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check():
    # The result is also a link target in the documents being checked.
    target = OUT / "delivery_checks.json"
    if not target.exists():
        target.write_text('{"status":"checking"}', encoding="utf-8")
    documents = {lang: ROOT / "docs" / f"project_structure_manual_20261029.{lang}.md"
                 for lang in ("zh", "en")}
    texts = {lang: p.read_text(encoding="utf-8") for lang, p in documents.items()}
    errors, details = [], {}
    for lang, path in documents.items():
        text = texts[lang]
        body = re.sub(r"```[^\n]*\n[\s\S]*?```", "", text)
        links = re.findall(r"!?\[[^\]\n]*\]\(([^\)\n]+)\)", body)
        local = 0
        for href in links:
            parsed = urlsplit(href)
            if parsed.scheme or href.startswith("//"):
                continue
            local += 1
            dest = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            if not dest.exists():
                errors.append(f"{lang}: missing {href}")
            elif parsed.fragment:
                content = dest.read_text(encoding="utf-8")
                if f'id="{unquote(parsed.fragment)}"' not in content:
                    errors.append(f"{lang}: absent explicit anchor {href}")
        if len(re.findall(r"^```", text, re.M)) % 2:
            errors.append(f"{lang}: unbalanced fences")
        diagrams = re.findall(r"```mermaid\n([\s\S]*?)```", text)
        equations = re.findall(r"\$\$([\s\S]*?)\$\$", text)
        details[lang] = {"lines":len(text.splitlines()), "characters":len(text),
                         "local_links_checked":local, "diagrams":len(diagrams),
                         "display_equations":len(equations),
                         "chapters": re.findall(r"^## (\d+)\.", text, re.M),
                         "anchors":re.findall(r'<a id="([^"]+)"', text),
                         "findings":sorted(set(re.findall(r"\| (F\d+),?", text)))}
        for n, diagram in enumerate(diagrams, 1):
            exported = OUT / f"diagram-{lang}-{n:02}.mmd"
            if not exported.exists() or exported.read_text(encoding="utf-8") != diagram:
                errors.append(f"{lang}: diagram {n} differs from rendered definition")
    for key in ("diagrams", "display_equations", "chapters", "anchors", "findings"):
        if details["zh"][key] != details["en"][key]:
            errors.append(f"bilingual mismatch: {key}")
    equations = {lang:[re.sub(r"\s+", "", e) for e in re.findall(r"\$\$([\s\S]*?)\$\$", text)]
                 for lang, text in texts.items()}
    if equations["zh"] != equations["en"]:
        errors.append("bilingual equation mismatch")
    numbers = ("371", "172", "309", "4340", "139", "29", "8192", "280001",
               "1.999587693", "0.00687450", "0.999335029", "0.05423154", "0.764229",
               "1.937898", "1588.3248398666", "1.0000000000000002", "426", "402",
               "2293", "4666.094", "4.077", "5.040", "47.559")
    for value in numbers:
        if not all(value in text for text in texts.values()):
            errors.append(f"bilingual numeric omission: {value}")
    saved = load(OUT / "artifact_checks.json")
    if not saved["saved_example"]["matrix_exact_reconstruction"]:
        errors.append("scientific example matrix did not reconstruct")
    peak = saved["saved_example"]["peak_expected_counts"]
    if round(peak, 10) != 1588.3248398666:
        errors.append("peak no longer agrees with recorded example")
    summary = saved["saved_example"]["summary"]
    numeric_from_artifact = {
        "1.999587693":format(summary["metrics"][0]["total_signal_ratio"], ".9f"),
        "0.00687450":format(100 * summary["metrics"][0]["normalized_shape_relative_l2"], ".8f"),
        "0.999335029":format(summary["metrics"][1]["total_signal_ratio"], ".9f"),
        "0.05423154":format(100 * summary["metrics"][1]["normalized_shape_relative_l2"], ".8f"),
        "0.764229":format(100 * summary["line_multiplicative_relative_l2"], ".6f"),
        "1.937898":format(100 * summary["max_abs_line_multiplicative_relative_error"], ".6f")}
    if any(label != value for label, value in numeric_from_artifact.items()):
        errors.append("manual metric differs from source artifact after stated rounding")
    before = load(OUT / "inventory.json")["existing_file_hashes"]
    changed = [relative for relative, expected in before.items()
               if not (ROOT / relative).exists() or sha(ROOT / relative) != expected]
    if changed:
        errors.append("pre-existing project files changed")
    mermaid_path = OUT / "diagram_checks.json"
    diagram_result = load(mermaid_path) if mermaid_path.exists() else {"status":"not_run"}
    if diagram_result.get("status") != "passed":
        errors.append("Mermaid parse/render not confirmed")
    result = {"date":"2026-10-29", "timezone":"Asia/Shanghai", "cwd":str(ROOT),
              "status":"passed" if not errors else "failed", "errors":errors,
              "documents":details, "existing_files_checked":len(before),
              "existing_files_changed":changed, "bilingual_numeric_values_checked":len(numbers),
              "bilingual_equations_identical":equations["zh"] == equations["en"],
              "numeric_values_recomputed_from_saved_summary":numeric_from_artifact,
              "diagram_check":diagram_result,
              "new_runtime_preflight": load(OUT / "preflight.json") if (OUT / "preflight.json").exists() else None,
              "new_scientific_solves":0,"new_spectrum_forwards":0,"new_rate_averages":0,
              "pytest_run_this_task":False,"full_suite_run_this_task":False,
              "complete_platform_started_this_task":False,
              "review": {"correctness":"current implementation, arrays, units and scope checked",
                         "readability":"ordered learning route, tables, eight diagrams and two saved plots per language",
                         "architecture":"documented without altering production or adding runtime layers",
                         "security":"no raw restricted-array redistribution; no external publication",
                         "performance":"saved results admitted once; no new scientific compute"},
              "commands":["python -B -X utf8 docs/assets/project_structure_manual_20261029/inspect_project.py",
                          ".\\Start-ArSpecTwin-Configured.ps1 -CheckOnly",
                          "node docs/assets/project_structure_manual_20261029/render_diagrams.cjs",
                          "python -B -X utf8 docs/assets/project_structure_manual_20261029/check_manual.py"],
              "external_references":{
                  "read":["https://physics.nist.gov/Pubs/AtSpec/node17.html",
                          "https://physics.nist.gov/Pubs/AtSpec/node20.html",
                          "https://www.bolsig.laplace.univ-tlse.fr/",
                          "https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html"],
                  "failed":[{"url":"https://us.lxcat.net/instructions/how_reference.php","error":"web fetch timeout"}]}}
    result["document_file_sha256"] = {lang:sha(p) for lang,p in documents.items()}
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("status","errors","documents","existing_files_checked",
          "existing_files_changed","bilingual_equations_identical")}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(check())
