"""Checks for OTIF rules. Usage: python scripts/audit3.py <db_path>"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from statistics import median


path = Path(sys.argv[1] if len(sys.argv) > 1 else "data/kestrel_ops.db").resolve()
db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)

def show(title, sql):
    print(f"\n## {title}")
    for row in db.execute(sql):
        print(" ", row)

show("delivery notes by order status: status, orders, with_delivery",
     """SELECT o.order_status, COUNT(*), COUNT(d.delivery_id)
        FROM orders o LEFT JOIN deliveries d USING(order_id) GROUP BY 1""")

show("order fill in eaches: status, orders, min, avg, max, >=0.90, >=0.95, >=0.98",
     """WITH f AS (SELECT order_id,
          SUM(delivered_qty*CASE qty_uom WHEN 'CASE' THEN case_pack_at_order ELSE 1 END)*1.0
          / SUM(ordered_qty*CASE qty_uom WHEN 'CASE' THEN case_pack_at_order ELSE 1 END) r
          FROM order_lines GROUP BY 1)
        SELECT o.order_status, COUNT(*), ROUND(MIN(r),3), ROUND(AVG(r),3), ROUND(MAX(r),3),
        SUM(r>=0.90), SUM(r>=0.95), SUM(r>=0.98)
        FROM f JOIN orders o USING(order_id)
        WHERE o.order_status IN ('DELIVERED','PARTIAL') GROUP BY 1""")

show("line shortfall (ordered-delivered, in booked uom): uom, shortfall, lines",
     """SELECT qty_uom, MIN(CAST(ordered_qty-delivered_qty AS INT),10) s, COUNT(*)
        FROM order_lines l JOIN orders o USING(order_id)
        WHERE o.order_status IN ('DELIVERED','PARTIAL') GROUP BY 1,2""")

def parse(s):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %I:%M %p"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass

groups = {}
for vendor, reason, delay, planned, actual in db.execute(
        """SELECT telematics_vendor, failure_reason_code IS NOT NULL, delay_minutes,
           planned_arrival, actual_arrival FROM deliveries"""):
    gap = (parse(actual) - parse(planned)).total_seconds() / 60
    groups.setdefault((vendor, reason), []).append((delay, gap))

print("\n## vendor, has_reason: n, delay_minutes(min,median,max), timestamp_gap(min,median,max)")
for key, rows in sorted(groups.items()):
    out = [tuple(round(f(col)) for f in (min, median, max)) for col in zip(*rows)]
    print(" ", key, len(rows), *out)

show("planned minus dispatch, hours: hours, deliveries",
     """SELECT ROUND((julianday(planned_arrival)-julianday(dispatch_datetime))*24,1), COUNT(*)
        FROM deliveries GROUP BY 1 ORDER BY 2 DESC LIMIT 8""")