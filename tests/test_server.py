"""End-to-end HTTP integration tests for the local workbench server."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from grok_erp_copilot.models import PricingPolicy
from grok_erp_copilot.server import WorkbenchServer
from grok_erp_copilot.storage import CatalogStore


class TestWorkbenchServer(unittest.TestCase):
    def setUp(self) -> None:
        self.store = CatalogStore(":memory:")
        self.server = WorkbenchServer(
            ("127.0.0.1", 0),
            self.store,
            PricingPolicy(),
            capture_token="test-token-123",
        )
        self.port = self.server.server_port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.store.close()

    def _request(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def test_dashboard_and_health(self) -> None:
        status, html = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Grok ERP Copilot", html)

        status, raw = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["catalog_count"], 0)

    def test_capture_requires_token_and_persists_record(self) -> None:
        sample = {
            "sku": "EXT-SKU-100",
            "title": "USB-C Aluminum Hub 7-in-1 Adapter",
            "source_url": "https://example.com/hub",
            "source_cost": 6.5,
            "domestic_shipping": 0.5,
            "images": ["https://cdn.example.com/hub.jpg"],
            "packaging": {
                "weight_g": 160,
                "length_cm": 14,
                "width_cm": 6,
                "height_cm": 2.5,
                "provenance": "measured",
            },
        }
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._request("POST", "/api/products/capture", body=sample)
        self.assertEqual(ctx.exception.code, 401)

        status, raw = self._request("POST", "/api/products/capture", body=sample, token="test-token-123")
        self.assertEqual(status, 201)
        data = json.loads(raw)
        self.assertEqual(data["gate"]["status"], "PASS")

        status, opt_raw = self._request("POST", "/api/products/optimize", body={"sku": "EXT-SKU-100"})
        self.assertEqual(status, 200)
        opt = json.loads(opt_raw)
        self.assertEqual(opt["sku"], "EXT-SKU-100")
        self.assertEqual(opt["mode"], "mock")


if __name__ == "__main__":
    unittest.main()
