"""Dark IDE theme inspired by TeXstudio Dark & VS Code Dark+."""

DARK_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #1e1e1e;
    color: #d4d4d4;
    font-family: "Segoe UI", sans-serif;
    font-size: 9.5pt;
}
QMenuBar {
    background-color: #252526;
    color: #cccccc;
    border-bottom: 1px solid #333333;
    padding: 2px;
}
QMenuBar::item:selected {
    background-color: #094771;
    color: #ffffff;
}
QMenu {
    background-color: #252526;
    color: #d4d4d4;
    border: 1px solid #454545;
    padding: 4px 0;
}
QMenu::item {
    padding: 5px 24px 5px 18px;
}
QMenu::item:selected {
    background-color: #094771;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #3c3c3c;
    margin: 4px 8px;
}
QToolBar {
    background-color: #252526;
    border-bottom: 1px solid #333333;
    spacing: 2px;
    padding: 2px 4px;
}
QToolButton {
    background-color: transparent;
    color: #d4d4d4;
    border: 1px solid transparent;
    border-radius: 3px;
    padding: 2px 5px;
}
QToolButton:hover {
    background-color: #37373d;
    border: 1px solid #4e4e56;
}
QToolButton:pressed, QToolButton:checked {
    background-color: #094771;
    border: 1px solid #007acc;
}
QTabWidget::pane {
    border: 1px solid #333333;
    background-color: #1e1e1e;
}
QTabBar::tab {
    background-color: #2d2d2d;
    color: #9e9e9e;
    border: 1px solid #252526;
    border-bottom: none;
    padding: 5px 12px;
    margin-right: 1px;
}
QTabBar::tab:selected {
    background-color: #1e1e1e;
    color: #ffffff;
    border-top: 2px solid #007acc;
}
QTabBar::tab:hover:!selected {
    background-color: #383838;
    color: #e0e0e0;
}
QSplitter::handle {
    background-color: #2d2d30;
}
QSplitter::handle:hover {
    background-color: #007acc;
}
QPlainTextEdit, QTextEdit {
    background-color: #1e1e1e;
    color: #d4d4d4;
    border: none;
    selection-background-color: #264f78;
    selection-color: #ffffff;
}
QLineEdit, QComboBox, QSpinBox {
    background-color: #2d2d30;
    color: #e0e0e0;
    border: 1px solid #454545;
    border-radius: 3px;
    padding: 3px 6px;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #007acc;
}
QComboBox::drop-down {
    border: none;
    width: 18px;
}
QComboBox QAbstractItemView {
    background-color: #252526;
    color: #e0e0e0;
    selection-background-color: #094771;
    border: 1px solid #454545;
}
QPushButton {
    background-color: #333337;
    color: #e0e0e0;
    border: 1px solid #4c4c52;
    border-radius: 3px;
    padding: 4px 10px;
}
QPushButton:hover {
    background-color: #3e3e44;
    border-color: #007acc;
}
QPushButton:pressed {
    background-color: #094771;
}
QPushButton#PrimaryBtn {
    background-color: #0e639c;
    border: 1px solid #1177bb;
    color: #ffffff;
    font-weight: bold;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1177bb;
}
QPushButton#TurboBtn {
    background-color: #1b7f4b;
    border: 1px solid #26a260;
    color: #ffffff;
    font-weight: bold;
}
QPushButton#TurboBtn:hover {
    background-color: #23995b;
}
QTreeWidget, QListWidget, QTableWidget {
    background-color: #1e1e1e;
    color: #d4d4d4;
    border: 1px solid #333333;
    alternate-background-color: #242426;
}
QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {
    background-color: #094771;
    color: #ffffff;
}
QHeaderView::section {
    background-color: #252526;
    color: #cccccc;
    padding: 4px 6px;
    border: 1px solid #333333;
}
QDockWidget {
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
    color: #e0e0e0;
}
QDockWidget::title {
    background-color: #252526;
    padding: 5px 8px;
    border-bottom: 1px solid #333333;
    font-weight: bold;
}
QStatusBar {
    background-color: #007acc;
    color: #ffffff;
}
QStatusBar QLabel {
    color: #ffffff;
    background: transparent;
    padding: 0 6px;
}
QScrollBar:vertical {
    background: #1e1e1e;
    width: 11px;
}
QScrollBar::handle:vertical {
    background: #424242;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #5c5c5c;
}
QScrollBar:horizontal {
    background: #1e1e1e;
    height: 11px;
}
QScrollBar::handle:horizontal {
    background: #424242;
    min-width: 24px;
    border-radius: 4px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QProgressBar {
    background-color: #2d2d30;
    border: 1px solid #3e3e42;
    border-radius: 3px;
    text-align: center;
    color: #ffffff;
}
QProgressBar::chunk {
    background-color: #0e639c;
}
"""

SYNTAX_COLORS = {
    "background": "#1e1e1e",
    "foreground": "#d4d4d4",
    "current_line": "#282a2e",
    "gutter_bg": "#252526",
    "gutter_fg": "#858585",
    "gutter_active_fg": "#c6c6c6",
    "comment": "#6a9955",
    "command": "#569cd6",
    "section": "#c586c0",
    "env_keyword": "#4ec9b0",
    "env_name": "#dcdcaa",
    "math": "#9cdcfe",
    "math_delim": "#d7ba7d",
    "custom_macro": "#ce9178",  # \choice, \loigiai, \hoac, \heva...
    "brace_match_bg": "#3b514d",
    "brace_match_fg": "#ffd700",
    "error_line_bg": "#4b1818",
    "warning_line_bg": "#4b3e18",
    "search_match_bg": "#515c6a",
}
