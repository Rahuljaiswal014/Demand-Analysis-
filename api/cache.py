"""Result cache for service functions: the API's st.cache_data.

Keys are (store version, fabric version, function, arguments), so a re-ingest invalidates everything at once, exactly as
app.py's `_mtime()` / `_fab_mtime()` cache keys do. Bounded (least recently used entries are dropped) and single-flight: when
two requests ask for the same uncomputed result, one computes and the other waits for it.
Cached values are shared between requests and must be treated as read-only.
"""
from __future__ import annotations

import functools
import threading
from collections import OrderedDict
from typing import Any, Callable

from .store import Store

MAX_ENTRIES = 256


class ResultCache:
    def __init__(self, max_entries: int = MAX_ENTRIES):
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._inflight: dict = {}
        self.max_entries = max_entries

    def get_or_compute(self, key: tuple, compute: Callable[[], Any]) -> Any:
        while True:
            with self._lock:
                if key in self._data:
                    self._data.move_to_end(key)
                    return self._data[key]
                event = self._inflight.get(key)
                if event is None:
                    event = self._inflight[key] = threading.Event()
                    owner = True
                else:
                    owner = False
            if not owner:
                event.wait()
                continue                              # the owner stored it (or failed: then this request computes)
            try:
                value = compute()
                with self._lock:
                    self._data[key] = value
                    self._data.move_to_end(key)
                    while len(self._data) > self.max_entries:
                        self._data.popitem(last=False)
                return value
            finally:
                with self._lock:
                    self._inflight.pop(key, None)
                event.set()

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


cache = ResultCache()


def cached(fn: Callable) -> Callable:
    """Cache a service function whose first argument is the Store and whose other arguments are hashable."""
    name = f"{fn.__module__}.{fn.__qualname__}"

    @functools.wraps(fn)
    def wrapper(store: Store, *args, **kwargs):
        key = (store.version, store.fab_version, name, args, tuple(sorted(kwargs.items())))
        return cache.get_or_compute(key, lambda: fn(store, *args, **kwargs))

    return wrapper
