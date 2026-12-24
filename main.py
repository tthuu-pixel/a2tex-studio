"""Entry point for A2Tex-Studio."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from studio import __app_name__
from studio.theme import DARK_STYLESHEET
from studio.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setStyleSheet(DARK_STYLESHEET)

    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "studio" / "tainguyen" / "icon.ico")))

    win = MainWindow()
    win.show()
    if "--tu-kiem" in sys.argv:  # GitHub Actions: mở được cửa sổ rồi tự thoát
        QTimer.singleShot(1500, app.quit)
    else:
        win.cap_nhat.bat_dau()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
