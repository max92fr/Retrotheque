"""Libretro : miniatures libres (GitHub libretro-thumbnails) et métadonnées des DAT libretro.

Aucune clé requise. Fonctionne à partir du nom No-Intro/Redump du jeu.
"""
from __future__ import annotations

import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .. import dats
from ..util import http_exists, norm_title, pretty_name, similarity
from .base import Candidate, Scraper, ss_date

RAW = "https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/{folder}/{name}.png"
FOLDERS = [("Named_Boxarts", "thumbnail", "Jaquette"), ("Named_Snaps", "image", "Capture"),
           ("Named_Titles", "titleshot", "Écran-titre"), ("Named_Logos", "marquee", "Logo")]


def thumb_name(name: str) -> str:
    return re.sub(r'[&*/:`<>?\\|"]', "_", name)


class Libretro(Scraper):
    id = "libretro"
    label = "Libretro"
    description = "Jaquettes, captures, écrans-titres et logos libres ; genre, année et éditeur depuis les DAT."
    languages = "—"

    def supports(self, ctx):
        return bool((ctx["system"].get("libretro") or {}).get("thumbs"))

    def search(self, ctx: dict) -> list[Candidate]:
        info = ctx["system"]
        lr = info.get("libretro") or {}
        repo = lr.get("thumbs")
        if not repo:
            return []
        names: list[tuple[str, float, str]] = []
        idx = None
        try:
            idx = dats.get_index(info, download=True)
        except Exception:
            idx = None
        crc = ctx.get("crc")
        if ctx.get("query") and idx:
            q = norm_title(ctx["query"])
            scored = []
            for g in idx.games:
                if "bios" in g["flags"]:
                    continue
                s = similarity(g["name"], ctx["query"]) if q else 0
                if s > 0.6:
                    scored.append((s, g["name"]))
            scored.sort(reverse=True)
            names = [(n, s, "") for s, n in scored[:5]]
        elif ctx.get("dat_name"):
            names = [(ctx["dat_name"], 1.0 if ctx.get("dat_how") in ("crc", "nom") else 0.85, "")]
        else:
            names = [(ctx["rom"]["stem"], 0.7, "")]
        meta = {}
        if crc:
            try:
                meta = dats.get_meta(info).get(crc.upper(), {})
            except Exception:
                meta = {}
        repo_path = repo.replace(" ", "_")
        out = []
        for name, score, _ in names:
            c = Candidate("libretro", name, pretty_name(name), score, platform=repo)
            urls = [(RAW.format(repo=urllib.parse.quote(repo_path), folder=f,
                                name=urllib.parse.quote(thumb_name(name))), tag, label) for f, tag, label in FOLDERS]
            with ThreadPoolExecutor(max_workers=4) as ex:
                oks = list(ex.map(lambda u: http_exists(u[0]), urls))
            for (u, tag, label), ok in zip(urls, oks):
                if ok:
                    c.add_media(tag, u, label)
                    if tag == "marquee":
                        c.add_media("wheel", u, label)
            g = None
            if idx:
                i = idx.by_name.get(name.casefold())
                g = idx.games[i] if i is not None else None
            year = meta.get("releaseyear") or (g or {}).get("year")
            month = meta.get("releasemonth")
            date = ""
            if year:
                date = ss_date(f"{year}{int(month):02d}01" if month and str(month).isdigit() else str(year))
            c.fields = {
                "name": pretty_name(name),
                "genre": meta.get("genre", ""),
                "developer": meta.get("developer", ""),
                "publisher": meta.get("publisher") or (g or {}).get("publisher") or "",
                "releasedate": date,
                "players": str(meta.get("maxusers", "")) if meta.get("maxusers") else "",
                "family": meta.get("franchise", ""),
            }
            if c.media or any(c.fields.values()):
                out.append(c)
        return out
