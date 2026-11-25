"""HomeMonde Demand Intelligence API: the FastAPI app that serves the React frontend.

Standalone: imports the `demand` package and FastAPI, never Streamlit. Run with `python -m api` (see api/__main__.py).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth
from .routers import ai, fabric, meta, pages
from .routers import auth as auth_routes
from .store import holder

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
# the Vite dev server (npm run dev) runs on its own port and proxies /api; these are the only other origins allowed
DEV_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    holder.start()                     # load the store in the background; /api/status reports progress
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="HomeMonde Demand Intelligence API", version="0.1.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-HM-Client"],
                       allow_credentials=False)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        # actions (Claude calls, uploads, ingest) must come from this app's own pages: a custom header cannot be sent cross-site
        # without a CORS preflight, which only the dev origins pass, so another website cannot trigger them in the user's browser
        if request.method == "POST" and request.url.path.startswith("/api/") and request.headers.get("x-hm-client") != "web":
            return JSONResponse(status_code=403, content={"detail": "Requests must come from the HomeMonde app."})
        # viewer gate (APP_PASSWORD): data and actions need the session cookie; the pages themselves hold no data
        if not auth.allowed(request.url.path, request.cookies.get(auth.COOKIE)):
            return JSONResponse(status_code=401, content={"detail": "Sign in to see the data."})
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Content-Security-Policy",
                                        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'")
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        # details go to the server log only; the browser gets a plain message
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. The details are in the server log."})

    app.include_router(auth_routes.router)
    app.include_router(meta.router)
    app.include_router(pages.router)
    app.include_router(fabric.router)
    app.include_router(ai.router)

    # the built frontend (npm run build) is served from the same origin, so no CORS is needed outside development
    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            target = (WEB_DIST / path).resolve()
            if path and target.is_file() and WEB_DIST in target.parents:
                return FileResponse(target)
            return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()
