"""Registre des scrapers. Pour ajouter une source : créer une classe Scraper et l'ajouter ici."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .arcadedb import ArcadeDB
from .emumovies import EmuMovies
from .base import Candidate, Scraper, ScraperError
from .igdb import IGDB
from .launchbox import LaunchBox
from .libretro import Libretro
from .screenscraper import ScreenScraper
from .thegamesdb import TheGamesDB
from .wikipedia import Wikipedia

ALL = [ScreenScraper, Wikipedia, LaunchBox, EmuMovies, Libretro, ArcadeDB, TheGamesDB, IGDB]
BY_ID = {c.id: c for c in ALL}


def describe(cfg: dict) -> list[dict]:
    out = []
    for cls in ALL:
        s = cls(cfg)
        ok, why = s.ready()
        out.append({"id": cls.id, "label": cls.label, "description": cls.description, "languages": cls.languages,
                    "enabled": s.enabled(), "ready": ok, "reason": why})
    return out


_down: dict[str, float] = {}  # source injoignable -> heure jusqu'à laquelle on ne la sollicite plus
DOWN_FOR = 600


def _is_network_error(msg: str) -> bool:
    m = msg.casefold()
    return any(k in m for k in ("connexion impossible", "timed out", "délai", "10051", "10060", "unreachable"))


def run_search(cfg: dict, ctx: dict, sources: list[str] | None = None) -> dict:
    """Interroge les sources en parallèle. Renvoie {source: {candidates|error}}."""
    todo = []
    now = time.time()
    for cls in ALL:
        if sources is not None and cls.id not in sources:
            continue
        if _down.get(cls.id, 0) > now:  # injoignable récemment : on ne bloque pas chaque jeu 20 s
            out_err = f"{cls.label} injoignable, nouvel essai dans {int(_down[cls.id] - now) // 60 + 1} min"
            todo.append((cls(cfg), out_err))
            continue
        s = cls(cfg)
        if sources is None and not s.enabled():
            continue
        if not s.supports(ctx):
            continue
        ok, why = s.ready()
        if not ok:
            if sources is not None:  # demandé explicitement : on explique pourquoi
                todo.append((s, why))
            continue
        todo.append((s, None))
    out: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(todo))) as ex:
        futs = {}
        for s, err in todo:
            if err:
                out[s.id] = {"label": s.label, "error": err, "candidates": []}
            else:
                futs[ex.submit(s.search, ctx)] = s
        for f in as_completed(futs):
            s = futs[f]
            try:
                cands = f.result()
                out[s.id] = {"label": s.label, "candidates": cands}
            except ScraperError as e:
                out[s.id] = {"label": s.label, "error": str(e), "candidates": []}
                if _is_network_error(str(e)):
                    _down[s.id] = time.time() + DOWN_FOR
                else:
                    _down.pop(s.id, None)
            except Exception as e:  # pragma: no cover - robustesse
                out[s.id] = {"label": s.label, "error": f"Erreur inattendue : {e}", "candidates": []}
    return out
