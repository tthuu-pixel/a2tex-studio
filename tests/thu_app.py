"""Mở app thật rồi biên dịch, nhảy SyncTeX, lưu tệp, chạy macro. Cần TeX Live."""

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# Tên tài khoản Windows có dấu và khoảng trắng. "Ấ" không có trong bảng mã 1252 lẫn 1258.
GOC = Path(tempfile.mkdtemp()).resolve()
T = GOC / os.environ.get("A2TEX_TEN_THU", "Nguyễn Ấn")
T.mkdir()
os.environ.update(A2TEX_CAI_DAT=str(T), APPDATA=str(T / "dl"), LOCALAPPDATA=str(T / "tam"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
(T / "dl").mkdir()

from PySide6.QtCore import QPointF, QTimer  # noqa: E402
from PySide6.QtPdfWidgets import QPdfView  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QFileDialog, QMessageBox  # noqa: E402

from studio import config  # noqa: E402
from studio.core.txs_importer import ToolbarAction  # noqa: E402
from studio.ui.main_window import MainWindow  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a: QMessageBox.Discard)
hoi = []
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a: hoi.append(a[2]))
w = MainWindow()
w.resize(1400, 800)
w.show()
hong = 0


def dat(ten, dung, them=""):
    global hong
    hong += not dung
    print("đạt " if dung else "HỎNG", ten, them if not dung else "", flush=True)
    if not dung and "SyncTeX" in ten or not dung and "bấm vào" in ten:
        import gzip
        for x in Path(w.pdf_viewer.current_pdf_path).parent.glob("*.synctex.gz"):
            print("   ", [d for d in gzip.decompress(x.read_bytes()).splitlines() if d.startswith(b"Input:") and b".tex" in d and b"texmf" not in d][:8], flush=True)
    if not dung and "TikZ" in ten:
        for x in [*config.get_local_cache_dir().rglob("tikz_preview*.log"), *config.get_local_cache_dir().rglob("preview.log")]:
            print("   ", x.name, [d for d in x.read_text("utf-8", "replace").splitlines() if d.startswith("!") or ": " in d and "rror" in d][:6], flush=True)
    if not dung:
        print("      " + "\n      ".join(w.bottom_panel._messages.toPlainText()[-900:].splitlines()), flush=True)


def cho(dieu_kien, s=170):
    t = time.time()
    while not dieu_kien() and time.time() - t < s:
        app.processEvents()
        time.sleep(0.01)
    return dieu_kien()


def dich(che_do="turbo", pham_vi=0):
    w._cb_scope.setCurrentIndex(pham_vi)
    w.trigger_compile(che_do)
    cho(lambda: not w._lbl_build.text().startswith("⏳") and not w._compile_worker.isRunning())
    return w._lbl_build.text()


def loi():
    return [(Path(e.file_path).name, e.line) for e in w.bottom_panel._all_log_entries if e.severity == "error"]


def di_ve(tep, dong):
    """Mã -> PDF -> bấm đúng chỗ đó -> mã. Trả về tệp và dòng quay về."""
    w.open_file(str(tep)).goto_line(1)
    t = w.synctex.forward_search(*(w._vi_tri.ve_tam(str(tep), dong) if w._vi_tri else (str(tep), dong)), 0,
                                 w.pdf_viewer.current_pdf_path, cwd=w._last_root_dir)
    if not t:
        return "không có PDF", 0
    w._on_inverse_sync(w.pdf_viewer.current_pdf_path, t.page, t.x + 3, t.y - 2)
    ed = w.current_editor()
    return Path(ed.file_path).name, ed.textCursor().blockNumber() + 1


# ----- Tệp chưa lưu -----
f0 = T / "mới tạo.tex"
QFileDialog.getSaveFileName = staticmethod(lambda *a: (str(f0), ""))
w.current_editor().setPlainText("\\documentclass{article}\n\\begin{document}\nXin\n\\end{document}\n")
r = dich()
dat("tệp chưa lưu: hỏi chỗ lưu rồi biên dịch", r.startswith("✓") and f0.is_file(), r)

