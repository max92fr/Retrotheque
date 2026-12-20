"""Nouveautés de Batocera : notes de version officielles et nouveaux systèmes de chaque version.

Les nouveaux systèmes sont calculés précisément en comparant la liste officielle des systèmes
(es_systems.yml) d'une version à celle de la version précédente.
"""
from __future__ import annotations

import re

from . import bios
from .util import http_get

CHANGELOG = "https://raw.githubusercontent.com/" + bios.REPO + "/master/batocera-Changelog.md"
YML = "https://raw.githubusercontent.com/" + bios.REPO + "/{ref}/package/batocera/emulationstation/batocera-es-system/es_systems.yml"


def _systems_at(ref: str) -> dict[str, str]:
    txt = bios._cached(f"es_systems-{ref}.yml", 86400 if ref == "master" else -1,
                       lambda: http_get(YML.format(ref=ref), timeout=60)[0].decode("utf-8", "replace"))
    out, cur = {}, None
    for line in txt.splitlines():
        m = re.match(r"^([A-Za-z0-9_+\-]+):\s*$", line)
        if m:
            cur = m.group(1)
            out[cur] = cur
            continue
        m = re.match(r"^\s+name:\s*(.+?)\s*$", line)
        if m and cur and out.get(cur) == cur:
            out[cur] = m.group(1).strip("'\"")
    return out


def parse(text: str) -> list[dict]:
    versions, cur, sec = [], None, None
    for line in text.splitlines():
        m = re.match(r"^#\s+(\S+)\s+-\s+batocera\.linux\s+([\d.]+)(?:\s+-\s+(.+))?", line)
        if m:
            cur = {"date": m.group(1), "version": m.group(2), "name": (m.group(3) or "").strip(), "sections": []}
            versions.append(cur)
            sec = None
            continue
        if not cur:
            continue
        m = re.match(r"^###\s+(.+)", line)
        if m:
            sec = {"title": m.group(1).strip(), "items": []}
            cur["sections"].append(sec)
            continue
        if sec is None:
            continue
        if line.startswith("- "):
            sec["items"].append(line[2:].strip())
        elif line.startswith("  ") and sec["items"] and line.strip():
            sec["items"][-1] += "\n" + line.strip()
    return versions


def overview(limit: int = 6) -> dict:
    text = bios._cached("batocera-Changelog.md", 86400,
                        lambda: http_get(CHANGELOG, timeout=60)[0].decode("utf-8", "replace"))
    versions = parse(text)[:limit]
    installed = bios.installed_version()
    tags = set(bios.tags())

    def ref(v: str) -> str | None:
        if f"batocera-{v}" in tags:
            return f"batocera-{v}"
        return None

    root = bios.share_root()
    have = {p.name for p in (root / "roms").iterdir() if p.is_dir()} if root else set()
    all_versions = parse(text)
    for i, v in enumerate(versions):
        cur_ref = ref(v["version"]) or ("master" if i == 0 and "xx" in v["date"] else None)
        prev = next((ref(x["version"]) for x in all_versions[i + 1:] if ref(x["version"])), None)
        v["new_systems"] = []
        if cur_ref and prev:
            try:
                a, b = _systems_at(prev), _systems_at(cur_ref)
                v["new_systems"] = [{"id": k, "name": b[k], "present": k in have} for k in b if k not in a]
            except Exception as e:  # réseau indisponible : on affiche quand même les notes
                v["new_systems_error"] = str(e)
        v["installed"] = bool(installed) and v["version"].split(".")[0] == installed.split(".")[0] \
            and v["version"] == max((x["version"] for x in all_versions
                                     if x["version"].split(".")[0] == installed.split(".")[0]), key=_vkey)
        v["dev"] = "xx" in v["date"]
    latest = next((v for v in versions if not v["dev"]), None)
    return {"installed": installed, "latest": latest["version"] if latest else None, "versions": versions,
            "version_info": bios.version_info()}


def _vkey(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v))
