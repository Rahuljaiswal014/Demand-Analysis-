"""Claude endpoints and the job status endpoint. Every Claude call runs as a background job (20-90 s): POST starts it, the
browser polls GET /api/jobs/{id}."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..deps import ready_store
from ..filters import Filters, filters_query
from ..jobs import jobs
from ..services import ai_page as AIP
from ..store import Store

router = APIRouter(prefix="/api", tags=["ai"])

PlanKind = Literal["weekly", "festive", "place", "product", "fabric", "outsource"]


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="That job is no longer known (the server may have restarted). Start it again.")
    return job.public()


@router.get("/ai/info")
def info() -> dict:
    return {"backend": AIP.backend_label()}


@router.post("/ai/brief/{brief_id}")
def brief(brief_id: str) -> dict:
    """'Go deeper with Claude' on a page: the evidence of the page view the browser is showing (its brief_id)."""
    b = AIP.briefs.get(brief_id)
    if b is None:
        raise HTTPException(status_code=404, detail="This view has changed since the page loaded. Reload the page and try again.")
    return jobs.start("brief", lambda job: {"text": AIP.run_brief(b["tables"], b["focus"])}).public()


@router.post("/forecast/plan")
def forecast_plan(store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    filt = f.key(store)
    return jobs.start("forecast_plan", lambda job: {"text": AIP.run_suggestions(AIP.forecast_plan_tables(store, filt))}).public()


@router.get("/ai/suggestions")
def suggestions(store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.suggestions_page(store, f.key(store))


@router.get("/ai/districts")
def districts(state: str = Query(..., max_length=80), store: Store = Depends(ready_store)) -> list[str]:
    return AIP.districts(store, state)


def _spec(store, kind, level, place, sku):
    spec = AIP.plan_spec(store, kind, level, place, sku)
    if spec is None:
        raise HTTPException(status_code=404, detail="That plan is not available for this choice.")
    return spec


@router.get("/ai/plan")
def plan(kind: PlanKind, level: str | None = Query(None, max_length=20), place: str | None = Query(None, max_length=120),
         sku: str | None = Query(None, max_length=80), store: Store = Depends(ready_store)) -> dict:
    return AIP.plan_view(store, _spec(store, kind, level, place, sku))


@router.post("/ai/plan")
def plan_write(kind: PlanKind, level: str | None = Query(None, max_length=20), place: str | None = Query(None, max_length=120),
               sku: str | None = Query(None, max_length=80), store: Store = Depends(ready_store)) -> dict:
    spec = _spec(store, kind, level, place, sku)

    def run(job):
        try:
            return AIP.run_plan(spec)
        except Exception as e:
            raise RuntimeError(AIP.friendly(e).removeprefix("⚠️ ")) from e
    return jobs.start("plan", run).public()


@router.get("/ai/analyst")
def analyst(store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.analyst_info(store, f)


class Question(BaseModel):
    session: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    question: str = Field(..., min_length=1, max_length=2000)
    scoped: bool = False


@router.post("/ai/analyst/ask")
def analyst_ask(q: Question, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return jobs.start("analyst", lambda job: AIP.ask(store, q.session, q.question, q.scoped, f, job)).public()


@router.post("/ai/analyst/reset")
def analyst_reset(session: str = Query(..., min_length=8, max_length=64)) -> dict:
    AIP.sessions.drop(session)
    return {"ok": True}
