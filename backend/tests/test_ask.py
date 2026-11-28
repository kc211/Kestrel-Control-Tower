import sqlite3
import tempfile
import unittest
from pathlib import Path

import ask
import metrics
from tests.test_metrics import FIXTURE

# A fully filled May order to compare with June; the OPEN order sets "today" to 30 June.
EXTRA = """
INSERT INTO orders VALUES (5,'2026-05-10',1,1,1,1,'DELIVERED'),
  (6,'2026-06-30',1,1,1,1,'OPEN');
INSERT INTO order_lines(order_id, ordered_qty, delivered_qty, qty_uom, case_pack_at_order)
  VALUES (5,10,10,'CASE',10);
INSERT INTO deliveries(order_id, delay_minutes) VALUES (5,0);
"""


class AskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        source = Path(self.tmp.name) / "source.db"
        db = sqlite3.connect(source)
        db.executescript(FIXTURE + EXTRA)
        db.close()
        mart = Path(self.tmp.name) / "mart.db"
        metrics.build_mart(source, mart)
        self.db = metrics.connect(mart)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_worst_outlets(self):
        result = ask.answer(self.db, "Which five outlets had the lowest case fill rate "
                                     "last month, excluding closed and test outlets?")
        self.assertTrue(result["ok"], result["answer"])
        self.assertEqual(result["tables"][0]["rows"][0][2], 76.0)

    def test_group_by_region(self):
        result = ask.answer(self.db, "What was OTIF by region last month?")
        self.assertIn("50.0%", result["answer"])

    def test_refuses_instead_of_ignoring(self):
        for question in ("fill rate for dairy last month",
                         "best outlets by fill rate", "freight cost by warehouse"):
            self.assertFalse(ask.answer(self.db, question)["ok"], question)

    def test_why_breaks_down_by_reason(self):
        result = ask.answer(self.db, "Why did fill rate drop in the West last month?")
        self.assertIn("dropped: 100.0% to 76.0%", result["answer"])
        self.assertEqual(result["tables"][0]["rows"][0],
                         ["SH01_STOCKOUT", 0.0, 20.0, 20.0])


if __name__ == "__main__":
    unittest.main()