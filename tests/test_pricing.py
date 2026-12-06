"""Unit tests for landed-cost freight tiering and net-margin solving."""

from __future__ import annotations

import unittest

from grok_erp_copilot.models import PackagingSpec, PricingPolicy, ProductRecord
from grok_erp_copilot.pricing import margin_sensitivity_table, solve_unit_economics


class TestPricingEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = PricingPolicy()

    def test_solves_target_margin_with_actual_weight(self) -> None:
        product = ProductRecord(
            sku="LED-40CM",
            title="Under-Cabinet Motion Sensor LED Light Bar 40cm",
            source_cost=4.8,
            domestic_shipping=0.6,
            packaging=PackagingSpec(
                weight_g=215,
                length_cm=42,
                width_cm=5,
                height_cm=3.5,
                provenance="measured",
            ),
        )
        res = solve_unit_economics(product, self.policy)
        self.assertEqual(res.freight_tier, "small-parcel-economy")
        self.assertGreater(res.recommended_price, res.break_even_price)
        self.assertAlmostEqual(res.net_margin, self.policy.target_net_margin, delta=0.005)
        self.assertEqual(res.warnings, [])

    def test_volumetric_weight_dominates_bulky_parcel(self) -> None:
        product = ProductRecord(
            sku="BULK-PILLOW",
            title="Ergonomic Travel Neck Pillow",
            source_cost=3.0,
            domestic_shipping=0.5,
            packaging=PackagingSpec(
                weight_g=180,
                length_cm=30,
                width_cm=25,
                height_cm=15,
                provenance="measured",
            ),
        )
        res = solve_unit_economics(product, self.policy)
        self.assertGreater(res.volumetric_weight_g, 1800)
        self.assertEqual(res.freight_tier, "standard-air")
        self.assertTrue(any("Volumetric weight" in w for w in res.warnings))

    def test_override_below_floor_triggers_warning(self) -> None:
        product = ProductRecord(
            sku="LOW-MARGIN",
            title="Test Low Margin Product",
            source_cost=10.0,
            domestic_shipping=1.0,
            packaging=PackagingSpec(
                weight_g=300,
                length_cm=15,
                width_cm=10,
                height_cm=5,
                provenance="measured",
            ),
        )
        base = solve_unit_economics(product, self.policy)
        low = solve_unit_economics(product, self.policy, selling_price_override=base.break_even_price + 0.2)
        self.assertLess(low.net_margin, self.policy.min_net_margin)
        self.assertTrue(any("below policy floor" in w for w in low.warnings))

    def test_sensitivity_table_returns_monotonic_margins(self) -> None:
        product = ProductRecord(
            sku="STAND-01",
            title="Aluminum Laptop Stand",
            source_cost=8.0,
            domestic_shipping=1.0,
            packaging=PackagingSpec(700, 26, 22, 5, provenance="measured"),
        )
        rows = margin_sensitivity_table(product, self.policy)
        self.assertEqual(len(rows), 5)
        margins = [r["net_margin_pct"] for r in rows]
        self.assertEqual(margins, sorted(margins))

    def test_rejects_impossible_rate_sum(self) -> None:
        bad_policy = PricingPolicy(
            platform_commission_rate=0.6,
            payment_fee_rate=0.2,
            target_net_margin=0.25,
        )
        product = ProductRecord(
            sku="BAD-RATE",
            title="Rate Overflow Item",
            source_cost=5.0,
            packaging=PackagingSpec(200, 10, 10, 5, provenance="measured"),
        )
        with self.assertRaises(ValueError):
            solve_unit_economics(product, bad_policy)


if __name__ == "__main__":
    unittest.main()
