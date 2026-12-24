"""Macro execution engine: Snippets, Env wrapping, Builtins, and TeXstudio JS (QJSEngine)."""

from __future__ import annotations

import json
from typing import Any, Callable, List, Optional

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QTextCursor
from PySide6.QtQml import QJSEngine
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QWidget,
)

from studio.core.txs_importer import ToolbarAction


def _hop_nhap(parent: Optional[QWidget], tieu_de: str, truong: List[dict]) -> Optional[dict]:
    """Hộp nhập liệu cho UniversalInputDialog. Trả về None nếu bấm Cancel."""
    dlg = QDialog(parent)
    dlg.setWindowTitle(tieu_de)
    dlg.setMinimumWidth(420)
    layout = QFormLayout(dlg)
    lay: dict[str, Callable[[], Any]] = {}
    for f in truong:
        val = f["val"]
        if isinstance(val, list):
            w = QComboBox(dlg)
            w.addItems([str(x) for x in val])
            w.setCurrentIndex(f["idx"] if 0 <= f["idx"] < len(val) else 0)
            lay[f["key"]] = w.currentText
        elif isinstance(val, bool):
            w = QCheckBox(dlg)
            w.setChecked(val)
            lay[f["key"]] = w.isChecked
        else:
            w = QLineEdit("" if val is None else str(val), dlg)
            lay[f["key"]] = w.text
        layout.addRow(f["label"], w)
    btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dlg)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    layout.addRow(btns)
    kq = {k: g() for k, g in lay.items()} if dlg.exec() == QDialog.Accepted else None
    dlg.deleteLater()
    return kq


class _EditorBridge(QObject):
    """Exposes TeXstudio-like editor & cursor methods to QJSEngine."""

    def __init__(self, editor_widget, parent_widget: Optional[QWidget] = None) -> None:
        super().__init__()
        self._ed = editor_widget
        self._parent = parent_widget

    @Slot(result=str)
    def text(self) -> str:
        return self._ed.toPlainText()

    @Slot(str)
    def setText(self, txt: str) -> None:
        cur = self._ed.textCursor()
        cur.beginEditBlock()
        cur.select(QTextCursor.Document)
        cur.insertText(txt)
        cur.endEditBlock()

    @Slot(str)
    def write(self, txt: str) -> None:
        self._ed.insert_snippet(txt)

    @Slot(str)
    def insertText(self, txt: str) -> None:
        self._ed.insert_snippet(txt)

    @Slot(result=bool)
    def hasSelection(self) -> bool:
        return self._ed.textCursor().hasSelection()

    @Slot(result=str)
    def selectedText(self) -> str:
        return self._ed.textCursor().selectedText().replace("\u2029", "\n")

    @Slot(str)
    def replaceSelectedText(self, txt: str) -> None:
        cur = self._ed.textCursor()
        cur.insertText(txt)
        self._ed.setTextCursor(cur)

    @Slot(result=int)
    def lineNumber(self) -> int:
        return self._ed.textCursor().blockNumber()

    @Slot(result=int)
    def columnNumber(self) -> int:
        return self._ed.textCursor().positionInBlock()

    @Slot(str)
    def alert(self, msg: str) -> None:
        QMessageBox.information(self._parent, "A2Tex-Studio Macro", msg)

    @Slot(str, result=bool)
    def confirm(self, msg: str) -> bool:
        res = QMessageBox.question(self._parent, "Xác nhận Macro", msg)
        return res == QMessageBox.Yes

    @Slot(str, str, result=str)
    def nhap(self, tieu_de: str, truong: str) -> str:
        # Trao đổi bằng JSON: trả QObject của Python cho QJSEngine làm app tắt đột ngột.
        return json.dumps(_hop_nhap(self._parent, tieu_de, json.loads(truong)), ensure_ascii=False)


