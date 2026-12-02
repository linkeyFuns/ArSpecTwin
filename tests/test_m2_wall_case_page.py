from pathlib import Path

import pytest

from workflows import build_m2_wall_case_page as page


def test_duplicate_cases_are_rejected_before_output(tmp_path, monkeypatch):
    monkeypatch.setattr(page, "load_selected", lambda _: ("3%", [[0, 650, 1, 2]]))
    out = tmp_path / "page"
    with pytest.raises(ValueError, match="duplicate"):
        page.build([Path("first"), Path("second")], out)
    assert not out.exists()


def test_empty_selection_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="at least one"):
        page.build([], tmp_path / "page")
