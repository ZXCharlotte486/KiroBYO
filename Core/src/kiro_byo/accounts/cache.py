"""Bounded process-local query cache with per-key single-flight.
Callers must provide an identity-safe key and a suitable TTL. Negative results
are cached too, preventing retries from turning read queries into recurring fees.
"""
from __future__ import annotations

from concurrent.futures import Future
from copy import deepcopy
from threading import Lock
from time import monotonic


class QueryCache:
    def __init__(self, *, max_entries: int, ttl: float):
        self._max_entries = max_entries
        self._ttl = ttl
        self._entries = {}
        self._inflight = {}
        self._lock = Lock()

    def get_or_load(self, key, loader):
        with self._lock:
            now = monotonic()
            for k, (expiry, _) in list(self._entries.items()):
                if expiry <= now:
                    del self._entries[k]
            if key in self._entries:
                return deepcopy(self._entries[key][1])
            pending = self._inflight.get(key)
            owner = pending is None
            if owner:
                # Never evict a valid throttle entry to make another paid call.
                if len(self._entries) + len(self._inflight) >= self._max_entries:
                    return None
                pending = self._inflight[key] = Future()
        if not owner:
            return deepcopy(pending.result())
        value = None
        try:
            value = deepcopy(loader())
        finally:
            # Even exceptions throttle subsequent attempts; let the owner
            # propagate its exception to the service's ordinary error boundary.
            with self._lock:
                self._entries[key] = (monotonic() + self._ttl, value)
                del self._inflight[key]
                pending.set_result(value)
        return deepcopy(value)