_JS_PRELUDE = """
function UniversalInputDialog() {
    var title = 'Nhập thông tin Macro', fields = [], values = {};
    this.setWindowTitle = function(t) { title = String(t); };
    this.add = function(val, label, key, idx) {
        var n = fields.length;
        fields.push({val: val === undefined ? '' : val, label: String(label || key || ''),
                     key: String(key || label || n), idx: typeof idx === 'number' ? idx : 0});
    };
    this.exec = function() {
        var r = JSON.parse(__bridge.nhap(title, JSON.stringify(fields)));
        if (r === null) return null;
        values = r;
        return true;
    };
    this.get = function(k) { return k in values ? values[k] : ''; };
}
var editor = {
    text: function() { return __bridge.text(); },
    setText: function(t) { __bridge.setText(String(t)); },
    write: function(t) { __bridge.write(String(t)); },
    insertText: function(t) { __bridge.insertText(String(t)); },
    fileName: function() { return __fileName; }
};
var cursor = {
    hasSelection: function() { return __bridge.hasSelection(); },
    selectedText: function() { return __bridge.selectedText(); },
    replaceSelectedText: function(t) { __bridge.replaceSelectedText(String(t)); },
    insertText: function(t) { __bridge.insertText(String(t)); },
    lineNumber: function() { return __bridge.lineNumber(); },
    columnNumber: function() { return __bridge.columnNumber(); }
};
function alert(m) { __bridge.alert(String(m)); }
function information(m) { __bridge.alert(String(m)); }
function confirm(m) { return __bridge.confirm(String(m)); }
"""


class MacroEngine:
    """Executes custom toolbar actions on the active LaTeX editor."""

    def execute(
        self,
        action: ToolbarAction,
        editor_widget,
        parent_widget: Optional[QWidget] = None,
        on_compile_preset: Optional[Callable[[str], None]] = None,
        on_message: Optional[Callable[[str], None]] = None,
    ) -> None:
        if action.kind == "snippet":
            editor_widget.insert_snippet(action.payload)
        elif action.kind == "wrap":
            env = action.payload.strip()
            editor_widget.insert_snippet(f"\\begin{{{env}}}\n\t%s%|\n\\end{{{env}}}\n")
        elif action.kind == "compile_preset":
            if on_compile_preset:
                on_compile_preset(action.payload)
        elif action.kind == "builtin":
            self._run_builtin(action.payload, editor_widget)
        elif action.kind == "txs_script":
            self._run_txs_script(action.payload, editor_widget, parent_widget, on_message)

    def _run_builtin(self, cmd: str, editor_widget) -> None:
        cur = editor_widget.textCursor()
        if cmd == "remove_empty_lines":
            if cur.hasSelection():
                txt = cur.selectedText().replace("\u2029", "\n")
                cleaned = "\n".join(l for l in txt.splitlines() if l.strip())
                cur.insertText(cleaned)
            else:
                txt = editor_widget.toPlainText()
                cleaned = "\n".join(l for l in txt.splitlines() if l.strip())
                cur.beginEditBlock()
                cur.select(QTextCursor.Document)
                cur.insertText(cleaned)
                cur.endEditBlock()
        elif cmd == "remove_comments":
            txt = cur.selectedText().replace("\u2029", "\n") if cur.hasSelection() else editor_widget.toPlainText()
            cleaned = "\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("%"))
            if cur.hasSelection():
                cur.insertText(cleaned)
            else:
                cur.beginEditBlock()
                cur.select(QTextCursor.Document)
                cur.insertText(cleaned)
                cur.endEditBlock()

    def _run_txs_script(
        self,
        script_code: str,
        editor_widget,
        parent_widget: Optional[QWidget],
        on_message: Optional[Callable[[str], None]],
    ) -> None:
        code = script_code
        if code.lstrip().startswith("%SCRIPT"):
            code = "\n".join(code.splitlines()[1:])

        engine = QJSEngine()
        bridge = _EditorBridge(editor_widget, parent_widget)
        engine.globalObject().setProperty("__bridge", engine.newQObject(bridge))
        engine.globalObject().setProperty("__fileName", getattr(editor_widget, "file_path", "") or "")

        engine.evaluate(_JS_PRELUDE)
        res = engine.evaluate(code)
        if res.isError():
            msg = f"Lỗi chạy Macro JS (dòng {res.property('lineNumber').toInt()}): {res.toString()}"
            if on_message:
                on_message(msg)
            else:
                QMessageBox.warning(parent_widget, "Lỗi Macro", msg)
