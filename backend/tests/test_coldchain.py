import sqlite3
import tempfile
import unittest
from pathlib import Path

import coldchain
import metrics
from tests.test_metrics import FIXTURE


class ColdChainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        source = Path(self.tmp.name) / "source.db"
        db = sqlite3.connect(source)
        db.executescript(FIXTURE)
        db.close()
        mart = Path(self.tmp.name) / "mart.db"
        metrics.build_mart(source, mart)
        self.db = metrics.connect(mart)
        self.result = coldchain.report(self.db, "2026-06-01", "2026-06-30")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_only_chilled_real_deliveries_counted(self):
        self.assertEqual(self.result["excursions"],
                         {"chilled_deliveries": 1, "excursions": 1, "per_100": 100.0})

    def test_returns_split_by_status(self):
        self.assertEqual(self.result["returns"], {
            "approved_inr": 125.0, "pending_inr": 40.0,
            "approved_non_chilled_inr": 25.0})

    def test_stock_uses_latest_snapshot_up_to_anchor(self):
        stock = self.result["stock"]
        self.assertEqual(stock["near_expiry_cases"], 10)
        self.assertEqual(stock["expired_cases"], 3)
        self.assertEqual([b["batch_id"] for b in stock["batches"]], ["A"])


if __name__ == "__main__":
    unittest.main()