"""TikZ & tikzset visual library: auto-index Tikzset.tex + SQLite user vault + PNG thumbnail cache."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPdf import QPdfDocument

from studio.config import KHONG_HIEN_CONSOLE, get_app_data_dir, get_build_cache_dir, get_tikz_thumb_dir
from studio.core.tex import moi_truong, tham_so
from studio.core.fmt_manager import FmtManager


@dataclass
class TikzItem:
    id: str
    title: str
    category: str
    tags: str
    code: str
    call_snippet: str
    source: str  # "tikzset" | "user"
    line_number: int = 0


def strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").replace("đ", "d")


_CATEGORY_PREFIXES = {
    "thucvat": "Thực vật",
    "dovat": "Đồ vật",
    "traicay": "Trái cây",
    "thucpham": "Thực phẩm",
    "baitoantrongcay": "Bài toán trồng cây",
    "dongvat": "Động vật",
    "phuongtien": "Phương tiện",
    "hinhhoc": "Hình học",
}


def _guess_category(pic_name: str, comment: str) -> str:
    low = strip_accents(pic_name)
    for pref, cat in _CATEGORY_PREFIXES.items():
        if low.startswith(pref):
            return cat
    if any(k in low for k in ("vuong", "tron", "tamgiac", "hinhthoi", "ngoisao", "ex_mark")):
        return "Hình học & Ký hiệu"
    if any(k in low for k in ("xe", "tau", "maybay")):
        return "Phương tiện"
    if any(k in strip_accents(comment) for k in ("cay", "hoa", "la", "qua")):
        return "Thực vật"
    return "Hình thực tế (tikzset)"


def parse_tikzset_file(tikzset_path: Path) -> List[TikzItem]:
    """Extract all /.pic= definitions from a user-selected Tikzset.tex file."""
    if not tikzset_path.is_file():
        return []
    lines = tikzset_path.read_text(encoding="utf-8", errors="replace").splitlines()
    items: List[TikzItem] = []
    pic_re = re.compile(r"^\s*([A-Za-z0-9_\-\s\.]+)/\.pic\s*=\s*\{")
    seen: set[str] = set()

    for i, line in enumerate(lines):
        m = pic_re.match(line)
        if not m:
            continue
        pic_name = m.group(1).strip()
        if not pic_name or pic_name in seen:
            continue
        seen.add(pic_name)

        # Look upwards for comment title
        comment = ""
        for k in range(i - 1, max(-1, i - 8), -1):
            st = lines[k].strip()
            if st.startswith("%"):
                cleaned = st.lstrip("%").strip(" -=")
                if cleaned and cleaned.upper() != "OK":
                    comment = cleaned
                    break
            elif st and not st.startswith("\\tikzset"):
                break

        # Collect balanced braces for the pic definition preview
        depth = 0
        block_lines: List[str] = []
        for j in range(i, min(len(lines), i + 250)):
            ln = lines[j]
            block_lines.append(ln)
            depth += ln.count("{") - ln.count("}")
            if depth <= 0 and j >= i:
                break

        cat = _guess_category(pic_name, comment)
        title = comment if comment else pic_name
        call_snip = f"\\pic[scale=0.6] at (0,0) {{{pic_name}}};"
        items.append(
            TikzItem(
                id=f"pic:{pic_name}",
                title=f"{title} ({pic_name})" if comment and comment.lower() != pic_name.lower() else pic_name,
                category=cat,
                tags=f"{pic_name}, {cat}, tikzset, pic",
                code="\n".join(block_lines),
                call_snippet=call_snip,
                source="tikzset",
                line_number=i + 1,
            )
        )

    return items


class TikzLibraryStore:
    """Combines auto-indexed Tikzset.tex items with a user SQLite snippet database."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_app_data_dir() / "tikz_library.db")
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_snippets (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    tags TEXT DEFAULT '',
                    code TEXT NOT NULL,
                    call_snippet TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()

    def list_user_items(self) -> List[TikzItem]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT id, title, category, tags, code, call_snippet FROM user_snippets ORDER BY created_at DESC"
            ).fetchall()
        return [
            TikzItem(
                id=r[0],
                title=r[1],
                category=r[2],
                tags=r[3],
                code=r[4],
                call_snippet=r[5],
                source="user",
            )
            for r in rows
        ]

    def save_user_item(self, title: str, category: str, tags: str, code: str) -> TikzItem:
        item_id = "user:" + hashlib.sha1(f"{title}:{code[:120]}".encode("utf-8")).hexdigest()[:12]
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO user_snippets (id, title, category, tags, code, call_snippet)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (item_id, title.strip(), category.strip() or "Hình thực tế", tags.strip(), code, code),
            )
            conn.commit()
        return TikzItem(
            id=item_id,
            title=title.strip(),
            category=category.strip() or "Hình thực tế",
            tags=tags.strip(),
            code=code,
            call_snippet=code,
            source="user",
        )

    def delete_user_item(self, item_id: str) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM user_snippets WHERE id = ?", (item_id,))
            conn.commit()

    def all_items(self, tikzset_path: str = "") -> List[TikzItem]:
        user_items = self.list_user_items()
        if tikzset_path and Path(tikzset_path).is_file():
            return user_items + parse_tikzset_file(Path(tikzset_path))
        return user_items

    def search(self, items: List[TikzItem], query: str, category: str = "Tất cả") -> List[TikzItem]:
        q = strip_accents(query.strip())
        out: List[TikzItem] = []
        for it in items:
            if category and category != "Tất cả" and it.category != category:
                continue
            if not q:
                out.append(it)
                continue
            hay = strip_accents(f"{it.title} {it.category} {it.tags}")
            hay_compact = re.sub(r"[\s\-_]+", "", hay)
            q_compact = re.sub(r"[\s\-_]+", "", q)
            tokens = [t for t in q.split() if t]
            if q in hay or q_compact in hay_compact or all(t in hay for t in tokens):
                out.append(it)
        return out


