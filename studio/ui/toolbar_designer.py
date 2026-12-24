"""Custom Quick-Action Toolbar widget and visual Toolbar Designer dialog."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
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
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from studio.core.txs_importer import ToolbarAction, ToolbarStore, import_txs_profile


def make_badge_icon(text: str, bg: str = "#0e639c", fg: str = "#ffffff", size: int = 24) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(bg))
    p.setPen(QColor("#ffffff44"))
    p.drawRoundedRect(1, 1, size - 2, size - 2, 4, 4)
    p.setPen(QColor(fg))
    label = (text or "?")[:4]
    f = QFont("Segoe UI", 7 if len(label) >= 3 else 8, QFont.Bold)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignCenter, label)
    p.end()
    return QIcon(pix)


def icon_for_action(act: ToolbarAction) -> QIcon:
    if act.icon_path and Path(act.icon_path).is_file():
        ic = QIcon(act.icon_path)
        if not ic.isNull():
            return ic
    return make_badge_icon(act.badge_text or act.label[:3], act.badge_bg, act.badge_fg)


class CustomQuickToolbar(QToolBar):
    """Top customizable quick-action icon bar modeled after TeXstudio."""

    action_triggered = Signal(object)  # ToolbarAction
    customize_requested = Signal()

    def __init__(self, store: ToolbarStore, parent=None) -> None:
        super().__init__("Thanh công cụ nhanh", parent)
        self.store = store
        self.setIconSize(QSize(22, 22))
        self.setMovable(False)
        self.rebuild()

    def rebuild(self) -> None:
        self.clear()
        for act in self.store.actions:
            qa = QAction(icon_for_action(act), act.label, self)
            qa.setToolTip(act.tooltip or act.label)
            if act.shortcut:
                try:
                    qa.setShortcut(QKeySequence(act.shortcut))
                except Exception:
                    pass
            qa.triggered.connect(lambda _checked=False, a=act: self.action_triggered.emit(a))
            self.addAction(qa)

        self.addSeparator()
        qa_cfg = QAction("⚙ Tùy biến", self)
        qa_cfg.setToolTip("Thêm / sửa / sắp xếp / nhập nút từ .txsprofile")
        qa_cfg.triggered.connect(self.customize_requested.emit)
        self.addAction(qa_cfg)


class ToolbarDesignerDialog(QDialog):
    """Visual editor to customize Quick-Action Toolbar buttons and import TeXstudio profiles."""

    toolbar_updated = Signal()

    def __init__(self, store: ToolbarStore, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Tùy biến Thanh công cụ nút bấm nhanh (Quick-Action Toolbar)")
        self.resize(920, 560)

        root = QHBoxLayout(self)

        # Left list
        left = QVBoxLayout()
        self._list = QListWidget(self)
        self._list.currentRowChanged.connect(self._load_selected)
        left.addWidget(self._list, 1)

        lbtns = QHBoxLayout()
        for text, fn in (
            ("+ Thêm", self._add_new),
            ("▲", lambda: self._move(-1)),
            ("▼", lambda: self._move(1)),
            ("Xóa", self._delete),
        ):
            b = QPushButton(text)
            b.clicked.connect(fn)
            lbtns.addWidget(b)
        left.addLayout(lbtns)

        imp_row = QHBoxLayout()
        btn_txs = QPushButton("Nhập từ .txsprofile...")
        btn_txs.clicked.connect(self._import_txs)
        btn_exp = QPushButton("Xuất JSON")
        btn_exp.clicked.connect(self._export_json)
        btn_imp = QPushButton("Nhập JSON")
        btn_imp.clicked.connect(self._import_json)
        for b in (btn_txs, btn_exp, btn_imp):
            imp_row.addWidget(b)
        left.addLayout(imp_row)
        root.addLayout(left, 2)

        # Right form
        right = QVBoxLayout()
        form = QFormLayout()
        self._ed_label = QLineEdit()
        self._ed_tooltip = QLineEdit()
        self._cb_kind = QComboBox()
        self._cb_kind.addItems(["snippet", "wrap", "txs_script", "compile_preset", "builtin"])
        self._ed_shortcut = QLineEdit()
        self._ed_shortcut.setPlaceholderText("VD: Ctrl+Alt+E")

        icon_row = QHBoxLayout()
        self._ed_icon = QLineEdit()
        btn_pick_icon = QPushButton("Chọn ảnh...")
        btn_pick_icon.clicked.connect(self._pick_icon)
        icon_row.addWidget(self._ed_icon, 1)
        icon_row.addWidget(btn_pick_icon)

        badge_row = QHBoxLayout()
        self._ed_badge = QLineEdit()
        self._ed_badge.setMaximumWidth(80)
        self._ed_badge.setPlaceholderText("EX")
        self._btn_color = QPushButton("Màu nền")
        self._badge_bg = "#0e639c"
        self._btn_color.clicked.connect(self._pick_color)
        badge_row.addWidget(self._ed_badge)
        badge_row.addWidget(self._btn_color)
        badge_row.addStretch(1)

        form.addRow("Tên nút:", self._ed_label)
        form.addRow("Tooltip:", self._ed_tooltip)
        form.addRow("Loại lệnh:", self._cb_kind)
        form.addRow("Phím tắt:", self._ed_shortcut)
        form.addRow("File icon (.png/.svg):", icon_row)
        form.addRow("Nhãn màu (nếu không có icon):", badge_row)
        right.addLayout(form)

        right.addWidget(QLabel("Nội dung lệnh / Snippet (%s = vùng chọn, %| = vị trí con trỏ) / Script JS:"))
        self._ed_payload = QPlainTextEdit()
        self._ed_payload.setFont(QFont("Consolas", 10))
        right.addWidget(self._ed_payload, 1)

        save_row = QHBoxLayout()
        btn_apply = QPushButton("Lưu nút này")
        btn_apply.setObjectName("PrimaryBtn")
        btn_apply.clicked.connect(self._apply_current)
        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)
        save_row.addStretch(1)
        save_row.addWidget(btn_apply)
        save_row.addWidget(btn_close)
        right.addLayout(save_row)

        root.addLayout(right, 3)
        self._refresh_list()

    def _refresh_list(self, select_row: int = 0) -> None:
        self._list.blockSignals(True)
        self._list.clear()
        for act in self.store.actions:
            item = QListWidgetItem(icon_for_action(act), f"{act.label}  [{act.kind}]")
            self._list.addItem(item)
        self._list.blockSignals(False)
        if self.store.actions:
            row = max(0, min(select_row, len(self.store.actions) - 1))
            self._list.setCurrentRow(row)
            self._load_selected(row)

    def _load_selected(self, row: int) -> None:
        if row < 0 or row >= len(self.store.actions):
            return
        act = self.store.actions[row]
        self._ed_label.setText(act.label)
        self._ed_tooltip.setText(act.tooltip)
        idx = self._cb_kind.findText(act.kind)
        self._cb_kind.setCurrentIndex(max(0, idx))
        self._ed_shortcut.setText(act.shortcut)
        self._ed_icon.setText(act.icon_path)
        self._ed_badge.setText(act.badge_text)
        self._badge_bg = act.badge_bg or "#0e639c"
        self._btn_color.setStyleSheet(f"background-color: {self._badge_bg}; color: #ffffff;")
        self._ed_payload.setPlainText(act.payload)

    def _apply_current(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self.store.actions):
            return
        act = self.store.actions[row]
        act.label = self._ed_label.text().strip() or act.label
        act.tooltip = self._ed_tooltip.text().strip() or act.label
        act.kind = self._cb_kind.currentText()
        act.shortcut = self._ed_shortcut.text().strip()
        act.icon_path = self._ed_icon.text().strip()
        act.badge_text = self._ed_badge.text().strip() or act.label[:3].upper()
        act.badge_bg = self._badge_bg
        act.payload = self._ed_payload.toPlainText()
        self.store.save()
        self._refresh_list(row)
        self.toolbar_updated.emit()

    def _add_new(self) -> None:
        idx = len(self.store.actions) + 1
        self.store.actions.append(
            ToolbarAction(
                id=f"custom_{idx}",
                label=f"Nút mới {idx}",
                tooltip="Lệnh tùy biến",
                kind="snippet",
                payload="%|",
                badge_text=f"B{idx}",
            )
        )
        self.store.save()
        self._refresh_list(len(self.store.actions) - 1)
        self.toolbar_updated.emit()

    def _move(self, delta: int) -> None:
        row = self._list.currentRow()
        nxt = row + delta
        if row < 0 or nxt < 0 or nxt >= len(self.store.actions):
            return
        self.store.actions[row], self.store.actions[nxt] = (
            self.store.actions[nxt],
            self.store.actions[row],
        )
        self.store.save()
        self._refresh_list(nxt)
        self.toolbar_updated.emit()

    def _delete(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self.store.actions):
            return
        self.store.actions.pop(row)
        self.store.save()
        self._refresh_list(max(0, row - 1))
        self.toolbar_updated.emit()

    def _pick_icon(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(
            self, "Chọn icon nút", "", "Images (*.png *.svg *.ico *.jpg)"
        )
        if fpath:
            self._ed_icon.setText(fpath)

    def _pick_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._badge_bg), self, "Chọn màu nền badge")
        if col.isValid():
            self._badge_bg = col.name()
            self._btn_color.setStyleSheet(f"background-color: {self._badge_bg}; color: #ffffff;")

    def _import_txs(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(
            self, "Chọn file .txsprofile của TeXstudio", "", "TeXstudio Profile (*.txsprofile)"
        )
        if not fpath:
            return
        imported = import_txs_profile(fpath)
        if not imported:
            QMessageBox.warning(self, "Nhập Profile", "Không tìm thấy nút CustomToolBar trong file này.")
            return
        self.store.actions = imported
        self.store.save()
        self._refresh_list(0)
        self.toolbar_updated.emit()
        QMessageBox.information(self, "Nhập Profile", f"Đã nhập thành công {len(imported)} nút từ TeXstudio!")

    def _export_json(self) -> None:
        fpath, _ = QFileDialog.getSaveFileName(self, "Xuất cấu hình Toolbar", "a2tex_toolbar.json", "JSON (*.json)")
        if fpath:
            Path(fpath).write_text(
                json.dumps([asdict(a) for a in self.store.actions], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def _import_json(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(self, "Nhập cấu hình Toolbar", "", "JSON (*.json)")
        if not fpath:
            return
        try:
            raw = json.loads(Path(fpath).read_text(encoding="utf-8"))
            valid = {f.name for f in ToolbarAction.__dataclass_fields__.values()}
            self.store.actions = [ToolbarAction(**{k: v for k, v in d.items() if k in valid}) for d in raw]
            self.store.save()
            self._refresh_list(0)
            self.toolbar_updated.emit()
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi nhập JSON", str(exc))
