"""Tự cập nhật từ GitHub Releases (phần xử lý, không dính giao diện).

Mỗi bản phát hành có ba tệp:
  latest.json                      số phiên bản, ghi chú, kích thước và SHA-256 của hai tệp dưới
  A2Tex-Studio-app-<ver>.zip       chỉ có mã của app, vài trăm KB
  A2Tex-Studio-Setup-<ver>.exe     bộ cài đầy đủ (kèm Python và PySide6)

Máy đã cài mà môi trường (Python + PySide6) không đổi thì chỉ tải tệp zip. Zip được giải nén
sang app-moi/, lần mở app sau khoi-dong.py đổi app-moi/ thành app/.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from studio import __version__

KHO = "tthuu-pixel/a2tex-studio"
GOC = f"https://github.com/{KHO}/releases"
TRANG_TAI = f"{GOC}/latest"


class LoiCapNhat(Exception):
    pass


@dataclass
class BanMoi:
    phien_ban: str
    ghi_chu: str
    ca_bo_cai: bool  # True: phải tải bộ cài đầy đủ
    ten: str
    kich_thuoc: int
    sha256: str
    url: str


def thu_muc_cai() -> Optional[Path]:
    """Thư mục cài đặt, hoặc None khi chạy từ mã nguồn."""
    d = os.environ.get("A2TEX_CAI_DAT")
    return Path(d) if d else None


def so_phien_ban(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in s.strip().lstrip("v").split("."))


def _mo(url: str, timeout: int):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": f"A2Tex-Studio/{__version__}"}), timeout=timeout
    )


def _moi_truong(cai: Path) -> str:
    try:
        return json.loads((cai / "moi-truong.json").read_text(encoding="utf-8"))["ma"]
    except (OSError, ValueError, KeyError):
        return ""


def kiem_tra(cai: Path, tay: bool = False, hien_tai: str = __version__, goc: str = GOC) -> Optional[BanMoi]:
    """Trả về bản mới hơn, hoặc None. tay=False thì bỏ qua bản từng bị lỗi khi mở."""
    try:
        with _mo(f"{goc}/latest/download/latest.json", 15) as r:
            d = json.loads(r.read().decode("utf-8"))
        ver = d["phien_ban"]
        if so_phien_ban(ver) <= so_phien_ban(hien_tai):
            return None
        loi = cai / "ban-loi.txt"
        if not tay and loi.is_file() and loi.read_text(encoding="utf-8").strip() == ver:
            return None
        ca_bo = d["moi_truong"] != _moi_truong(cai)
        t = d["bo_cai"] if ca_bo else d["app"]
        return BanMoi(ver, d.get("ghi_chu", ""), ca_bo, t["ten"], int(t["kich_thuoc"]), t["sha256"],
                      f"{goc}/download/v{ver}/{t['ten']}")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise LoiCapNhat(f"Không kiểm tra được bản mới: {e}") from e


def tai(ban: BanMoi, tien: Callable[[int], None] = lambda _: None,
        huy: Callable[[], bool] = lambda: False) -> Optional[Path]:
    """Tải tệp về thư mục tạm và đối chiếu SHA-256. Trả về None nếu người dùng hủy."""
    d = Path(tempfile.mkdtemp(prefix="a2tex-cap-nhat-"))
    dich, bam, da = d / Path(ban.ten).name, hashlib.sha256(), 0
    try:
        with _mo(ban.url, 30) as r, open(dich, "wb") as f:
            while khoi := r.read(1 << 18):
                if huy():
                    f.close()
                    shutil.rmtree(d, ignore_errors=True)
                    return None
                f.write(khoi)
                bam.update(khoi)
                da += len(khoi)
                tien(min(100, da * 100 // max(1, ban.kich_thuoc)))
    except OSError as e:
        shutil.rmtree(d, ignore_errors=True)
        raise LoiCapNhat(f"Tải bị gián đoạn: {e}") from e
    if bam.hexdigest() != ban.sha256:
        shutil.rmtree(d, ignore_errors=True)
        raise LoiCapNhat("Tệp tải về không khớp mã kiểm tra, đã bỏ. Hãy thử lại.")
    return dich


def dat_ban_moi(tep_zip: Path, cai: Path) -> None:
    """Giải nén zip thành app-moi/. Đổi tên ở bước cuối nên không bao giờ có app-moi/ dở dang."""
    tam, moi = cai / "app-tam", cai / "app-moi"
    try:
        shutil.rmtree(tam, ignore_errors=True)
        with zipfile.ZipFile(tep_zip) as z:
            z.extractall(tam)
        if not (tam / "main.py").is_file():
            raise LoiCapNhat("Gói cập nhật thiếu main.py.")
        if moi.exists():
            shutil.rmtree(moi)
        tam.rename(moi)
    except (OSError, zipfile.BadZipFile) as e:
        raise LoiCapNhat(f"Không ghi được bản mới: {e}") from e
    finally:
        shutil.rmtree(tep_zip.parent, ignore_errors=True)