# ----- Tệp riêng, không có Main -----
f = T / "bài thử.tex"
doan = "\n\n".join(f"Doan so {i}." for i in range(1, 9))
f.write_text("\\documentclass{article}\n\\begin{document}\n" + doan + "\n\\newpage\n" + doan + "\n\\end{document}\n", encoding="utf-8")
ed = w.open_file(str(f))
r = dich()
dat("tệp riêng", r.startswith("✓") and "2 trang" in r, r)
dat("tệp riêng: SyncTeX đi về", di_ve(f, 23) == ("bài thử.tex", 23), str(di_ve(f, 23)))

v = w.pdf_viewer._view
for che_do in (QPdfView.ZoomMode.FitToWidth, QPdfView.ZoomMode.FitInView, QPdfView.ZoomMode.Custom):
    v.setZoomMode(che_do)
    v.setZoomFactor(1.5)
    app.processEvents()
    v.verticalScrollBar().setValue(0)
    v.pageNavigator().jump(1, QPointF(0, 0))
    app.processEvents()
    y0 = v.verticalScrollBar().value()
    tr, x, y = v._vi_tri_pdf(QPointF(v.viewport().width() / 2, 200))
    rong = v.document().pagePointSize(0).width()
    # Cuộn tới đầu trang 2 thì điểm trên cùng phải là y = 0 của trang 2.
    tr0, _, yd = v._vi_tri_pdf(QPointF(v.viewport().width() / 2, 1))
    cuon_ngang = v.horizontalScrollBar().maximum() > 0
    dung = y0 > 0 and (cuon_ngang or abs(x - rong / 2) < 2) and (tr0 == 2 and yd < 8 or v.verticalScrollBar().value() == v.verticalScrollBar().maximum())
    dat(f"tọa độ bấm trên PDF, {che_do.name}", dung, f"trang {tr0} y={yd:.1f} x={x:.1f}/{rong / 2:.1f}")

ed.setPlainText("\\documentclass{article}\n\\begin{document}\nA\n\\lenhsai\n\\end{document}\n")
ed.document().setModified(True)
r = dich()
dat("lỗi lệnh: đúng tệp, đúng dòng", loi() == [("bài thử.tex", 4)] and 4 in ed._error_lines and "1 lỗi" in r, f"{loi()} {r}")
ed.setPlainText("\\documentclass{khongcolopnay}\n\\begin{document}a\\end{document}\n")
ed.document().setModified(True)
r = dich()
dat("lỗi nặng: không lấy PDF cũ", r.startswith("✕"), r)

# ----- Main + subfile + .fmt -----
goc = T / "Tài liệu"
(goc / "bai").mkdir(parents=True)
main = goc / "Main-Thu.tex"
main.write_text("""\\documentclass{article}
\\usepackage{amsmath,tikz,subfiles}
% chú thích
\\newtheorem{ex}{Cau}

\\begin{document}
Mo dau

\\subfile{bai/b1}

Cuoi bai
\\end{document}
""", encoding="utf-8")
b1 = goc / "bai" / "b1.tex"
b1.write_text("""\\documentclass[../Main-Thu]{subfiles}
\\begin{document}
\\begin{ex}
Cau mot
\\end{ex}

\\begin{ex}
Cau hai

dong cuoi
\\end{ex}
\\end{document}
""", encoding="utf-8")
prof = w.vault.add_main(str(main))
w._reload_main_combo()
ed = w.open_file(str(b1))
for pv, ten in ((0, "subfile"), (1, "một câu"), (2, "cả Main")):
    for cd in ("turbo", "release"):
        w.open_file(str(b1)).goto_line(10)
        r = dich(cd, pv)
        dat(f"{ten}, {cd}", r.startswith("✓") and (("FMT" in r) == (cd == "turbo")), r + str(loi()))
        dat(f"{ten}, {cd}: SyncTeX đi về", di_ve(b1, 10) == ("b1.tex", 10), str(di_ve(b1, 10)))
    if pv == 2:
        r = dich("turbo", pv)
        dat("cả Main: SyncTeX về Main", di_ve(main, 11) == ("Main-Thu.tex", 11), str(di_ve(main, 11)))
