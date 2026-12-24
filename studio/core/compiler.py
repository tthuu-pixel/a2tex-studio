"""Turbo LaTeX compiler: .fmt precompilation, shadow build outside OneDrive, and smart passes."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Optional, Tuple

from PySide6.QtCore import QThread, Signal

from studio.config import KHONG_HIEN_CONSOLE, get_build_cache_dir
from studio.core.fmt_manager import FmtManager, extract_preamble_split
from studio.core.log_parser import ParsedLog, parse_latex_log
from studio.core.main_vault import MainProfile, _make_profile_id

TEN_TAM = "a2tex_runner"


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
    vi_tri: Optional["ViTriNguon"] = None


@dataclass
class ViTriNguon:
    """Tệp chạy tạm chép nội dung từ tệp gốc: đổi số dòng qua lại giữa hai tệp."""

    tam: str  # tệp chạy tạm
    goc: str  # tệp người dùng đang soạn ("" nếu tệp tạm chỉ có \\subfile)
    dong_tam: int = 0  # dòng dong_tam của tệp tạm ứng với dòng dong_goc của tệp gốc
    dong_goc: int = 0
    so_dong: int = 0

    @staticmethod
    def _cung(a: str, b: str) -> bool:
        return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))

    def ve_goc(self, tep: str, dong: int) -> Tuple[str, int]:
        """Tệp tạm -> tệp gốc. Trả về ("", 0) nếu dòng đó không có trong tệp gốc."""
        if not self._cung(tep, self.tam):
            return tep, dong
        k = dong - self.dong_tam
        return (self.goc, self.dong_goc + k) if self.goc and 0 <= k < self.so_dong else ("", 0)

    def ve_tam(self, tep: str, dong: int) -> Tuple[str, int]:
        k = dong - self.dong_goc
        return (self.tam, self.dong_tam + k) if self._cung(tep, self.goc) and 0 <= k < self.so_dong else (tep, dong)


_MT_RE = re.compile(r"\\(begin|end)\s*\{([^{}]+)\}")
_CAU = {"ex", "bt", "vd"}


def extract_current_question_block(text: str, cursor_line: int) -> Optional[Tuple[int, str]]:
    """Khối chứa con trỏ, trả về (dòng đầu, nội dung).

    Trong ex, bt, vd thì lấy câu đó. Ngoài ra lấy môi trường ngoài cùng bao con trỏ
    (dang, tomtat, luuy, dn, tikzpicture...). Không đọc \\begin, \\end nằm sau dấu %.
    """
    mo: list[Tuple[str, int, int]] = []  # (tên, dòng, vị trí) các môi trường chưa đóng
    bao: list[Tuple[str, int, int, int]] = []  # (tên, dòng đầu, từ, đến), trong trước ngoài sau
    vt = 0
    for so, dong in enumerate(text.split("\n"), 1):
        ma = re.split(r"(?<!\\)(?:\\\\)*%", dong, maxsplit=1)[0]
        for m in _MT_RE.finditer(ma):
            ten = m[2].strip()
            if m[1] == "begin":
                mo.append((ten, so, vt + m.start()))
            elif any(x[0] == ten for x in mo):
                while mo[-1][0] != ten:  # bỏ qua \\begin quên đóng
                    mo.pop()
                _, dau, tu = mo.pop()
                if dau <= cursor_line <= so and ten != "document":
                    bao.append((ten, dau, tu, vt + m.end()))
        vt += len(dong) + 1
    if not bao:
        return None
    _, dau, tu, den = next((b for b in bao if b[0] in _CAU), bao[-1])
    return dau, text[tu:den]


def _rel_tex_path(target: Path, root: Path) -> str:
    try:
        rel = os.path.relpath(str(target), str(root)).replace("\\", "/")
    except ValueError:
        rel = str(target).replace("\\", "/")
    if rel.endswith(".tex"):
        rel = rel[:-4]
    return rel


_LOP_RE = re.compile(r"^[^%\n]*?\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", re.M)


def _chon_cach_dich(req: CompileRequest) -> CompileRequest:
    """Khớp Main và phạm vi với tệp đang mở."""
    src, prof = req.source_file, req.main_profile
    if not src or not (prof and prof.exists):
        prof = None if not (prof and prof.exists) else prof
    elif os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(prof.path)):
        return req if req.compile_scope == "question" else replace(req, compile_scope="main")
    m = _LOP_RE.search(req.source_text)
    if m and m[1].strip() != "subfiles":  # tài liệu có \\documentclass riêng: không dùng Main đang chọn
        prof = None
        if req.compile_scope == "question" and src:
            p = Path(src).resolve()
            prof = MainProfile(id=_make_profile_id(str(p)), name=p.stem, path=str(p), root_dir=str(p.parent))
    return replace(req, main_profile=prof)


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
                "-file-line-error",
                f"-jobname={TEN_TAM}",
                f"-synctex={'1' if synctex else '0'}",
                f"-output-directory={out_dir}",
            ]
        )
        if draft:
            cmd.append("-draftmode")
        cmd.append(str(tex_path))

        env = os.environ.copy()
        fmt_dir = str(fmt_path.parent) if fmt_path else ""
        env["TEXINPUTS"] = os.pathsep.join((str(cwd), str(out_dir), fmt_dir, "")) + env.get("TEXINPUTS", "")
        env["TEXFORMATS"] = fmt_dir + os.pathsep + env.get("TEXFORMATS", "")
        env["max_print_line"] = "2000"  # TeX không ngắt đôi đường dẫn dài trong log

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

        req = _chon_cach_dich(req)
        src_path = Path(req.source_file).resolve() if req.source_file else None
        profile = req.main_profile

        # Determine working directory and build scope
        if profile and profile.exists:
            root_dir = Path(profile.root_dir).resolve()
        elif src_path and src_path.parent.is_dir():
            root_dir = src_path.parent
        else:
            emit("[Build] Không xác định được file nguồn để biên dịch.")
            return CompileResult(False, None, "", 0.0, 0, False, messages=messages)

        # Create isolated shadow build directory
        job_key_raw = f"{profile.id if profile else 'standalone'}|{src_path}|{req.compile_scope}"
        job_hash = hashlib.sha1(job_key_raw.encode("utf-8")).hexdigest()[:12]
        out_dir = get_build_cache_dir() / job_hash
        out_dir.mkdir(parents=True, exist_ok=True)
        # TeX không tự tạo thư mục khi ghi ans/..., ansbook/... hay \include{data/...}
        for ten in {"ans", "ansbook", *(d.name for d in root_dir.iterdir() if d.is_dir() and d.name[0] != ".")}:
            (out_dir / ten).mkdir(exist_ok=True)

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
        vi_tri: Optional[ViTriNguon] = None
        if req.compile_scope == "main" and profile and profile.exists and not used_fmt:
            runner_tex = Path(profile.path)
        elif not (profile and profile.exists):
            runner_tex = src_path  # biên dịch thẳng tệp đang mở để SyncTeX và số dòng lỗi trỏ đúng tệp
        else:
            runner_tex = out_dir / f"{TEN_TAM}.tex"
            body, vi_tri = self._build_runner_source(
                req=req,
                src_path=src_path,
                root_dir=root_dir,
                used_fmt=used_fmt,
                post_preamble=post_preamble,
            )
            runner_tex.write_text(body, encoding="utf-8")
            vi_tri.tam = str(runner_tex)

        # Bỏ PDF lần trước: biên dịch hỏng mà còn PDF cũ thì sẽ bị tính là thành công.
        pdf_file = out_dir / f"{TEN_TAM}.pdf"
        try:
            pdf_file.unlink(missing_ok=True)
        except OSError as exc:
            emit(f"[Build] Không xóa được PDF cũ: {exc}")

        aux = out_dir / f"{TEN_TAM}.aux"
        aux_cu = aux.read_bytes() if aux.is_file() else b""

        log_file = out_dir / f"{TEN_TAM}.log"
        log_file.unlink(missing_ok=True)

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
        if used_fmt and not pdf_file.is_file() and (not log_file.is_file() or "format file" in out1):
            # Bản TeX này không nạp được .fmt: dịch theo cách thường thay vì báo lỗi cho người dùng.
            emit(f"[FMT] Không nạp được .fmt, chuyển sang biên dịch chuẩn. {out1.strip()[-300:]}")
            return self.compile(replace(req, use_fmt_cache=False), on_log)
        log_text = log_file.read_text(encoding="utf-8", errors="replace") if log_file.is_file() else out1
        parsed = parse_latex_log(log_text, root_dir=str(root_dir))

        # Lượt 2 khi .aux đổi: hình "remember picture" (đầu trang, chân trang) không báo trong log.
        # Siêu tốc chỉ chạy lượt 2 ở lần đầu, lúc chưa có .aux.
        aux_doi = aux.is_file() and aux.read_bytes() != aux_cu
        if parsed.error_count == 0 and (
            (aux_doi or parsed.needs_rerun) if req.compile_mode != "turbo" else (aux_doi and not aux_cu)
        ):
            emit("[Build] Cần chạy lượt 2 (đầu trang, tham chiếu trang, bảng đáp án)...")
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
            vi_tri=vi_tri,
        )

    @staticmethod
    def _lenh_nap(req: CompileRequest, src_path: Path, root_dir: Path) -> str:
        """Tệp có \\documentclass{subfiles} thì \\subfile, tệp chỉ có nội dung thì \\input."""
        lenh = "subfile" if _LOP_RE.search(req.source_text) else "input"
        return f"\\{lenh}{{{_rel_tex_path(src_path, root_dir)}}}"

    def _build_runner_source(
        self,
        req: CompileRequest,
        src_path: Optional[Path],
        root_dir: Path,
        used_fmt: bool,
        post_preamble: str,
    ) -> Tuple[str, ViTriNguon]:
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

        header_parts.append("\\begin{document}")
        vi_tri = ViTriNguon("", "", dong_tam="\n".join(header_parts).count("\n") + 2)

        if req.compile_scope == "main" and profile and profile.exists:
            # Extract original document body of Main
            main_txt = Path(profile.path).read_text(encoding="utf-8", errors="replace")
            m1 = re.search(r"\\begin\{document\}", main_txt)
            m2 = re.search(r"\\end\{document\}", main_txt)
            if m1 and m2:
                body = main_txt[m1.end() : m2.start()]
                header_parts.append(body)
                vi_tri.goc = str(profile.path)
                vi_tri.dong_goc = main_txt.count("\n", 0, m1.end()) + 1
                vi_tri.so_dong = body.count("\n") + 1
        elif req.compile_scope == "question":
            block = extract_current_question_block(req.source_text, req.cursor_line)
            if block:
                vi_tri.dong_goc, body = block
                header_parts.append(body)
                vi_tri.goc = str(src_path) if src_path else ""
                vi_tri.so_dong = body.count("\n") + 1
            elif src_path:
                header_parts.append(self._lenh_nap(req, src_path, root_dir))
        else:
            # subfile scope (default)
            if src_path:
                header_parts.append(self._lenh_nap(req, src_path, root_dir))

        header_parts.append("\\end{document}\n")
        return "\n".join(header_parts), vi_tri


class CompileWorker(QThread):
    log_line = Signal(str)
    finished_result = Signal(object)

    def __init__(self, request: CompileRequest, parent=None) -> None:
        super().__init__(parent)
        self.request = request

    def run(self) -> None:
        compiler = TurboCompiler(pdflatex_cmd=self.request.pdflatex_cmd)
        try:
            res = compiler.compile(self.request, on_log=self.log_line.emit)
        except FileNotFoundError:
            res = self._hong(f"Không tìm thấy lệnh '{self.request.pdflatex_cmd}'. Hãy cài TeX Live rồi mở lại app.")
        except subprocess.TimeoutExpired:
            res = self._hong("Quá 180 giây chưa xong nên đã dừng.")
        except Exception as exc:  # luồng phải luôn báo kết quả, nếu không giao diện chờ mãi
            res = self._hong(f"{type(exc).__name__}: {exc}")
        if res.vi_tri:
            for e in res.parsed_log.entries:
                e.file_path, e.line = res.vi_tri.ve_goc(e.file_path, e.line)
        self.finished_result.emit(res)

    def _hong(self, chu: str) -> CompileResult:
        self.log_line.emit(f"[Lỗi] {chu}")
        return CompileResult(False, None, "", 0.0, 0, False, messages=[chu])
