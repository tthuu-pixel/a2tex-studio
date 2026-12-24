"""Khác biệt giữa TeX Live và MiKTeX khi gọi pdflatex."""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Iterable, List, Optional

from studio.config import KHONG_HIEN_CONSOLE


@lru_cache(maxsize=8)
def _la_miktex(tep: str) -> bool:
    if "miktex" in tep.lower():
        return True
    try:
        r = subprocess.run([tep, "--version"], creationflags=KHONG_HIEN_CONSOLE, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b"MiKTeX" in r.stdout


def la_miktex(lenh: str) -> bool:
    tep = shutil.which(lenh)
    return bool(tep) and _la_miktex(tep)


def tham_so(lenh: str, fmt: Optional[Path] = None) -> List[str]:
    """Phần đầu dòng lệnh pdflatex. MiKTeX không đọc TEXFORMATS và max_print_line trong biến môi trường."""
    if la_miktex(lenh):
        return [lenh, "--max-print-line=2000", *([f"-undump={fmt.as_posix()}"] if fmt else [])]
    return [lenh, *([f"-fmt={fmt.stem}"] if fmt else [])]


def moi_truong(fmt: Optional[Path] = None, tim: Iterable[object] = ()) -> dict:
    """Biến môi trường cho pdflatex. tim: các thư mục tìm tệp .tex trước thư mục của TeX."""
    env = os.environ.copy()
    env["TEXINPUTS"] = os.pathsep.join([*(str(d) for d in tim), ""]) + env.get("TEXINPUTS", "")
    if fmt:
        env["TEXFORMATS"] = str(fmt.parent) + os.pathsep + env.get("TEXFORMATS", "")
    env["max_print_line"] = "2000"  # TeX không ngắt đôi đường dẫn dài trong log
    return env
