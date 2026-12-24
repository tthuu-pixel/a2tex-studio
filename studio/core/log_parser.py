"""Structured LaTeX .log parser for Errors, Warnings, Overfull, and Rerun detection."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


@dataclass
class LogEntry:
    severity: str  # error | warning | badbox
    file_path: str
    line: int
    message: str


@dataclass
class ParsedLog:
    entries: List[LogEntry] = field(default_factory=list)
    needs_rerun: bool = False
    page_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    badbox_count: int = 0


_RERUN_PATTERNS = (
    re.compile(r"Rerun to get", re.IGNORECASE),
    re.compile(r"Label\(s\) may have changed", re.IGNORECASE),
    re.compile(r"Please rerun LaTeX", re.IGNORECASE),
    re.compile(r"Rerun LaTeX", re.IGNORECASE),
    re.compile(r"Table widths have changed", re.IGNORECASE),
)

_PAGES_RE = re.compile(r"\((\d+)\s+pages?,\s+\d+\s+bytes\)", re.IGNORECASE)
_LINE_ERR_RE = re.compile(r"^l\.(\d+)\s*(.*)$")
_FILE_LINE_ERR_RE = re.compile(r"^(.+?\.[A-Za-z]{2,4}):(\d+): (.+)$")  # -file-line-error
_WARN_LINE_RE = re.compile(r"on input line (\d+)", re.IGNORECASE)
_BADBOX_RE = re.compile(r"^(Overfull|Underfull)\s+\\[hv]box.+at lines?\s+(\d+)", re.IGNORECASE)
_FILE_OPEN_RE = re.compile(r"\((?:\"([^\"]+\.(?:tex|sty|cls))\"|([^\s()]+\.(?:tex|sty|cls)))")


def parse_latex_log(log_text: str, root_dir: str = "") -> ParsedLog:
    result = ParsedLog()
    lines = log_text.splitlines()
    file_stack: List[str] = []

    def _resolve(f: str) -> str:
        if not f:
            return ""
        f_clean = f.strip().strip('"')
        if os.path.isabs(f_clean):
            return os.path.normpath(f_clean)
        if root_dir:
            return os.path.normpath(str(Path(root_dir) / f_clean))
        return f_clean

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        # Track file opens/closes heuristically
        for m in _FILE_OPEN_RE.finditer(line):
            fname = m.group(1) or m.group(2)
            if fname:
                file_stack.append(_resolve(fname))
        closes = line.count(")") - line.count("(")
        if closes > 0 and file_stack:
            for _ in range(min(closes, len(file_stack) - 1)):
                file_stack.pop()

        current_file = file_stack[-1] if file_stack else ""

        # Page count
        mp = _PAGES_RE.search(line)
        if mp:
            result.page_count = int(mp.group(1))

        # Rerun detection
        if not result.needs_rerun and any(p.search(line) for p in _RERUN_PATTERNS):
            result.needs_rerun = True

        # TeX Error (`! ...` hoặc `tệp:dòng: ...`)
        mf = _FILE_LINE_ERR_RE.match(line)
        if mf or line.startswith("! "):
            err_msg = (mf[3] if mf else line[2:]).strip()
            err_line = int(mf[2]) if mf else 0
            if mf:
                current_file = _resolve(mf[1])
            for j in range(i + 1, min(i + 10, n)):
                ml = _LINE_ERR_RE.match(lines[j])
                if ml:
                    err_line = err_line or int(ml.group(1))
                    ctx = ml.group(2).strip()
                    if ctx:
                        err_msg = f"{err_msg}  ({ctx})"
                    break
            result.entries.append(LogEntry("error", current_file, err_line, err_msg))
            result.error_count += 1
            i += 1
            continue

        # Warnings
        if "Warning:" in line and not line.startswith("pdfTeX warning (ext4): destination"):
            wline = 0
            mw = _WARN_LINE_RE.search(line)
            if mw:
                wline = int(mw.group(1))
            elif i + 1 < n:
                mw2 = _WARN_LINE_RE.search(lines[i + 1])
                if mw2:
                    wline = int(mw2.group(1))
            result.entries.append(LogEntry("warning", current_file, wline, line.strip()))
            result.warning_count += 1
            i += 1
            continue

        # Overfull / Underfull boxes
        mb = _BADBOX_RE.match(line)
        if mb:
            result.entries.append(LogEntry("badbox", current_file, int(mb.group(2)), line.strip()))
            result.badbox_count += 1

        i += 1

    return result
