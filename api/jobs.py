"""Background jobs: work that takes longer than a page request should (Claude answers take 20-90 s, an ingest minutes).

A job runs in a small thread pool. The browser starts it with a POST, gets an id back, and polls GET /api/jobs/{id}, which
returns the status, the progress lines so far (e.g. each SQL query the analyst runs) and, when done, the result. Finished
jobs are kept for a while so a reload can still pick up the answer; the oldest are dropped beyond MAX_KEPT."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

log = logging.getLogger("api.jobs")

MAX_KEPT = 200


@dataclass
class Job:
    id: str
    kind: str
    status: str = "running"                 # running | done | error
    progress: list[str] = field(default_factory=list)
    result: Any = None
    error: str | None = None
    started: float = field(default_factory=time.time)
    finished: float | None = None

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "progress": list(self.progress), "result": self.result,
                "error": self.error, "seconds": round((self.finished or time.time()) - self.started, 1)}


class Jobs:
    def __init__(self, workers: int = 3):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="job")
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()
        self._exclusive: dict[str, str] = {}   # kind -> id of the running job, for kinds that must run one at a time

    def start(self, kind: str, fn: Callable[[Job], Any], exclusive: bool = False) -> Job:
        """Run fn(job) in the background; fn may append to job.progress and returns the result. `exclusive`: only one job of
        this kind at a time (an ingest); a second request gets the running job back instead of starting another."""
        with self._lock:
            if exclusive and (running := self._exclusive.get(kind)) and self._jobs.get(running, Job("", "")).status == "running":
                return self._jobs[running]
            job = Job(id=uuid.uuid4().hex, kind=kind)
            self._jobs[job.id] = job
            if exclusive:
                self._exclusive[kind] = job.id
            while len(self._jobs) > MAX_KEPT:
                old_id, old = next(iter(self._jobs.items()))
                if old.status == "running":
                    break
                self._jobs.pop(old_id)

        def run():
            try:
                job.result = fn(job)
                job.status = "done"
            except Exception as e:                                  # the message is for the user; details go to the log
                log.exception("job %s (%s) failed", job.id, kind)
                job.error = str(e) or type(e).__name__
                job.status = "error"
            finally:
                job.finished = time.time()

        self._pool.submit(run)
        return job

    def running(self, kind: str) -> Job | None:
        """The running job of an exclusive kind, if any."""
        with self._lock:
            job = self._jobs.get(self._exclusive.get(kind, ""))
            return job if job and job.status == "running" else None

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)


jobs = Jobs()
