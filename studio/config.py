"""Application paths, persistent JSON settings, and default configuration."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from functools import lru_cache
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_LATEX_ROOT = ""
# App không có console: thiếu cờ này thì mỗi lần gọi pdflatex nháy một cửa sổ đen.
KHONG_HIEN_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULT_TXS_PROFILE = ""
DEFAULT_EXTERNAL_PDF_VIEWER = ""


def get_app_data_dir() -> Path:
    """Bản cài đặt: %APPDATA%\\A2Tex-Studio-Public (cập nhật không đụng tới). Chạy từ mã nguồn: data/."""
    if os.environ.get("A2TEX_CAI_DAT"):
        d = Path(os.environ.get("APPDATA", Path.home())) / "A2Tex-Studio-Public"
    else:
        d = Path(__file__).resolve().parent.parent / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_local_cache_dir() -> Path:
    d = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "A2Tex-Studio-Public"
    if not str(d).isascii():
        d = _thu_muc_khong_dau(str(d)) or d
    d.mkdir(parents=True, exist_ok=True)
    return d


@lru_cache(maxsize=2)
def _thu_muc_khong_dau(goc: str) -> Optional[Path]:
    """Tên tài khoản Windows có dấu ("Nguyễn Ấn"): pdflatex không nạp được .fmt, synctex không mở được PDF
    ở đường dẫn đó. Dùng một thư mục trong ProgramData, chỉ tài khoản này đọc được."""
    d = Path(os.environ.get("ProgramData") or tempfile.gettempdir()) / "A2Tex-Studio" / hashlib.sha1(goc.encode()).hexdigest()[:12]
    try:
        moi = not d.is_dir()
        d.mkdir(parents=True, exist_ok=True)
        if moi and os.name == "nt":
            ten = f"{os.environ.get('USERDOMAIN', '.')}\\{os.environ['USERNAME']}"
            subprocess.run(["icacls", str(d), "/inheritance:r", "/grant:r", f"{ten}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                           creationflags=KHONG_HIEN_CONSOLE, capture_output=True, timeout=20, check=True)
        (d / "thu.tmp").write_bytes(b"")
        (d / "thu.tmp").unlink()
        return d if str(d).isascii() else None
    except (OSError, KeyError, subprocess.SubprocessError):
        return None


def get_fmt_cache_dir() -> Path:
    d = get_local_cache_dir() / "fmt"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_build_cache_dir() -> Path:
    d = get_local_cache_dir() / "build"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_tikz_thumb_dir() -> Path:
    d = get_local_cache_dir() / "tikz_thumbs"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class AppSettings:
    latex_root: str = DEFAULT_LATEX_ROOT
    pdflatex_cmd: str = "pdflatex"
    synctex_cmd: str = "synctex"
    external_pdf_viewer: str = DEFAULT_EXTERNAL_PDF_VIEWER
    txs_profile_path: str = DEFAULT_TXS_PROFILE
    tikzset_path: str = ""
    editor_font_family: str = "Consolas"
    editor_font_size: int = 11
    tab_width: int = 4
    word_wrap: bool = True
    live_preview: bool = False
    live_preview_delay_ms: int = 900
    compile_mode: str = "turbo"  # turbo | fast | release
    compile_scope: str = "subfile"  # subfile | question | main
    use_fmt_cache: bool = True
    sync_pdf_to_source_dir: bool = False
    active_main_id: str = ""
    open_files: List[str] = field(default_factory=list)
    active_file: str = ""
    recent_files: List[str] = field(default_factory=list)
    window_geometry: str = ""
    splitter_sizes: List[int] = field(default_factory=lambda: [820, 680])
    editor_vsplitter_sizes: List[int] = field(default_factory=lambda: [620, 180])

    @classmethod
    def settings_path(cls) -> Path:
        return get_app_data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "AppSettings":
        path = cls.settings_path()
        if not path.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            raw: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            valid = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in raw.items() if k in valid}
            return cls(**filtered)
        except Exception:
            return cls()

    def save(self) -> None:
        path = self.settings_path()
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add_recent_file(self, filepath: str) -> None:
        norm = os.path.normpath(filepath)
        if norm in self.recent_files:
            self.recent_files.remove(norm)
        self.recent_files.insert(0, norm)
        self.recent_files = self.recent_files[:20]
