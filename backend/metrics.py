"""Single source of truth for metric definitions. The API and Ask box use only this."""
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
import coldchain

SOURCE_DB = Path(os.getenv("KESTREL_DB", "data/kestrel_ops.db"))
MART_DB = Path("build/mart.db")

ON_TIME_MINUTES = 30       # assumption
IN_FULL_TOLERANCE = 0.90   # assumption: no order in the data is 100% filled
LATE_MINUTES = 120

BUILD_SQL = """
CREATE TABLE fact_order AS
SELECT o.order_id, o.order_date, o.outlet_id, o.region_id, o.warehouse_id, o.route_id,
       l.ordered_eaches, l.delivered_eaches, l.ordered_cases, l.delivered_cases,
       d.delay_minutes
FROM src.orders o
JOIN (
    SELECT order_id,
      SUM(ordered_qty   * CASE qty_uom WHEN 'CASE' THEN case_pack_at_order ELSE 1 END) AS ordered_eaches,
      SUM(delivered_qty * CASE qty_uom WHEN 'CASE' THEN case_pack_at_order ELSE 1 END) AS delivered_eaches,
      SUM(ordered_qty   / CASE qty_uom WHEN 'CASE' THEN 1.0 ELSE case_pack_at_order END) AS ordered_cases,
      SUM(delivered_qty / CASE qty_uom WHEN 'CASE' THEN 1.0 ELSE case_pack_at_order END) AS delivered_cases
    FROM src.order_lines GROUP BY order_id
) l ON l.order_id = o.order_id
JOIN src.deliveries d ON d.order_id = o.order_id
JOIN src.outlets t ON t.outlet_id = o.outlet_id
WHERE o.order_status IN ('DELIVERED', 'PARTIAL')
  AND t.outlet_code NOT LIKE 'TST%';

CREATE INDEX ix_fact_date ON fact_order(order_date);
CREATE TABLE short_fact AS
SELECT order_id, short_reason_code AS reason,
  SUM((ordered_qty - delivered_qty)
      * CASE qty_uom WHEN 'CASE' THEN case_pack_at_order ELSE 1 END) AS short_eaches
FROM src.order_lines WHERE delivered_qty < ordered_qty
GROUP BY order_id, short_reason_code;
CREATE INDEX ix_short_order ON short_fact(order_id);
CREATE TABLE regions AS SELECT region_id, region_name FROM src.regions;
CREATE TABLE warehouses AS SELECT warehouse_id, warehouse_name FROM src.warehouses;
CREATE TABLE routes AS SELECT route_id, route_code, route_name FROM src.routes;
CREATE TABLE outlets AS
  SELECT outlet_id, outlet_code, outlet_name, city, status, is_deleted FROM src.outlets;
CREATE TABLE meta AS SELECT MAX(order_date) AS anchor_date FROM src.orders;
"""

# group -> (id column, label expression, join)
GROUPS = {
    "total": ("0", "'All'", ""),
    "region": ("f.region_id", "g.region_name", "JOIN regions g USING(region_id)"),
    "warehouse": ("f.warehouse_id", "g.warehouse_name", "JOIN warehouses g USING(warehouse_id)"),
    "route": ("f.route_id", "g.route_code || ' ' || g.route_name", "JOIN routes g USING(route_id)"),
    "outlet": ("f.outlet_id", "g.outlet_code || ' ' || g.outlet_name || ', ' || g.city",
               "JOIN outlets g ON g.outlet_id = f.outlet_id "
               "AND g.status = 'ACTIVE' AND g.is_deleted = 0"),
}
# sort key -> direction that puts the worst first
SORTS = {"case_fill_pct": "ASC", "each_fill_pct": "ASC", "otif_pct": "ASC",
         "on_time_pct": "ASC", "late_2h_pct": "DESC"}


