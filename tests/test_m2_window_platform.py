import shutil
from pathlib import Path

import pytest

from workflows.m2_window_holdout_view import RANKINGS, SavedHoldoutView
from workflows.serve_m2_window_platform import SavedWindow


@pytest.mark.local_reports
def test_saved_window_rejects_changed_registered_image(tmp_path: Path) -> None:
    original = Path("reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0")
    copy = tmp_path / "figure"
    shutil.copytree(original, copy)
    window = SavedWindow(copy)
    assert window.pixels == 1024
    zh = window.render("zh").decode()
    en = window.render("en", "/window/1").decode()
    assert "/window/files/spectrum.zh.png" in zh
    assert "/window/1/files/spectrum.en.png" in en
    assert "/window/1/index.zh.html" in en
    assert "<dt>外给电子密度</dt><dd>2e+16 m⁻³</dd>" in zh
    assert "<dt>Hypothetical excited-state wall return</dt><dd>3%</dd>" in en
    assert "<dt>Exposure</dt><dd>0.1 s</dd>" in en
    (copy / "spectrum.zh.png").write_bytes(b"changed")
    with pytest.raises((ValueError, OSError)):
        window.check()


def test_saved_window_rejects_missing_manifest(tmp_path: Path) -> None:
    with pytest.raises((ValueError, OSError)):
        SavedWindow(tmp_path)


@pytest.fixture(scope="module")
def holdout_view() -> SavedHoldoutView:
    return SavedHoldoutView(
        Path("reports/m2_window_local_holdouts_700_900_20261128_v0.1.0"),
        Path("reports/m2_window_local_gap_700_900_20261128_v0.1.0"),
    )


@pytest.mark.local_reports
def test_holdout_page_renders_saved_rankings_and_gaps(holdout_view: SavedHoldoutView) -> None:
    zh = holdout_view.render("zh", "/window/1").decode()
    en = holdout_view.render("en", "/window/1").decode()
    assert '<html lang="zh">' in zh
    assert '<html lang="en">' in en
    assert "/window/1/holdouts.en.html" in zh
    assert "/window/1/index.en.html" in en
    assert "2.25 eV · 截断表" in zh
    assert "2.75 eV · Zero onset" in en
    assert "<td>+0.597155</td>" in zh
    assert "<td>810.3693</td><td>-0.6261</td>" in en
    assert "/window/1/holdout-files/aperture-contributions.csv" in en


@pytest.mark.local_reports
def test_holdout_download_rejects_changed_content(
    holdout_view: SavedHoldoutView, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = tmp_path / RANKINGS
    original = holdout_view.download(RANKINGS)
    copy.write_bytes(original)
    monkeypatch.setitem(holdout_view.files, RANKINGS, copy)
    assert holdout_view.download(RANKINGS) == original
    copy.write_bytes(b"changed")
    with pytest.raises(ValueError, match="registered holdout result changed"):
        holdout_view.download(RANKINGS)
