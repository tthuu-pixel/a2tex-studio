"""Mở A2Tex-Studio ở bản cài đặt. Nằm ngoài app/ nên không đổi khi cập nhật nhỏ.

Có app-moi/ (vừa tải về) thì đổi thành app/, bản cũ giữ ở app-cu/. Bản mới lỗi ngay khi mở
thì quay lại bản cũ và ghi số phiên bản vào ban-loi.txt để không tự mời cài lại.
"""

import os
import re
import runpy
import shutil
import sys
import time
import traceback
from pathlib import Path

GOC = Path(__file__).resolve().parent
APP, MOI, CU = GOC / "app", GOC / "app-moi", GOC / "app-cu"


def doi_ten(a, b):
    """App cũ có thể chưa thoát hẳn hoặc phần mềm diệt virus đang quét: thử lại trong 6 giây."""
    for lan in range(30):
        try:
            a.rename(b)
            return
        except OSError:
            if lan == 29:
                raise
            time.sleep(0.2)


def thay_ban_moi():
    """Trả về True nếu lần mở này vừa thay bản mới."""
    if not APP.exists() and CU.exists():  # lần trước mất điện giữa hai lần đổi tên
        doi_ten(CU, APP)
    if not (MOI / "main.py").is_file():
        return False
    shutil.rmtree(CU, ignore_errors=True)
    try:
        doi_ten(APP, CU)
    except OSError:
        return False  # để lần mở sau
    try:
        doi_ten(MOI, APP)
    except OSError:
        doi_ten(CU, APP)
        return False
    return True


def quay_lai():
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (APP / "studio" / "__init__.py").read_text(encoding="utf-8"))
    (GOC / "ban-loi.txt").write_text(m[1] if m else "", encoding="utf-8")
    hong = GOC / "app-hong"
    shutil.rmtree(hong, ignore_errors=True)
    doi_ten(APP, hong)
    doi_ten(CU, APP)
    shutil.rmtree(hong, ignore_errors=True)


def bao(chu):
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, chu, "A2Tex-Studio", 0x10)
    elif sys.stderr:
        print(chu, file=sys.stderr)


def main():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("A2TexStudio.Public")
    os.environ["A2TEX_CAI_DAT"] = str(GOC)
    vua_thay = thay_ban_moi()
    sys.path.insert(0, str(APP))
    try:
        runpy.run_path(str(APP / "main.py"), run_name="__main__")
    except Exception:
        loi = traceback.format_exc()
        (GOC / "loi-khoi-dong.txt").write_text(loi, encoding="utf-8")
        if vua_thay and CU.exists():
            quay_lai()
            os.environ.pop("A2TEX_CAI_DAT", None)
            import subprocess
            bao("Bản mới không mở được trên máy này. App sẽ mở lại bản cũ.")
            subprocess.Popen([sys.executable, str(GOC / "khoi-dong.py"), *sys.argv[1:]], cwd=str(GOC))
        else:
            bao("App không mở được:\n\n" + loi[-1500:])
        sys.exit(1)


if __name__ == "__main__":
    main()
