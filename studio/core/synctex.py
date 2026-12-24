"""Bidirectional SyncTeX integration using TeX Live synctex.exe."""

from __future__ import annotations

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


class SyncTexEngine:
    def __init__(self, synctex_cmd: str = "synctex") -> None:
        self.synctex_cmd = synctex_cmd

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
                cwd=cwd or str(Path(pdf_file).parent),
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
        self,
        pdf_file: str,
        page: int,
        x_pt: float,
        y_pt: float,
        root_dir: str = "",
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
                cwd=root_dir or str(Path(pdf_file).parent),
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
