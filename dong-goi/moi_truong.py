"""Dựng thư mục python/ cho bản cài đặt: Python nhúng + phần PySide6 mà app thật sự dùng.

Đổi tệp này, yeu-cau.txt hoặc khoi-dong.py thì mã môi trường đổi, và người dùng sẽ tải
bộ cài đầy đủ ở lần cập nhật kế tiếp. Thêm mã Python thường thì không phải đụng tới đây.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

PYTHON = "3.13.17"
MODULE = ["QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtQml", "QtPdf", "QtPdfWidgets", "QtSvg"]
PLUGIN = ["platforms/qwindows.dll", "platforms/qoffscreen.dll", "styles", "iconengines", "imageformats"]

DAY = Path(__file__).resolve().parent
KHO = DAY.parent


def ma_moi_truong() -> str:
    h = hashlib.sha256()
    for f in (Path(__file__), DAY / "yeu-cau.txt", KHO / "khoi-dong.py"):
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def tai_python(dich: Path) -> None:
    for ten in (f"python-{PYTHON}-embeddable-amd64.zip", f"python-{PYTHON}-embed-amd64.zip"):
        try:
            urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{PYTHON}/{ten}", dich)
            return
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    raise SystemExit(f"Không tìm thấy Python nhúng {PYTHON} trên python.org")


def dll_can(tep: Path) -> set[str]:
    import pefile
    pe = pefile.PE(str(tep), fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                               pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
    ds = [*getattr(pe, "DIRECTORY_ENTRY_IMPORT", []), *getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])]
    ten = {d.dll.decode().lower() for d in ds}
    pe.close()
    return ten


def tia_pyside(sp: Path) -> None:
    """Giữ các module trong MODULE cùng những DLL chúng cần, bỏ phần còn lại của PySide6."""
    ps = sp / "PySide6"
    co = {f.name.lower(): f for f in ps.glob("*.dll")}
    giu = {ps / f"{m}.pyd" for m in MODULE} | set(ps.glob("*.py"))
    for p in PLUGIN:
        q = ps / "plugins" / p
        giu |= set(q.glob("*.dll")) if q.is_dir() else {q}
    thieu = [f for f in giu if not f.is_file()]
    if thieu:
        raise SystemExit(f"PySide6 thiếu: {thieu}")
    cho = [f for f in giu if f.suffix in (".pyd", ".dll")] + list((sp / "shiboken6").glob("*.pyd"))
    while cho:
        for ten in dll_can(cho.pop()):
            f = co.get(ten)
            if f and f not in giu:
                giu.add(f)
                cho.append(f)
    for f in list(ps.rglob("*")):
        if f.is_file() and f not in giu:
            f.unlink()
    for d in sorted((d for d in ps.rglob("*") if d.is_dir()), key=lambda d: -len(d.parts)):
        if not any(d.iterdir()):
            d.rmdir()


def dung(goc: Path) -> None:
    """Tạo goc/python/ và goc/moi-truong.json."""
    py = goc / "python"
    shutil.rmtree(py, ignore_errors=True)
    py.mkdir(parents=True)
    tep = goc / "python-nhung.zip"
    tai_python(tep)
    with zipfile.ZipFile(tep) as z:
        z.extractall(py)
    tep.unlink()
    sp = py / "Lib" / "site-packages"
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-compile", "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", ".".join(PYTHON.split(".")[:2]),
                    "--target", str(sp), "-r", str(DAY / "yeu-cau.txt")], check=True)
    tia_pyside(sp)
    pth = next(py.glob("python3*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\nLib\\site-packages\n", encoding="utf-8")
    (goc / "moi-truong.json").write_text(json.dumps({"ma": ma_moi_truong()}), encoding="utf-8")
