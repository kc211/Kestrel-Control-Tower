"""Cold chain definitions: temperature excursions, near-expiry stock, RT06 returns."""

NEAR_EXPIRY_DAYS = 7  # assumption

BUILD_SQL = """
CREATE TABLE delivery_temp AS
SELECT f.order_id, f.order_date, f.region_id, f.warehouse_id,
       d.temperature_excursion_flag AS excursion,
       f.order_id IN (
           SELECT l.order_id FROM src.order_lines l
           JOIN src.products p ON p.product_id = l.product_id
           WHERE p.is_chilled = 1 AND l.delivered_qty > 0) AS chilled
FROM fact_order f JOIN src.deliveries d ON d.order_id = f.order_id;

CREATE TABLE chilled_stock AS
SELECT w.region_id, w.warehouse_name, p.sku_code, p.product_name, s.batch_id,
       s.snapshot_date, s.expiry_date, s.on_hand_cases,
       CAST(julianday(s.expiry_date) - julianday(s.snapshot_date) AS INTEGER) AS days_left
FROM src.inventory_snapshots s
JOIN src.products p ON p.product_id = s.product_id
JOIN src.warehouses w ON w.warehouse_id = s.warehouse_id
WHERE p.is_chilled = 1 AND s.snapshot_date = (
    SELECT MAX(snapshot_date) FROM src.inventory_snapshots
    WHERE snapshot_date <= (SELECT MAX(order_date) FROM src.orders));

CREATE TABLE cold_return AS
SELECT r.return_date, o.region_id, p.is_chilled, r.status,
       r.credit_note_value_inr AS value
FROM src.returns_credit_notes r
JOIN src.orders o ON o.order_id = r.order_id
JOIN src.outlets t ON t.outlet_id = o.outlet_id
JOIN src.products p ON p.product_id = r.product_id
WHERE r.return_reason_code = 'RT06_COLD_CHAIN_BREACH'
  AND t.outlet_code NOT LIKE 'TST%';
"""

REGION = "(:region IS NULL OR region_id = :region)"
RATE = """COUNT(*) AS chilled_deliveries, COALESCE(SUM(excursion), 0) AS excursions,
          ROUND(100.0 * SUM(excursion) / NULLIF(COUNT(*), 0), 2) AS per_100"""
IN_PERIOD = f"chilled = 1 AND order_date BETWEEN :start AND :end AND {REGION}"


def _rows(db, sql, params):
    return [dict(row) for row in db.execute(sql, params)]


def report(db, start, end, region_id=None):
    p = {"start": str(start), "end": str(end), "region": region_id,
         "days": NEAR_EXPIRY_DAYS}

    excursions = _rows(db, f"SELECT {RATE} FROM delivery_temp WHERE {IN_PERIOD}", p)[0]
    warehouses = _rows(db, f"""
        SELECT w.warehouse_name, {RATE}
        FROM delivery_temp JOIN warehouses w USING(warehouse_id)
        WHERE {IN_PERIOD} GROUP BY w.warehouse_id ORDER BY per_100 DESC""", p)
    monthly = _rows(db, f"""
        SELECT substr(order_date, 1, 7) AS month, {RATE}
        FROM delivery_temp WHERE chilled = 1 AND {REGION}
        GROUP BY 1 ORDER BY 1""", p)  # full history, ignores the period
    returns = _rows(db, f"""
        SELECT
          ROUND(TOTAL(CASE WHEN status = 'APPROVED' THEN value END), 2) AS approved_inr,
          ROUND(TOTAL(CASE WHEN status = 'PENDING' THEN value END), 2) AS pending_inr,
          ROUND(TOTAL(CASE WHEN status = 'APPROVED' AND is_chilled = 0 THEN value END), 2)
            AS approved_non_chilled_inr
        FROM cold_return
        WHERE return_date BETWEEN :start AND :end AND {REGION}""", p)[0]
    stock = _rows(db, f"""
        SELECT MAX(snapshot_date) AS snapshot_date,
          TOTAL(CASE WHEN days_left BETWEEN 0 AND :days THEN on_hand_cases END)
            AS near_expiry_cases,
          TOTAL(CASE WHEN days_left < 0 THEN on_hand_cases END) AS expired_cases
        FROM chilled_stock WHERE {REGION}""", p)[0]
    stock["batches"] = _rows(db, f"""
        SELECT warehouse_name, sku_code, product_name, batch_id, expiry_date,
               days_left, on_hand_cases
        FROM chilled_stock
        WHERE days_left BETWEEN 0 AND :days AND on_hand_cases > 0 AND {REGION}
        ORDER BY days_left, on_hand_cases DESC LIMIT 10""", p)

    return {"excursions": excursions, "warehouses": warehouses, "monthly": monthly,
            "returns": returns, "stock": stock}


if __name__ == "__main__":
    import metrics

    metrics.build_mart()
    db = metrics.connect()
    start, end = metrics.periods(metrics.anchor_date(db))["q1"]
    result = report(db, start, end)
    for key in ("excursions", "returns"):
        print(key, result[key])
    print("stock", {k: v for k, v in result["stock"].items() if k != "batches"})
    print("\nlast 6 months:", *result["monthly"][-6:], sep="\n  ")
    print("\nassumption checks, all dates")
    print("  (chilled, deliveries, excursions):", [tuple(r) for r in db.execute(
        "SELECT chilled, COUNT(*), SUM(excursion) FROM delivery_temp GROUP BY 1")])
    print("  RT06 rows (product_is_chilled, rows):", [tuple(r) for r in db.execute(
        "SELECT is_chilled, COUNT(*) FROM cold_return GROUP BY 1")])
    db.close()