ed = w.open_file(str(b1))
ed.goto_line(10)
ed.insertPlainText("\\lenhsai ")
r = dich("turbo", 1)
dat("một câu: dòng lỗi trỏ về tệp gốc", loi() == [("b1.tex", 10)], str(loi()))

# ----- Main gọi bài bằng \\input, không có gói subfiles; chân trang vẽ bằng remember picture -----
g2 = T / "Main kieu input"
(g2 / "data").mkdir(parents=True)
tam_dir = config.get_local_cache_dir()
print("     thư mục tạm:", tam_dir)
dat("thư mục tạm không có dấu", str(tam_dir).isascii())
m2 = g2 / "main.tex"
m2.write_text("""\\documentclass{article}
\\usepackage{tikz}
\\newtheorem{bt}{Bai}
\\AddToHook{shipout/background}{\\put(0,0){\\begin{tikzpicture}[remember picture,overlay]
\\node at (current page.center) {LOGO};\\end{tikzpicture}}}
\\begin{document}
\\input{data/bai1}
\\end{document}
""", encoding="utf-8")
d1 = g2 / "data" / "bai1.tex"
d1.write_text("\\begin{bt}\nMot\n\\end{bt}\n\n\\begin{bt}\nHai\n\\end{bt}\n"
              "\\newwrite\\da\\immediate\\openout\\da=ansbook/x.tex \\immediate\\closeout\\da\n", encoding="utf-8")
p2 = w.vault.add_main(str(m2))
w.settings.active_main_id = p2.id
w._reload_main_combo()
w.open_file(str(d1)).goto_line(6)
r = dich("turbo", 0)
dat("bài \\input: lần đầu chạy 2 lượt", r.startswith("✓") and "2 pass" in r, r + str(loi()))
dat("bài \\input: SyncTeX đi về", di_ve(d1, 6) == ("bai1.tex", 6), str(di_ve(d1, 6)))
r = dich("turbo", 0)
dat("bài \\input: lần sau 1 lượt", r.startswith("✓") and "1 pass" in r, r)
r = dich("turbo", 1)
dat("bài \\input: một câu", r.startswith("✓"), r + str(loi()))
d2 = g2 / "data" / "bài số 2.tex"
d2.write_text("\\begin{bt}\nBa\n\\end{bt}\n\n\\begin{bt}\nBon\n\\end{bt}\n", encoding="utf-8")
w.open_file(str(d2)).goto_line(6)
r = dich("turbo", 0)
dat("bài có tên tiếng Việt và khoảng trắng", r.startswith("✓") and "FMT" in r, r + str(loi()))
dat("bài có tên tiếng Việt: SyncTeX đi về", di_ve(d2, 6) == ("bài số 2.tex", 6), str(di_ve(d2, 6)))
w.open_file(str(m2))
r = dich("turbo", 0)
dat("đang mở chính tệp Main", r.startswith("✓"), r + str(loi()))
w.open_file(str(f0))
r = dich("turbo", 0)
dat("tệp có documentclass riêng không dùng Main đang chọn", r.startswith("✓") and "FMT" not in r, r + str(loi()))
w.vault.remove_main(p2.id)

# Dịch cả Main, đang mở bài khác, bấm vào chữ của bài có tên tiếng Việt.
m4 = g2 / "main-khong-logo.tex"
m4.write_text("\\documentclass{article}\n\\newtheorem{bt}{Bai}\n\\begin{document}\n\\input{data/bai1}\n"
              "\\newpage\n\\input{data/bài số 2}\n\\end{document}\n", encoding="utf-8")
p4 = w.vault.add_main(str(m4))
w.settings.active_main_id = p4.id
w._reload_main_combo()
w.open_file(str(d2)).goto_line(1)
w.open_file(str(d1))
r = dich("turbo", 2)
t = w.synctex.forward_search(str(d2), 6, 0, w.pdf_viewer.current_pdf_path, cwd=str(g2))
if t:
    w._on_inverse_sync(w.pdf_viewer.current_pdf_path, t.page, t.x + 3, t.y - 2)
