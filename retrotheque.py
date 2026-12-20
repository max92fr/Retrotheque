#!/usr/bin/env python3
"""Retrothèque — lance le serveur local et ouvre l'interface dans le navigateur.

    python retrotheque.py            # port par défaut (8765)
    python retrotheque.py --port 9000 --no-browser
"""
import argparse
import sys
import threading
import webbrowser

if sys.version_info < (3, 10):
    sys.exit("Retrothèque nécessite Python 3.10 ou plus récent.")

from app import VERSION, config, remote, trash  # noqa: E402
from app.server import serve  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Retrothèque — gestionnaire de gamelists Batocera")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--roms", help="Dossier des ROMs à utiliser pour cette session (sans modifier les réglages)")
    args = ap.parse_args()
    if args.roms:
        config.set_session_roms(args.roms)
    cfg = config.load()
    port = args.port or int(cfg.get("port", 8765))
    try:
        srv = serve(port)
    except OSError:
        url = f"http://127.0.0.1:{port}/"
        print(f"Retrothèque semble déjà lancée : ouverture de {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return
    url = f"http://127.0.0.1:{port}/"
    print(f"Retrothèque {VERSION} — {url}")
    print(f"Dossier des ROMs : {cfg.get('roms_path') or '(à configurer dans Réglages)'}")
    print("Fermez cette fenêtre (ou Ctrl+C) pour quitter.")
    threading.Thread(target=remote.purge_old, daemon=True).start()
    trash.auto_purge_loop()
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
