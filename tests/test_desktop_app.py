"""Offscreen checks for the desktop form-to-request mapping."""

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Import the Qt binding itself: the ``PySide6`` package can be installed while a system
# library it needs (e.g. libEGL.so.1) is not, in which case only the submodule import fails.
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import QApplication  # noqa: E402

from arspectwin.desktop.app import MainWindow  # noqa: E402


def test_window_loads_template_and_maps_parameters() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window._load_template_values()
        assert window.temperature.text().strip()
        assert window.density.text().strip()
        assert window.sigma.text().strip()
        window.temperature.setText("1.7")
        request = window._request()
        assert request.excitation_temperature_eV == 1.7
        request.require_complete()
    finally:
        window.close()
        app.processEvents()


def test_history_table_lists_and_shows_a_job(tmp_path: Path) -> None:
    job = tmp_path / "20261203T010000_demo_11111111"
    job.mkdir()
    (job / "job.state.json").write_text(
        json.dumps({"status": "completed", "started_at": "2026-12-03T01:00:00+00:00"}),
        encoding="utf-8",
    )
    (job / "request.json").write_text(
        json.dumps({"job_name": "demo", "excitation_temperature_eV": 1.5}),
        encoding="utf-8",
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.output_root.setText(str(tmp_path))
        window._refresh_history()
        assert window.history_table.rowCount() == 1
        assert window.history_table.item(0, 2).text() == "demo"
        window.history_table.selectRow(0)
        window._history_selected()
        assert "completed" in window.history_detail.toPlainText()
        assert "1.5" in window.history_detail.toPlainText()
    finally:
        window.close()
        app.processEvents()

