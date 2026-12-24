"""Kho Main (Main Vault) management for clean release."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from studio.config import get_app_data_dir


@dataclass
class MainProfile:
    id: str
    name: str
    path: str
    root_dir: str
    category: str = "Tài liệu"
    pinned: bool = False
    is_a5: bool = False
    is_eng: bool = False
    engine: str = "pdflatex"

    @property
    def exists(self) -> bool:
        return Path(self.path).is_file()


def _make_profile_id(path: str) -> str:
    norm = os.path.normcase(os.path.abspath(path))
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


def _classify_main(tex_path: Path) -> Dict[str, object]:
    name = tex_path.stem
    try:
        head = tex_path.read_text(encoding="utf-8", errors="ignore")[:4000]
    except Exception:
        head = ""
    is_a5 = "A5" in name.upper() or "2 on 1" in head
    is_eng = "ENG" in name.upper()
    if is_a5:
        cat = "Khổ A5"
    elif is_eng:
        cat = "Tiếng Anh"
    else:
        cat = "Tài liệu"
    return {
        "category": cat,
        "is_a5": is_a5,
        "is_eng": is_eng,
    }


class MainVault:
    """Manages the persistent library of LaTeX Main files (starts empty)."""

    def __init__(self, vault_path: Optional[Path] = None) -> None:
        self.vault_path = vault_path or (get_app_data_dir() / "main_vault.json")
        self.profiles: List[MainProfile] = []
        self.load()

    def load(self) -> None:
        if self.vault_path.exists():
            try:
                raw = json.loads(self.vault_path.read_text(encoding="utf-8"))
                valid = {f.name for f in MainProfile.__dataclass_fields__.values()}
                self.profiles = [
                    MainProfile(**{k: v for k, v in item.items() if k in valid})
                    for item in raw
                    if isinstance(item, dict) and item.get("path")
                ]
            except Exception:
                self.profiles = []

    def save(self) -> None:
        self.vault_path.write_text(
            json.dumps([asdict(p) for p in self.profiles], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add_main(self, tex_path: str, name: Optional[str] = None, pinned: bool = False) -> MainProfile:
        p = Path(tex_path).resolve()
        pid = _make_profile_id(str(p))
        for existing in self.profiles:
            if existing.id == pid:
                if name:
                    existing.name = name
                existing.pinned = existing.pinned or pinned
                self.save()
                return existing
        meta = _classify_main(p)
        prof = MainProfile(
            id=pid,
            name=name or p.stem,
            path=str(p),
            root_dir=str(p.parent),
            category=str(meta["category"]),
            pinned=pinned,
            is_a5=bool(meta["is_a5"]),
            is_eng=bool(meta["is_eng"]),
        )
        self.profiles.append(prof)
        self._sort()
        self.save()
        return prof

    def remove_main(self, profile_id: str) -> None:
        self.profiles = [p for p in self.profiles if p.id != profile_id]
        self.save()

    def get(self, profile_id: str) -> Optional[MainProfile]:
        for p in self.profiles:
            if p.id == profile_id:
                return p
        return None

    def get_by_path(self, tex_path: str) -> Optional[MainProfile]:
        norm = os.path.normcase(os.path.abspath(tex_path))
        for p in self.profiles:
            if os.path.normcase(os.path.abspath(p.path)) == norm:
                return p
        return None

    def scan_directory(self, folder: str, pin_defaults: bool = False) -> List[MainProfile]:
        root = Path(folder)
        added: List[MainProfile] = []
        if not root.is_dir():
            return added
        for f in sorted(root.glob("Main-*.tex")):
            added.append(self.add_main(str(f), pinned=pin_defaults))
        return added

    def _sort(self) -> None:
        self.profiles.sort(key=lambda p: (not p.pinned, p.category, p.name.lower()))
