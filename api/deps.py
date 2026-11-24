"""Shared FastAPI dependencies."""
from __future__ import annotations

from fastapi import HTTPException

from .store import Store, holder


def ready_store() -> Store:
    """The loaded store, or 503 while the first load runs (the frontend shows a loading screen and retries)."""
    store = holder.current()
    if store is None:
        raise HTTPException(status_code=503, detail=holder.error or "The data is still loading. Try again in a few seconds.")
    return store


def current_user() -> str:
    """Hook for a login later. For now the app is open to anyone who can reach it, which is why it listens on this
    computer only (see api/__main__.py)."""
    return "local"
