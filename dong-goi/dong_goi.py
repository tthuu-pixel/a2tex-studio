"""Đóng gói A2Tex-Studio (chạy trên Windows, thường là GitHub Actions). Kết quả nằm ở dist/.

  python dong-goi/dong_goi.py dung      dựng dist/goi (bản chạy được)
  python dong-goi/dong_goi.py phat-hanh nén app, chạy Inno Setup, ghi latest.json
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import moi_truong

KHO = Path(__file__).resolve().parent.parent
DIST = KHO / "dist"
GOI = DIST / "goi"


def phien_ban() -> str:
    v = re.search(r'__version__\s*=\s*"(\d+\.\d+\.\d+)"', (KHO / "studio" / "__init__.py").read_text(encoding="utf-8"))
    if not v:
        raise SystemExit('studio/__init__.py cần có dạng __version__ = "1.2.3"')
    return v[1]


def ghi_chu(ver: str) -> str:
    """Lấy mục "## <ver>" trong NHAT-KY.md."""
    s = (KHO / "NHAT-KY.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(ver)}\b[^\n]*\n(.*?)(?=^## |\Z)", s, re.M | re.S)
    if not m or not m[1].strip():
        raise SystemExit(f"NHAT-KY.md chưa có mục '## {ver}'")
    return m[1].strip()


def tep_app():
    yield KHO / "main.py"
    for f in sorted((KHO / "studio").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            yield f


def dung() -> None:
    shutil.rmtree(DIST, ignore_errors=True)
    GOI.mkdir(parents=True)
    moi_truong.dung(GOI)
    for f in tep_app():
        d = GOI / "app" / f.relative_to(KHO)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, d)
    shutil.copy2(KHO / "khoi-dong.py", GOI)
    shutil.copy2(KHO / "studio" / "tainguyen" / "icon.ico", GOI)


def thong_tin(f: Path) -> dict:
    return {"ten": f.name, "kich_thuoc": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}


def nen_app(ver: str) -> Path:
    z = DIST / f"A2Tex-Studio-app-{ver}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zz:
        for f in tep_app():
            zz.write(f, f.relative_to(KHO).as_posix())
    return z


def phat_hanh() -> None:
    ver = phien_ban()
    chu = ghi_chu(ver)
    for d in GOI.rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)
    iscc = shutil.which("iscc") or next(
        (str(p) for g in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""))
         for p in sorted(Path(g).glob("Inno Setup */ISCC.exe"), reverse=True)), None)
    if not iscc:
        raise SystemExit("Chưa cài Inno Setup")
    subprocess.run([iscc, "/Qp", f"/DPhienBan={ver}", str(KHO / "dong-goi" / "bo-cai.iss")], check=True)
    ban = {"phien_ban": ver, "ghi_chu": chu, "moi_truong": moi_truong.ma_moi_truong(),
           "app": thong_tin(nen_app(ver)), "bo_cai": thong_tin(DIST / f"A2Tex-Studio-Setup-{ver}.exe")}
    (DIST / "latest.json").write_text(json.dumps(ban, ensure_ascii=False, indent=2), encoding="utf-8")
    (DIST / "ghi-chu.md").write_text(chu + "\n", encoding="utf-8")


if __name__ == "__main__":
    viec = {"dung": dung, "phat-hanh": phat_hanh, "phien-ban": lambda: print(phien_ban())}
    if len(sys.argv) != 2 or sys.argv[1] not in viec:
        raise SystemExit(__doc__)
    viec[sys.argv[1]]()
