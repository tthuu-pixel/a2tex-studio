"""Turbo LaTeX compiler: .fmt precompilation, shadow build outside OneDrive, and smart passes."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Tuple

from PySide6.QtCore import QThread, Signal

from studio.config import KHONG_HIEN_CONSOLE, get_build_cache_dir
from studio.core.fmt_manager import FmtManager, extract_preamble_split
from studio.core.log_parser import ParsedLog, parse_latex_log
from studio.core.main_vault import MainProfile


@dataclass
class CompileRequest:
    source_file: str
    source_text: str = ""
    cursor_line: int = 1
    main_profile: Optional[MainProfile] = None
    compile_mode: str = "turbo"  # turbo | fast | release
    compile_scope: str = "subfile"  # subfile | question | main
    use_fmt_cache: bool = True
    sync_pdf_to_source_dir: bool = False
    pdflatex_cmd: str = "pdflatex"


@dataclass
class CompileResult:
    ok: bool
    pdf_path: Optional[str]
    tex_working_dir: str
    elapsed_sec: float
    passes: int
    used_fmt: bool
    parsed_log: ParsedLog = field(default_factory=ParsedLog)
    raw_log: str = ""
    messages: list[str] = field(default_factory=list)


def extract_current_question_block(text: str, cursor_line: int) -> Optional[str]:
    """Extract the \\begin{ex|bt|vd}...\\end{ex|bt|vd} block surrounding cursor_line (1-indexed)."""
    lines = text.splitlines()
    if not lines:
        return None
    idx = max(0, min(len(lines) - 1, cursor_line - 1))
    begin_re = re.compile(r"\\begin\{(ex|bt|vd)\}")
    end_re = re.compile(r"\\end\{(ex|bt|vd)\}")

    start = None
    env_name = None
    for i in range(idx, -1, -1):
        m = begin_re.search(lines[i])
        if m:
            start = i
            env_name = m.group(1)
            break
        if i < idx and end_re.search(lines[i]):
            break
    if start is None or env_name is None:
        return None

    end_pat = re.compile(rf"\\end\{{{env_name}\}}")
    end = None
    for j in range(start, len(lines)):
        if end_pat.search(lines[j]):
            end = j
            break
    if end is None:
        return None
    return "\n".join(lines[start : end + 1])


def _rel_tex_path(target: Path, root: Path) -> str:
    try:
        rel = os.path.relpath(str(target), str(root)).replace("\\", "/")
    except ValueError:
        rel = str(target).replace("\\", "/")
    if rel.endswith(".tex"):
        rel = rel[:-4]
    return rel


class TurboCompiler:
    """High-speed pdflatex orchestrator with .fmt caching and out-of-OneDrive shadow builds."""

    def __init__(self, pdflatex_cmd: str = "pdflatex") -> None:
        self.pdflatex_cmd = pdflatex_cmd
        self.fmt_mgr = FmtManager(pdflatex_cmd=pdflatex_cmd)

    def _run_pdflatex(
        self,
        tex_path: Path,
        cwd: Path,
        out_dir: Path,
        fmt_path: Optional[Path] = None,
        draft: bool = False,
        synctex: bool = True,
    ) -> Tuple[int, str]:
        cmd = [self.pdflatex_cmd]
        if fmt_path is not None:
            cmd.append(f"-fmt={fmt_path.stem}")
        cmd.extend(
            [
                "-interaction=nonstopmode",
                f"-synctex={'1' if synctex else '0'}",
                f"-output-directory={out_dir}",
            ]
        )
        if draft:
            cmd.append("-draftmode")
        cmd.append(str(tex_path))

        env = os.environ.copy()
        fmt_dir = str(fmt_path.parent) if fmt_path else ""
        env["TEXINPUTS"] = f"{cwd};{out_dir};{fmt_dir};" + env.get("TEXINPUTS", "")
        env["TEXFORMATS"] = f"{fmt_dir};" + env.get("TEXFORMATS", "")

        proc = subprocess.run(
            cmd,
            creationflags=KHONG_HIEN_CONSOLE,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=180,
        )
        return proc.returncode, proc.stdout

    def compile(
        self,
        req: CompileRequest,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> CompileResult:
        t0 = time.perf_counter()
        messages: list[str] = []

        def emit(msg: str) -> None:
            messages.append(msg)
            if on_log:
                on_log(msg)

        src_path = Path(req.source_file).resolve() if req.source_file else None
        profile = req.main_profile

        # Determine working directory and build scope
        if profile and profile.exists:
            root_dir = Path(profile.root_dir).resolve()
        elif src_path and src_path.parent.is_dir():
            root_dir = src_path.parent
        else:
            return CompileResult(
                False, None, "", 0.0, 0, False, messages=["Không xác định được file nguồn để biên dịch."]
            )

        # Create isolated shadow build directory
        job_key_raw = f"{profile.id if profile else 'standalone'}|{src_path}|{req.compile_scope}"
        job_hash = hashlib.sha1(job_key_raw.encode("utf-8")).hexdigest()[:12]
        out_dir = get_build_cache_dir() / job_hash
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ans").mkdir(exist_ok=True)

        # Decide whether to use .fmt precompiled format
        used_fmt = False
        fmt_path: Optional[Path] = None
        post_preamble = ""
        use_fmt = (
            req.use_fmt_cache
            and profile is not None
            and profile.exists
            and req.compile_mode in ("turbo", "fast")
        )

        if use_fmt and profile is not None:
            fmt_res = self.fmt_mgr.ensure_main_fmt(profile, on_log=emit)
            emit(f"[FMT] {fmt_res.message}")
            if fmt_res.ok and fmt_res.fmt_path is not None:
                used_fmt = True
                fmt_path = fmt_res.fmt_path
                post_preamble = fmt_res.post_preamble

        # Prepare runner .tex file
        if req.compile_scope == "main" and profile and profile.exists and not used_fmt:
            runner_tex = Path(profile.path)
        else:
            runner_tex = out_dir / "a2tex_runner.tex"
            body = self._build_runner_source(
                req=req,
                src_path=src_path,
                root_dir=root_dir,
                used_fmt=used_fmt,
                post_preamble=post_preamble,
            )
            runner_tex.write_text(body, encoding="utf-8")

        # Pass 1
        mode_label = {"turbo": "Siêu tốc", "fast": "Nhanh (Chuẩn)", "release": "Xuất bản"}.get(
            req.compile_mode, req.compile_mode
        )
        emit(
            f"[Build] Chế độ: {mode_label} | Phạm vi: {req.compile_scope} | "
            f"FMT: {'BẬT' if used_fmt else 'TẮT'} | Cache: {out_dir}"
        )

        rc1, out1 = self._run_pdflatex(
            runner_tex,
            cwd=root_dir,
            out_dir=out_dir,
            fmt_path=fmt_path,
            draft=False,
            synctex=True,
        )
        passes = 1
        log_file = out_dir / f"{runner_tex.stem}.log"
        log_text = log_file.read_text(encoding="utf-8", errors="replace") if log_file.is_file() else out1
        parsed = parse_latex_log(log_text, root_dir=str(root_dir))

        # Smart Pass 2 (only in fast/release when log asks for rerun)
        if req.compile_mode != "turbo" and parsed.error_count == 0 and parsed.needs_rerun:
            emit("[Build] Phát hiện cần Pass 2 (bảng đáp án / tham chiếu trang), đang chạy Pass 2...")
            rc2, out2 = self._run_pdflatex(
                runner_tex,
                cwd=root_dir,
                out_dir=out_dir,
                fmt_path=fmt_path,
                draft=False,
                synctex=True,
            )
            passes = 2
            rc1 = rc2
            log_text = log_file.read_text(encoding="utf-8", errors="replace") if log_file.is_file() else out2
            parsed = parse_latex_log(log_text, root_dir=str(root_dir))

        pdf_file = out_dir / f"{runner_tex.stem}.pdf"
        ok = pdf_file.is_file() and pdf_file.stat().st_size > 0
        final_pdf = str(pdf_file) if ok else None

        # Optionally copy PDF back next to source/main file
        if ok and req.sync_pdf_to_source_dir and src_path is not None:
            dest_pdf = src_path.with_suffix(".pdf")
            try:
                shutil.copy2(pdf_file, dest_pdf)
                emit(f"[Export] Đã sao chép PDF về: {dest_pdf}")
            except OSError as exc:
                emit(f"[Export] Không thể chép PDF về thư mục nguồn (file đang mở?): {exc}")

        elapsed = time.perf_counter() - t0
        status_txt = "THÀNH CÔNG" if ok else f"LỖI (rc={rc1})"
        emit(
            f"[Done] {status_txt} trong {elapsed:.2f}s | {passes} pass | "
            f"{parsed.page_count} trang | {parsed.error_count} lỗi, {parsed.warning_count} cảnh báo."
        )

        return CompileResult(
            ok=ok,
            pdf_path=final_pdf,
            tex_working_dir=str(root_dir),
            elapsed_sec=elapsed,
            passes=passes,
            used_fmt=used_fmt,
            parsed_log=parsed,
            raw_log=log_text,
            messages=messages,
        )

    def _build_runner_source(
        self,
        req: CompileRequest,
        src_path: Optional[Path],
        root_dir: Path,
        used_fmt: bool,
        post_preamble: str,
    ) -> str:
        profile = req.main_profile
        header_parts: list[str] = []

        if used_fmt:
            # Format already contains preamble; only run dynamic post-fmt lines
            if post_preamble.strip():
                header_parts.append(post_preamble)
        elif profile and profile.exists:
            dump_pre, post_pre, _ = extract_preamble_split(Path(profile.path))
            header_parts.append(dump_pre)
            if post_pre.strip():
                header_parts.append(post_pre)
        else:
            # Standalone fallback
            if src_path and src_path.is_file():
                return src_path.read_text(encoding="utf-8", errors="replace")
            return req.source_text

        header_parts.append("\\begin{document}")

        if req.compile_scope == "main" and profile and profile.exists:
            # Extract original document body of Main
            main_txt = Path(profile.path).read_text(encoding="utf-8", errors="replace")
            m1 = re.search(r"\\begin\{document\}", main_txt)
            m2 = re.search(r"\\end\{document\}", main_txt)
            if m1 and m2:
                header_parts.append(main_txt[m1.end() : m2.start()])
        elif req.compile_scope == "question":
            block = extract_current_question_block(req.source_text, req.cursor_line)
            if block:
                header_parts.append(block)
            elif src_path:
                header_parts.append(f"\\subfile{{{_rel_tex_path(src_path, root_dir)}}}")
        else:
            # subfile scope (default)
            if src_path:
                header_parts.append(f"\\subfile{{{_rel_tex_path(src_path, root_dir)}}}")

        header_parts.append("\\end{document}\n")
        return "\n".join(header_parts)


class CompileWorker(QThread):
    log_line = Signal(str)
    finished_result = Signal(object)

    def __init__(self, request: CompileRequest, parent=None) -> None:
        super().__init__(parent)
        self.request = request

    def run(self) -> None:
        compiler = TurboCompiler(pdflatex_cmd=self.request.pdflatex_cmd)
        res = compiler.compile(self.request, on_log=self.log_line.emit)
        self.finished_result.emit(res)
