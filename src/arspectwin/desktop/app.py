"""PySide6 desktop window for parameterized M1 previews."""

from __future__ import annotations

import sys
from typing import Any

import yaml
from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtGui import QFont, QFontDatabase, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from arspectwin.desktop.m1_job import (
    IncompleteM1RequestError,
    M1DesktopJobResult,
    M1DesktopRequest,
    resolve_repo_path,
    run_m1_desktop_job,
)


class _JobWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, request: M1DesktopRequest) -> None:
        super().__init__()
        self.request = request

    def run(self) -> None:
        try:
            self.completed.emit(run_m1_desktop_job(self.request))
        except Exception as error:
            self.failed.emit(f"{type(error).__name__}: {error}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ArSpecTwin Desktop - M1 参数化预览")
        self.resize(980, 760)
        self._worker: _JobWorker | None = None
        defaults = M1DesktopRequest()

        central = QWidget()
        layout = QVBoxLayout(central)
        form = QFormLayout()
        self.template = self._path_row(form, "预览模板", defaults.template_preview_config, False)
        self.atomic = self._path_row(form, "原子快照", defaults.atomic_snapshot_path, False)
        self.selection = self._path_row(form, "谱线选择", defaults.line_selection_path, False)
        self.instrument = self._path_row(form, "仪器配置", defaults.instrument_config_path, False)
        self.output_root = self._path_row(form, "作业目录", defaults.output_root, True)
        self.temperature = self._number_row(form, "激发温度 / eV", "未配置（运行前必填）")
        self.density = self._number_row(form, "上能级柱密度 / m^-2", "未配置（运行前必填）")
        self.sigma = self._number_row(form, "本征 Gaussian σ / m", "未配置（运行前必填）")
        self.lorentz = self._number_row(form, "本征 Lorentz HWHM / m", "可选，留空使用模板值")
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.load_button = QPushButton("从模板载入默认值")
        self.run_button = QPushButton("运行 M1 预览")
        self.load_button.clicked.connect(self._load_template_values)
        self.run_button.clicked.connect(self._run)
        buttons.addWidget(self.load_button)
        buttons.addWidget(self.run_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.status = QLabel("就绪。参数可以留空，运行前会明确提示缺失项。")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(200)
        layout.addWidget(self.log)
        self.image = QLabel("结果图将显示在这里")
        self.image.setMinimumHeight(260)
        self.image.setStyleSheet("border: 1px solid #999; padding: 4px;")
        layout.addWidget(self.image)
        self.setCentralWidget(central)

    def _path_row(self, form: QFormLayout, label: str, default: str, directory: bool) -> QLineEdit:
        field = QLineEdit(default)
        button = QPushButton("浏览")
        button.clicked.connect(lambda: self._browse(field, directory))
        row = QHBoxLayout()
        row.addWidget(field)
        row.addWidget(button)
        form.addRow(label, row)
        return field

    def _number_row(self, form: QFormLayout, label: str, placeholder: str) -> QLineEdit:
        field = QLineEdit()
        field.setPlaceholderText(placeholder)
        form.addRow(label, field)
        return field

    def _browse(self, field: QLineEdit, directory: bool) -> None:
        start = str(resolve_repo_path(field.text() or "."))
        if directory:
            value = QFileDialog.getExistingDirectory(self, "选择目录", start)
        else:
            value, _ = QFileDialog.getOpenFileName(self, "选择文件", start)
        if value:
            field.setText(value)

    def _load_template_values(self) -> None:
        try:
            path = resolve_repo_path(self.template.text())
            payload: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("模板不是 YAML 映射")
            for field, key in (
                (self.temperature, "excitation_temperature_eV"),
                (self.density, "total_upper_column_density_m2"),
                (self.sigma, "intrinsic_gaussian_sigma_m"),
                (self.lorentz, "intrinsic_lorentz_hwhm_m"),
            ):
                value = payload.get(key)
                field.setText("" if value is None else str(value))
            self.status.setText(f"已从模板载入参数：{path.name}（仍可修改）")
        except Exception as error:
            QMessageBox.critical(self, "载入失败", f"{type(error).__name__}: {error}")

    def _request(self) -> M1DesktopRequest:
        def optional(field: QLineEdit, label: str) -> float | None:
            text = field.text().strip()
            if not text:
                return None
            try:
                return float(text)
            except ValueError as error:
                raise ValueError(f"{label} 不是有效数字") from error

        return M1DesktopRequest(
            template_preview_config=self.template.text().strip(),
            atomic_snapshot_path=self.atomic.text().strip(),
            line_selection_path=self.selection.text().strip(),
            instrument_config_path=self.instrument.text().strip(),
            output_root=self.output_root.text().strip(),
            excitation_temperature_eV=optional(self.temperature, "激发温度"),
            total_upper_column_density_m2=optional(self.density, "柱密度"),
            intrinsic_gaussian_sigma_m=optional(self.sigma, "Gaussian σ"),
            intrinsic_lorentz_hwhm_m=optional(self.lorentz, "Lorentz HWHM"),
        )

    def _run(self) -> None:
        try:
            request = self._request()
            request.require_complete()
        except (ValueError, IncompleteM1RequestError) as error:
            QMessageBox.warning(self, "参数未齐", str(error))
            return
        self.run_button.setEnabled(False)
        self.status.setText("运行中：参数校验 -> M1 正演 -> 仪器计数 -> 写入结果")
        self.log.clear()
        self._worker = _JobWorker(request)
        self._worker.completed.connect(self._completed)
        self._worker.failed.connect(self._failed)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.start()

    def _completed(self, result: object) -> None:
        self.run_button.setEnabled(True)
        assert isinstance(result, M1DesktopJobResult)
        self.status.setText(f"完成：{result.output_directory}")
        self.log.appendPlainText(f"作业目录：{result.job_directory}")
        self.log.appendPlainText(f"结果清单：{result.manifest_path}")
        pixmap = QPixmap(str(result.figure_path))
        if not pixmap.isNull():
            self.image.setPixmap(pixmap.scaledToWidth(900))

    def _failed(self, message: str) -> None:
        self.run_button.setEnabled(True)
        self.status.setText("失败：状态和错误已写入作业目录")
        self.log.appendPlainText(message)
        QMessageBox.critical(self, "运行失败", message)


def _set_cjk_font(app: QApplication) -> None:
    families = set(QFontDatabase.families())
    for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC"):
        if candidate in families:
            app.setFont(QFont(candidate, 10))
            return


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    smoke = "--smoke-test" in args
    app = QApplication([sys.argv[0], *[arg for arg in args if arg != "--smoke-test"]])
    _set_cjk_font(app)
    window = MainWindow()
    window.show()
    if smoke:
        QTimer.singleShot(250, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