def render_tikz_thumbnail(
    item: TikzItem,
    latex_root: str = "",
    tikzset_path: str = "",
    pdflatex_cmd: str = "pdflatex",
    force: bool = False,
) -> Tuple[bool, Optional[Path], str]:
    """Render a TikZ item (pic or full tikzpicture) into a cached PNG thumbnail."""
    snippet = item.call_snippet.strip()
    if "\\begin{tikzpicture}" not in snippet:
        body = (
            "\\begin{tikzpicture}[line join=round, line cap=round, >=stealth]\n"
            + snippet
            + "\n\\end{tikzpicture}"
        )
    else:
        body = snippet

    key = hashlib.sha256(f"{item.id}|{body}".encode("utf-8")).hexdigest()[:16]
    thumb_dir = get_tikz_thumb_dir()
    png_path = thumb_dir / f"{key}.png"
    if png_path.is_file() and not force:
        return True, png_path, "Cached"

    fmt_mgr = FmtManager(pdflatex_cmd=pdflatex_cmd)
    ok_fmt, fmt_path, fmt_msg = fmt_mgr.ensure_tikz_preview_fmt(
        latex_root=latex_root, tikzset_file_path=tikzset_path
    )

    work_dir = get_build_cache_dir() / f"tikz_{key}"
    work_dir.mkdir(parents=True, exist_ok=True)
    tex_file = work_dir / "preview.tex"

    if ok_fmt and fmt_path is not None:
        tex_src = "\\begin{document}\n" + body + "\n\\end{document}\n"
        cmd = [
            *tham_so(pdflatex_cmd, fmt_path),
            "-interaction=nonstopmode",
            f"-output-directory={work_dir}",
            str(tex_file),
        ]
    else:
        tex_src = (
            "\\documentclass[tikz,border=4pt]{standalone}\n"
            "\\usepackage[utf8]{vietnam}\n"
            "\\usepackage{amsmath,amssymb,tikz,tkz-euclide,tkz-tab,pgfplots}\n"
            "\\pgfplotsset{compat=1.18}\n"
            "\\begin{document}\n"
            + body
            + "\n\\end{document}\n"
        )
        fmt_path = None
        cmd = [
            *tham_so(pdflatex_cmd),
            "-interaction=nonstopmode",
            f"-output-directory={work_dir}",
            str(tex_file),
        ]

    tex_file.write_text(tex_src, encoding="utf-8")
    pdf_file = work_dir / "preview.pdf"
    pdf_file.unlink(missing_ok=True)
    try:
        subprocess.run(
            cmd,
            creationflags=KHONG_HIEN_CONSOLE,
            cwd=latex_root if latex_root and Path(latex_root).is_dir() else str(work_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=moi_truong(fmt_path),
            timeout=45,
        )
    except Exception as exc:
        return False, None, f"Lỗi pdflatex: {exc}"

    if not pdf_file.is_file():
        nhat_ky = pdf_file.with_suffix(".log")
        loi = nhat_ky.read_text("utf-8", "replace").splitlines() if nhat_ky.is_file() else []
        loi = next((d[1:].strip() for d in loi if d.startswith("!")), fmt_msg)
        return False, None, f"Không dựng được hình: {loi}"

    # Xuất ảnh bằng QtPdf có sẵn trong app, không cần pdftoppm.
    doc = QPdfDocument()
    if doc.load(str(pdf_file)) != QPdfDocument.Error.None_ or doc.pageCount() == 0:
        return False, None, "Không đọc được PDF xem trước"
    co = doc.pagePointSize(0) * (140 / 72)
    anh = QImage(co.toSize().expandedTo(QSize(1, 1)), QImage.Format.Format_RGB32)
    anh.fill(Qt.GlobalColor.white)
    trang = doc.render(0, anh.size())
    ve = QPainter(anh)
    ve.drawImage(0, 0, trang)
    ve.end()
    doc.close()
    if trang.isNull() or not anh.save(str(png_path)):
        return False, None, "Không tạo được ảnh PNG"
    return True, png_path, "OK"
