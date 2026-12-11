"""Path checks used by readers of source-bound artifacts."""

from pathlib import Path


def reject_linked_path(path: Path) -> None:
    """Reject a link or Windows junction in an absolute path or any ancestor."""
    if any(part.is_symlink() or part.is_junction() for part in (path, *path.parents)):
        raise ValueError("symlink/junction paths unsupported")
