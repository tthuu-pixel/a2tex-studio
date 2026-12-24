"""Full-featured LaTeX code editor with dark highlighting, folding, autocomplete, and SyncTeX."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from PySide6.QtCore import QRect, QSize, QStringListModel, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QSyntaxHighlighter,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import QCompleter, QPlainTextEdit, QTextEdit, QWidget

from studio.theme import SYNTAX_COLORS

BASE_LATEX_COMPLETIONS: List[str] = [
    "\\begin{ex}",
    "\\end{ex}",
    "\\begin{bt}",
    "\\end{bt}",
    "\\begin{vd}",
    "\\end{vd}",
    "\\begin{tikzpicture}",
    "\\end{tikzpicture}",
    "\\begin{itemize}",
    "\\begin{enumerate}",
    "\\begin{aligned}",
    "\\begin{cases}",
    "\\begin{center}",
    "\\begin{tabular}",
    "\\begin{minipage}",
    "\\begin{multicols}",
    "\\choice",
    "\\choiceTF",
    "\\shortans{}",
    "\\True",
    "\\loigiai{}",
    "\\immini{}{}",
    "\\hoac{& \\\\ & }",
    "\\heva{& \\\\ & }",
    "\\subfile{}",
    "\\section{}",
    "\\subsection{}",
    "\\subsubsection{}",
    "\\textbf{}",
    "\\textit{}",
    "\\textcolor{}{}",
    "\\frac{}{}",
    "\\dfrac{}{}",
    "\\sqrt{}",
    "\\lim_{x \\to }",
    "\\int_{}^{}",
    "\\sum_{i=1}^{n}",
    "\\Leftrightarrow",
    "\\Rightarrow",
    "\\mathbb{R}",
    "\\mathbb{N}",
    "\\mathbb{Z}",
    "\\tkzTabInit",
    "\\tkzTabLine",
    "\\tkzTabVar",
    "\\draw",
    "\\fill",
    "\\filldraw",
    "\\node",
    "\\path",
    "\\coordinate",
    "\\pic",
    "\\SN{}",
    "\\SNN{}",
]


class LatexSyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self._rules: List[Tuple[re.Pattern, QTextCharFormat]] = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        # Generic LaTeX command
        self._rules.append((re.compile(r"\\[A-Za-z@]+"), fmt(SYNTAX_COLORS["command"])))
        # Sectioning commands
        self._rules.append(
            (
                re.compile(r"\\(?:chapter|section|subsection|subsubsection|paragraph)\*?"),
                fmt(SYNTAX_COLORS["section"], bold=True),
            )
        )
        # \begin{...} / \end{...}
        self._rules.append(
            (re.compile(r"\\(?:begin|end)\b"), fmt(SYNTAX_COLORS["env_keyword"], bold=True))
        )
        self._rules.append(
            (
                re.compile(r"(?<=\\begin\{)[^}]+(?=\})|(?<=\\end\{)[^}]+(?=\})"),
                fmt(SYNTAX_COLORS["env_name"], bold=True),
            )
        )
        # Custom exam/math macros
        self._rules.append(
            (
                re.compile(
                    r"\\(?:choiceTF|choice|shortans|loigiai|True|immini|hoac|heva|subfile|pic)\b"
                ),
                fmt(SYNTAX_COLORS["custom_macro"], bold=True),
            )
        )
        # Inline math $...$
        self._rules.append((re.compile(r"\$[^$\n]+\$"), fmt(SYNTAX_COLORS["math"])))
        # Comments %...
        self._comment_re = re.compile(r"(?<!\\)%[^\n]*")
        self._comment_fmt = fmt(SYNTAX_COLORS["comment"], italic=True)

    def highlightBlock(self, text: str) -> None:
        for pat, char_fmt in self._rules:
            for m in pat.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), char_fmt)
        # Apply comment last so it overrides commands inside comments
        for m in self._comment_re.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._comment_fmt)


class _LineNumberArea(QWidget):
    def __init__(self, editor: "LatexCodeEditor") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:
        self._editor.paint_line_number_area(event)

    def mousePressEvent(self, event) -> None:
        self._editor.handle_gutter_click(event.position().toPoint())


class LatexCodeEditor(QPlainTextEdit):
    """LaTeX editor with line numbers, code folding, bracket matching, autocomplete, and SyncTeX."""

    forward_sync_requested = Signal(int, int)  # (line_1based, col)
    cursor_position_info = Signal(int, int)  # (line_1based, col_1based)

    _FOLD_BEGIN_RE = re.compile(r"^\s*(?:\\begin\{([^}]+)\}|%%%={2,}Câu_)")

    def __init__(self, file_path: str = "", parent=None) -> None:
        super().__init__(parent)
        self.file_path = file_path
        self.bang_ma = "utf-8"
        self.xuong_dong = os.linesep
        self._folded_starts: Set[int] = set()
        self._error_lines: Dict[int, str] = {}
        self._line_area = _LineNumberArea(self)

        font = QFont("Consolas", 11)
        font.setStyleHint(QFont.Monospace)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)

        self.highlighter = LatexSyntaxHighlighter(self.document())

        # Autocomplete
        self._completer_model = QStringListModel(BASE_LATEX_COMPLETIONS, self)
        self._completer = QCompleter(self._completer_model, self)
        self._completer.setWidget(self)
        self._completer.setCompletionMode(QCompleter.PopupCompletion)
        self._completer.setCaseSensitivity(Qt.CaseInsensitive)
        self._completer.activated.connect(self._insert_completion)

        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._on_cursor_changed)

        self._update_line_number_area_width(0)
        self._highlight_extra_selections()

    def set_completion_words(self, extra_words: List[str]) -> None:
        merged = sorted(set(BASE_LATEX_COMPLETIONS) | set(extra_words))
        self._completer_model.setStringList(merged)

    def set_editor_font(self, family: str, size: int, tab_width: int = 4) -> None:
        f = QFont(family, size)
        f.setStyleHint(QFont.Monospace)
        self.setFont(f)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * tab_width)
        self._update_line_number_area_width(0)

    def set_error_markers(self, markers: Dict[int, str]) -> None:
        self._error_lines = markers
        self._highlight_extra_selections()

    def goto_line(self, line_1based: int, col: int = 0) -> None:
        block = self.document().findBlockByNumber(max(0, line_1based - 1))
        if not block.isValid():
            return
        # Ensure unfolded if hidden
        if not block.isVisible():
            self.unfold_all()
        cur = QTextCursor(block)
        cur.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, max(0, col))
        self.setTextCursor(cur)
        self.centerCursor()
        self.setFocus()

    def insert_snippet(self, snippet: str) -> None:
        """Insert snippet supporting %s (selected text) and %| (final cursor position)."""
        cur = self.textCursor()
        selected = cur.selectedText().replace("\u2029", "\n")
        text = snippet.replace("%s", selected)
        marker_pos = text.find("%|")
        if marker_pos >= 0:
            text = text.replace("%|", "", 1)

        start_pos = cur.selectionStart()
        cur.beginEditBlock()
        cur.insertText(text)
        cur.endEditBlock()

        if marker_pos >= 0:
            cur.setPosition(start_pos + marker_pos)
            self.setTextCursor(cur)
        self.setFocus()

    # ---------- Line numbers & folding ----------

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 22 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_area.scroll(0, dy)
        else:
            self._line_area.update(0, rect.y(), self._line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height()))

    def _is_foldable_block(self, block: QTextBlock) -> bool:
        return bool(self._FOLD_BEGIN_RE.match(block.text()))

    def _find_fold_end(self, start_block: QTextBlock) -> int:
        txt = start_block.text()
        m = re.match(r"^\s*\\begin\{([^}]+)\}", txt)
        start_num = start_block.blockNumber()
        if m:
            env = m.group(1)
            b_pat = re.compile(rf"\\begin\{{{re.escape(env)}\}}")
            e_pat = re.compile(rf"\\end\{{{re.escape(env)}\}}")
            depth = 0
            blk = start_block
            while blk.isValid():
                t = blk.text()
                depth += len(b_pat.findall(t)) - len(e_pat.findall(t))
                if depth <= 0 and blk.blockNumber() > start_num:
                    return blk.blockNumber()
                blk = blk.next()
            return start_num
        # Fold question comment header until next header or \end{ex}
        blk = start_block.next()
        last = start_num
        while blk.isValid():
            t = blk.text()
            if t.lstrip().startswith("%%%===Câu_") or t.lstrip().startswith("\\end{document}"):
                return last
            last = blk.blockNumber()
            if "\\end{ex}" in t or "\\end{bt}" in t:
                return last
            blk = blk.next()
        return last

    def toggle_fold(self, block_num: int) -> None:
        start_blk = self.document().findBlockByNumber(block_num)
        if not start_blk.isValid() or not self._is_foldable_block(start_blk):
            return
        end_num = self._find_fold_end(start_blk)
        if end_num <= block_num:
            return
        if block_num in self._folded_starts:
            self._folded_starts.remove(block_num)
            visible = True
        else:
            self._folded_starts.add(block_num)
            visible = False
        blk = start_blk.next()
        while blk.isValid() and blk.blockNumber() <= end_num:
            blk.setVisible(visible)
            blk = blk.next()
        self.document().markContentsDirty(start_blk.position(), 1)
        self.viewport().update()
        self._line_area.update()

    def unfold_all(self) -> None:
        self._folded_starts.clear()
        blk = self.document().begin()
        while blk.isValid():
            blk.setVisible(True)
            blk = blk.next()
        self.viewport().update()
        self._line_area.update()

    def handle_gutter_click(self, pos) -> None:
        if pos.x() < self.line_number_area_width() - 16:
            return
        blk = self.firstVisibleBlock()
        top = int(self.blockBoundingGeometry(blk).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(blk).height())
        while blk.isValid():
            if blk.isVisible() and top <= pos.y() <= bottom:
                if self._is_foldable_block(blk):
                    self.toggle_fold(blk.blockNumber())
                break
            blk = blk.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(blk).height())

    def paint_line_number_area(self, event) -> None:
        painter = QPainter(self._line_area)
        painter.fillRect(event.rect(), QColor(SYNTAX_COLORS["gutter_bg"]))

        blk = self.firstVisibleBlock()
        block_num = blk.blockNumber()
        top = int(self.blockBoundingGeometry(blk).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(blk).height())
        active_num = self.textCursor().blockNumber()
        w = self._line_area.width()
        fh = self.fontMetrics().height()

        while blk.isValid() and top <= event.rect().bottom():
            if blk.isVisible() and bottom >= event.rect().top():
                num_str = str(block_num + 1)
                painter.setPen(
                    QColor(
                        SYNTAX_COLORS["gutter_active_fg"]
                        if block_num == active_num
                        else SYNTAX_COLORS["gutter_fg"]
                    )
                )
                painter.drawText(0, top, w - 16, fh, Qt.AlignRight, num_str)

                if self._is_foldable_block(blk):
                    marker = "▸" if block_num in self._folded_starts else "▾"
                    painter.drawText(w - 14, top, 12, fh, Qt.AlignCenter, marker)

            blk = blk.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(blk).height())
            block_num += 1

    # ---------- Highlighting & bracket matching ----------

    def _on_cursor_changed(self) -> None:
        cur = self.textCursor()
        self.cursor_position_info.emit(cur.blockNumber() + 1, cur.positionInBlock() + 1)
        self._highlight_extra_selections()

    def _highlight_extra_selections(self) -> None:
        selections: List[QTextEdit.ExtraSelection] = []

        # Current line highlight
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(SYNTAX_COLORS["current_line"]))
        sel.format.setProperty(QTextFormat.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        selections.append(sel)

        # Error/warning markers
        for line_no, sev in self._error_lines.items():
            blk = self.document().findBlockByNumber(line_no - 1)
            if blk.isValid():
                es = QTextEdit.ExtraSelection()
                es.format.setBackground(
                    QColor(
                        SYNTAX_COLORS["error_line_bg"]
                        if sev == "error"
                        else SYNTAX_COLORS["warning_line_bg"]
                    )
                )
                es.format.setProperty(QTextFormat.FullWidthSelection, True)
                es.cursor = QTextCursor(blk)
                selections.append(es)

        # Matching brace highlight
        pair = self._find_matching_brace()
        if pair:
            for pos in pair:
                bs = QTextEdit.ExtraSelection()
                bs.format.setBackground(QColor(SYNTAX_COLORS["brace_match_bg"]))
                bs.format.setForeground(QColor(SYNTAX_COLORS["brace_match_fg"]))
                c = self.textCursor()
                c.setPosition(pos)
                c.setPosition(pos + 1, QTextCursor.KeepAnchor)
                bs.cursor = c
                selections.append(bs)

        self.setExtraSelections(selections)

    def _find_matching_brace(self) -> Optional[Tuple[int, int]]:
        doc_text = self.toPlainText()
        pos = self.textCursor().position()
        if not doc_text:
            return None
        pairs = {"{": "}", "[": "]", "(": ")"}
        rev = {v: k for k, v in pairs.items()}
        check_pos = pos if pos < len(doc_text) and doc_text[pos] in "{}[]()" else pos - 1
        if check_pos < 0 or check_pos >= len(doc_text):
            return None
        ch = doc_text[check_pos]
        if ch in pairs:
            target = pairs[ch]
            depth = 0
            for i in range(check_pos, min(len(doc_text), check_pos + 4000)):
                if doc_text[i] == ch:
                    depth += 1
                elif doc_text[i] == target:
                    depth -= 1
                    if depth == 0:
                        return (check_pos, i)
        elif ch in rev:
            target = rev[ch]
            depth = 0
            for i in range(check_pos, max(-1, check_pos - 4000), -1):
                if doc_text[i] == ch:
                    depth += 1
                elif doc_text[i] == target:
                    depth -= 1
                    if depth == 0:
                        return (i, check_pos)
        return None

    # ---------- Input, Autocomplete, Auto-indent, Ctrl+Click SyncTeX ----------

    def _current_command_prefix(self) -> str:
        cur = self.textCursor()
        line = cur.block().text()[: cur.positionInBlock()]
        m = re.search(r"(\\[A-Za-z@]*)$", line)
        return m.group(1) if m else ""

    def _insert_completion(self, completion: str) -> None:
        prefix = self._current_command_prefix()
        cur = self.textCursor()
        if prefix:
            cur.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, len(prefix))
            cur.removeSelectedText()
        cur.insertText(completion)
        self.setTextCursor(cur)

    def keyPressEvent(self, event) -> None:
        if self._completer.popup().isVisible():
            if event.key() in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab):
                event.ignore()
                return

        # Auto-indent on Enter
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers():
            cur = self.textCursor()
            line_txt = cur.block().text()
            indent = re.match(r"^[ \t]*", line_txt).group(0)
            super().keyPressEvent(event)
            if indent:
                self.insertPlainText(indent)
            return

        # Auto-close { }
        if event.text() == "{":
            cur = self.textCursor()
            if cur.hasSelection():
                sel = cur.selectedText().replace("\u2029", "\n")
                cur.insertText("{" + sel + "}")
                return
            super().keyPressEvent(event)
            self.insertPlainText("}")
            cur = self.textCursor()
            cur.movePosition(QTextCursor.Left)
            self.setTextCursor(cur)
            return

        super().keyPressEvent(event)

        prefix = self._current_command_prefix()
        if len(prefix) >= 2:
            self._completer.setCompletionPrefix(prefix)
            if self._completer.completionCount() > 0:
                cr = self.cursorRect()
                cr.setWidth(
                    self._completer.popup().sizeHintForColumn(0)
                    + self._completer.popup().verticalScrollBar().sizeHint().width()
                    + 24
                )
                self._completer.complete(cr)
                return
        self._completer.popup().hide()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton and (event.modifiers() & Qt.ControlModifier):
            cur = self.textCursor()
            self.forward_sync_requested.emit(cur.blockNumber() + 1, cur.positionInBlock())
