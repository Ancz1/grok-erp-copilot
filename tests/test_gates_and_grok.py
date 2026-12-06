"""Tests for pre-publish provenance gates and Grok listing optimization."""

from __future__ import annotations

import unittest

from grok_erp_copilot.gates import evaluate_publish_gates
from grok_erp_copilot.grok_client import build_listing_messages, optimize_listing_with_grok
from grok_erp_copilot.models import PackagingSpec, PricingPolicy, ProductRecord


class TestGatesAndGrokClient(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = PricingPolicy()

    def test_measured_product_passes_cleanly(self) -> None:
        product = ProductRecord(
            sku="HOME-LED-001",
            title="Rechargeable Magnetic LED Light Bar 40cm",
            source_url="https://example.com/item/1",
            source_cost=4.8,
            domestic_shipping=0.6,
            images=["https://cdn.example.com/1.jpg"],
            packaging=PackagingSpec(215, 42, 5, 3.5, provenance="measured"),
        )
        report = evaluate_publish_gates(product, self.policy)
        self.assertEqual(report.status, "PASS")
        self.assertTrue(report.ready_to_publish)

    def test_unconfirmed_estimated_packaging_is_blocked(self) -> None:
        product = ProductRecord(
            sku="EST-UNCONFIRMED",
            title="Silicone Air Fryer Liner 2-Pack",
            source_url="https://example.com/item/2",
            source_cost=3.0,
            images=["https://cdn.example.com/2.jpg"],
            packaging=PackagingSpec(
                310, 21, 21, 7, provenance="estimated", evidence_note="rough guess", operator_confirmed=False
            ),
        )
        report = evaluate_publish_gates(product, self.policy)
        self.assertEqual(report.status, "BLOCKED")
        self.assertFalse(report.ready_to_publish)
        codes = {f.code for f in report.findings}
        self.assertIn("ESTIMATED_PACKAGING_UNCONFIRMED", codes)

    def test_confirmed_estimated_packaging_marks_review_required(self) -> None:
        product = ProductRecord(
            sku="EST-CONFIRMED",
            title="Foldable Aluminum Laptop Stand",
            source_url="https://example.com/item/3",
            source_cost=9.2,
            images=["https://cdn.example.com/3.jpg"],
            packaging=PackagingSpec(
                780, 26.5, 22, 5.2,
                provenance="estimated",
                evidence_note="Supplier carton table",
                operator_confirmed=True,
            ),
        )
        report = evaluate_publish_gates(product, self.policy)
        self.assertEqual(report.status, "REVIEW_REQUIRED")
        self.assertTrue(report.ready_to_publish)

    def test_grok_client_mock_and_message_builder(self) -> None:
        product = ProductRecord(
            sku="HOME-LED-001",
            title="Rechargeable Magnetic LED Light Bar 40cm",
            category="Home & Lighting",
            brand="Generic",
            source_cost=4.8,
            packaging=PackagingSpec(215, 42, 5, 3.5, provenance="measured"),
            attributes={"power": "USB-C"},
        )
        messages = build_listing_messages(product, target_locale="de-DE")
        self.assertEqual(len(messages), 2)
        self.assertIn("de-DE", messages[1]["content"])

        result = optimize_listing_with_grok(product, target_locale="en-US", api_key="", allow_mock_fallback=True)
        self.assertEqual(result.mode, "mock")
        self.assertEqual(result.sku, "HOME-LED-001")
        self.assertEqual(len(result.bullet_points), 4)


if __name__ == "__main__":
    unittest.main()
