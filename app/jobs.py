"""Tâches de fond (téléchargement des DAT, empreintes, scraping par lot) avec progression."""
from __future__ import annotations

import threading
import time
import traceback
import uuid


class Job:
    def __init__(self, kind: str, title: str, system: str | None, total: int = 0):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.title = title
        self.system = system
        self.total = total
        self.done = 0
        self.state = "en cours"   # en cours | terminé | annulé | erreur
        self.message = ""
        self.log: list[dict] = []
        self.started = time.time()
        self.ended: float | None = None
        self.cancelled = False
        self.stats: dict[str, int] = {}

    def step(self, msg: str = "", n: int = 1):
        self.done += n
        if msg:
            self.message = msg

    def add_log(self, level: str, text: str):
        self.log.append({"t": time.time(), "level": level, "text": text})
        if len(self.log) > 500:
            self.log = self.log[-500:]

    def count(self, key: str, n: int = 1):
        self.stats[key] = self.stats.get(key, 0) + n

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "system": self.system,
                "total": self.total, "done": self.done, "state": self.state, "message": self.message,
                "log": self.log[-60:], "started": self.started, "ended": self.ended, "stats": self.stats}


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def start(kind: str, title: str, system: str | None, fn, total: int = 0) -> Job:
    job = Job(kind, title, system, total)
    with _lock:
        _jobs[job.id] = job
        # on ne garde que les 30 dernières tâches terminées
        finished = sorted((j for j in _jobs.values() if j.ended), key=lambda j: j.ended or 0)
        for j in finished[:-30]:
            _jobs.pop(j.id, None)

    def run():
        try:
            fn(job)
            if job.cancelled:
                job.state = "annulé"
            else:
                job.state = "terminé"
        except Exception as e:  # robustesse : on rapporte l'erreur dans l'interface
            job.state = "erreur"
            job.message = str(e)
            job.add_log("error", traceback.format_exc(limit=3))
        finally:
            job.ended = time.time()

    threading.Thread(target=run, name=f"job-{kind}", daemon=True).start()
    return job


def get(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def cancel(job_id: str) -> bool:
    j = _jobs.get(job_id)
    if j and not j.ended:
        j.cancelled = True
        return True
    return False


def all_jobs() -> list[dict]:
    with _lock:
        return [j.to_dict() for j in sorted(_jobs.values(), key=lambda j: j.started, reverse=True)]


def running(kind: str, system: str | None) -> Job | None:
    for j in _jobs.values():
        if j.kind == kind and j.system == system and not j.ended:
            return j
    return None
