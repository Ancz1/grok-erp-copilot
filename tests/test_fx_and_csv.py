"""Tests for multi-currency FX conversion and batch CSV catalog import/export."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from grok_erp_copilot.gates import evaluate_publish_gates
from grok_erp_copilot.io_csv import export_audit_csv, load_catalog_csv
from grok_erp_copilot.models import PackagingSpec, PricingPolicy, ProductRecord
from grok_erp_copilot.pricing import solve_unit_economics


class TestFxAndCsvBatch(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = PricingPolicy()
        self.sample_csv = Path(__file__).resolve().parent.parent / "examples" / "sample_catalog.csv"

    def test_multi_currency_preserves_margin_ratio(self) -> None:
        product = ProductRecord(
            sku="FX-ITEM-01",
            title="Portable USB-C GaN Charger 65W",
            source_cost=6.0,
            domestic_shipping=0.5,
            packaging=PackagingSpec(180, 12, 8, 4, provenance="measured"),
        )
        usd = solve_unit_economics(product, self.policy, target_currency="USD")
        eur = solve_unit_economics(product, self.policy, target_currency="EUR")
        cny = solve_unit_economics(product, self.policy, target_currency="CNY")

        self.assertEqual(eur.currency, "EUR")
        self.assertEqual(cny.currency, "CNY")
        self.assertAlmostEqual(eur.recommended_price, round(usd.recommended_price * 0.92, 2), delta=0.05)
        self.assertAlmostEqual(usd.net_margin, eur.net_margin, delta=0.005)
        self.assertAlmostEqual(usd.net_margin, cny.net_margin, delta=0.005)

    def test_unsupported_currency_raises_value_error(self) -> None:
        product = ProductRecord(
            sku="FX-ERR",
            title="Invalid Currency Test Item",
            source_cost=5.0,
            packaging=PackagingSpec(150, 10, 10, 5, provenance="measured"),
        )
        with self.assertRaises(ValueError):
            solve_unit_economics(product, self.policy, target_currency="XYZ")

    def test_csv_import_and_audit_csv_export(self) -> None:
        items = load_catalog_csv(self.sample_csv)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0].sku, "HOME-LED-001")
        self.assertEqual(items[0].packaging.provenance, "measured")
        self.assertFalse(items[2].packaging.operator_confirmed)

        reports = [evaluate_publish_gates(item, self.policy, target_currency="EUR") for item in items]
        self.assertEqual([r.status for r in reports], ["PASS", "REVIEW_REQUIRED", "BLOCKED"])

        with tempfile.TemporaryDirectory() as tmp:
            out_csv = export_audit_csv(reports, Path(tmp) / "audit.csv")
            with out_csv.open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["currency"], "EUR")
            self.assertEqual(rows[2]["status"], "BLOCKED")
            self.assertIn("IMAGES_MISSING", rows[2]["findings"])


if __name__ == "__main__":
    unittest.main()
