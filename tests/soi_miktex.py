import os, subprocess, sys, tempfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
T = Path(tempfile.mkdtemp()).resolve(); f = T / "fmt"; g = T / "goc"; o = T / "ra"
for d in (f, g, o): d.mkdir()
(f / "d.tex").write_text("\\documentclass{article}\\usepackage{amsmath}\\dump\n")
(g / "phu.tex").write_text("PHU\n")
(o / "r.tex").write_text("\\begin{document}A \\input{phu}\n\n\\lenhsai\n\\end{document}\n")
def chay(*a, cwd=g, **e):
    p = subprocess.run(["pdflatex", *map(str, a)], cwd=cwd, env={**os.environ, **e}, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout + p.stderr
print(chay("-ini", "-interaction=nonstopmode", "-jobname=ff", f"-output-directory={f}", "&pdflatex", f / "d.tex")[-300:]); print(list(f.iterdir()))
c = ["-interaction=nonstopmode", "-file-line-error", "-jobname=j", "-synctex=1", f"-output-directory={o}"]
def thu(ten, *a, **k):
    for x in o.glob("j.*"): x.unlink()
    r = chay(*a, *c, o / "r.tex", **k); print("=====", ten, (o / "j.pdf").exists()); print(r[-500:] if not (o / "j.pdf").exists() else "")
thu("fmt day du", f"-fmt={(f/'ff.fmt').as_posix()}")
thu("fmt day du khong duoi", f"-fmt={(f/'ff').as_posix()}")
thu("undump day du", f"-undump={(f/'ff.fmt').as_posix()}")
thu("&", "&" + (f/'ff').as_posix())
thu("cwd=fmt, TEXINPUTS", "-fmt=ff", cwd=f, TEXINPUTS=f"{g};{o};")
thu("cwd=fmt, include-directory", "-undump=ff", f"-include-directory={g}", cwd=f)
print((Path(os.environ["LOCALAPPDATA"]) / "MiKTeX/miktex/log/pdflatex.log").read_text(errors="replace")[-1800:])
u = Path(os.environ["LOCALAPPDATA"]) / "MiKTeX/miktex/data/le"
print([str(x) for x in Path(os.environ["LOCALAPPDATA"], "MiKTeX").rglob("*.fmt")], [str(x) for x in Path("C:/ProgramData/MiKTeX").rglob("*.fmt")])
import shutil
(u / "pdftex").mkdir(parents=True, exist_ok=True); shutil.copy(f / "ff.fmt", u / "pdftex" / "ff.fmt")
thu("fmt trong data/le/pdftex", "-undump=ff")
for x in ("ff.fmt",): (g / x).write_bytes((f / x).read_bytes())
thu("fmt trong cwd", "-fmt=ff")
thu("khong fmt")
print("----- LOG"); p = subprocess.run(["pdflatex", *c, str(g / "x.tex")], cwd=g, capture_output=True)
(g / "x.tex").write_text("\\documentclass{article}\\begin{document}\nA\n\\lenhsai\n\\end{document}\n")
c += ["--max-print-line=2000"]
for e in ({}, {"max_print_line": "2000"}):
    for x in o.glob("j.*"): x.unlink()
    r = chay(*c, g / "x.tex", **e); print("ENV", e, "STDOUT", r[-700:]); print("LOG", (o / "j.log").read_bytes()[-1500:] if (o / "j.log").exists() else None, list(o.iterdir()))
