"""Read-only data audit. Usage: python scripts/audit.py [db_path]"""
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "data/kestrel_ops.db").resolve()
db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)

def q(sql):
    return db.execute(sql).fetchall()

def show(title, sql):
    print(f"\n## {title}")
    try:
        for row in q(sql):
            print(" ", row)
    except sqlite3.Error as e:
        print("  ERROR:", e)

print("## SCHEMA (* = primary key; enums listed if <=8 values)")
for (t,) in q("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
    cols = q(f"PRAGMA table_info({t})")
    print(f"\n{t}: " + ", ".join(c[1] + ("*" if c[5] else "") for c in cols))
    for c in cols:
        if "CHAR" in c[2].upper() or "TEXT" in c[2].upper():
            vals = q(f'SELECT DISTINCT "{c[1]}" FROM {t} LIMIT 9')
            if len(vals) <= 8:
                print(f"  {c[1]}: {[v[0] for v in vals]}")

show("order date range", "SELECT MIN(order_date), MAX(order_date) FROM orders")
show("orders by source,status",
     "SELECT source_system, order_status, COUNT(*) FROM orders GROUP BY 1,2")

for table, col, grp in [("orders", "order_date", "source_system"),
                        ("orders", "created_at", "source_system"),
                        ("deliveries", "planned_arrival", "telematics_vendor"),
                        ("deliveries", "actual_arrival", "telematics_vendor")]:
    print(f"\n## formats {table}.{col}")
    try:
        c = Counter((g, re.sub(r"\d", "9", str(v)))
                    for g, v in q(f"SELECT {grp}, {col} FROM {table}"))
        for k, n in c.most_common(10):
            print(" ", k, n)
    except sqlite3.Error as e:
        print("  ERROR:", e)

show("uom: lines, avg case pack, avg price, avg ordered",
     """SELECT qty_uom, COUNT(*), ROUND(AVG(case_pack_at_order),1),
        ROUND(AVG(unit_price_inr),1), ROUND(AVG(ordered_qty),1)
        FROM order_lines GROUP BY 1""")
show("qty anomalies: over-delivered, negative, null delivered, null case pack",
     """SELECT SUM(delivered_qty>ordered_qty), SUM(ordered_qty<0 OR delivered_qty<0),
        SUM(delivered_qty IS NULL), SUM(case_pack_at_order IS NULL OR case_pack_at_order<=0)
        FROM order_lines""")
show("line_value within Rs1: total, ordered, allocated, delivered",
     "SELECT COUNT(*)," + ",".join(
         f"SUM(ABS(line_value_inr-{c}*unit_price_inr*(1-line_discount_pct/100.0))<1)"
         for c in ("ordered_qty", "allocated_qty", "delivered_qty")) + " FROM order_lines")
show("header vs lines: source, orders, mismatches, avg header/lines ratio",
     """WITH l AS (SELECT order_id, SUM(line_value_inr) v FROM order_lines GROUP BY 1)
        SELECT o.source_system, COUNT(*), SUM(ABS(o.order_value_gross_inr-l.v)>1),
        ROUND(AVG(o.order_value_gross_inr/NULLIF(l.v,0)),4)
        FROM orders o JOIN l USING(order_id) GROUP BY 1""")
show("deliveries per order: n_deliveries, n_orders",
     """SELECT n, COUNT(*) FROM (SELECT order_id, COUNT(*) n FROM deliveries
        GROUP BY 1) GROUP BY 1""")
show("delay_minutes: min, max, avg, nulls",
     """SELECT MIN(delay_minutes), MAX(delay_minutes), ROUND(AVG(delay_minutes),1),
        SUM(delay_minutes IS NULL) FROM deliveries""")

show("outlet status x is_deleted",
     "SELECT status, is_deleted, COUNT(*) FROM outlets GROUP BY 1,2")
show("suspect test/migration outlets",
     """SELECT outlet_id, outlet_code, outlet_name, status, is_deleted FROM outlets
        WHERE lower(outlet_name) LIKE '%test%' OR lower(outlet_name) LIKE '%dummy%'
        OR lower(outlet_name) LIKE '%migr%' OR lower(outlet_name) LIKE '%demo%'
        LIMIT 25""")
show("duplicate outlet name+city: groups (first 10)",
     """SELECT lower(trim(outlet_name)), lower(trim(city)), COUNT(*),
        group_concat(outlet_id||':'||status) FROM outlets
        GROUP BY 1,2 HAVING COUNT(*)>1 LIMIT 10""")
show("city spellings",
     "SELECT group_concat(city,' | ') FROM (SELECT DISTINCT city FROM outlets ORDER BY 1)")
show("returns sign by uom",
     """SELECT qty_uom, SUM(return_qty<0), SUM(return_qty>0), COUNT(*)
        FROM returns_credit_notes GROUP BY 1""")

for t in ("orders", "order_lines", "deliveries", "returns_credit_notes",
          "inventory_snapshots", "outlets", "products"):
    print(f"\n## sample {t}")
    cur = db.execute(f"SELECT * FROM {t} LIMIT 1")
    print(" ", dict(zip([d[0] for d in cur.description], cur.fetchone())))