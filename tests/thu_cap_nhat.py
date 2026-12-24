"""Thử trọn đường cập nhật với một máy chủ giả: tải, đổi bản, quay lại khi bản mới hỏng."""

import functools
import hashlib
import http.server
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # Python nhúng bỏ qua PYTHONUTF8
KHO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KHO))
from studio.core import cap_nhat as cn

tam = Path(tempfile.mkdtemp())
web, cai = tam / "web", tam / "cai đặt"
MAIN = 'import studio\nopen("chay.txt","a").write(studio.__version__+"\\n")\n'


def app(d, ver, main=MAIN):
    (d / "studio").mkdir(parents=True)
    (d / "studio" / "__init__.py").write_text(f'__version__ = "{ver}"\n', encoding="utf-8")
    (d / "main.py").write_text(main, encoding="utf-8")


def phat_hanh(ver, main=MAIN, mt="A", sai=False):
    d = web / "download" / f"v{ver}"
    d.mkdir(parents=True)
    app(tam / ver, ver, main)
    with zipfile.ZipFile(d / "app.zip", "w") as z:
        for f in (tam / ver).rglob("*.py"):
            z.write(f, f.relative_to(tam / ver).as_posix())
    (d / "setup.exe").write_bytes(b"bo cai")
    tt = lambda f: {"ten": f.name, "kich_thuoc": f.stat().st_size,
                    "sha256": "0" * 64 if sai else hashlib.sha256(f.read_bytes()).hexdigest()}
    lt = web / "latest" / "download"
    lt.mkdir(parents=True, exist_ok=True)
    (lt / "latest.json").write_text(json.dumps({"phien_ban": ver, "ghi_chu": "Thử", "moi_truong": mt,
                                                "app": tt(d / "app.zip"), "bo_cai": tt(d / "setup.exe")}), encoding="utf-8")


def mo():
    subprocess.run([sys.executable, str(cai / "khoi-dong.py")], cwd=cai, timeout=60)
    return (cai / "chay.txt").read_text().split()[-1]


class Im(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


web.mkdir()
may = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Im, directory=str(web)))
threading.Thread(target=may.serve_forever, daemon=True).start()
goc = f"http://127.0.0.1:{may.server_port}"

app(cai / "app", "1.0.0")
shutil.copy2(KHO / "khoi-dong.py", cai)
(cai / "moi-truong.json").write_text('{"ma": "A"}')
assert mo() == "1.0.0"

phat_hanh("1.0.0")
assert cn.kiem_tra(cai, hien_tai="1.0.0", goc=goc) is None

phat_hanh("1.0.10")
b = cn.kiem_tra(cai, hien_tai="1.0.9", goc=goc)
assert b.phien_ban == "1.0.10" and not b.ca_bo_cai
moc = []
cn.dat_ban_moi(cn.tai(b, moc.append), cai)
assert moc[-1] == 100 and mo() == "1.0.10" and not (cai / "app-moi").exists()
assert cn.tai(b, huy=lambda: True) is None

phat_hanh("1.1.0", mt="B")
assert cn.kiem_tra(cai, hien_tai="1.0.10", goc=goc).ca_bo_cai

phat_hanh("1.2.0", sai=True)
try:
    cn.tai(cn.kiem_tra(cai, hien_tai="1.0.10", goc=goc))
    raise SystemExit("Tệp sai mã kiểm tra mà vẫn nhận")
except cn.LoiCapNhat:
    pass

# Bản hỏng: quay lại bản cũ, không tự mời lại, kiểm tra tay thì vẫn thấy.
spec = importlib.util.spec_from_file_location("kd", KHO / "khoi-dong.py")
kd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kd)
phat_hanh("1.3.0", main="import khong_co_module_nay\n")
cn.dat_ban_moi(cn.tai(cn.kiem_tra(cai, hien_tai="1.0.10", goc=goc)), cai)
kd.GOC, kd.APP, kd.MOI, kd.CU = cai, cai / "app", cai / "app-moi", cai / "app-cu"
assert kd.thay_ban_moi()
kd.quay_lai()
assert mo() == "1.0.10"
assert cn.kiem_tra(cai, hien_tai="1.0.10", goc=goc) is None
assert cn.kiem_tra(cai, tay=True, hien_tai="1.0.10", goc=goc).phien_ban == "1.3.0"

# Mất điện giữa hai lần đổi tên.
(cai / "app").rename(cai / "app-cu")
assert mo() == "1.0.10"

shutil.rmtree(tam, ignore_errors=True)
print("Cập nhật: đạt")
