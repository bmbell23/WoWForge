"""WoW addons built from this repo's addons/ folder.

Layout: addons/<Name>/<Name>.toc plus its Lua files; shared libraries live in
addons/lib/ and are copied in wherever a .toc lists `Libs\\<file>`.
A build is a zip holding one top-level <Name>/ folder, ready to unzip into
Interface\\AddOns.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "addons"
INTERFACE = "16001"  # WoW Forever 1.60.1, from select(4, GetBuildInfo())
EXTRAS = ("Bindings.xml",)  # loaded by WoW from the addon folder, never listed in the .toc
_COLOR = re.compile(r"\|c[0-9a-fA-F]{8}|\|r")


@dataclass
class Addon:
    name: str
    title: str
    notes: str
    version: str
    interface: str
    files: list[str]  # toc load order, as written (backslashes)

    @property
    def zip_name(self) -> str:
        return f"{self.name}-{self.version}.zip"


def parse_toc(path: Path) -> Addon:
    meta: dict[str, str] = {}
    files: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("##"):
            key, _, val = line[2:].partition(":")
            meta[key.strip()] = val.strip()
        elif line and not line.startswith("#"):
            files.append(line)
    name = path.stem
    return Addon(
        name=name,
        title=_COLOR.sub("", meta.get("Title", name)),
        notes=meta.get("Notes", ""),
        version=meta.get("Version", "0.0.0"),
        interface=meta.get("Interface", ""),
        files=files,
    )


def discover(root: Path = ROOT) -> list[Addon]:
    if not root.is_dir():
        return []
    return [parse_toc(d / f"{d.name}.toc") for d in sorted(root.iterdir())
            if (d / f"{d.name}.toc").is_file()]


def get(name: str, root: Path = ROOT) -> Addon | None:
    return next((a for a in discover(root) if a.name == name), None)


def _source(addon: Addon, entry: str, root: Path) -> Path:
    rel = entry.replace("\\", "/")
    if rel.startswith("Libs/"):
        return root / "lib" / rel[len("Libs/"):]
    return root / addon.name / rel


def check(addon: Addon, root: Path = ROOT) -> list[str]:
    """Problems that would stop the addon loading cleanly in game."""
    problems = []
    if addon.interface != INTERFACE:
        problems.append(f"{addon.name}: Interface {addon.interface or 'missing'}, want {INTERFACE}")
    if addon.version == "0.0.0":
        problems.append(f"{addon.name}: no ## Version")
    for entry in addon.files:
        if not _source(addon, entry, root).is_file():
            problems.append(f"{addon.name}: {entry} listed in the .toc but not found")
    return problems


def art_files(addon: Addon, root: Path = ROOT) -> list[Path]:
    """Textures in addons/<Name>/Art/ (TGA/BLP): not in the .toc, loaded by path."""
    art = root / addon.name / "Art"
    return sorted(p for p in art.rglob("*") if p.suffix.lower() in (".tga", ".blp")) if art.is_dir() else []


def build_zip(addon: Addon, root: Path = ROOT) -> bytes:
    problems = check(addon, root)
    if problems:
        raise ValueError("; ".join(problems))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(root / addon.name / f"{addon.name}.toc", f"{addon.name}/{addon.name}.toc")
        for entry in addon.files:
            z.write(_source(addon, entry, root), f"{addon.name}/{entry.replace(chr(92), '/')}")
        for extra in EXTRAS:  # files WoW loads by name without a .toc entry
            if (root / addon.name / extra).is_file():
                z.write(root / addon.name / extra, f"{addon.name}/{extra}")
        for path in art_files(addon, root):  # textures the Lua points at by path
            z.write(path, f"{addon.name}/{path.relative_to(root / addon.name).as_posix()}")
    return buf.getvalue()
