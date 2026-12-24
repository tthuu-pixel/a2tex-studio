"""Giao diện tự cập nhật: nút trên thanh trạng thái, hộp thoại, tiến độ tải."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog, QPushButton

from studio import __app_name__, __version__
from studio.core import cap_nhat as cn


class _Luong(QThread):
    xong = Signal(object)
    loi = Signal(str)
    tien = Signal(int)

    def __init__(self, viec, parent=None) -> None:
        super().__init__(parent)
        self._viec = viec

    def run(self) -> None:
        try:
            self.xong.emit(self._viec(self))
        except Exception as e:  # lỗi mạng, đĩa đầy...: báo lên giao diện
            self.loi.emit(str(e))


class BoCapNhat(QObject):
    def __init__(self, cua_so) -> None:
        super().__init__(cua_so)
        self._cs = cua_so
        self._ban: Optional[cn.BanMoi] = None
        self._san_sang = False  # đã tải xong, chỉ còn mở lại app
        self._bo_cai: Optional[Path] = None
        self._luong: Optional[_Luong] = None
        self.nut = QPushButton()
        self.nut.setObjectName("PrimaryBtn")
        self.nut.clicked.connect(self._bam_nut)
        self.nut.hide()

    def bat_dau(self) -> None:
        if cn.thu_muc_cai():
            QTimer.singleShot(4000, self.kiem_tra)

    def gioi_thieu(self) -> None:
        QMessageBox.about(self._cs, "Giới thiệu",
                          f"{__app_name__} {__version__}<br><a href='{cn.TRANG_TAI}'>{cn.TRANG_TAI}</a>")

    def _dang_chay(self) -> bool:
        return self._luong is not None and self._luong.isRunning()

    def _chay(self, viec, xong, loi) -> _Luong:
        self._luong = _Luong(viec, self)
        self._luong.xong.connect(xong)
        self._luong.loi.connect(loi)
        # Thoát app khi đang tải thì chờ luồng dừng, tránh Qt báo lỗi hủy luồng đang chạy.
        QApplication.instance().aboutToQuit.connect(self._luong.requestInterruption)
        QApplication.instance().aboutToQuit.connect(lambda l=self._luong: l.wait(20000))
        return self._luong

    def kiem_tra(self, tay: bool = False) -> None:
        cai = cn.thu_muc_cai()
        if not cai:
            if tay:
                QMessageBox.information(self._cs, "Cập nhật", "Bản chạy từ mã nguồn không tự cập nhật. "
                                        f"Bộ cài ở: {cn.TRANG_TAI}")
            return
        if self._dang_chay():
            return
        if self._san_sang:
            self._hoi_mo_lai()
            return

        def xong(ban) -> None:
            self._ban = ban
            if ban:
                self.nut.setText(f"⬇ Cập nhật {ban.phien_ban}")
                self.nut.show()
                if tay:
                    self._hoi_tai()
            elif tay:
                QMessageBox.information(self._cs, "Cập nhật", f"Đang dùng bản mới nhất ({__version__}).")

        self._chay(lambda _: cn.kiem_tra(cai, tay), xong,
                   lambda e: QMessageBox.warning(self._cs, "Cập nhật", e) if tay else None).start()

    def _bam_nut(self) -> None:
        if self._dang_chay():
            return
        self._hoi_mo_lai() if self._san_sang else self._hoi_tai()

    def _hoi_tai(self) -> None:
        b = self._ban
        hop = QMessageBox(self._cs)
        hop.setWindowTitle("Cập nhật")
        hop.setTextFormat(Qt.PlainText)
        mb = b.kich_thuoc / 1048576
        hop.setText(f"Có bản {b.phien_ban} (đang dùng {__version__}). Dung lượng tải: "
                    + (f"{mb:.0f} MB." if mb >= 1 else f"{b.kich_thuoc / 1024:.0f} KB."))
        hop.setInformativeText(b.ghi_chu)
        tai = hop.addButton("Tải và cập nhật", QMessageBox.AcceptRole)
        hop.addButton("Để sau", QMessageBox.RejectRole)
        web = hop.addButton("Mở trang tải", QMessageBox.HelpRole)
        hop.exec()
        if hop.clickedButton() is web:
            QDesktopServices.openUrl(QUrl(cn.TRANG_TAI))
        elif hop.clickedButton() is tai:
            self._tai()

    def _tai(self) -> None:
        ban, cai = self._ban, cn.thu_muc_cai()
        hop = QProgressDialog(f"Đang tải bản {ban.phien_ban}...", "Hủy", 0, 100, self._cs)
        hop.setWindowTitle("Cập nhật")
        hop.setWindowModality(Qt.WindowModal)
        hop.setMinimumDuration(0)
        hop.setAutoClose(False)
        hop.setAutoReset(False)

        def viec(luong):
            tep = cn.tai(ban, luong.tien.emit, luong.isInterruptionRequested)
            if tep and not ban.ca_bo_cai:
                cn.dat_ban_moi(tep, cai)
            return tep

        def xong(tep) -> None:
            hop.close()
            hop.deleteLater()
            if not tep:
                return
            self._bo_cai = tep if ban.ca_bo_cai else None
            self._san_sang = True
            self.nut.setText("↻ Mở lại để cập nhật")
            self._hoi_mo_lai()

        def loi(e) -> None:
            hop.close()
            hop.deleteLater()
            QMessageBox.warning(self._cs, "Cập nhật", e)

        luong = self._chay(viec, xong, loi)
        luong.tien.connect(hop.setValue)
        hop.canceled.connect(luong.requestInterruption)
        hop.setValue(0)
        luong.start()

    def _hoi_mo_lai(self) -> None:
        if QMessageBox.question(self._cs, "Cập nhật", "Đã tải xong. Mở lại app để dùng bản mới?",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        if not self._cs.close():  # còn tab chưa lưu và người dùng bấm Cancel
            return
        cai = cn.thu_muc_cai()
        lenh = ([str(self._bo_cai), "/SILENT", "/MOLAI=1"] if self._bo_cai
                else [sys.executable, str(cai / "khoi-dong.py")])
        try:
            subprocess.Popen(lenh, cwd=str(cai))
        except OSError as e:
            QMessageBox.warning(None, "Cập nhật", f"Không mở lại được app: {e}")
        QApplication.quit()
