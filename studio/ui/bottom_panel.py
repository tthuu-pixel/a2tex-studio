"""Bottom 4-tab dock panel: Messages, Log, Preview, and Search Results."""

from __future__ import annotations

from pathlib import Path
from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from studio.core.log_parser import LogEntry, ParsedLog


class BottomPanel(QTabWidget):
    """TeXstudio-style 4-tab bottom panel."""

    jump_to_location = Signal(str, int)  # (file_path, line_1based)
    request_preview_selection = Signal()
    request_search_in_files = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._all_log_entries: List[LogEntry] = []

        # 1. Messages tab
        self._messages = QPlainTextEdit(self)
        self._messages.setReadOnly(True)
        self.addTab(self._messages, "Messages")

        # 2. Log tab
        log_tab = QWidget(self)
        log_lay = QVBoxLayout(log_tab)
        log_lay.setContentsMargins(4, 4, 4, 4)
        filter_row = QHBoxLayout()
        self._btn_err = QPushButton("Errors (0)")
        self._btn_err.setCheckable(True)
        self._btn_err.setChecked(True)
        self._btn_warn = QPushButton("Warnings (0)")
        self._btn_warn.setCheckable(True)
        self._btn_warn.setChecked(True)
        self._btn_box = QPushButton("BadBox (0)")
        self._btn_box.setCheckable(True)
        self._btn_box.setChecked(False)
        for b in (self._btn_err, self._btn_warn, self._btn_box):
            b.clicked.connect(self._refresh_log_table)
            filter_row.addWidget(b)
        filter_row.addStretch(1)
        log_lay.addLayout(filter_row)

        self._log_table = QTableWidget(0, 4, log_tab)
        self._log_table.setHorizontalHeaderLabels(["Loại", "File", "Dòng", "Nội dung"])
        self._log_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._log_table.setSelectionBehavior(QTableWidget.SelectRows)
        self._log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._log_table.cellDoubleClicked.connect(self._on_log_double_click)
        log_lay.addWidget(self._log_table)
        self.addTab(log_tab, "Log")

        # 3. Preview tab (TikZ / Selection instant PNG preview)
        prev_tab = QWidget(self)
        prev_lay = QVBoxLayout(prev_tab)
        prev_lay.setContentsMargins(4, 4, 4, 4)
        prev_bar = QHBoxLayout()
        btn_prev = QPushButton("Xem trước vùng đang chọn / khối TikZ (Alt+P)")
        btn_prev.clicked.connect(self.request_preview_selection.emit)
        prev_bar.addWidget(btn_prev)
        self._prev_status = QLabel("")
        prev_bar.addWidget(self._prev_status, 1)
        prev_lay.addLayout(prev_bar)

        self._prev_scroll = QScrollArea(prev_tab)
        self._prev_scroll.setWidgetResizable(True)
        self._prev_img = QLabel("Chọn đoạn TikZ hoặc công thức rồi nhấn Alt+P để xem trước nhanh.")
        self._prev_img.setAlignment(Qt.AlignCenter)
        self._prev_scroll.setWidget(self._prev_img)
        prev_lay.addWidget(self._prev_scroll, 1)
        self.addTab(prev_tab, "Preview")

        # 4. Search Results tab
        srch_tab = QWidget(self)
        srch_lay = QVBoxLayout(srch_tab)
        srch_lay.setContentsMargins(4, 4, 4, 4)
        sbar = QHBoxLayout()
        self._search_box = QLineEdit(srch_tab)
        self._search_box.setPlaceholderText("Tìm trong tất cả tab đang mở...")
        self._search_box.returnPressed.connect(
            lambda: self.request_search_in_files.emit(self._search_box.text())
        )
        btn_go = QPushButton("Tìm")
        btn_go.clicked.connect(lambda: self.request_search_in_files.emit(self._search_box.text()))
        sbar.addWidget(self._search_box, 1)
        sbar.addWidget(btn_go)
        srch_lay.addLayout(sbar)

        self._search_table = QTableWidget(0, 3, srch_tab)
        self._search_table.setHorizontalHeaderLabels(["File", "Dòng", "Nội dung"])
        self._search_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._search_table.setSelectionBehavior(QTableWidget.SelectRows)
        self._search_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._search_table.cellDoubleClicked.connect(self._on_search_double_click)
        srch_lay.addWidget(self._search_table)
        self.addTab(srch_tab, "Search Results")

    def clear_messages(self) -> None:
        self._messages.clear()

    def append_message(self, text: str) -> None:
        self._messages.appendPlainText(text)

    def set_parsed_log(self, parsed: ParsedLog) -> None:
        self._all_log_entries = parsed.entries
        self._btn_err.setText(f"Errors ({parsed.error_count})")
        self._btn_warn.setText(f"Warnings ({parsed.warning_count})")
        self._btn_box.setText(f"BadBox ({parsed.badbox_count})")
        self._refresh_log_table()
        if parsed.error_count > 0:
            self.setCurrentIndex(1)

    def _refresh_log_table(self) -> None:
        allowed = set()
        if self._btn_err.isChecked():
            allowed.add("error")
        if self._btn_warn.isChecked():
            allowed.add("warning")
        if self._btn_box.isChecked():
            allowed.add("badbox")

        filtered = [e for e in self._all_log_entries if e.severity in allowed]
        self._log_table.setRowCount(len(filtered))
        for r, entry in enumerate(filtered):
            it_sev = QTableWidgetItem(entry.severity.upper())
            if entry.severity == "error":
                it_sev.setForeground(QColor("#f48771"))
            elif entry.severity == "warning":
                it_sev.setForeground(QColor("#cca700"))
            else:
                it_sev.setForeground(QColor("#9cdcfe"))
            it_file = QTableWidgetItem(Path(entry.file_path).name if entry.file_path else "")
            it_file.setData(Qt.UserRole, entry.file_path)
            it_line = QTableWidgetItem(str(entry.line) if entry.line else "")
            it_msg = QTableWidgetItem(entry.message)
            self._log_table.setItem(r, 0, it_sev)
            self._log_table.setItem(r, 1, it_file)
            self._log_table.setItem(r, 2, it_line)
            self._log_table.setItem(r, 3, it_msg)

    def _on_log_double_click(self, row: int, _col: int) -> None:
        f_item = self._log_table.item(row, 1)
        l_item = self._log_table.item(row, 2)
        fpath = f_item.data(Qt.UserRole) if f_item else ""
        try:
            line = int(l_item.text()) if l_item and l_item.text() else 1
        except ValueError:
            line = 1
        self.jump_to_location.emit(fpath or "", line)

    def show_preview_image(self, png_path: Optional[str], status_msg: str) -> None:
        self._prev_status.setText(status_msg)
        self.setCurrentIndex(2)
        if png_path and Path(png_path).is_file():
            pix = QPixmap(png_path)
            self._prev_img.setPixmap(pix)
        else:
            self._prev_img.setPixmap(QPixmap())
            self._prev_img.setText(status_msg)

    def set_search_results(self, hits: List[tuple[str, int, str]]) -> None:
        self._search_table.setRowCount(len(hits))
        for r, (fpath, line_no, text) in enumerate(hits):
            it_f = QTableWidgetItem(Path(fpath).name if fpath else "Untitled")
            it_f.setData(Qt.UserRole, fpath)
            self._search_table.setItem(r, 0, it_f)
            self._search_table.setItem(r, 1, QTableWidgetItem(str(line_no)))
            self._search_table.setItem(r, 2, QTableWidgetItem(text.strip()))
        self.setCurrentIndex(3)

    def _on_search_double_click(self, row: int, _col: int) -> None:
        f_item = self._search_table.item(row, 0)
        l_item = self._search_table.item(row, 1)
        fpath = f_item.data(Qt.UserRole) if f_item else ""
        line = int(l_item.text()) if l_item else 1
        self.jump_to_location.emit(fpath or "", line)
