"""Response models shared by every endpoint. The frontend's TypeScript types are generated from these (OpenAPI)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class Column(BaseModel):
    key: str
    label: str
    type: Literal["number", "text", "date", "bool"]
    format: str | None = None          # display hint: "int", "dec1", "dec2", "pct1", "signed1", "inr", "metres" ...


class Table(BaseModel):
    columns: list[Column]
    rows: list[list[Any]]
    total: int                         # rows before any limit


class Metric(BaseModel):
    label: str
    value: str                         # formatted exactly as Streamlit shows it
    help: str | None = None


class Status(BaseModel):
    state: Literal["loading", "ready", "error"]
    message: str | None = None
    loaded_at: float | None = None
    version: float | None = None


class EventItem(BaseModel):
    date: str
    end_date: str | None = None
    event: str
    kind: str | None = None


class Meta(BaseModel):
    data_from: str
    data_to: str
    data_caption: str
    categories: list[str]
    regions: list[str]
    states: list[str]
    districts_by_state: dict[str, list[str]]
    districts: list[str]
    sourcing: list[str]
    sourcing_help: str
    marketplaces: list[str]
    months: list[str]
    events: list[EventItem]
    ai_backend: str
    has_fabric: bool
    has_outsource: bool
