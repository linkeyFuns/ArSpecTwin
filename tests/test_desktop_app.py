"""Offscreen checks for the desktop form-to-request mapping."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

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
