"""Dockable visual library for real-life TikZ drawings and user-selected Tikzset.tex pics."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from studio.core.tikz_library import TikzItem, TikzLibraryStore, render_tikz_thumbnail


class _ThumbWorker(QThread):
    finished_thumb = Signal(str, bool, str, str)  # (item_id, ok, png_path, msg)

    def __init__(self, item: TikzItem, tikzset_path: str, pdflatex_cmd: str, pdftoppm_cmd: str, parent=None) -> None:
        super().__init__(parent)
        self.item = item
        self.tikzset_path = tikzset_path
        self.pdflatex_cmd = pdflatex_cmd
        self.pdftoppm_cmd = pdftoppm_cmd

    def run(self) -> None:
        ok, path, msg = render_tikz_thumbnail(
            self.item,
            latex_root=str(Path(self.tikzset_path).parent) if self.tikzset_path else "",
            tikzset_path=self.tikzset_path,
            pdflatex_cmd=self.pdflatex_cmd,
            pdftoppm_cmd=self.pdftoppm_cmd,
        )
        self.finished_thumb.emit(self.item.id, ok, str(path) if path else "", msg)


class SaveTikzDialog(QDialog):
    def __init__(self, initial_code: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Lưu hình thực tế TikZ vào thư viện")
        self.resize(560, 440)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_title = QLineEdit()
        self.ed_title.setPlaceholderText("VD: Cây phượng sân trường / Bài toán cái thang")
        self.cb_cat = QComboBox()
        self.cb_cat.setEditable(True)
        self.cb_cat.addItems(
            ["Hình thực tế", "Thực vật", "Đồ vật", "Trái cây", "Thực phẩm", "Hình học không gian", "Đồ thị"]
        )
        self.ed_tags = QLineEdit()
        self.ed_tags.setPlaceholderText("VD: lop 9, tam giac vuong, thuc te")
        form.addRow("Tên hình:", self.ed_title)
        form.addRow("Chủ đề:", self.cb_cat)
        form.addRow("Từ khóa (tags):", self.ed_tags)
        lay.addLayout(form)

        self.ed_code = QPlainTextEdit()
        self.ed_code.setFont(QFont("Consolas", 10))
        self.ed_code.setPlainText(initial_code)
        lay.addWidget(self.ed_code, 1)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, self)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)


class TikzLibraryPanel(QWidget):
    """Searchable visual browser for Tikzset.tex pics and user real-life TikZ snippets."""

    insert_snippet_requested = Signal(str)
    request_save_selection = Signal()
    tikzset_path_changed = Signal(str)

    def __init__(
        self,
        tikzset_path: str = "",
        pdflatex_cmd: str = "pdflatex",
        pdftoppm_cmd: str = "pdftoppm",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.tikzset_path = tikzset_path
        self.pdflatex_cmd = pdflatex_cmd
        self.pdftoppm_cmd = pdftoppm_cmd
        self.store = TikzLibraryStore()
        self._all_items: List[TikzItem] = []
        self._filtered: List[TikzItem] = []
        self._worker: Optional[_ThumbWorker] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Search + Category
        top = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("Tìm hình TikZ / tikzset (không dấu)...")
        self._search.textChanged.connect(self._apply_filter)
        top.addWidget(self._search, 1)

        self._cat = QComboBox()
        self._cat.currentTextChanged.connect(self._apply_filter)
        top.addWidget(self._cat)
        layout.addLayout(top)

        # Actions row
        arow = QHBoxLayout()
        btn_save_sel = QPushButton("+ Lưu vùng chọn")
        btn_save_sel.setToolTip("Lưu đoạn TikZ đang bôi đen trong editor vào kho riêng")
        btn_save_sel.clicked.connect(self.request_save_selection.emit)
        btn_reload = QPushButton("Chọn file Tikzset.tex...")
        btn_reload.clicked.connect(self._pick_tikzset_file)
        arow.addWidget(btn_save_sel)
        arow.addWidget(btn_reload)
        layout.addLayout(arow)

        # Item list
        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_select)
        self._list.itemDoubleClicked.connect(lambda _: self._insert_current())
        layout.addWidget(self._list, 2)

        # Preview area
        self._prev_scroll = QScrollArea()
        self._prev_scroll.setWidgetResizable(True)
        self._prev_scroll.setMinimumHeight(150)
        self._prev_lbl = QLabel("Chọn một hình để xem trước")
        self._prev_lbl.setAlignment(Qt.AlignCenter)
        self._prev_scroll.setWidget(self._prev_lbl)
        layout.addWidget(self._prev_scroll, 2)

        # Scale + Insert controls
        ctrl = QHBoxLayout()
        ctrl.addWidget(QLabel("Tỉ lệ (scale):"))
        self._scale = QDoubleSpinBox()
        self._scale.setRange(0.1, 5.0)
        self._scale.setSingleStep(0.1)
        self._scale.setValue(0.6)
        ctrl.addWidget(self._scale)

        btn_render = QPushButton("Xem trước")
        btn_render.clicked.connect(self._render_current_thumb)
        ctrl.addWidget(btn_render)

        btn_ins = QPushButton("Chèn vào Editor")
        btn_ins.setObjectName("PrimaryBtn")
        btn_ins.clicked.connect(self._insert_current)
        ctrl.addWidget(btn_ins)

        btn_del = QPushButton("Xóa")
        btn_del.clicked.connect(self._delete_current)
        ctrl.addWidget(btn_del)
        layout.addLayout(ctrl)

        # Code preview
        self._code_view = QPlainTextEdit()
        self._code_view.setReadOnly(True)
        self._code_view.setFont(QFont("Consolas", 9))
        self._code_view.setMaximumHeight(110)
        layout.addWidget(self._code_view)

        self.reload_library()

    def _pick_tikzset_file(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(self, "Chọn file Tikzset.tex", "", "LaTeX (*.tex)")
        if fpath:
            self.tikzset_path = fpath
            self.tikzset_path_changed.emit(fpath)
            self.reload_library()

    def reload_library(self) -> None:
        self._all_items = self.store.all_items(self.tikzset_path)
        cats = sorted({it.category for it in self._all_items})
        self._cat.blockSignals(True)
        prev = self._cat.currentText()
        self._cat.clear()
        self._cat.addItem("Tất cả")
        self._cat.addItems(cats)
        idx = self._cat.findText(prev)
        self._cat.setCurrentIndex(max(0, idx))
        self._cat.blockSignals(False)
        self._apply_filter()

    def all_pic_completions(self) -> List[str]:
        return [it.call_snippet for it in self._all_items if it.source == "tikzset"]

    def _apply_filter(self) -> None:
        self._filtered = self.store.search(
            self._all_items, self._search.text(), self._cat.currentText()
        )
        self._list.clear()
        for it in self._filtered:
            tag = "[Kho]" if it.source == "user" else "[tikzset]"
            self._list.addItem(QListWidgetItem(f"{tag} {it.title}"))

    def _current_item(self) -> Optional[TikzItem]:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._filtered):
            return None
        return self._filtered[row]

    def _on_select(self, row: int) -> None:
        it = self._current_item()
        if not it:
            return
        self._code_view.setPlainText(it.call_snippet if it.source == "tikzset" else it.code)
        self._render_current_thumb()

    def _render_current_thumb(self) -> None:
        it = self._current_item()
        if not it:
            return
        self._prev_lbl.setPixmap(QPixmap())
        self._prev_lbl.setText("Đang render xem trước bằng tikz_preview.fmt...")
        self._worker = _ThumbWorker(
            it, self.tikzset_path, self.pdflatex_cmd, self.pdftoppm_cmd, self
        )
        self._worker.finished_thumb.connect(self._on_thumb_ready)
        self._worker.start()

    def _on_thumb_ready(self, item_id: str, ok: bool, png_path: str, msg: str) -> None:
        cur = self._current_item()
        if not cur or cur.id != item_id:
            return
        if ok and png_path and Path(png_path).is_file():
            pix = QPixmap(png_path)
            scaled = pix.scaled(320, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self._prev_lbl.setPixmap(scaled)
        else:
            self._prev_lbl.setText(f"Chưa render được: {msg}")

    def _insert_current(self) -> None:
        it = self._current_item()
        if not it:
            return
        if it.source == "tikzset":
            sc = self._scale.value()
            snippet = it.call_snippet.replace("scale=0.6", f"scale={sc:.2g}")
            self.insert_snippet_requested.emit(snippet + "\n")
        else:
            self.insert_snippet_requested.emit(it.code + "\n")

    def save_snippet_dialog(self, selected_code: str) -> None:
        dlg = SaveTikzDialog(selected_code, self)
        if dlg.exec() == QDialog.Accepted:
            title = dlg.ed_title.text().strip()
            code = dlg.ed_code.toPlainText().strip()
            if not title or not code:
                QMessageBox.warning(self, "Lưu hình TikZ", "Vui lòng nhập Tên hình và Code TikZ.")
                return
            self.store.save_user_item(title, dlg.cb_cat.currentText(), dlg.ed_tags.text(), code)
            self.reload_library()

    def _delete_current(self) -> None:
        it = self._current_item()
        if not it:
            return
        if it.source != "user":
            QMessageBox.information(
                self, "Thư viện TikZ", "Mục này đọc trực tiếp từ file Tikzset.tex nên không xóa ở đây."
            )
            return
        self.store.delete_user_item(it.id)
        self.reload_library()
