"""Collections personnalisées d'EmulationStation (Batocera).

Batocera lit les collections dans /userdata/system/configs/emulationstation/collections/custom-<nom>.cfg :
un chemin de jeu par ligne. Retrothèque mémorise des règles (systèmes, mots du titre, série, genre,
carte arcade…) et régénère la liste à la demande : ajouter un jeu « Mario » puis cliquer sur
« Mettre à jour » suffit à le faire apparaître dans la collection.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, library
from .gamelist import norm_path
from .util import norm_title, sanitize_filename

USERDATA = "/userdata"


def collections_dir() -> Path | None:
    """Dossier lu par EmulationStation : sur la console si elle est joignable (ses réglages sont internes),
    sinon la copie du partage."""
    from . import bios
    croot = bios.console_root()
    root = croot or (config.roms_root().parent if config.roms_root() else None)
    if not root:
        return None
    return root / "system" / "configs" / "emulationstation" / "collections"


def batocera_path(sid: str, rel: str) -> str:
    return f"{USERDATA}/roms/{sid}/{norm_path(rel)}"


def _words(text: str) -> tuple[list[str], list[str]]:
    inc, exc = [], []
    for w in (text or "").split():
        if w.startswith("-") and len(w) > 1:
            exc.append(norm_title(w[1:]))
        else:
            inc.append(norm_title(w))
    return [w for w in inc if w], [w for w in exc if w]


def systems_with_games() -> list[str]:
    return [s["id"] for s in library.overview()["systems"] if s["files"] > 0]


def evaluate(rules: dict, job=None) -> list[dict]:
    systems = rules.get("systems") or systems_with_games()
    inc, exc = _words(rules.get("text", ""))
    fields = rules.get("fields") or ["name", "family"]
    boards = {b.lower() for b in rules.get("boards") or []}
    genres = [g.lower() for g in rules.get("genres") or []]
    primary_only = rules.get("primary_only", True)
    include_hidden = rules.get("include_hidden", False)
    out = []
    if job:
        job.total = len(systems)

    def load(sid):
        try:
            return sid, library.load_system(sid)
        except (OSError, ValueError):
            return sid, None
    with ThreadPoolExecutor(max_workers=6) as ex:
        loaded = list(ex.map(load, systems))
    for sid, data in loaded:
        if data is None:
            continue
        for g in data["games"]:
            if not g["exists"] or not g["in_gamelist"]:
                continue
            if g["hidden"] and not include_hidden:
                continue
            if primary_only and g.get("primary") is False:
                continue
            if boards and (g.get("board") or "").lower() not in boards:
                continue
            if genres and not any(x in (g.get("genre") or "").lower() for x in genres):
                continue
            hay = " ".join(norm_title(g.get(f) or "") for f in fields)
            hay = f" {hay} "
            if inc and not all(f" {w} " in hay or (len(w) > 3 and w in hay) for w in inc):
                continue
            if exc and any(f" {w} " in hay for w in exc):
                continue
            if rules.get("favorites") and not g["favorite"]:
                continue
            out.append({"system": sid, "rel": g["rel"], "name": g["name"] or g["stem"], "board": g.get("board", ""),
                        "year": (g.get("releasedate") or "")[:4], "thumb": (g["media"].get("thumbnail")
                                                                         or g["media"].get("image"))})
        if job:
            job.step(sid)
    out.sort(key=lambda x: (x["name"].casefold(), x["system"]))
    return out


def file_for(name: str) -> Path | None:
    d = collections_dir()
    return d / f"custom-{sanitize_filename(name)}.cfg" if d else None


def write(name: str, games: list[dict]) -> Path:
    p = file_for(name)
    if p is None:
        raise FileNotFoundError("Dossier Batocera introuvable")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text("".join(batocera_path(g["system"], g["rel"]) + "\n" for g in games), encoding="utf-8", newline="\n")
    os.replace(tmp, p)
    return p


def existing() -> list[dict]:
    d = collections_dir()
    if not d or not d.is_dir():
        return []
    managed = {sanitize_filename(c["name"]).casefold() for c in config.get("collections") or []}
    out = []
    for f in sorted(d.glob("custom-*.cfg")):
        name = f.stem[len("custom-"):]
        try:
            n = sum(1 for line in f.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip())
        except OSError:
            n = 0
        out.append({"name": name, "games": n, "managed": name.casefold() in managed, "file": f.name})
    return out


def save_definition(defn: dict, old_name: str | None = None) -> list[dict]:
    name = (defn.get("name") or "").strip()
    if not name or not re.sub(r"[\\/:*?\"<>|]", "", name):
        raise ValueError("Nom de collection invalide")
    cols = [c for c in (config.get("collections") or []) if c["name"] not in (name, old_name)]
    cols.append({"name": name, "rules": defn.get("rules") or {}})
    cols.sort(key=lambda c: c["name"].casefold())
    config.set_value("collections", cols)
    if old_name and old_name != name:
        f = file_for(old_name)
        if f and f.exists():
            f.unlink()
    return cols


def delete(name: str, delete_file: bool = True) -> list[dict]:
    cols = [c for c in (config.get("collections") or []) if c["name"] != name]
    config.set_value("collections", cols)
    if delete_file:
        f = file_for(name)
        if f and f.exists():
            f.unlink()
    return cols


def board_choices() -> list[dict]:
    """Cartes arcade présentes dans vos dossiers (pour regrouper CPS-1, CPS-2, CPS-3, Neo Geo…)."""
    counts: dict[str, int] = {}
    for sid in ("fbneo", "mame", "neogeo"):
        try:
            data = library.load_system(sid)
        except (OSError, ValueError):
            continue
        for g in data["games"]:
            b = g.get("board")
            if b and g["exists"]:
                counts[b] = counts.get(b, 0) + 1
    return [{"board": b, "count": n} for b, n in sorted(counts.items(), key=lambda x: -x[1])]
