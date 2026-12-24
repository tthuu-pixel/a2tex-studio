"""Import TeXstudio .txsprofile (CustomToolBar + customIcons) and .txsMacro JSON files."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from studio.config import DEFAULT_TXS_PROFILE, get_app_data_dir


@dataclass
class ToolbarAction:
    id: str
    label: str
    tooltip: str = ""
    kind: str = "snippet"  # snippet | wrap | txs_script | compile_preset | builtin
    payload: str = ""
    icon_path: str = ""
    badge_text: str = ""
    badge_bg: str = "#0e639c"
    badge_fg: str = "#ffffff"
    shortcut: str = ""
    group: str = "custom"  # custom | math
    txs_macro_path: str = ""


def _parse_custom_icons(profile_text: str) -> Dict[str, str]:
    """Decode Qt QVariant UTF-16BE customIcons line from a .txsprofile file."""
    icon_map: Dict[str, str] = {}
    for line in profile_text.splitlines():
        if not line.startswith("customIcons=@Variant("):
            continue
        raw = line[len("customIcons=@Variant(") : -1]
        try:
            b = raw.encode("latin1").decode("unicode_escape").encode("latin1")
            u16 = b.decode("utf-16be", errors="ignore")
            tokens = re.findall(
                r"(?:main/macros/tag\d+|[A-Za-z]:/[^\x00-\x1f]+?\.(?:png|svg|ico|jpg|jpeg))",
                u16,
            )
            i = 0
            while i + 1 < len(tokens):
                if tokens[i].startswith("main/macros/tag") and not tokens[i + 1].startswith(
                    "main/macros/tag"
                ):
                    icon_map[tokens[i]] = tokens[i + 1]
                    i += 2
                else:
                    i += 1
        except Exception:
            pass
        break
    return icon_map


def _make_short_badge(name: str, fallback: str) -> str:
    clean = re.sub(r"^\d+\.\s*", "", name).strip()
    if not clean:
        return fallback[:4]
    words = clean.split()
    if len(words) == 1:
        return words[0][:4].upper()
    return "".join(w[0] for w in words[:3] if w).upper()


_BADGE_PALETTE = [
    "#0e639c",
    "#1b7f4b",
    "#8e44ad",
    "#c0392b",
    "#d35400",
    "#16a085",
    "#2980b9",
    "#b7950b",
]


def import_txs_profile(
    profile_path: str = DEFAULT_TXS_PROFILE,
    macro_dir: Optional[str] = None,
) -> List[ToolbarAction]:
    """Import ordered custom toolbar actions + icons + scripts from a TeXstudio profile."""
    p = Path(profile_path)
    if not p.is_file():
        return default_toolbar_actions()

    txt = p.read_text(encoding="utf-8", errors="replace")
    icon_map = _parse_custom_icons(txt)

    toolbar_tags: List[str] = []
    for line in txt.splitlines():
        if line.startswith("CustomToolBar="):
            raw_list = line[len("CustomToolBar=") :].strip()
            toolbar_tags = [x.strip() for x in raw_list.split(",") if x.strip()]
            break

    mdir = Path(macro_dir) if macro_dir else (Path(os.environ.get("APPDATA", "")) / "texstudio" / "macro")
    actions: List[ToolbarAction] = []

    for idx, tag_ref in enumerate(toolbar_tags):
        m = re.match(r"main/macros/tag(\d+)$", tag_ref)
        if not m:
            continue
        num = int(m.group(1))
        macro_file = mdir / f"Macro_{num}.txsMacro"
        icon_path = icon_map.get(tag_ref, "")
        if icon_path and not Path(icon_path).is_file():
            icon_path = ""

        if macro_file.is_file():
            try:
                data = json.loads(macro_file.read_text(encoding="utf-8"))
                name = str(data.get("name") or f"Macro {num}")
                mtype = str(data.get("type") or "Snippet")
                tag_lines = data.get("tag") or []
                payload = "\n".join(str(x) for x in tag_lines)
                shortcut = str(data.get("shortcut") or "")
                desc = str(data.get("description") or name)
                kind = "txs_script" if mtype.lower() == "script" else "snippet"
                actions.append(
                    ToolbarAction(
                        id=f"txs_tag{num}",
                        label=name,
                        tooltip=f"{name}" + (f" ({shortcut})" if shortcut else ""),
                        kind=kind,
                        payload=payload,
                        icon_path=icon_path,
                        badge_text=_make_short_badge(name, f"M{num}"),
                        badge_bg=_BADGE_PALETTE[idx % len(_BADGE_PALETTE)],
                        shortcut=shortcut,
                        group="custom",
                        txs_macro_path=str(macro_file),
                    )
                )
                continue
            except Exception:
                pass

        # Fallback if macro JSON file is missing
        actions.append(
            ToolbarAction(
                id=f"txs_tag{num}",
                label=f"Tag {num}",
                tooltip=f"TeXstudio macro tag{num}",
                kind="snippet",
                payload="",
                icon_path=icon_path,
                badge_text=f"T{num}",
                badge_bg=_BADGE_PALETTE[idx % len(_BADGE_PALETTE)],
                group="custom",
            )
        )

    return actions if actions else default_toolbar_actions()


def default_toolbar_actions() -> List[ToolbarAction]:
    """Built-in starter quick-action buttons if no TeXstudio profile is loaded."""
    return [
        ToolbarAction(
            id="env_ex",
            label="Câu trắc nghiệm (ex)",
            tooltip="Chèn môi trường \\begin{ex}...\\end{ex}",
            kind="snippet",
            payload="\\begin{ex}\n\t%|\n\t\\choice\n\t{\\True }\n\t{}\n\t{}\n\t{}\n\t\\loigiai{\n\t\t\n\t}\n\\end{ex}\n",
            badge_text="EX",
            badge_bg="#0e639c",
            shortcut="Ctrl+Alt+E",
        ),
        ToolbarAction(
            id="env_bt",
            label="Bài tập (bt)",
            tooltip="Chèn môi trường \\begin{bt}...\\end{bt}",
            kind="snippet",
            payload="\\begin{bt}\n\t%|\n\t\\loigiai{\n\t\t\n\t}\n\\end{bt}\n",
            badge_text="BT",
            badge_bg="#1b7f4b",
        ),
        ToolbarAction(
            id="env_vd",
            label="Ví dụ (vd)",
            tooltip="Chèn môi trường \\begin{vd}...\\end{vd}",
            kind="snippet",
            payload="\\begin{vd}\n\t%|\n\t\\loigiai{\n\t\t\n\t}\n\\end{vd}\n",
            badge_text="VD",
            badge_bg="#8e44ad",
        ),
        ToolbarAction(
            id="cmd_loigiai",
            label="Lời giải",
            tooltip="Chèn \\loigiai{...}",
            kind="snippet",
            payload="\\loigiai{\n\t%s%|\n}",
            badge_text="LG",
            badge_bg="#c0392b",
        ),
        ToolbarAction(
            id="cmd_choiceTF",
            label="Đúng/Sai (choiceTF)",
            tooltip="Chèn \\choiceTF",
            kind="snippet",
            payload="\\choiceTF\n\t{\\True %|}\n\t{}\n\t{}\n\t{}\n",
            badge_text="TF",
            badge_bg="#d35400",
        ),
        ToolbarAction(
            id="cmd_shortans",
            label="Trả lời ngắn",
            tooltip="Chèn \\shortans{...}",
            kind="snippet",
            payload="\\shortans{%s%|}",
            badge_text="TLN",
            badge_bg="#16a085",
        ),
        ToolbarAction(
            id="env_tikz",
            label="Khung TikZ",
            tooltip="Chèn khung \\begin{tikzpicture}...\\end{tikzpicture}",
            kind="snippet",
            payload="\\begin{center}\n\t\\begin{tikzpicture}[scale=1, font=\\footnotesize, line join=round, line cap=round, >=stealth]\n\t\t%|\n\t\\end{tikzpicture}\n\\end{center}\n",
            badge_text="TikZ",
            badge_bg="#2980b9",
        ),
        ToolbarAction(
            id="cmd_heva",
            label="Hệ phương trình",
            tooltip="Chèn \\heva{...}",
            kind="snippet",
            payload="\\heva{& %| \\\\ & }",
            badge_text="Hệ",
            badge_bg="#7f8c8d",
        ),
        ToolbarAction(
            id="cmd_hoac",
            label="Hoặc",
            tooltip="Chèn \\hoac{...}",
            kind="snippet",
            payload="\\hoac{& %| \\\\ & }",
            badge_text="Hoặc",
            badge_bg="#7f8c8d",
        ),
        ToolbarAction(
            id="builtin_clean_blank",
            label="Xóa dòng trống",
            tooltip="Xóa các dòng trống trong vùng chọn hoặc toàn file",
            kind="builtin",
            payload="remove_empty_lines",
            badge_text="CLN",
            badge_bg="#555555",
        ),
    ]


class ToolbarStore:
    """Persists custom quick-action toolbar buttons to %APPDATA%\\A2Tex-Studio\\toolbar.json."""

    def __init__(self, store_path: Optional[Path] = None) -> None:
        self.store_path = store_path or (get_app_data_dir() / "toolbar.json")
        self.actions: List[ToolbarAction] = []
        self.load()

    def load(self) -> None:
        if self.store_path.exists():
            try:
                raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                valid = {f.name for f in ToolbarAction.__dataclass_fields__.values()}
                self.actions = [
                    ToolbarAction(**{k: v for k, v in item.items() if k in valid})
                    for item in raw
                    if isinstance(item, dict)
                ]
                if self.actions:
                    return
            except Exception:
                pass
        # Clean release starts with built-in default buttons; users can import their own .txsprofile anytime.
        self.actions = default_toolbar_actions()
        self.save()

    def save(self) -> None:
        self.store_path.write_text(
            json.dumps([asdict(a) for a in self.actions], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