def build_mart(source=SOURCE_DB, mart=MART_DB):
    source, mart = Path(source).resolve(), Path(mart).resolve()
    if not source.exists():
        raise FileNotFoundError(f"Source DB not found: {source}. Set KESTREL_DB.")
    mart.parent.mkdir(parents=True, exist_ok=True)
    tmp = mart.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp.as_uri(), uri=True)
    try:
        db.execute("ATTACH DATABASE ? AS src", (f"{source.as_uri()}?mode=ro",))
        db.executescript(BUILD_SQL + coldchain.BUILD_SQL)
        db.commit()
    finally:
        db.close()
    tmp.replace(mart)


def connect(mart=MART_DB):
    db = sqlite3.connect(f"{Path(mart).resolve().as_uri()}?mode=ro", uri=True,
                         check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def anchor_date(db):
    return date.fromisoformat(db.execute("SELECT anchor_date FROM meta").fetchone()[0])


def periods(anchor):
    """Named date ranges (inclusive). Financial year starts 1 April."""
    nxt = anchor + timedelta(days=1)
    month_end = nxt.replace(day=1) - timedelta(days=1)
    quarter_end = date(nxt.year, (nxt.month - 1) // 3 * 3 + 1, 1) - timedelta(days=1)
    quarter_start = date(quarter_end.year, (quarter_end.month - 1) // 3 * 3 + 1, 1)
    fy = anchor.year if anchor.month >= 4 else anchor.year - 1
    week = timedelta(days=7)
    return {
        "q1": (date(fy, 4, 1), min(date(fy, 6, 30), anchor)),
        "last_quarter": (quarter_start, quarter_end),
        "last_month": (month_end.replace(day=1), month_end),
        "last_week": (anchor - timedelta(days=6), anchor),
        "prior_week": (anchor - timedelta(days=6) - week, anchor - week),
    }


def service(db, start, end, group="total", region_id=None,
            sort="case_fill_pct", limit=None, tolerance=IN_FULL_TOLERANCE):
    key, label, join = GROUPS[group]   # whitelisted: unknown values raise KeyError
    direction = SORTS[sort]
    in_full = "(f.delivered_eaches >= f.ordered_eaches * :tol - 1e-9)"
    on_time = "(f.delay_minutes <= :grace)"
    sql = f"""
      SELECT {key} AS id, {label} AS name, COUNT(*) AS orders,
        ROUND(100.0 * SUM(f.delivered_cases) / SUM(f.ordered_cases), 2) AS case_fill_pct,
        ROUND(100.0 * SUM(f.delivered_eaches) / SUM(f.ordered_eaches), 2) AS each_fill_pct,
        ROUND(100.0 * AVG({on_time}), 2) AS on_time_pct,
        ROUND(100.0 * AVG({in_full}), 2) AS in_full_pct,
        ROUND(100.0 * AVG({on_time} AND {in_full}), 2) AS otif_pct,
        ROUND(100.0 * AVG(f.delay_minutes > :late), 2) AS late_2h_pct
      FROM fact_order f {join}
      WHERE f.order_date BETWEEN :start AND :end
        AND (:region IS NULL OR f.region_id = :region)
      GROUP BY 1
      ORDER BY {sort} {direction}, orders DESC, id
      LIMIT :limit"""
    params = {"start": str(start), "end": str(end), "region": region_id,
              "tol": tolerance, "grace": ON_TIME_MINUTES, "late": LATE_MINUTES,
              "limit": -1 if limit is None else limit}
    return [dict(row) for row in db.execute(sql, params)]


if __name__ == "__main__":
    build_mart()
    db = connect()
    ranges = periods(anchor_date(db))
    for title, period, kwargs in [
        ("Q1 total", "q1", {}),
        ("Last quarter by region", "last_quarter", {"group": "region", "sort": "otif_pct"}),
        ("Worst 5 outlets last month", "last_month", {"group": "outlet", "limit": 5}),
    ]:
        start, end = ranges[period]
        print(f"\n## {title} ({start} to {end})")
        for row in service(db, start, end, **kwargs):
            print(" ", row)
    db.close()