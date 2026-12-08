"""Automated integrity, anchor, math, and lab verification for docs/textbook/."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEXTBOOK_DIR = Path(__file__).resolve().parent
LABS_DIR = TEXTBOOK_DIR / "labs"
FIGURES_DIR = TEXTBOOK_DIR / "figures"

EXPECTED_MARKDOWN_FILES: tuple[str, ...] = (
    "README.md",
    "ch01_oes_and_digital_twin.md",
    "ch02_atomic_data_and_coordinates.md",
    "ch03_eedf_and_rate_integration.md",
    "ch04_boltzmann_to_reduced_cr.md",
    "ch05_rate_matrix_and_flux_budget.md",
    "ch06_emission_and_line_broadening.md",
    "ch07_self_absorption_and_continuum.md",
    "ch08_multiscale_scientific_computing.md",
    "ch09_spectrometer_digital_twin.md",
    "ch10_scan_acquisition_and_calibration.md",
    "ch11_count_domain_inversion.md",
    "ch12_fisher_and_identifiability.md",
    "ch13_experimental_epistemology_gates.md",
    "ch14_scientific_software_architecture.md",
    "ch15_offline_fullstack_workbench.md",
    "ch16_ci_cd_deep_dive.md",
    "ch17_agentic_engineering_governance.md",
    "ch18_multi_agent_review_and_case_study.md",
    "appendix_a_formula_and_code_index.md",
    "appendix_b_labs_guide.md",
    "appendix_c_scientific_figures_guide.md",
    "appendix_d_glossary_and_references.md",
)

EXPECTED_CHAPTER_PREFIXES: tuple[str, ...] = tuple(f"ch{idx:02d}_" for idx in range(1, 19))

EXPECTED_LAB_PREFIXES: tuple[str, ...] = tuple(f"lab{idx:02d}_" for idx in range(1, 19))

_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_REPO_PATH_RE = re.compile(
    r"`((?:src/arspectwin|backend|frontend/src|tests|configs|data/manifests|\.github)/"
    r"[A-Za-z0-9_./-]+\.(?:py|tsx|ts|yaml|yml|json|md))(?:::[A-Za-z0-9_]+)?`"
)


def _strip_fenced_blocks(text: str) -> tuple[str, list[str]]:
    """Return text outside fenced code blocks and any fence-closure errors."""
    lines = text.splitlines()
    in_fence = False
    fence_marker = ""
    kept: list[str] = []
    for line in lines:
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_marker = stripped[:3]
            continue
        if in_fence and stripped.startswith(fence_marker):
            in_fence = False
            fence_marker = ""
            continue
        if not in_fence:
            kept.append(line)
    errors: list[str] = []
    if in_fence:
        errors.append("unclosed fenced code block")
    return "\n".join(kept), errors


def check_markdown_file(path: Path, *, min_chapter_chars: int) -> list[str]:
    """Validate links, code anchors, fenced blocks, and math delimiters for one file."""
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")
    outside_code, fence_errors = _strip_fenced_blocks(text)
    for err in fence_errors:
        errors.append(f"{path.name}: {err}")

    if any(path.name.startswith(prefix) for prefix in EXPECTED_CHAPTER_PREFIXES):
        non_space_chars = len(re.sub(r"\s+", "", text))
        if non_space_chars < min_chapter_chars:
            errors.append(
                f"{path.name}: too short ({non_space_chars} non-whitespace chars "
                f"< {min_chapter_chars})"
            )

    without_inline_code = re.sub(r"`[^`\n]+`", "", outside_code)
    display_math_count = without_inline_code.count("$$")
    if display_math_count % 2 != 0:
        errors.append(f"{path.name}: odd number of display-math '$$' delimiters")

    cjk_punct = "（），。、：；！？“”‘’【】《》—…·"
    gfm_punct_re = re.compile(
        rf"([{re.escape(cjk_punct)}]\$(?!\$)(?![\s$]))"
        rf"|((?<![\s\\\$])\$[{re.escape(cjk_punct)}])"
    )
    for ln_no, ln in enumerate(without_inline_code.splitlines(), 1):
        ln_no_disp = ln.replace("$$", "")
        if gfm_punct_re.search(ln_no_disp):
            errors.append(
                f"{path.name}:{ln_no}: inline math '$' touches CJK punctuation (breaks GitHub GFM)"
            )
            break
        for m in re.finditer(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$", ln_no_disp):
            inner = m.group(1)
            if ln.lstrip().startswith("|") and "|" in inner:
                errors.append(
                    f"{path.name}:{ln_no}: raw '|' inside table inline math "
                    "(use \\lvert/\\rvert/\\lVert/\\rVert)"
                )
                break
            if re.search(r"[^\w\s\\]_\S", inner) or re.search(r"(?<!\\)\*", inner):
                errors.append(
                    f"{path.name}:{ln_no}: CommonMark '_' or '*' inside inline math "
                    "(use ' _ ' or '\\ast')"
                )
                break

    fence_prefix: str | None = None
    in_math_fence = False
    in_dollar_block = False
    after_top_math = False
    for ln_no, ln in enumerate(text.splitlines(), 1):
        stripped = ln.strip()
        fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if fence_match:
            marker, info = fence_match.group(1), fence_match.group(2).strip()
            if fence_prefix is None:
                if info == "math" and ln.lstrip() != ln:
                    errors.append(
                        f"{path.name}:{ln_no}: indented '```math' fails in GitHub GFM lists; "
                        "use top-level '$$' block"
                    )
                fence_prefix = marker[0] * len(marker)
                in_math_fence = info == "math"
                after_top_math = False
            elif (
                marker.startswith(fence_prefix[0])
                and len(marker) >= len(fence_prefix)
                and not info
            ):
                fence_prefix = None
                after_top_math = in_math_fence
                in_math_fence = False
            continue
        if fence_prefix is not None:
            continue

        if after_top_math:
            if stripped == "":
                continue
            if re.match(r"^ {4,}(?!(?:[-*]|\d+\.)\s)", ln):
                errors.append(
                    f"{path.name}:{ln_no}: >=4-space indented continuation after top-level "
                    "math block renders as a code block in GitHub GFM"
                )
            after_top_math = False

        unquoted = re.sub(r"^(?:>\s*)+", "", ln)
        unquoted_stripped = unquoted.strip()
        if re.match(r"^[ \t]+\$\$", unquoted):
            errors.append(
                f"{path.name}:{ln_no}: indented '$$' fails in GitHub GFM lists; "
                "use top-level '$$' block"
            )
        elif re.match(r"^\$\$.+\$\$$", unquoted_stripped):
            errors.append(
                f"{path.name}:{ln_no}: single-line '$$...$$' fails in GitHub GFM; "
                "split across 3 lines"
            )
        elif unquoted_stripped == "$$":
            if in_dollar_block:
                in_dollar_block = False
                after_top_math = not ln.lstrip().startswith(">")
            else:
                in_dollar_block = True

    for match in _LINK_RE.finditer(outside_code):
        target = match.group(1).strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        clean_target = target.split("#", maxsplit=1)[0]
        if not clean_target:
            continue
        resolved = (path.parent / clean_target).resolve()
        if not resolved.exists():
            errors.append(f"{path.name}: broken relative link '{target}'")

    for match in _REPO_PATH_RE.finditer(outside_code):
        rel = match.group(1)
        if "*" in rel or "{" in rel or "<" in rel:
            continue
        candidate = REPO_ROOT / rel
        if not candidate.exists():
            errors.append(f"{path.name}: referenced repo path does not exist: '{rel}'")

    return errors


def check_labs(*, run_labs: bool) -> list[str]:
    """Verify all 18 lab scripts exist and optionally execute them."""
    errors: list[str] = []
    if not LABS_DIR.is_dir():
        return [f"missing labs directory: {LABS_DIR}"]
    lab_files = sorted(LABS_DIR.glob("lab*.py"))
    for prefix in EXPECTED_LAB_PREFIXES:
        matches = [p for p in lab_files if p.name.startswith(prefix)]
        if len(matches) != 1:
            errors.append(f"labs/: expected exactly 1 script for {prefix}*, found {len(matches)}")
    if run_labs and not errors:
        for script in lab_files:
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout).strip().splitlines()[-8:]
                errors.append(
                    f"lab failed ({script.name}, rc={proc.returncode}): " + " | ".join(tail)
                )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify ArSpecTwin textbook integrity.")
    parser.add_argument(
        "--run-labs",
        action="store_true",
        help="Execute all 18 lab scripts and require exit code 0.",
    )
    parser.add_argument(
        "--min-chapter-chars",
        type=int,
        default=4500,
        help="Minimum non-whitespace character count for each chapter.",
    )
    args = parser.parse_args(argv)

    errors: list[str] = []
    for name in EXPECTED_MARKDOWN_FILES:
        md_path = TEXTBOOK_DIR / name
        if not md_path.is_file():
            errors.append(f"missing markdown file: {name}")
            continue
        errors.extend(check_markdown_file(md_path, min_chapter_chars=args.min_chapter_chars))

    for extra_md in (LABS_DIR / "README.md", FIGURES_DIR / "README.md"):
        if not extra_md.is_file():
            errors.append(f"missing readme: {extra_md.relative_to(TEXTBOOK_DIR)}")
        else:
            errors.extend(check_markdown_file(extra_md, min_chapter_chars=0))

    errors.extend(check_labs(run_labs=args.run_labs))

    if errors:
        print(f"Textbook verification FAILED with {len(errors)} issue(s):", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"Textbook verification PASSED: {len(EXPECTED_MARKDOWN_FILES)} core markdown files, "
        f"18 labs (executed={args.run_labs}), 0 broken links, 0 missing repo anchors."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
