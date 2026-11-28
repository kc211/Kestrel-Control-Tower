"""Follow-up checks. Usage: python scripts/audit2.py <db_path>"""
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "data/kestrel_ops.db").resolve()
db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)

def show(title, sql):
    print(f"\n## {title}")
    for row in db.execute(sql):
        print(" ", row)

show("fill by status: lines, full, short, zero, avg delivered/ordered",
     """SELECT o.order_status, COUNT(*), SUM(l.delivered_qty=l.ordered_qty),
        SUM(l.delivered_qty<l.ordered_qty), SUM(l.delivered_qty=0),
        ROUND(AVG(l.delivered_qty*1.0/NULLIF(l.ordered_qty,0)),4)
        FROM order_lines l JOIN orders o USING(order_id) GROUP BY 1""")
show("orders fully filled: status, orders, in_full",
     """SELECT s, COUNT(*), SUM(f) FROM (SELECT o.order_status s,
        MIN(l.delivered_qty>=l.ordered_qty) f FROM order_lines l
        JOIN orders o USING(order_id) GROUP BY o.order_id) GROUP BY 1""")
show("sample lines: ordered, allocated, delivered, uom, short_reason",
     """SELECT ordered_qty, allocated_qty, delivered_qty, qty_uom, short_reason_code
        FROM order_lines LIMIT 12""")

def parse(s):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %I:%M %p"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass

diffs, buckets = {}, {}
for vendor, planned, actual, delay in db.execute(
        "SELECT telematics_vendor, planned_arrival, actual_arrival, delay_minutes FROM deliveries"):
    p, a = parse(planned), parse(actual)
    gap = round(delay - (a - p).total_seconds() / 60) if p and a else "unparsed"
    diffs.setdefault(vendor, Counter())[gap] += 1
    b = next((n for n, hi in [("<=0", 0), ("1-30", 30), ("31-60", 60),
             ("61-120", 120)] if delay <= hi), ">120")
    buckets.setdefault(vendor, Counter())[b] += 1
print("\n## delay_minutes minus (actual-planned): top values")
for v, c in diffs.items():
    print(" ", v, c.most_common(6))
print("\n## delay buckets")
for v, c in buckets.items():
    print(" ", v, dict(c))

show("case_pack differs from product master",
     """SELECT COUNT(*) FROM order_lines l JOIN products p USING(product_id)
        WHERE l.case_pack_at_order<>p.case_pack""")
show("returns: status, rows, negative_value, uom_mismatch, qty_exceeds_delivered",
     """SELECT r.status, COUNT(*), SUM(r.credit_note_value_inr<0),
        SUM(r.qty_uom<>l.qty_uom), SUM(ABS(r.return_qty)>l.delivered_qty)
        FROM returns_credit_notes r JOIN order_lines l USING(order_line_id) GROUP BY 1""")
show("orders by outlet type: type, orders, after_closed_date",
     """SELECT CASE WHEN t.outlet_code LIKE 'TST%' THEN 'TEST' ELSE t.status END,
        COUNT(*), SUM(o.order_date>t.closed_date)
        FROM orders o JOIN outlets t USING(outlet_id) GROUP BY 1""")
for col in ("gst_number", "contact_phone", "latitude||','||longitude"):
    show(f"duplicate outlets by {col}: groups, extra rows",
         f"""SELECT COUNT(*), SUM(n-1) FROM (SELECT COUNT(*) n FROM outlets
             GROUP BY {col} HAVING COUNT(*)>1)""")
show("order region differs from outlet region",
     """SELECT COUNT(*) FROM orders o JOIN outlets t USING(outlet_id)
        WHERE o.region_id<>t.region_id""")