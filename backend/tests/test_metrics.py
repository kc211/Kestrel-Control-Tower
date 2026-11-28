import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

import metrics

FIXTURE = """
CREATE TABLE orders(order_id, order_date, outlet_id, region_id, warehouse_id, route_id, order_status);
CREATE TABLE order_lines(order_id, ordered_qty, delivered_qty, qty_uom, case_pack_at_order);
CREATE TABLE deliveries(order_id, delay_minutes);
CREATE TABLE outlets(outlet_id, outlet_code, outlet_name, city, status, is_deleted);
CREATE TABLE regions(region_id, region_name);
CREATE TABLE warehouses(warehouse_id, warehouse_name);
CREATE TABLE routes(route_id, route_code, route_name);
INSERT INTO outlets VALUES (1,'OUT00001','A','Pune','ACTIVE',0), (2,'TST00001','T','Pune','ACTIVE',0);
INSERT INTO regions VALUES (1,'West');
INSERT INTO warehouses VALUES (1,'WH');
INSERT INTO routes VALUES (1,'R1','Route');
INSERT INTO orders VALUES (1,'2026-06-01',1,1,1,1,'DELIVERED'), (2,'2026-06-02',1,1,1,1,'PARTIAL'),
  (3,'2026-06-03',1,1,1,1,'OPEN'), (4,'2026-06-04',2,1,1,1,'DELIVERED');
INSERT INTO order_lines VALUES (1,10,9,'CASE',10), (1,100,100,'EACH',20), (2,10,5,'CASE',10),
  (3,10,0,'CASE',10), (4,10,0,'CASE',10);
INSERT INTO deliveries VALUES (1,10), (2,150), (4,0);
"""

FIXTURE += """
ALTER TABLE warehouses ADD COLUMN region_id DEFAULT 1;
ALTER TABLE order_lines ADD COLUMN product_id DEFAULT 1;
UPDATE order_lines SET product_id = 2 WHERE order_id = 2;
ALTER TABLE deliveries ADD COLUMN temperature_excursion_flag DEFAULT 1;
CREATE TABLE products(product_id, sku_code, product_name, category, is_chilled);
INSERT INTO products VALUES (1,'S1','Milk','Dairy',1), (2,'S2','Rice','Staples',0);
CREATE TABLE inventory_snapshots(snapshot_date, warehouse_id, product_id, batch_id,
  on_hand_cases, expiry_date);
INSERT INTO inventory_snapshots VALUES
  ('2026-05-25',1,1,'OLD',99,'2026-05-28'), ('2026-06-01',1,1,'A',10,'2026-06-05'),
  ('2026-06-01',1,1,'B',3,'2026-05-30'), ('2026-06-01',1,1,'C',50,'2026-07-15'),
  ('2026-06-08',1,1,'FUTURE',77,'2026-06-10');
CREATE TABLE returns_credit_notes(order_id, product_id, return_date,
  credit_note_value_inr, return_reason_code, status);
INSERT INTO returns_credit_notes VALUES
  (1,1,'2026-06-10',100,'RT06_COLD_CHAIN_BREACH','APPROVED'),
  (1,1,'2026-06-10',40,'RT06_COLD_CHAIN_BREACH','PENDING'),
  (1,1,'2026-06-10',7,'RT06_COLD_CHAIN_BREACH','REJECTED'),
  (1,1,'2026-06-10',500,'RT04_QUALITY','APPROVED'),
  (4,1,'2026-06-10',999,'RT06_COLD_CHAIN_BREACH','APPROVED'),
  (1,2,'2026-06-10',25,'RT06_COLD_CHAIN_BREACH','APPROVED');
"""
FIXTURE += """
ALTER TABLE order_lines ADD COLUMN short_reason_code DEFAULT 'SH01_STOCKOUT';
"""


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        source = Path(self.tmp.name) / "source.db"
        db = sqlite3.connect(source)
        db.executescript(FIXTURE)
        db.close()
        mart = Path(self.tmp.name) / "mart.db"
        metrics.build_mart(source, mart)
        self.db = metrics.connect(mart)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_uom_conversion_and_exclusions(self):
        row = metrics.service(self.db, "2026-06-01", "2026-06-30")[0]
        self.assertEqual(row["orders"], 2)  # OPEN and test outlet excluded
        self.assertEqual(row["each_fill_pct"], 80.0)   # 240 / 300
        self.assertEqual(row["case_fill_pct"], 76.0)   # 19 / 25
        self.assertEqual(row["on_time_pct"], 50.0)
        self.assertEqual(row["otif_pct"], 50.0)
        self.assertEqual(row["late_2h_pct"], 50.0)

    def test_strict_in_full(self):
        row = metrics.service(self.db, "2026-06-01", "2026-06-30", tolerance=1.0)[0]
        self.assertEqual(row["in_full_pct"], 0.0)

    def test_unknown_group_rejected(self):
        with self.assertRaises(KeyError):
            metrics.service(self.db, "2026-06-01", "2026-06-30", group="x; DROP")

    def test_financial_periods(self):
        p = metrics.periods(date(2026, 6, 30))
        self.assertEqual(p["q1"], (date(2026, 4, 1), date(2026, 6, 30)))
        self.assertEqual(p["last_quarter"], p["q1"])
        self.assertEqual(p["last_month"], (date(2026, 6, 1), date(2026, 6, 30)))
        p = metrics.periods(date(2026, 5, 15))
        self.assertEqual(p["last_quarter"], (date(2026, 1, 1), date(2026, 3, 31)))


if __name__ == "__main__":
    unittest.main()