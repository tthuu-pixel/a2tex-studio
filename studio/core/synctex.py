"""Bidirectional SyncTeX integration using TeX Live synctex.exe."""

from __future__ import annotations

import gzip
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from studio.config import KHONG_HIEN_CONSOLE


@dataclass
class ForwardSyncTarget:
    page: int  # 1-indexed
    x: float
    y: float
    width: float
    height: float


@dataclass
class InverseSyncTarget:
    file_path: str
    line: int
    column: int


_NUM_FIELD = {
    "Page": re.compile(r"^Page:(\d+)"),
    "x": re.compile(r"^x:([-\d.]+)"),
    "y": re.compile(r"^y:([-\d.]+)"),
    "W": re.compile(r"^W:([-\d.]+)"),
    "H": re.compile(r"^H:([-\d.]+)"),
}


_DIEM_RE = re.compile(r"^[xgk$h(](\d+),(\d+):(-?\d+),(-?\d+)", re.M)


class SyncTexEngine:
    def __init__(self, synctex_cmd: str = "synctex") -> None:
        self.synctex_cmd = synctex_cmd
        self._da_doc: tuple = (None, "")

    def forward_search(
        self,
        tex_file: str,
        line: int,
        column: int,
        pdf_file: str,
        cwd: Optional[str] = None,
    ) -> Optional[ForwardSyncTarget]:
        if not pdf_file or not Path(pdf_file).is_file():
            return None
        tex_arg = tex_file.replace("\\", "/")
        cmd = [
            self.synctex_cmd,
            "view",
            "-i",
            f"{max(1, line)}:{max(0, column)}:{tex_arg}",
            "-o",
            pdf_file,
        ]
        try:
            proc = subprocess.run(
                cmd,
                creationflags=KHONG_HIEN_CONSOLE,
                cwd=str(Path(pdf_file).parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
        except Exception:
            return None

        page = 0
        x = y = w = h = 0.0
        for raw in proc.stdout.splitlines():
            s = raw.strip()
            if page == 0:
                m = _NUM_FIELD["Page"].match(s)
                if m:
                    page = int(m.group(1))
            elif m := _NUM_FIELD["x"].match(s):
                x = float(m.group(1))
            elif m := _NUM_FIELD["y"].match(s):
                y = float(m.group(1))
            elif m := _NUM_FIELD["W"].match(s):
                w = float(m.group(1))
            elif m := _NUM_FIELD["H"].match(s):
                h = float(m.group(1))
                break
        if page > 0:
            return ForwardSyncTarget(page=page, x=x, y=y, width=w, height=h)
        return None

    def inverse_search(
        self, pdf_file: str, page: int, x_pt: float, y_pt: float, root_dir: str = "", dang_mo: str = ""
    ) -> Optional[InverseSyncTarget]:
        """Trang có logo chìm hay khung vẽ phủ kín thì synctex trả về tệp vẽ logo hoặc \\end{document}.
        Khi kết quả không thuộc tệp đang mở thì tự tìm trong .synctex.gz chữ của tệp đó sát chỗ bấm."""
        dau = self._tra(pdf_file, page, x_pt, y_pt, root_dir)
        if not dang_mo or (dau and self._cung(dau.file_path, dang_mo)):
            return dau
        try:
            dong = self._tim_gan(pdf_file, page, x_pt, y_pt, root_dir, dang_mo)
        except (OSError, ValueError, EOFError):
            dong = 0
        return InverseSyncTarget(os.path.normpath(dang_mo), dong, 0) if dong else dau

    @staticmethod
    def _cung(a: str, b: str) -> bool:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))

    def _tim_gan(self, pdf_file: str, page: int, x: float, y: float, root_dir: str, tep: str) -> int:
        """Dòng của tep có chữ gần (x, y) nhất trên trang, lệch dọc tối đa 15 pt. Không có thì 0."""
        goc = Path(pdf_file).with_suffix(".synctex.gz")
        khoa = (str(goc), goc.stat().st_mtime_ns)
        if self._da_doc[0] != khoa:
            self._da_doc = (khoa, gzip.decompress(goc.read_bytes()).decode("utf-8", "replace"))
        nd = self._da_doc[1]
        the = {
            m[1]
            for m in re.finditer(r"^Input:(\d+):(.+)$", nd, re.M)
            if self._cung(os.path.join(root_dir, m[2].strip()), tep)
        }
        don_vi = re.search(r"^Unit:(\d+)", nd, re.M)
        dau = re.search(rf"^\{{{page}$", nd, re.M)
        if not the or not don_vi or not dau:
            return 0
        cuoi = nd.find(f"\n}}{page}\n", dau.end())
        k = int(don_vi[1]) / 65781.76  # đơn vị trong tệp -> pt của PDF
        tot = (15.0, 0.0, 0)
        for m in _DIEM_RE.finditer(nd, dau.end(), cuoi if cuoi > 0 else len(nd)):
            if m[1] in the:
                duoi = int(m[4]) * k  # đường chân chữ: chữ nằm phía trên
                d = max(0.0, duoi - 9 - y, y - duoi - 3)
                tot = min(tot, (d, abs(int(m[3]) * k - x), int(m[2])))
        return tot[2]

    def _tra(
        self, pdf_file: str, page: int, x_pt: float, y_pt: float, root_dir: str
    ) -> Optional[InverseSyncTarget]:
        if not pdf_file or not Path(pdf_file).is_file():
            return None
        cmd = [
            self.synctex_cmd,
            "edit",
            "-o",
            f"{max(1, page)}:{x_pt:.2f}:{y_pt:.2f}:{pdf_file}",
        ]
        try:
            proc = subprocess.run(
                cmd,
                creationflags=KHONG_HIEN_CONSOLE,
                cwd=str(Path(pdf_file).parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
            )
        except Exception:
            return None

        in_file = ""
        line = 1
        col = 0
        for raw in proc.stdout.splitlines():
            s = raw.strip()
            if s.startswith("Input:"):
                in_file = s[6:].strip()
            elif s.startswith("Line:"):
                try:
                    line = int(s[5:].strip())
                except ValueError:
                    pass
            elif s.startswith("Column:"):
                try:
                    col = max(0, int(s[7:].strip()))
                except ValueError:
                    pass
                break

        if not in_file:
            return None
        # Normalize relative ./ paths returned by synctex
        in_file = in_file.replace("/./", "/").replace("\\.\\", "\\")
        p = Path(in_file)
        if not p.is_absolute() and root_dir:
            p = Path(root_dir) / p
        return InverseSyncTarget(file_path=os.path.normpath(str(p)), line=line, column=col)
