"""Data page: "Add a new report" (app.py, moved verbatim). The upload is saved under data/raw, recognised by its columns, and
ingested in a background job whose log lines show in the page. When the store files change, the API reloads the data by itself
(api/store.py watches their modification times), so every page shows the new month without a restart."""
from __future__ import annotations

import re
from pathlib import Path

from demand import config as cfg
from demand import marketplace as MP

ALLOWED = {".xlsx", ".txt", ".tsv", ".csv"}           # app.py's file_uploader types
MAX_BYTES = 300 * 1024 * 1024                         # an All Orders year is ~60 MB; anything far bigger is not a report

INTRO = ("Download **Reports → Fulfilment / Orders → All Orders** from Seller Central for the new month and upload it here "
         f"(or drop it into `{cfg.RAW_DIR}` and run `python -m demand.ingest`). Re-uploading a month is safe: newer order statuses replace older ones. "
         "A Flipkart, Myntra, website, Ajio or Blinkit sales export (or a new SKU Master workbook) can be uploaded the same way: the tool recognises it by "
         f"its columns and files it under `{cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}`.")


def safe_name(name: str) -> str:
    """The file's own name only (never a folder path from the browser), with characters a file system might trip on replaced."""
    base = Path(name.replace("\\", "/")).name
    base = re.sub(r"[^A-Za-z0-9 ._()&+-]", "_", base).strip(" .")
    if not base or Path(base).suffix.lower() not in ALLOWED:
        raise ValueError("Upload an .xlsx, .txt, .tsv or .csv report.")
    return base[:150]


def ingest_upload(dest: Path, original_name: str, log) -> dict:
    """app.py's "Ingest file" button, step for step. `dest` is the uploaded file already saved in data/raw."""
    from demand.ingest import ingest
    from demand.weather import update_weather
    cfg.MARKETPLACE_DIR.mkdir(parents=True, exist_ok=True)
    kind = MP.AMAZON
    low = original_name.lower().replace("_", " ")
    if low.startswith("sku master") and dest.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        kind = "SKU master"
    elif low.startswith("master sku"):
        kind = "Master"
    elif dest.suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv"):
        try:
            kind = MP.detect(MP._read_any(dest, nrows=5).columns) or MP.AMAZON
        except Exception:
            kind = MP.AMAZON
    if kind == MP.AMAZON:
        ingest(log=log)
        update_weather(log=log)
    elif kind == "SKU master":
        dest = dest.replace(cfg.RAW_DIR / "SKU Master.xlsx")
        log(f"universal SKU master filed as {dest.relative_to(cfg.ROOT).as_posix()}")
    elif kind == "Master":
        dest = dest.replace(cfg.MARKETPLACE_DIR / dest.name)
        log(f"Master SKU sheet filed under {cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}")
    else:
        # the copy the tool keeps is the report sheet only, without buyer names, phones, e-mails or street addresses
        kept = MP.sanitise(dest, cfg.MARKETPLACE_DIR, dest.stem)
        dest.unlink()
        log(f"{kind} report filed as {kept.relative_to(cfg.ROOT).as_posix()}")
    if kind != MP.AMAZON:
        MP.update_marketplaces(log=log)
    return {"kind": kind}
