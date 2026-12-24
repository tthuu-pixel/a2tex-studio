"""Kho Main (Main Vault) management dialog with .fmt precompile status and actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from studio.core.fmt_manager import FmtManager
from studio.core.main_vault import MainProfile, MainVault


class _FmtBuildWorker(QThread):
    done = Signal(str, bool, str)

    def __init__(self, profile: MainProfile, pdflatex_cmd: str, parent=None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.pdflatex_cmd = pdflatex_cmd

    def run(self) -> None:
        mgr = FmtManager(pdflatex_cmd=self.pdflatex_cmd)
        res = mgr.ensure_main_fmt(self.profile, force_rebuild=True)
        self.done.emit(self.profile.id, res.ok, res.message)


class MainVaultDialog(QDialog):
    vault_changed = Signal()

    def __init__(self, vault: MainVault, pdflatex_cmd: str = "pdflatex", parent=None) -> None:
        super().__init__(parent)
        self.vault = vault
        self.pdflatex_cmd = pdflatex_cmd
        self._fmt_mgr = FmtManager(pdflatex_cmd=pdflatex_cmd)
        self._worker: _FmtBuildWorker | None = None

        self.setWindowTitle("Kho Main (Quản lý File Main & .fmt Cache)")
        self.resize(860, 460)

        layout = QVBoxLayout(self)
        info = QLabel(
            "Quản lý danh sách file Main để chọn nhanh khi biên dịch subfile. "
            "Tạo trước file .fmt giúp tốc độ biên dịch nhanh hơn nhiều lần."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self._table = QTableWidget(0, 4, self)
        self._table.setHorizontalHeaderLabels(["Tên Main", "Nhóm", "Trạng thái .fmt", "Đường dẫn"])
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self._table, 1)

        btn_row = QHBoxLayout()
        btn_add = QPushButton("+ Thêm file Main...")
        btn_add.clicked.connect(self._add_file)
        btn_scan = QPushButton("Quét thư mục...")
        btn_scan.clicked.connect(self._scan_folder)
        btn_pin = QPushButton("Ghim / Bỏ ghim")
        btn_pin.clicked.connect(self._toggle_pin)
        btn_fmt = QPushButton("⚡ Tạo / Cập nhật .fmt")
        btn_fmt.setObjectName("TurboBtn")
        btn_fmt.clicked.connect(self._rebuild_fmt)
        btn_del = QPushButton("Xóa khỏi kho")
        btn_del.clicked.connect(self._delete_selected)
        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)

        for b in (btn_add, btn_scan, btn_pin, btn_fmt, btn_del):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        self._status = QLabel("")
        layout.addWidget(self._status)

        self.refresh()

    def refresh(self) -> None:
        self._table.setRowCount(len(self.vault.profiles))
        for r, prof in enumerate(self.vault.profiles):
            prefix = "★ " if prof.pinned else ""
            it_name = QTableWidgetItem(prefix + prof.name)
            it_name.setData(Qt.UserRole, prof.id)
            st_label, _ = self._fmt_mgr.get_status(prof)
            self._table.setItem(r, 0, it_name)
            self._table.setItem(r, 1, QTableWidgetItem(prof.category))
            self._table.setItem(r, 2, QTableWidgetItem(st_label))
            self._table.setItem(r, 3, QTableWidgetItem(prof.path))

    def _selected_profile(self) -> MainProfile | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        pid = self._table.item(row, 0).data(Qt.UserRole)
        return self.vault.get(pid)

    def _add_file(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(self, "Chọn file Main .tex", "", "LaTeX (*.tex)")
        if fpath:
            self.vault.add_main(fpath, pinned=True)
            self.refresh()
            self.vault_changed.emit()

    def _scan_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa các file Main-*.tex")
        if folder:
            added = self.vault.scan_directory(folder)
            self._status.setText(f"Đã quét và nạp {len(added)} file Main từ {folder}")
            self.refresh()
            self.vault_changed.emit()

    def _toggle_pin(self) -> None:
        prof = self._selected_profile()
        if not prof:
            return
        prof.pinned = not prof.pinned
        self.vault._sort()
        self.vault.save()
        self.refresh()
        self.vault_changed.emit()

    def _delete_selected(self) -> None:
        prof = self._selected_profile()
        if not prof:
            return
        self.vault.remove_main(prof.id)
        self.refresh()
        self.vault_changed.emit()

    def _rebuild_fmt(self) -> None:
        prof = self._selected_profile()
        if not prof:
            QMessageBox.information(self, "Kho Main", "Hãy chọn một file Main trong bảng.")
            return
        self._status.setText(f"Đang biên dịch trước .fmt cho {prof.name}...")
        self._worker = _FmtBuildWorker(prof, self.pdflatex_cmd, self)
        self._worker.done.connect(self._on_fmt_done)
        self._worker.start()

    def _on_fmt_done(self, _pid: str, ok: bool, msg: str) -> None:
        self._status.setText(msg)
        self.refresh()
        if not ok:
            QMessageBox.warning(self, "Tạo .fmt", msg)
