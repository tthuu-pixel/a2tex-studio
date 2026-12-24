"""Integrated native QtPdf PDF viewer with non-locking reload, search, zoom, and SyncTeX."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QBuffer, QIODevice, QPointF, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtPdf import QPdfDocument, QPdfSearchModel
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QSpinBox,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class _SyncPdfView(QPdfView):
    """QPdfView subclass that emits Ctrl+Click inverse SyncTeX coordinates in PDF points."""

    ctrl_clicked_pdf = Signal(int, float, float)  # (page_1based, x_pt, y_pt)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and (event.modifiers() & Qt.ControlModifier):
            doc = self.document()
            if doc and doc.pageCount() > 0:
                self.ctrl_clicked_pdf.emit(*self._vi_tri_pdf(event.position()))
                return
        super().mousePressEvent(event)

    def _vi_tri_pdf(self, pos: QPointF) -> tuple[int, float, float]:
        """Điểm bấm -> (trang, x, y) theo pt. Tính lại cách QPdfView xếp trang vì Qt không cho biết."""
        doc, m, vp = self.document(), self.documentMargins(), self.viewport().size()
        dpi = QGuiApplication.primaryScreen().logicalDotsPerInch() / 72.0
        co = []  # (rộng, cao, tỉ lệ px/pt) từng trang
        for i in range(doc.pageCount()):
            s = doc.pagePointSize(i)
            if self.zoomMode() == QPdfView.ZoomMode.FitToWidth:
                k = (vp.width() - m.left() - m.right()) / s.width()
            elif self.zoomMode() == QPdfView.ZoomMode.FitInView:
                k = min((vp.width() - m.left() - m.right()) / s.width(), (vp.height() - self.pageSpacing()) / s.height())
            else:
                k = self.zoomFactor() * dpi
            co.append((s.width() * k, s.height() * k, k))
        rong = max(max(c[0] for c in co) + m.left() + m.right(), vp.width())
        x = pos.x() + self.horizontalScrollBar().value()
        y = pos.y() + self.verticalScrollBar().value() - m.top()
        for i, (w, h, k) in enumerate(co):
            if y < h + self.pageSpacing() or i == len(co) - 1:
                return i + 1, max(0.0, (x - (rong - w) / 2) / k), min(max(0.0, y / k), h / k)
            y -= h + self.pageSpacing()


class PdfViewerPanel(QWidget):
    """Right-side integrated PDF viewer modeled after TeXstudio."""

    inverse_sync_requested = Signal(str, int, float, float)  # (pdf_path, page_1based, x_pt, y_pt)

    def __init__(self, external_viewer: str = "", parent=None) -> None:
        super().__init__(parent)
        self.external_viewer = external_viewer
        self.current_pdf_path: str = ""
        self._buffer: Optional[QBuffer] = None

        self._doc = QPdfDocument(self)
        self._search_model = QPdfSearchModel(self)
        self._search_model.setDocument(self._doc)
        self._search_idx = 0

        self._view = _SyncPdfView(self)
        self._view.setDocument(self._doc)
        self._view.setPageMode(QPdfView.PageMode.MultiPage)
        self._view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self._view.setSearchModel(self._search_model)
        self._view.ctrl_clicked_pdf.connect(self._on_ctrl_click)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top toolbar
        tb = QToolBar(self)
        tb.setMovable(False)

        self._btn_ext = QToolButton(tb)
        self._btn_ext.setText("Mở ngoài")
        self._btn_ext.setToolTip("Mở PDF bằng trình xem mặc định của hệ thống")
        self._btn_ext.clicked.connect(self.open_external)
        tb.addWidget(self._btn_ext)

        tb.addSeparator()

        btn_prev = QToolButton(tb)
        btn_prev.setText("◀")
        btn_prev.setToolTip("Trang trước")
        btn_prev.clicked.connect(self.prev_page)
        tb.addWidget(btn_prev)

        self._page_spin = QSpinBox(tb)
        self._page_spin.setMinimum(1)
        self._page_spin.setMaximum(1)
        self._page_spin.setFixedWidth(56)
        self._page_spin.valueChanged.connect(self._on_page_spin_changed)
        tb.addWidget(self._page_spin)

        self._page_total_lbl = QLabel(" / 0 ", tb)
        tb.addWidget(self._page_total_lbl)

        btn_next = QToolButton(tb)
        btn_next.setText("▶")
        btn_next.setToolTip("Trang sau")
        btn_next.clicked.connect(self.next_page)
        tb.addWidget(btn_next)

        tb.addSeparator()

        btn_fit_w = QToolButton(tb)
        btn_fit_w.setText("Vừa ngang")
        btn_fit_w.clicked.connect(lambda: self._view.setZoomMode(QPdfView.ZoomMode.FitToWidth))
        tb.addWidget(btn_fit_w)

        btn_fit_p = QToolButton(tb)
        btn_fit_p.setText("Vừa trang")
        btn_fit_p.clicked.connect(lambda: self._view.setZoomMode(QPdfView.ZoomMode.FitInView))
        tb.addWidget(btn_fit_p)

        tb.addSeparator()

        self._search_input = QLineEdit(tb)
        self._search_input.setPlaceholderText("Tìm trong PDF...")
        self._search_input.setMaximumWidth(160)
        self._search_input.returnPressed.connect(self.search_next)
        tb.addWidget(self._search_input)

        btn_find = QToolButton(tb)
        btn_find.setText("🔍")
        btn_find.clicked.connect(self.search_next)
        tb.addWidget(btn_find)

        layout.addWidget(tb)
        layout.addWidget(self._view, 1)

        # Bottom status bar
        bottom = QHBoxLayout()
        bottom.setContentsMargins(8, 3, 8, 3)
        self._status_lbl = QLabel("Chưa có PDF — Nhấn F5 để biên dịch")
        bottom.addWidget(self._status_lbl, 1)

        self._zoom_lbl = QLabel("100%")
        bottom.addWidget(self._zoom_lbl)

        self._zoom_slider = QSlider(Qt.Horizontal)
        self._zoom_slider.setRange(35, 300)
        self._zoom_slider.setValue(100)
        self._zoom_slider.setFixedWidth(120)
        self._zoom_slider.valueChanged.connect(self._on_zoom_slider)
        bottom.addWidget(self._zoom_slider)

        layout.addLayout(bottom)

        nav = self._view.pageNavigator()
        nav.currentPageChanged.connect(self._on_nav_page_changed)

    def load_pdf(self, pdf_path: str, preserve_page: bool = True) -> bool:
        p = Path(pdf_path)
        if not p.is_file():
            return False
        prev_page = self._view.pageNavigator().currentPage() if preserve_page else 0
        try:
            data = p.read_bytes()
        except OSError:
            return False

        # Load from memory buffer so pdflatex can overwrite file on disk without Windows lock!
        new_buf = QBuffer(self)
        new_buf.setData(data)
        new_buf.open(QIODevice.ReadOnly)
        self._doc.close()
        self._doc.load(new_buf)
        if self._buffer is not None:
            self._buffer.close()
        self._buffer = new_buf
        self.current_pdf_path = str(p)

        count = self._doc.pageCount()
        self._page_spin.blockSignals(True)
        self._page_spin.setMaximum(max(1, count))
        target_page = min(prev_page, max(0, count - 1))
        self._page_spin.setValue(target_page + 1)
        self._page_spin.blockSignals(False)
        self._page_total_lbl.setText(f" / {count} ")

        if count > 0:
            self._view.pageNavigator().jump(target_page, QPointF(0, 0))
            self._status_lbl.setText(
                f"Trang {target_page + 1}/{count}  •  Ctrl+Click để SyncTeX về mã nguồn"
            )
        return count > 0

    def jump_to_page(self, page_1based: int, y_pt: float = 0.0) -> None:
        count = self._doc.pageCount()
        if count <= 0:
            return
        idx = max(0, min(count - 1, page_1based - 1))
        self._view.pageNavigator().jump(idx, QPointF(0, max(0.0, y_pt - 40.0)))

    def prev_page(self) -> None:
        cur = self._view.pageNavigator().currentPage()
        if cur > 0:
            self._view.pageNavigator().jump(cur - 1, QPointF(0, 0))

    def next_page(self) -> None:
        cur = self._view.pageNavigator().currentPage()
        if cur + 1 < self._doc.pageCount():
            self._view.pageNavigator().jump(cur + 1, QPointF(0, 0))

    def _on_page_spin_changed(self, val: int) -> None:
        self.jump_to_page(val)

    def _on_nav_page_changed(self, page_idx: int) -> None:
        count = self._doc.pageCount()
        self._page_spin.blockSignals(True)
        self._page_spin.setValue(page_idx + 1)
        self._page_spin.blockSignals(False)
        if count > 0:
            self._status_lbl.setText(
                f"Trang {page_idx + 1}/{count}  •  Ctrl+Click để SyncTeX về mã nguồn"
            )

    def _on_zoom_slider(self, val: int) -> None:
        self._view.setZoomMode(QPdfView.ZoomMode.Custom)
        self._view.setZoomFactor(val / 100.0)
        self._zoom_lbl.setText(f"{val}%")

    def search_next(self) -> None:
        q = self._search_input.text().strip()
        if not q or self._doc.pageCount() <= 0:
            return
        if self._search_model.searchString() != q:
            self._search_model.setSearchString(q)
            self._search_idx = 0
        total = self._search_model.rowCount(self._search_model.index(0, 0).parent())
        if total <= 0:
            return
        self._search_idx = self._search_idx % total
        self._view.setCurrentSearchResultIndex(self._search_idx)
        loc = self._search_model.resultAtIndex(self._search_idx)
        self._view.pageNavigator().jump(loc.page(), loc.location())
        self._search_idx += 1

    def open_external(self) -> None:
        if not self.current_pdf_path or not Path(self.current_pdf_path).is_file():
            return
        if self.external_viewer and Path(self.external_viewer).is_file():
            subprocess.Popen([self.external_viewer, self.current_pdf_path])
        else:
            os.startfile(self.current_pdf_path)

    def _on_ctrl_click(self, page_1based: int, x_pt: float, y_pt: float) -> None:
        if self.current_pdf_path:
            self.inverse_sync_requested.emit(self.current_pdf_path, page_1based, x_pt, y_pt)
