"""HTTP layer only. All metric logic lives in metrics.py."""
from contextlib import asynccontextmanager, closing
from fastapi import FastAPI, Query
from typing import Literal
from pathlib import Path

from fastapi.staticfiles import StaticFiles
import ask
import coldchain
import metrics




@asynccontextmanager
async def lifespan(app: FastAPI):
    metrics.build_mart()  # rebuild on every start so the data is never stale
    yield


app = FastAPI(title="Kestrel Control Tower", lifespan=lifespan)


@app.get("/api/meta")
def meta():
    with closing(metrics.connect()) as db:
        anchor = metrics.anchor_date(db)
        regions = db.execute("SELECT region_id, region_name FROM regions ORDER BY region_id")
        return {
            "anchor_date": anchor,
            "periods": {name: {"start": start, "end": end}
                        for name, (start, end) in metrics.periods(anchor).items()},
            "regions": [dict(row) for row in regions],
        }


@app.get("/api/service")
def service(
    period: Literal["q1", "last_quarter", "last_month", "last_week", "prior_week"] = "q1",
    group: Literal["total", "region", "warehouse", "route", "outlet"] = "total",
    sort: Literal["case_fill_pct", "each_fill_pct", "otif_pct",
                  "on_time_pct", "late_2h_pct"] = "case_fill_pct",
    region_id: int | None = None,
    limit: int | None = Query(None, ge=1, le=500),
):
    with closing(metrics.connect()) as db:
        start, end = metrics.periods(metrics.anchor_date(db))[period]
        rows = metrics.service(db, start, end, group=group, region_id=region_id,
                               sort=sort, limit=limit)
    return {"period": period, "start": start, "end": end, "rows": rows}


@app.get("/api/coldchain")
def cold_chain(
    period: Literal["q1", "last_quarter", "last_month", "last_week", "prior_week"] = "q1",
    region_id: int | None = None,
):
    with closing(metrics.connect()) as db:
        start, end = metrics.periods(metrics.anchor_date(db))[period]
        return {"start": start, "end": end,
                **coldchain.report(db, start, end, region_id)}


@app.get("/api/ask")
def ask_question(q: str = Query(..., min_length=3, max_length=300),
                 region_id: int | None = None):
    with closing(metrics.connect()) as db:
        return ask.answer(db, q, region_id)

# Serve the built React app from the same server (after `npm run build`)
DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="ui")