ed = w.current_editor()
kq = (t and t.page, Path(ed.file_path).name, ed.textCursor().blockNumber() + 1)
dat("cả Main: bấm vào bài khác có tên tiếng Việt", kq == (2, "bài số 2.tex", 6), f"{r} {kq}")
w.vault.remove_main(p4.id)

# ----- Dịch riêng khối tại con trỏ với từng môi trường -----
g3 = T / "Moi truong"
g3.mkdir()
m3 = g3 / "main.tex"
mt = "ex bt vd dang tomtat luuy note nx dl dn".split()
m3.write_text("\\documentclass{article}\n\\usepackage{amsmath,tikz,multicol,enumerate}\n"
              + "".join(f"\\newenvironment{{{x}}}[1][]{{\\par MO-{x}: }}{{\\par DONG-{x} }}\n" for x in mt)
              + "\\newcommand{\\loigiai}[1]{\\par #1}\n\\begin{document}\n\\input{bai}\n\\end{document}\n", encoding="utf-8")
nd, dong_cua = ["\\section{Dau}"], {}
for x in mt:
    nd += ["% \\begin{ex} dong chu thich", f"\\begin{{{x}}}", f"Noi dung {x} 50\\% xong"]
    dong_cua[x] = len(nd)
    nd += ["\\loigiai{", "\\begin{align*}", "a&=b", "\\end{align*}", "}", "%\\end{" + x + "}",
           "\\begin{tikzpicture}\\draw (0,0)--(1,1);\\end{tikzpicture}", f"\\end{{{x}}}", ""]
nd += ["\\begin{dang}", "Trong dang", "\\begin{multicols}{2}", "\\begin{ex}", "Cau trong cot", "\\end{ex}\\begin{bt}", "Sat nhau",
       "\\end{bt}", "\\end{multicols}", "\\end{dang}", "", "\\begin{align*}", "x&=1", "\\end{align*}"]
k0 = nd.index("Trong dang") + 1
b3 = g3 / "bai.tex"
b3.write_text("\n".join(nd) + "\n", encoding="utf-8")
p3 = w.vault.add_main(str(m3))
w.settings.active_main_id = p3.id
w._reload_main_combo()


def chu_pdf():
    d = w.pdf_viewer._view.document()
    return " ".join(d.getAllText(i).text() for i in range(d.pageCount()))


def mot_khoi(ten, dong, co, khong=()):
    w.open_file(str(b3)).goto_line(dong)
    r = dich("turbo", 1)
    c = chu_pdf()
    dat(f"khối tại con trỏ: {ten}", r.startswith("✓") and all(x in c for x in co) and not any(x in c for x in khong), f"{r} | {c[:200]!r}")


for x in mt:
    mot_khoi(x, dong_cua[x], [f"MO-{x}:", f"DONG-{x}"], [f"MO-{y}:" for y in mt if y != x])
    mot_khoi(f"{x}, con trỏ trong align* của lời giải", dong_cua[x] + 3, [f"MO-{x}:", f"DONG-{x}"])
mot_khoi("ex nằm trong dang và multicols", k0 + 3, ["Cau trong cot"], ["Trong dang", "Sat nhau"])
mot_khoi("bt viết liền sau ex trên một dòng", k0 + 5, ["Sat nhau"], ["Cau trong cot"])
mot_khoi("dang chứa câu", k0, ["Trong dang", "Cau trong cot", "Sat nhau"], ["MO-tomtat:"])
w.vault.remove_main(p3.id)

# ----- .fmt hỏng hoặc của bản TeX khác -----
prof = w.vault.add_main(str(main))
w.settings.active_main_id = prof.id
w._reload_main_combo()
w.open_file(str(b1)).goto_line(10)
b1.write_text(b1.read_text("utf-8").replace("\\lenhsai ", ""), encoding="utf-8")
for t in config.get_local_cache_dir().rglob("main_*.fmt"):
    t.write_bytes(b"hong")
r = dich("turbo", 1)
dat(".fmt hỏng: vẫn ra PDF", r.startswith("✓") or "vẫn ra PDF" in r, r)

