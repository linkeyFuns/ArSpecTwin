"""Lab 17 (Ch 17): Deterministic guardrail checker for AGENTS.md governance and repo hygiene."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    # 1. Verify .gitattributes freezes line endings on line 1 (* -text)
    gitattributes = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    first_non_empty = next(
        (ln.strip() for ln in gitattributes if ln.strip() and not ln.lstrip().startswith("#")),
        "",
    )

    # 2. Verify AGENTS.md single-source-of-truth sections exist
    agents_text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    required_clauses = (
        "科学计算约束",
        "行尾与内容哈希",
        "产物边界",
        "任务收尾",
    )
    missing_clauses = [c for c in required_clauses if c not in agents_text]

    # 3. Verify .gitignore excludes local research artifacts
    gitignore_text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    required_ignores = ("reports/", "outputs/", "migrations/")
    missing_ignores = [p for p in required_ignores if p not in gitignore_text]

    # 4. Verify tasks/todo.md exists and is non-empty
    todo_lines = len((REPO_ROOT / "tasks" / "todo.md").read_text(encoding="utf-8").splitlines())

    print("[Lab 17] Agentic Governance Deterministic Guardrail Audit")
    print(f"  .gitattributes first rule: {first_non_empty!r}")
    print(f"  AGENTS.md missing clauses: {missing_clauses}")
    print(f"  .gitignore missing rules:  {missing_ignores}")
    print(f"  tasks/todo.md line count:  {todo_lines}")

    assert first_non_empty == "* -text"
    assert not missing_clauses
    assert not missing_ignores
    assert todo_lines > 500
    print("Lab 17 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
