"""Precompiled .fmt format manager with dependency SHA-256 caching."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from studio.config import KHONG_HIEN_CONSOLE, get_fmt_cache_dir
from studio.core.main_vault import MainProfile

# Lines in a Main preamble that should run AFTER format loading
_POST_FMT_PATTERNS = (
    re.compile(r"^\s*\\pdfmapfile\b"),
    re.compile(r"^\s*\\pgfpagesuselayout\b"),
)

_INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")


@dataclass
class FmtBuildResult:
    ok: bool
    fmt_path: Optional[Path]
    post_preamble: str
    elapsed_sec: float
    from_cache: bool
    message: str
    log_tail: str = ""


def extract_preamble_split(main_tex: Path) -> Tuple[str, str, List[Path]]:
    """Split a Main .tex preamble into (dumpable_preamble, post_fmt_preamble, dependency_files)."""
    text = main_tex.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\\begin\{document\}", text)
    preamble = text[: m.start()] if m else text

    dump_lines: List[str] = []
    post_lines: List[str] = []
    deps: List[Path] = [main_tex]
    root = main_tex.parent

    # Always keep \pdfmapfile{+hunglan.map} in post_preamble if hunglan.map exists
    if (root / "hunglan.map").is_file():
        post_lines.append(r"\pdfmapfile{+hunglan.map}")

    for raw_line in preamble.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("%"):
            continue
        if any(pat.search(raw_line) for pat in _POST_FMT_PATTERNS):
            post_lines.append(raw_line)
            continue
        # Track \input dependencies for hash invalidation
        for inc in _INPUT_RE.findall(raw_line):
            inc_clean = inc.strip()
            cand = root / (inc_clean if inc_clean.endswith(".tex") else f"{inc_clean}.tex")
            if cand.is_file():
                deps.append(cand)
        dump_lines.append(raw_line)

    # Also track ex_test.sty if present
    ex_sty = root / "ex_test.sty"
    if ex_sty.is_file():
        deps.append(ex_sty)

    return "\n".join(dump_lines), "\n".join(post_lines), deps


def _dau_vet_tex(lenh: str) -> str:
    """Nơi đặt và ngày của pdflatex: .fmt tạo bằng bản TeX khác thì không nạp được."""
    tep = shutil.which(lenh) or ""
    try:
        return f"{os.path.realpath(tep)}:{os.stat(tep).st_mtime_ns}" if tep else ""
    except OSError:
        return tep


def compute_deps_hash(dump_preamble: str, deps: List[Path], lenh: str) -> str:
    h = hashlib.sha256()
    h.update(_dau_vet_tex(lenh).encode("utf-8"))
    h.update(dump_preamble.encode("utf-8"))
    for p in sorted({d.resolve() for d in deps}):
        try:
            st = p.stat()
            h.update(f"{p.name}:{st.st_size}:{st.st_mtime_ns}".encode("utf-8"))
        except OSError:
            pass
    return h.hexdigest()[:16]


class FmtManager:
    """Builds and caches precompiled pdflatex .fmt files for Main profiles and TikZ preview."""

    def __init__(self, pdflatex_cmd: str = "pdflatex") -> None:
        self.pdflatex_cmd = pdflatex_cmd
        self.fmt_dir = get_fmt_cache_dir()
        self.meta_path = self.fmt_dir / "fmt_index.json"
        self._index: dict = self._load_index()

    def _load_index(self) -> dict:
        if self.meta_path.exists():
            try:
                return json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_index(self) -> None:
        self.meta_path.write_text(
            json.dumps(self._index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_status(self, profile: MainProfile) -> Tuple[str, Optional[Path]]:
        """Return (status_label, fmt_path_if_ready)."""
        if not profile.exists:
            return ("Thiếu file Main", None)
        dump_pre, _, deps = extract_preamble_split(Path(profile.path))
        dep_hash = compute_deps_hash(dump_pre, deps, self.pdflatex_cmd)
        job_name = f"main_{profile.id}_{dep_hash}"
        fmt_file = self.fmt_dir / f"{job_name}.fmt"
        if fmt_file.is_file():
            return ("Sẵn sàng (.fmt)", fmt_file)
        return ("Chưa tạo .fmt", None)

    def ensure_main_fmt(
        self,
        profile: MainProfile,
        force_rebuild: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> FmtBuildResult:
        t0 = time.perf_counter()
        main_path = Path(profile.path)
        if not main_path.is_file():
            return FmtBuildResult(
                False, None, "", 0.0, False, f"Không tìm thấy file Main: {main_path}"
            )

        dump_pre, post_pre, deps = extract_preamble_split(main_path)
        dep_hash = compute_deps_hash(dump_pre, deps, self.pdflatex_cmd)
        job_name = f"main_{profile.id}_{dep_hash}"
        fmt_file = self.fmt_dir / f"{job_name}.fmt"

        if fmt_file.is_file() and not force_rebuild:
            return FmtBuildResult(
                ok=True,
                fmt_path=fmt_file,
                post_preamble=post_pre,
                elapsed_sec=time.perf_counter() - t0,
                from_cache=True,
                message=f"Dùng .fmt cache ({fmt_file.name})",
            )

        # Clean older .fmt files for this profile_id
        for old in self.fmt_dir.glob(f"main_{profile.id}_*.fmt"):
            try:
                old.unlink()
            except OSError:
                pass

        dump_tex = self.fmt_dir / f"{job_name}_dump.tex"
        dump_source = (
            dump_pre
            + "\n\\makeatletter\n"
            + "\\@ifundefined{pdfoutput}{}{\\pdfoutput=1}\n"
            + "\\makeatother\n"
            + "\\dump\n"
        )
        dump_tex.write_text(dump_source, encoding="utf-8")

        if on_log:
            on_log(f"[FMT] Đang biên dịch trước preamble cho {profile.name} (chỉ chạy 1 lần)...")

        cmd = [
            self.pdflatex_cmd,
            "-ini",
            "-interaction=nonstopmode",
            f"-jobname={job_name}",
            f"-output-directory={self.fmt_dir}",
            "&pdflatex",
            f'"{dump_tex.as_posix()}"',  # thiếu ngoặc kép thì đường dẫn có khoảng trắng bị cắt đôi
        ]
        env = os.environ.copy()
        env["TEXINPUTS"] = os.pathsep.join((profile.root_dir, str(self.fmt_dir), "")) + env.get("TEXINPUTS", "")

        try:
            proc = subprocess.run(
                cmd,
                creationflags=KHONG_HIEN_CONSOLE,
                cwd=profile.root_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=120,
            )
        except Exception as exc:
            return FmtBuildResult(
                False, None, post_pre, time.perf_counter() - t0, False, f"Lỗi tạo .fmt: {exc}"
            )

        elapsed = time.perf_counter() - t0
        if fmt_file.is_file():
            self._index[profile.id] = {
                "hash": dep_hash,
                "fmt": str(fmt_file),
                "post_preamble": post_pre,
                "built_at": time.time(),
            }
            self._save_index()
            return FmtBuildResult(
                ok=True,
                fmt_path=fmt_file,
                post_preamble=post_pre,
                elapsed_sec=elapsed,
                from_cache=False,
                message=f"Đã tạo .fmt cho {profile.name} trong {elapsed:.2f}s",
            )

        tail = "\n".join(proc.stdout.splitlines()[-30:])
        return FmtBuildResult(
            ok=False,
            fmt_path=None,
            post_preamble=post_pre,
            elapsed_sec=elapsed,
            from_cache=False,
            message=f"Không tạo được .fmt (rc={proc.returncode}), sẽ dùng chế độ biên dịch chuẩn.",
            log_tail=tail,
        )

    def ensure_tikz_preview_fmt(
        self,
        latex_root: str = "",
        tikzset_file_path: str = "",
        force_rebuild: bool = False,
    ) -> Tuple[bool, Optional[Path], str]:
        """Build a lightweight .fmt specifically for instant TikZ / tikzset preview."""
        root = Path(latex_root) if latex_root else self.fmt_dir
        tikzset_file = Path(tikzset_file_path) if tikzset_file_path else None
        deps = [tikzset_file] if (tikzset_file and tikzset_file.is_file()) else []
        preamble_lines = [
            r"\documentclass[tikz,border=4pt]{standalone}",
            r"\usepackage[utf8]{vietnam}",
            r"\usepackage{amsmath,amssymb,mathtools}",
            r"\usepackage{xcolor}",
            r"\usepackage{tikz}",
            r"\usepackage{tikz-3dplot}",
            r"\usepackage{tkz-euclide}",
            r"\usepackage{tkz-tab}",
            r"\usepackage{pgfplots}",
            r"\pgfplotsset{compat=1.18}",
            r"\usepackage{pgf-pie}",
            r"\usepackage{fontawesome,pifont}",
            r"\usetikzlibrary{calc,intersections,shapes.geometric,arrows,arrows.meta,patterns,patterns.meta,fadings,shadows,backgrounds,decorations.shapes,decorations.markings,positioning,decorations.text,decorations.pathmorphing,angles,quotes}",
        ]
        if tikzset_file and tikzset_file.is_file():
            preamble_lines.append(f"\\input{{{str(tikzset_file).replace(chr(92), '/')}}}")

        preamble = "\n".join(preamble_lines)
        dep_hash = compute_deps_hash(preamble, deps, self.pdflatex_cmd)
        job_name = f"tikz_preview_{dep_hash}"
        fmt_file = self.fmt_dir / f"{job_name}.fmt"

        if fmt_file.is_file() and not force_rebuild:
            return True, fmt_file, "Dùng tikz_preview.fmt cache"

        for old in self.fmt_dir.glob("tikz_preview_*.fmt"):
            try:
                old.unlink()
            except OSError:
                pass

        dump_tex = self.fmt_dir / f"{job_name}_dump.tex"
        dump_tex.write_text(preamble + "\n\\dump\n", encoding="utf-8")

        cmd = [
            self.pdflatex_cmd,
            "-ini",
            "-interaction=nonstopmode",
            f"-jobname={job_name}",
            f"-output-directory={self.fmt_dir}",
            "&pdflatex",
            f'"{dump_tex.as_posix()}"',  # thiếu ngoặc kép thì đường dẫn có khoảng trắng bị cắt đôi
        ]
        try:
            subprocess.run(
                cmd,
                creationflags=KHONG_HIEN_CONSOLE,
                cwd=str(root) if root.is_dir() else str(self.fmt_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
        except Exception as exc:
            return False, None, str(exc)

        if fmt_file.is_file():
            return True, fmt_file, f"Đã tạo {fmt_file.name}"
        return False, None, "Không tạo được tikz_preview.fmt"