# ----- Thiếu TeX, tệp cũ, macro, xem trước -----
w.settings.pdflatex_cmd = "khong-co-lenh-nay"
w.vault.remove_main(prof.id)
w._reload_main_combo()
r = dich()
dat("thiếu pdflatex: báo rõ, không treo", r.startswith("✕") and "TeX Live" in w.bottom_panel._messages.toPlainText(), r)
w.settings.pdflatex_cmd = "pdflatex"

g = T / "cu.tex"
g.write_bytes(b"caf\xe9\nhai\n")
w.save_editor(w.open_file(str(g)))
dat("lưu tệp không phải UTF-8 vẫn nguyên", g.read_bytes() == b"caf\xe9\nhai\n", str(g.read_bytes()))
f.write_bytes("Tiếng Việt\r\nhai\r\n".encode())
w.close_tab(next(i for i in range(w._tabs.count()) if w._tabs.widget(i).file_path == str(f)))
w.save_editor(w.open_file(str(f)))
dat("lưu tệp UTF-8 vẫn nguyên", f.read_bytes() == "Tiếng Việt\r\nhai\r\n".encode())

ed = w.new_tab()


def bam():
    d = app.activeModalWidget()
    if d:
        d.findChild(QComboBox).setCurrentIndex(1)
        d.accept()


QTimer.singleShot(500, bam)
w._run_toolbar_action(ToolbarAction("x", "x", kind="txs_script", payload="""%SCRIPT
var d = new UniversalInputDialog(); d.setWindowTitle("A");
d.add(["một", "hai"], "Số", "n"); d.add("q", "Chữ", "c"); d.add(true, "Có", "k");
if (d.exec() != null) editor.write(d.get("n") + d.get("c") + d.get("k"));"""))
dat("macro TeXstudio có hộp nhập", ed.toPlainText() == "haiqtrue", ed.toPlainText())

bo = goc / "Bộ hình.tex"
bo.write_text("\\tikzset{netdo/.style={red,thick}}\n", encoding="utf-8")
for tm in ("", str(goc), "tikzset"):
    if tm == "tikzset":
        w.settings.tikzset_path, tm = str(bo), str(goc)
        ed.setPlainText("\\begin{tikzpicture}\n\\draw[netdo] (0,0) circle(1);\n\\end{tikzpicture}")
        ten_tm = "Tikzset có dấu"
    else:
        ten_tm = f"thư mục gốc {'có' if tm else 'trống'}"
        ed.setPlainText("\\begin{tikzpicture}\n\\draw (0,0) circle(1) node {$x^2$};\n\\end{tikzpicture}")
    ed.selectAll()
    w._last_root_dir = tm
    w.preview_selection()
    cho(lambda: w._luong_xem and not w._luong_xem.isRunning())
    app.processEvents()
    s = w.bottom_panel._prev_status.text()
    dat("xem trước TikZ có dùng .fmt", any(config.get_local_cache_dir().rglob("tikz_preview_*.fmt")))
    dat(f"xem trước TikZ ({ten_tm})", s == "OK" and not w.bottom_panel._prev_img.pixmap().isNull(), s)
w.tikz_panel.store.save_user_item("Hình tròn", "Hình học", "tron", ed.toPlainText())
w.tikz_panel.reload_library()
w.tikz_panel._list.setCurrentRow(0)
cho(lambda: not w.tikz_panel._worker.isRunning())
app.processEvents()
dat("thư viện TikZ: ảnh xem trước", not w.tikz_panel._prev_lbl.pixmap().isNull(), w.tikz_panel._prev_lbl.text())

w.open_file(str(b1))
w.trigger_compile("turbo")
dat("đóng app khi đang biên dịch", w.close())
app.processEvents()
dat("cài đặt được lưu", "b1.tex" in json.loads((T / "dl" / "A2Tex-Studio-Public" / "settings.json").read_text("utf-8"))["active_file"] or
    any("b1.tex" in x for x in json.loads((T / "dl" / "A2Tex-Studio-Public" / "settings.json").read_text("utf-8"))["open_files"]))
shutil.rmtree(GOC, ignore_errors=True)
if not str(T).isascii():
    shutil.rmtree(config.get_local_cache_dir(), ignore_errors=True)
print("Hỏng:", hong, "| thông báo:", hoi)
sys.exit(bool(hong))
