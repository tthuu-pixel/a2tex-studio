"""Main IDE window for A2Tex-Studio."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QByteArray, Qt, QThread, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from studio import __app_name__, __version__
from studio.config import AppSettings
from studio.core.compiler import CompileRequest, CompileResult, CompileWorker, ViTriNguon
from studio.core.fmt_manager import FmtManager
from studio.core.macro_engine import MacroEngine
from studio.core.main_vault import MainVault
from studio.core.synctex import SyncTexEngine
from studio.core.tikz_library import TikzItem, render_tikz_thumbnail
from studio.core.txs_importer import ToolbarAction, ToolbarStore
from studio.ui.cap_nhat import BoCapNhat, Luong
from studio.ui.bottom_panel import BottomPanel
from studio.ui.latex_editor import LatexCodeEditor
from studio.ui.main_vault_dialog import MainVaultDialog
from studio.ui.pdf_viewer import PdfViewerPanel
from studio.ui.tikz_library_panel import TikzLibraryPanel
from studio.ui.toolbar_designer import CustomQuickToolbar, ToolbarDesignerDialog


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = AppSettings.load()
        self.vault = MainVault()
        self.toolbar_store = ToolbarStore()
        self.macro_engine = MacroEngine()
        self.synctex = SyncTexEngine(self.settings.synctex_cmd)
        self._compile_worker: Optional[CompileWorker] = None
        self._last_root_dir: str = self.settings.latex_root
        self._vi_tri: Optional[ViTriNguon] = None
        self._luong_xem: Optional[Luong] = None

        self.setWindowTitle(f"{__app_name__} v{__version__} — Turbo LaTeX IDE")
        self.resize(1520, 900)

        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.timeout.connect(lambda: self.trigger_compile("turbo", mode_tu_dong=True))

        self._build_menus()
        self._build_statusbar()
        self._build_toolbars()
        self._build_central_ui()
        self._build_docks()
        self._restore_session()

    # ---------- Menus ----------

    def _build_menus(self) -> None:
        mb = self.menuBar()

        m_file = mb.addMenu("&File")
        self._add_menu_act(m_file, "Tạo file mới", "Ctrl+N", lambda: self.new_tab())
        self._add_menu_act(m_file, "Mở file .tex...", "Ctrl+O", self.open_file_dialog)
        self._add_menu_act(m_file, "Lưu", "Ctrl+S", self.save_current_tab)
        self._add_menu_act(m_file, "Lưu thành...", "Ctrl+Shift+S", self.save_current_as)
        self._add_menu_act(m_file, "Lưu tất cả", "", self.save_all_tabs)
        m_file.addSeparator()
        self._add_menu_act(m_file, "Đóng tab hiện tại", "Ctrl+W", self.close_current_tab)
        self._add_menu_act(m_file, "Thoát", "Alt+F4", self.close)

        m_edit = mb.addMenu("&Edit")
        self._add_menu_act(m_edit, "Tìm kiếm / Thay thế", "Ctrl+F", self.show_find_bar)
        self._add_menu_act(m_edit, "Bật/Tắt comment (%)", "Ctrl+/", self.toggle_comment)
        self._add_menu_act(m_edit, "Mở gấp toàn bộ khối", "", self.unfold_all)

        m_build = mb.addMenu("&Build")
        self._add_menu_act(m_build, "⚡ Biên dịch Siêu tốc (Turbo .fmt)", "F5", lambda: self.trigger_compile("turbo"))
        self._add_menu_act(m_build, "▶ Biên dịch Nhanh (Chuẩn 2-pass)", "F6", lambda: self.trigger_compile("fast"))
        self._add_menu_act(m_build, "📦 Biên dịch Xuất bản (Full + Xuất PDF)", "F7", lambda: self.trigger_compile("release"))
        self._add_menu_act(m_build, "🎯 Biên dịch nhanh 1 câu tại con trỏ", "Shift+F5", self.compile_current_question)
        m_build.addSeparator()
        self._add_menu_act(m_build, "Quản lý Kho Main & .fmt Cache...", "Ctrl+M", self.open_main_vault_dialog)
        self._add_menu_act(m_build, "Xem trước đoạn đang chọn / TikZ", "Alt+P", self.preview_selection)

        m_view = mb.addMenu("&View")
        self._add_menu_act(m_view, "SyncTeX: Editor → PDF", "Ctrl+J", self.sync_editor_to_pdf)
        self._add_menu_act(m_view, "Ẩn/Hiện Thư viện TikZ", "F9", self.toggle_tikz_dock)
        self._add_menu_act(m_view, "Ẩn/Hiện Khung Messages/Log", "F10", self.toggle_bottom_panel)

        m_tools = mb.addMenu("&Tools")
        self._add_menu_act(m_tools, "⚙ Tùy biến Thanh công cụ nút bấm nhanh...", "", self.open_toolbar_designer)
        self._add_menu_act(m_tools, "Lưu vùng đang chọn vào Thư viện TikZ...", "", self.save_selection_to_tikz)

        self.cap_nhat = BoCapNhat(self)
        m_help = mb.addMenu("&Help")
        self._add_menu_act(m_help, "Kiểm tra cập nhật...", "", lambda: self.cap_nhat.kiem_tra(tay=True))
        self._add_menu_act(m_help, f"Giới thiệu {__app_name__}", "", self.cap_nhat.gioi_thieu)

    def _add_menu_act(self, menu, text: str, shortcut: str, slot) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    # ---------- Toolbars ----------

    def _build_toolbars(self) -> None:
        # Row 1: Custom Quick-Action Toolbar (from TeXstudio profile / user designer)
        self.quick_toolbar = CustomQuickToolbar(self.toolbar_store, self)
        self.quick_toolbar.action_triggered.connect(self._run_toolbar_action)
        self.quick_toolbar.customize_requested.connect(self.open_toolbar_designer)
        self.addToolBar(Qt.TopToolBarArea, self.quick_toolbar)
        self.addToolBarBreak(Qt.TopToolBarArea)

        # Row 2: Main Vault + Turbo Compile Bar
        cb = QToolBar("Biên dịch & Kho Main", self)
        cb.setMovable(False)

        cb.addWidget(QLabel(" Main: "))
        self._cb_main = QComboBox()
        self._cb_main.setMinimumWidth(190)
        self._cb_main.currentIndexChanged.connect(self._on_main_changed)
        cb.addWidget(self._cb_main)

        btn_vault = QPushButton("Kho Main...")
        btn_vault.clicked.connect(self.open_main_vault_dialog)
        cb.addWidget(btn_vault)

        cb.addSeparator()
        self._cb_scope = QComboBox()
        self._cb_scope.addItem("Subfile đang mở", "subfile")
        self._cb_scope.addItem("Chỉ 1 câu tại con trỏ", "question")
        self._cb_scope.addItem("Toàn bộ file Main", "main")
        cb.addWidget(self._cb_scope)

        btn_turbo = QPushButton("⚡ Siêu tốc (F5)")
        btn_turbo.setObjectName("TurboBtn")
        btn_turbo.clicked.connect(lambda: self.trigger_compile("turbo"))
        cb.addWidget(btn_turbo)

        btn_fast = QPushButton("▶ Chuẩn (F6)")
        btn_fast.setObjectName("PrimaryBtn")
        btn_fast.clicked.connect(lambda: self.trigger_compile("fast"))
        cb.addWidget(btn_fast)

        btn_rel = QPushButton("📦 Xuất bản (F7)")
        btn_rel.clicked.connect(lambda: self.trigger_compile("release"))
        cb.addWidget(btn_rel)

        self._chk_live = QCheckBox("Live")
        self._chk_live.setToolTip("Tự biên dịch nền sau khi ngừng gõ")
        self._chk_live.setChecked(self.settings.live_preview)
        self._chk_live.toggled.connect(self._on_live_toggled)
        cb.addWidget(self._chk_live)

        self.addToolBar(Qt.TopToolBarArea, cb)

        # Left vertical Math & Format Toolbar (like TeXstudio left strip)
        left_tb = QToolBar("Toán & Định dạng", self)
        left_tb.setMovable(False)
        math_items = [
            ("B", "Chữ đậm \\textbf{}", "\\textbf{%s%|}"),
            ("I", "Chữ nghiêng \\textit{}", "\\textit{%s%|}"),
            ("U", "Gạch chân \\underline{}", "\\underline{%s%|}"),
            ("$", "Công thức $...$", "$%s%|$"),
            ("x₂", "Chỉ số dưới", "_{%s%|}"),
            ("x²", "Số mũ", "^{%s%|}"),
            ("a/b", "Phân số \\dfrac{}{}", "\\dfrac{%s%|}{}"),
            ("√", "Căn bậc hai \\sqrt{}", "\\sqrt{%s%|}"),
            ("Hệ", "Hệ phương trình \\heva{}", "\\heva{& %s%| \\\\ & }"),
            ("Hoặc", "Tuyển \\hoac{}", "\\hoac{& %s%| \\\\ & }"),
            ("EX", "Môi trường câu hỏi ex", "\\begin{ex}\n\t%|\n\t\\choice\n\t{\\True }\n\t{}\n\t{}\n\t{}\n\t\\loigiai{\n\t\t\n\t}\n\\end{ex}\n"),
            ("LG", "Lời giải \\loigiai{}", "\\loigiai{\n\t%s%|\n}"),
        ]
        for lbl, tip, snip in math_items:
            a = QAction(lbl, self)
            a.setToolTip(tip)
            a.triggered.connect(lambda _=False, s=snip: self._insert_in_current(s))
            left_tb.addAction(a)
        self.addToolBar(Qt.LeftToolBarArea, left_tb)

        self._reload_main_combo()

    # ---------- Central Split Layout ----------

    def _build_central_ui(self) -> None:
        self._main_splitter = QSplitter(Qt.Horizontal, self)

        # Left side: Find bar + Editor tabs + Bottom 4-tab panel
        left_wrap = QWidget(self)
        left_lay = QVBoxLayout(left_wrap)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)

        # Inline Find/Replace bar (hidden by default)
        self._find_bar = QWidget(left_wrap)
        fb_lay = QHBoxLayout(self._find_bar)
        fb_lay.setContentsMargins(6, 4, 6, 4)
        self._find_input = QLineEdit()
        self._find_input.setPlaceholderText("Tìm kiếm (Enter)...")
        self._find_input.returnPressed.connect(self._find_next)
        self._replace_input = QLineEdit()
        self._replace_input.setPlaceholderText("Thay thế bằng...")
        btn_fn = QPushButton("Tìm tiếp")
        btn_fn.clicked.connect(self._find_next)
        btn_rep = QPushButton("Thay")
        btn_rep.clicked.connect(self._replace_one)
        btn_rep_all = QPushButton("Thay tất cả")
        btn_rep_all.clicked.connect(self._replace_all)
        btn_close_fb = QPushButton("✕")
        btn_close_fb.setFixedWidth(26)
        btn_close_fb.clicked.connect(self._find_bar.hide)
        for w in (self._find_input, self._replace_input, btn_fn, btn_rep, btn_rep_all, btn_close_fb):
            fb_lay.addWidget(w)
        self._find_bar.hide()
        left_lay.addWidget(self._find_bar)

        self._v_splitter = QSplitter(Qt.Vertical, left_wrap)

        self._tabs = QTabWidget(self._v_splitter)
        self._tabs.setTabsClosable(True)
        self._tabs.setMovable(True)
        self._tabs.tabCloseRequested.connect(self.close_tab)
        self._tabs.currentChanged.connect(self._on_tab_changed)

        self.bottom_panel = BottomPanel(self._v_splitter)
        self.bottom_panel.jump_to_location.connect(self.jump_to_file_line)
        self.bottom_panel.request_preview_selection.connect(self.preview_selection)
        self.bottom_panel.request_search_in_files.connect(self.search_across_open_tabs)

        self._v_splitter.addWidget(self._tabs)
        self._v_splitter.addWidget(self.bottom_panel)
        self._v_splitter.setSizes(self.settings.editor_vsplitter_sizes)
        left_lay.addWidget(self._v_splitter, 1)

        # Right side: PDF Viewer
        self.pdf_viewer = PdfViewerPanel(self.settings.external_pdf_viewer, self._main_splitter)
        self.pdf_viewer.inverse_sync_requested.connect(self._on_inverse_sync)

        self._main_splitter.addWidget(left_wrap)
        self._main_splitter.addWidget(self.pdf_viewer)
        self._main_splitter.setSizes(self.settings.splitter_sizes)

        self.setCentralWidget(self._main_splitter)

    def _build_docks(self) -> None:
        self._tikz_dock = QDockWidget("Thư viện hình TikZ & tikzset", self)
        self.tikz_panel = TikzLibraryPanel(
            tikzset_path=self.settings.tikzset_path,
            pdflatex_cmd=self.settings.pdflatex_cmd,
            parent=self._tikz_dock,
        )
        self.tikz_panel.insert_snippet_requested.connect(self._insert_in_current)
        self.tikz_panel.request_save_selection.connect(self.save_selection_to_tikz)
        self.tikz_panel.tikzset_path_changed.connect(self._on_tikzset_changed)
        self._tikz_dock.setWidget(self.tikz_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self._tikz_dock)
        self._tikz_dock.hide()  # Toggle via F9 or View menu

    def _build_statusbar(self) -> None:
        sb = QStatusBar(self)
        self.setStatusBar(sb)
        self._lbl_pos = QLabel("Line: 1 | Col: 1")
        self._lbl_fmt = QLabel("FMT: —")
        self._lbl_build = QLabel("Sẵn sàng")
        sb.addWidget(self._lbl_pos)
        sb.addWidget(QLabel("UTF-8"))
        sb.addPermanentWidget(self._lbl_fmt)
        sb.addPermanentWidget(self._lbl_build)
        sb.addPermanentWidget(self.cap_nhat.nut)

    # ---------- Tabs & Files ----------

    def current_editor(self) -> Optional[LatexCodeEditor]:
        w = self._tabs.currentWidget()
        return w if isinstance(w, LatexCodeEditor) else None

    def new_tab(self, initial_text: str = "", title: str = "Untitled.tex") -> LatexCodeEditor:
        ed = LatexCodeEditor("", self._tabs)
        ed.set_editor_font(
            self.settings.editor_font_family, self.settings.editor_font_size, self.settings.tab_width
        )
        ed.set_completion_words(self.tikz_panel.all_pic_completions())
        ed.setPlainText(initial_text)
        ed.cursor_position_info.connect(
            lambda l, c: self._lbl_pos.setText(f"Line: {l} | Col: {c}")
        )
        ed.forward_sync_requested.connect(self._on_forward_sync)
        ed.textChanged.connect(self._on_editor_text_changed)
        ed.document().modificationChanged.connect(lambda _: self._update_tab_title(ed))
        idx = self._tabs.addTab(ed, title)
        self._tabs.setCurrentIndex(idx)
        return ed

    def open_file(self, filepath: str) -> Optional[LatexCodeEditor]:
        p = Path(filepath)
        if not p.is_file():
            return None
        norm = os.path.normcase(os.path.abspath(str(p)))
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, LatexCodeEditor) and w.file_path:
                if os.path.normcase(os.path.abspath(w.file_path)) == norm:
                    self._tabs.setCurrentIndex(i)
                    return w
        raw = p.read_bytes()
        try:
            content, bang_ma = raw.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:  # latin-1 giữ nguyên từng byte, lưu lại không mất chữ
            content, bang_ma = raw.decode("latin-1"), "latin-1"
            self.bottom_panel.append_message(f"[File] {p.name} không phải UTF-8, chữ có dấu có thể hiện sai.")

        ed = self.new_tab(content.replace("\r\n", "\n"), p.name)
        ed.bang_ma = bang_ma
        ed.xuong_dong = "\r\n" if b"\r\n" in raw else "\n"
        ed.file_path = str(p)
        ed.document().setModified(False)
        self._update_tab_title(ed)
        self.settings.add_recent_file(str(p))
        return ed

    def open_file_dialog(self) -> None:
        start_dir = self.settings.latex_root if Path(self.settings.latex_root).is_dir() else ""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Mở file LaTeX", start_dir, "LaTeX (*.tex *.sty *.cls);;All (*.*)"
        )
        for f in files:
            self.open_file(f)

    def save_editor(self, ed: LatexCodeEditor) -> bool:
        if not ed.file_path:
            return self.save_editor_as(ed)
        try:
            text = ed.toPlainText().replace("\n", ed.xuong_dong)
            try:
                raw = text.encode(ed.bang_ma)
            except UnicodeEncodeError:
                ed.bang_ma, raw = "utf-8", text.encode("utf-8")
            Path(ed.file_path).write_bytes(raw)
            ed.document().setModified(False)
            self._update_tab_title(ed)
            return True
        except OSError as exc:
            QMessageBox.warning(self, "Lỗi lưu file", str(exc))
            return False

    def save_editor_as(self, ed: LatexCodeEditor) -> bool:
        fpath, _ = QFileDialog.getSaveFileName(self, "Lưu file LaTeX", "", "LaTeX (*.tex)")
        if not fpath:
            return False
        ed.file_path = fpath
        return self.save_editor(ed)

    def save_current_tab(self) -> None:
        ed = self.current_editor()
        if ed:
            self.save_editor(ed)

    def save_current_as(self) -> None:
        ed = self.current_editor()
        if ed:
            self.save_editor_as(ed)

    def save_all_tabs(self) -> None:
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, LatexCodeEditor) and w.document().isModified():
                self.save_editor(w)

    def close_tab(self, index: int) -> None:
        w = self._tabs.widget(index)
        if isinstance(w, LatexCodeEditor) and w.document().isModified():
            res = QMessageBox.question(
                self,
                "Chưa lưu thay đổi",
                f"Lưu thay đổi cho '{self._tabs.tabText(index).rstrip(' *')}'?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            )
            if res == QMessageBox.Cancel:
                return
            if res == QMessageBox.Save and not self.save_editor(w):
                return
        self._tabs.removeTab(index)

    def close_current_tab(self) -> None:
        idx = self._tabs.currentIndex()
        if idx >= 0:
            self.close_tab(idx)

    def _update_tab_title(self, ed: LatexCodeEditor) -> None:
        idx = self._tabs.indexOf(ed)
        if idx < 0:
            return
        name = Path(ed.file_path).name if ed.file_path else "Untitled.tex"
        if ed.document().isModified():
            name += " *"
        self._tabs.setTabText(idx, name)
        self._tabs.setTabToolTip(idx, ed.file_path or name)

    def _on_tab_changed(self, _idx: int) -> None:
        ed = self.current_editor()
        if ed:
            cur = ed.textCursor()
            self._lbl_pos.setText(f"Line: {cur.blockNumber() + 1} | Col: {cur.positionInBlock() + 1}")

    def _on_editor_text_changed(self) -> None:
        if self._chk_live.isChecked():
            self._live_timer.start(self.settings.live_preview_delay_ms)

    def _on_live_toggled(self, checked: bool) -> None:
        self.settings.live_preview = checked

    def _insert_in_current(self, snippet: str) -> None:
        ed = self.current_editor()
        if ed:
            ed.insert_snippet(snippet)

    # ---------- Main Vault & Compile ----------

    def _reload_main_combo(self) -> None:
        self._cb_main.blockSignals(True)
        self._cb_main.clear()
        for prof in self.vault.profiles:
            prefix = "★ " if prof.pinned else ""
            self._cb_main.addItem(f"{prefix}{prof.name}", prof.id)
        if self.settings.active_main_id:
            idx = self._cb_main.findData(self.settings.active_main_id)
            if idx >= 0:
                self._cb_main.setCurrentIndex(idx)
        self._cb_main.blockSignals(False)
        self._on_main_changed()

    def _selected_main_profile(self):
        pid = self._cb_main.currentData()
        return self.vault.get(pid) if pid else None

    def _on_main_changed(self) -> None:
        prof = self._selected_main_profile()
        if not prof:
            self._lbl_fmt.setText("FMT: Chưa chọn Main")
            return
        self.settings.active_main_id = prof.id
        st, _ = FmtManager(self.settings.pdflatex_cmd).get_status(prof)
        self._lbl_fmt.setText(f"Main: {prof.name} | {st}")

    def open_main_vault_dialog(self) -> None:
        dlg = MainVaultDialog(self.vault, self.settings.pdflatex_cmd, self)
        dlg.vault_changed.connect(self._reload_main_combo)
        dlg.exec()
        self._on_main_changed()

    def compile_current_question(self) -> None:
        self._cb_scope.setCurrentIndex(1)
        self.trigger_compile("turbo")

    def trigger_compile(self, mode: str = "turbo", mode_tu_dong: bool = False) -> None:
        if self._compile_worker and self._compile_worker.isRunning():
            self.bottom_panel.append_message("[Build] Đang biên dịch, vui lòng chờ hoàn tất...")
            return
        ed = self.current_editor()
        if not ed:
            QMessageBox.information(self, "Biên dịch", "Hãy mở một file .tex trước khi biên dịch.")
            return
        prof = self._selected_main_profile()
        scope = self._cb_scope.currentData() or "subfile"
        if ed.file_path:
            if ed.document().isModified() and not self.save_editor(ed):
                return
        elif not (prof and scope in ("question", "main")):
            if mode_tu_dong or not self.save_editor_as(ed):  # phải có tệp thì pdflatex mới chạy được
                return
        req = CompileRequest(
            source_file=ed.file_path,
            source_text=ed.toPlainText(),
            cursor_line=ed.textCursor().blockNumber() + 1,
            main_profile=prof,
            compile_mode=mode,
            compile_scope=scope,
            use_fmt_cache=self.settings.use_fmt_cache,
            sync_pdf_to_source_dir=(mode == "release" or self.settings.sync_pdf_to_source_dir),
            pdflatex_cmd=self.settings.pdflatex_cmd,
        )

        self.bottom_panel.clear_messages()
        self.bottom_panel.setCurrentIndex(0)
        self._lbl_build.setText("⏳ Đang biên dịch...")

        self._compile_worker = CompileWorker(req, self)
        self._compile_worker.log_line.connect(self.bottom_panel.append_message)
        self._compile_worker.finished_result.connect(self._on_compile_finished)
        self._compile_worker.start()

    def _on_compile_finished(self, res: CompileResult) -> None:
        self._last_root_dir = res.tex_working_dir or self.settings.latex_root
        self._vi_tri = res.vi_tri
        self.bottom_panel.set_parsed_log(res.parsed_log)
        self._on_main_changed()

        # Mark error/warning lines on current editor
        ed = self.current_editor()
        if ed:
            markers: Dict[int, str] = {}
            cur_norm = os.path.normcase(os.path.abspath(ed.file_path)) if ed.file_path else ""
            for e in res.parsed_log.entries:
                if e.line > 0 and (
                    not e.file_path
                    or (cur_norm and os.path.normcase(os.path.abspath(e.file_path)) == cur_norm)
                ):
                    if e.severity == "error" or e.line not in markers:
                        markers[e.line] = e.severity
            ed.set_error_markers(markers)

        if res.ok and res.pdf_path:
            self.pdf_viewer.load_pdf(res.pdf_path, preserve_page=True)
            fmt_tag = "FMT" if res.used_fmt else "Std"
            n = res.parsed_log.error_count
            self._lbl_build.setText(
                f"{f'⚠ {n} lỗi, vẫn ra PDF:' if n else '✓'} {res.elapsed_sec:.2f}s ({fmt_tag}, {res.passes} pass, {res.parsed_log.page_count} trang)"
            )
        else:
            self._lbl_build.setText(f"✕ Lỗi biên dịch ({res.parsed_log.error_count} lỗi)")

    # ---------- SyncTeX ----------

    def sync_editor_to_pdf(self) -> None:
        ed = self.current_editor()
        if ed:
            cur = ed.textCursor()
            self._on_forward_sync(cur.blockNumber() + 1, cur.positionInBlock())

    def _on_forward_sync(self, line: int, col: int) -> None:
        ed = self.current_editor()
        if not ed or not ed.file_path or not self.pdf_viewer.current_pdf_path:
            return
        tep = ed.file_path
        if self._vi_tri:
            tep, line = self._vi_tri.ve_tam(tep, line)
        target = self.synctex.forward_search(
            tep, line, col, self.pdf_viewer.current_pdf_path, cwd=self._last_root_dir
        )
        if target:
            self.pdf_viewer.jump_to_page(target.page, target.y)

    def _on_inverse_sync(self, pdf_path: str, page: int, x_pt: float, y_pt: float) -> None:
        ed = self.current_editor()
        dang_mo = ed.file_path if ed else ""
        if self._vi_tri and dang_mo:
            dang_mo = self._vi_tri.tam if self._vi_tri._cung(dang_mo, self._vi_tri.goc) else dang_mo
        target = self.synctex.inverse_search(pdf_path, page, x_pt, y_pt, self._last_root_dir, dang_mo)
        if not target:
            return
        tep, line = target.file_path, target.line
        if self._vi_tri:
            tep, line = self._vi_tri.ve_goc(tep, line)
        if tep:
            self.jump_to_file_line(tep, line)

    def jump_to_file_line(self, filepath: str, line: int) -> None:
        ed = self.open_file(filepath) if filepath and Path(filepath).is_file() else self.current_editor()
        if ed:
            ed.goto_line(line)

    # ---------- Macros, Preview, Search, TikZ ----------

    def _run_toolbar_action(self, action: ToolbarAction) -> None:
        ed = self.current_editor()
        if not ed:
            return
        self.macro_engine.execute(
            action,
            ed,
            parent_widget=self,
            on_compile_preset=lambda preset: self.trigger_compile(preset or "turbo"),
            on_message=self.bottom_panel.append_message,
        )

    def open_toolbar_designer(self) -> None:
        dlg = ToolbarDesignerDialog(self.toolbar_store, self)
        dlg.toolbar_updated.connect(self.quick_toolbar.rebuild)
        dlg.exec()

    def preview_selection(self) -> None:
        ed = self.current_editor()
        if not ed:
            return
        cur = ed.textCursor()
        sel = cur.selectedText().replace("\u2029", "\n").strip()
        if not sel:
            QMessageBox.information(
                self, "Preview", "Hãy bôi đen một đoạn TikZ (hoặc lệnh \\pic...) để xem trước nhanh."
            )
            return
        item = TikzItem("sel", "Selection", "Preview", "", sel, sel, "user")
        if self._luong_xem and self._luong_xem.isRunning():
            return
        tuy_chon = dict(
            latex_root=self._last_root_dir,
            tikzset_path=self.settings.tikzset_path,
            pdflatex_cmd=self.settings.pdflatex_cmd,
            force=True,
        )
        self.bottom_panel.show_preview_image(None, "Đang dựng hình, lần đầu mất vài chục giây...")
        self._luong_xem = Luong(lambda _: render_tikz_thumbnail(item, **tuy_chon), self)
        self._luong_xem.xong.connect(
            lambda kq: self.bottom_panel.show_preview_image(str(kq[1]) if kq[0] and kq[1] else None, kq[2])
        )
        self._luong_xem.loi.connect(lambda e: self.bottom_panel.show_preview_image(None, e))
        self._luong_xem.start()

    def _on_tikzset_changed(self, path: str) -> None:
        self.settings.tikzset_path = path
        self.settings.save()

    def save_selection_to_tikz(self) -> None:
        ed = self.current_editor()
        sel = ed.textCursor().selectedText().replace("\u2029", "\n").strip() if ed else ""
        self._tikz_dock.show()
        self.tikz_panel.save_snippet_dialog(sel)

    def toggle_tikz_dock(self) -> None:
        self._tikz_dock.setVisible(not self._tikz_dock.isVisible())

    def toggle_bottom_panel(self) -> None:
        self.bottom_panel.setVisible(not self.bottom_panel.isVisible())

    def show_find_bar(self) -> None:
        self._find_bar.show()
        self._find_input.setFocus()
        self._find_input.selectAll()

    def _find_next(self) -> None:
        ed = self.current_editor()
        q = self._find_input.text()
        if not ed or not q:
            return
        if not ed.find(q):
            cur = ed.textCursor()
            cur.movePosition(cur.MoveOperation.Start)
            ed.setTextCursor(cur)
            ed.find(q)

    def _replace_one(self) -> None:
        ed = self.current_editor()
        if not ed:
            return
        cur = ed.textCursor()
        if cur.hasSelection() and cur.selectedText() == self._find_input.text():
            cur.insertText(self._replace_input.text())
        self._find_next()

    def _replace_all(self) -> None:
        ed = self.current_editor()
        q = self._find_input.text()
        if not ed or not q:
            return
        txt = ed.toPlainText()
        new_txt = txt.replace(q, self._replace_input.text())
        cur = ed.textCursor()
        cur.beginEditBlock()
        cur.select(cur.SelectionType.Document)
        cur.insertText(new_txt)
        cur.endEditBlock()

    def search_across_open_tabs(self, query: str) -> None:
        q = query.strip()
        if not q:
            return
        hits = []
        low_q = q.lower()
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, LatexCodeEditor):
                for ln, line_txt in enumerate(w.toPlainText().splitlines(), start=1):
                    if low_q in line_txt.lower():
                        hits.append((w.file_path, ln, line_txt))
        self.bottom_panel.set_search_results(hits)

    def toggle_comment(self) -> None:
        ed = self.current_editor()
        if not ed:
            return
        cur = ed.textCursor()
        start = cur.selectionStart()
        end = cur.selectionEnd()
        cur.setPosition(start)
        first_blk = cur.blockNumber()
        cur.setPosition(end)
        last_blk = cur.blockNumber()

        cur.beginEditBlock()
        for bnum in range(first_blk, last_blk + 1):
            blk = ed.document().findBlockByNumber(bnum)
            c = ed.textCursor()
            c.setPosition(blk.position())
            txt = blk.text()
            if txt.lstrip().startswith("%"):
                idx = txt.find("%")
                c.setPosition(blk.position() + idx)
                c.deleteChar()
            else:
                c.insertText("%")
        cur.endEditBlock()

    def unfold_all(self) -> None:
        ed = self.current_editor()
        if ed:
            ed.unfold_all()

    # ---------- Session ----------

    def _restore_session(self) -> None:
        if self.settings.window_geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode("ascii")))
            except Exception:
                pass

        opened = False
        for f in self.settings.open_files:
            if Path(f).is_file():
                self.open_file(f)
                opened = True
        if not opened:
            self.new_tab(
                "% Chào mừng đến với A2Tex-Studio!\n"
                "% Mở file .tex (Ctrl+O), thêm file Main trong 'Kho Main...' rồi nhấn F5 để biên dịch siêu tốc.\n",
                "Welcome.tex",
            )

    def _hoi_luu_truoc_khi_dong(self) -> bool:
        """Hỏi lưu từng tab còn dở. Trả về False nếu người dùng bấm Cancel."""
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if not (isinstance(w, LatexCodeEditor) and w.document().isModified()):
                continue
            self._tabs.setCurrentIndex(i)
            res = QMessageBox.question(
                self,
                "Chưa lưu thay đổi",
                f"Lưu thay đổi cho '{self._tabs.tabText(i).rstrip(' *')}'?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            )
            if res == QMessageBox.Cancel or (res == QMessageBox.Save and not self.save_editor(w)):
                return False
        return True

    def closeEvent(self, event) -> None:
        if not self._hoi_luu_truoc_khi_dong():
            event.ignore()
            return
        self._live_timer.stop()
        for t in self.findChildren(QThread):  # luồng còn chạy lúc hủy cửa sổ làm app sập
            if t.isRunning():
                t.requestInterruption()
                if not t.wait(3000):
                    t.terminate()
                    t.wait(1000)
        self.settings.open_files = [
            self._tabs.widget(i).file_path
            for i in range(self._tabs.count())
            if isinstance(self._tabs.widget(i), LatexCodeEditor) and self._tabs.widget(i).file_path
        ]
        self.settings.splitter_sizes = self._main_splitter.sizes()
        self.settings.editor_vsplitter_sizes = self._v_splitter.sizes()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.settings.save()
        super().closeEvent(event)
