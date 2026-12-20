"""Régénère app/data/systems.json à partir des sources officielles Batocera.

Usage (maintenance uniquement, nécessite PyYAML) :
    python tools/build_catalog.py

Sources :
  - es_systems.yml (batocera.linux)            -> nom, constructeur, année, type
  - PlatformId.cpp + ScreenScraper.cpp (ES)    -> identifiant système ScreenScraper
  - app/data/libretro_map.json (manuel)        -> DAT libretro + dépôt de miniatures
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

import yaml  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "data" / "systems.json"
URLS = {
    "yml": "https://raw.githubusercontent.com/batocera-linux/batocera.linux/master/package/batocera/emulationstation/batocera-es-system/es_systems.yml",
    "pid": "https://raw.githubusercontent.com/batocera-linux/batocera-emulationstation/master/es-app/src/PlatformId.cpp",
    "ss": "https://raw.githubusercontent.com/batocera-linux/batocera-emulationstation/master/es-app/src/scrapers/ScreenScraper.cpp",
}

# Compléments / corrections connus (identifiants ScreenScraper)
SS_OVERRIDES = {
    "mame": 75, "fbneo": 75, "neogeo": 142, "naomi": 56, "atomiswave": 53,
    "model2": 54, "model3": 55, "cps1": 6, "cps2": 7, "cps3": 8, "daphne": 49,
    "ps2": 58, "ps3": 59, "psvita": 62, "xbox": 32, "xbox360": 33, "switch": 225,
    "windows": 138, "dos": 135, "scummvm": 123, "amiga500": 64, "amiga1200": 64,
    "atarist": 42, "megacd": 20, "segacd": 20,
    "pcenginecd": 114, "supergrafx": 105, "steam": 138,
}


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def main():
    yml = yaml.safe_load(fetch(URLS["yml"]))
    pid = fetch(URLS["pid"])
    ss = fetch(URLS["ss"])
    name_to_enum = dict(re.findall(r'\{\s*"([^"]+)",\s*([A-Z0-9_]+)\s*\}', pid))
    enum_to_ss = {e: int(i) for e, i in re.findall(r'\{\s*([A-Z0-9_]+),\s*(\d+)\s*\}', ss)}
    lmap = json.loads((ROOT / "app" / "data" / "libretro_map.json").read_text(encoding="utf-8"))

    systems = {}
    for key, s in yml.items():
        if not isinstance(s, dict):
            continue
        platforms = [p.strip() for p in str(s.get("platform") or key).split(",") if p.strip()]
        ss_id = SS_OVERRIDES.get(key)
        if ss_id is None:
            for p in platforms + [key]:
                e = name_to_enum.get(p)
                if e and e in enum_to_ss and enum_to_ss[e] != 0:
                    ss_id = enum_to_ss[e]
                    break
        entry = {
            "name": s.get("name") or key,
            "manufacturer": s.get("manufacturer") or "",
            "year": s.get("release") if isinstance(s.get("release"), int) else None,
            "hardware": s.get("hardware") or "",
            "platforms": platforms,
            "ss_id": ss_id,
        }
        if s.get("file_extensions"):
            entry["extensions"] = ["." + str(x).lower() for x in s["file_extensions"]]
        lm = lmap.get(key)
        if lm:
            entry["libretro"] = {k: v for k, v in lm.items()}
        if entry["hardware"] == "arcade" or (lm and lm.get("arcade")):
            entry["arcade"] = True
        systems[key] = entry

    OUT.write_text(json.dumps(systems, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{len(systems)} systèmes écrits dans {OUT}")


if __name__ == "__main__":
    sys.exit(main())
