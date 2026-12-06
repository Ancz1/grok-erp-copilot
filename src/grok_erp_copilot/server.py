"""Local HTTP workbench server + REST API for the Chrome MV3 capture extension."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .gates import evaluate_publish_gates
from .grok_client import optimize_listing_with_grok
from .models import PricingPolicy, ProductRecord
from .pricing import margin_sensitivity_table, solve_unit_economics
from .storage import CatalogStore

DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Grok ERP Copilot — Local Workbench</title>
  <style>
    :root {
      --bg: #0c1118;
      --panel: #131b26;
      --border: #243044;
      --text: #e6edf7;
      --muted: #8fa3bf;
      --accent: #38bdf8;
      --ok: #22c55e;
      --warn: #f59e0b;
      --bad: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.5;
    }
    header {
      padding: 18px 28px; border-bottom: 1px solid var(--border);
      display: flex; justify-content: space-between; align-items: center;
      background: #101722;
    }
    header h1 { margin: 0; font-size: 18px; letter-spacing: 0.2px; }
    .badge {
      font-size: 12px; padding: 4px 10px; border-radius: 999px;
      background: rgba(56, 189, 248, 0.14); color: var(--accent); border: 1px solid rgba(56,189,248,0.3);
    }
    main { max-width: 1120px; margin: 24px auto; padding: 0 20px; display: grid; gap: 20px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 18px; }
    .card {
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 12px; padding: 18px;
    }
    .card h2 { margin: 0 0 12px; font-size: 15px; color: #f8fafc; }
    label { display: block; font-size: 12px; color: var(--muted); margin: 8px 0 4px; }
    input, select {
      width: 100%; padding: 8px 10px; border-radius: 8px;
      border: 1px solid var(--border); background: #0c121b; color: var(--text);
    }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    button {
      margin-top: 12px; padding: 9px 14px; border: 0; border-radius: 8px;
      background: var(--accent); color: #06131f; font-weight: 600; cursor: pointer;
    }
    button.secondary { background: #1e293b; color: var(--text); border: 1px solid var(--border); }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { color: var(--muted); font-weight: 500; }
    .pill { padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
    .PASS { background: rgba(34,197,94,0.16); color: var(--ok); }
    .REVIEW_REQUIRED { background: rgba(245,158,11,0.16); color: var(--warn); }
    .BLOCKED { background: rgba(239,68,68,0.16); color: var(--bad); }
    pre {
      background: #0a0f17; border: 1px solid var(--border); border-radius: 8px;
      padding: 12px; overflow: auto; font-size: 12px; color: #cbd5e1;
    }
  </style>
</head>
<body>
  <header>
    <h1>Grok ERP Copilot — Cross-Border Workbench</h1>
    <span class="badge" id="statusBadge">Checking API...</span>
  </header>
  <main>
    <div class="grid">
      <section class="card">
        <h2>Interactive Unit-Economics & Margin Simulator</h2>
        <div class="row">
          <div><label>Source Cost (USD)</label><input id="source_cost" type="number" step="0.1" value="5.20" /></div>
          <div><label>Domestic Shipping (USD)</label><input id="domestic_shipping" type="number" step="0.1" value="0.60" /></div>
        </div>
        <div class="row">
          <div><label>Weight (g)</label><input id="weight_g" type="number" value="280" /></div>
          <div><label>Provenance</label>
            <select id="provenance">
              <option value="measured">measured</option>
              <option value="estimated">estimated</option>
            </select>
          </div>
        </div>
        <div class="row">
          <div><label>Length (cm)</label><input id="length_cm" type="number" value="28" /></div>
          <div><label>Width (cm)</label><input id="width_cm" type="number" value="14" /></div>
        </div>
        <div class="row">
          <div><label>Height (cm)</label><input id="height_cm" type="number" value="6" /></div>
          <div><label>SKU</label><input id="sku" type="text" value="SIM-SKU-001" /></div>
        </div>
        <button id="calcBtn">Calculate Landed Cost & Target Price</button>
        <pre id="calcOut">Click calculate to inspect margin breakdown...</pre>
      </section>

      <section class="card">
        <h2>Captured Catalog & Publish Gates</h2>
        <p style="font-size:12px;color:var(--muted);margin-top:0;">
          Products captured from the Chrome MV3 extension or CLI appear here with automatic provenance and margin gates.
        </p>
        <button class="secondary" id="refreshBtn" style="margin-top:0;margin-bottom:10px;">Refresh Catalog</button>
        <table>
          <thead><tr><th>SKU</th><th>Title</th><th>Gate</th><th>Target Price</th><th>Action</th></tr></thead>
          <tbody id="catalogRows"><tr><td colspan="5">Loading...</td></tr></tbody>
        </table>
        <pre id="detailOut" style="margin-top:12px;">Select a SKU to run Grok listing optimization...</pre>
      </section>
    </div>
  </main>
  <script>
    async function loadHealth() {
      const res = await fetch('/api/health');
      const data = await res.json();
      document.getElementById('statusBadge').textContent =
        `Policy: ${data.policy_name} · ${data.catalog_count} SKUs`;
    }
    async function loadCatalog() {
      const res = await fetch('/api/products');
      const data = await res.json();
      const tbody = document.getElementById('catalogRows');
      if (!data.items.length) {
        tbody.innerHTML = '<tr><td colspan="5">No products captured yet.</td></tr>';
        return;
      }
      tbody.innerHTML = '';
      for (const item of data.items) {
        const tr = document.createElement('tr');
        const price = item.gate.pricing ? `$${item.gate.pricing.recommended_price.toFixed(2)}` : '—';
        tr.innerHTML = `
          <td><code>${item.product.sku}</code></td>
          <td>${item.product.title.slice(0, 42)}</td>
          <td><span class="pill ${item.gate.status}">${item.gate.status}</span></td>
          <td>${price}</td>
          <td><button class="secondary" style="margin:0;padding:4px 8px;font-size:11px;" data-sku="${item.product.sku}">Optimize</button></td>
        `;
        tr.querySelector('button').onclick = () => optimizeSku(item.product.sku);
        tbody.appendChild(tr);
      }
    }
    async function optimizeSku(sku) {
      document.getElementById('detailOut').textContent = `Running Grok optimizer for ${sku}...`;
      const res = await fetch('/api/products/optimize', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({sku, target_locale: 'en-US'})
      });
      const data = await res.json();
      document.getElementById('detailOut').textContent = JSON.stringify(data, null, 2);
    }
    document.getElementById('calcBtn').onclick = async () => {
      const body = {
        sku: document.getElementById('sku').value,
        title: 'Simulated Cross-Border SKU',
        source_cost: Number(document.getElementById('source_cost').value),
        domestic_shipping: Number(document.getElementById('domestic_shipping').value),
        packaging: {
          weight_g: Number(document.getElementById('weight_g').value),
          length_cm: Number(document.getElementById('length_cm').value),
          width_cm: Number(document.getElementById('width_cm').value),
          height_cm: Number(document.getElementById('height_cm').value),
          provenance: document.getElementById('provenance').value,
          operator_confirmed: true,
          evidence_note: 'Workbench simulation'
        }
      };
      const res = await fetch('/api/pricing/calculate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)
      });
      const data = await res.json();
      document.getElementById('calcOut').textContent = JSON.stringify(data, null, 2);
    };
    document.getElementById('refreshBtn').onclick = () => { loadHealth(); loadCatalog(); };
    loadHealth();
    loadCatalog();
  </script>
</body>
</html>
"""


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        store: CatalogStore,
        policy: PricingPolicy,
        capture_token: str | None = None,
    ) -> None:
        self.store = store
        self.policy = policy
        self.capture_token = capture_token
        super().__init__(server_address, WorkbenchHandler)


class WorkbenchHandler(BaseHTTPRequestHandler):
    server: WorkbenchServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _cors_headers(self) -> dict[str, str]:
        origin = self.headers.get("Origin", "")
        allow_origin = origin if origin.startswith(("chrome-extension://", "http://127.0.0.1", "http://localhost")) else "*"
        return {
            "Access-Control-Allow-Origin": allow_origin,
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
        }

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        for key, value in self._cors_headers().items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_048_576:
            raise ValueError("Payload exceeds 1MB limit")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def _authorized(self) -> bool:
        expected = self.server.capture_token
        if not expected:
            return True
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {expected}"

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        for key, value in self._cors_headers().items():
            self.send_header(key, value)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            html = DASHBOARD_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if parsed.path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "policy_name": self.server.policy.policy_name,
                    "currency": self.server.policy.currency,
                    "catalog_count": len(self.server.store.list_all(limit=1000)),
                },
            )
            return

        if parsed.path == "/api/products":
            records = self.server.store.list_all(limit=100)
            items = [
                {
                    "product": rec.to_dict(),
                    "gate": evaluate_publish_gates(rec, self.server.policy).to_dict(),
                }
                for rec in records
            ]
            self._send_json(HTTPStatus.OK, {"count": len(items), "items": items})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            body = self._read_json()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if parsed.path == "/api/pricing/calculate":
            try:
                product = ProductRecord.from_dict(body)
                breakdown = solve_unit_economics(
                    product,
                    self.server.policy,
                    selling_price_override=body.get("selling_price_override"),
                )
                sensitivity = margin_sensitivity_table(product, self.server.policy)
            except (KeyError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(
                HTTPStatus.OK,
                {"breakdown": breakdown.to_dict(), "sensitivity": sensitivity},
            )
            return

        if parsed.path == "/api/products/capture":
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid or missing bearer token"})
                return
            try:
                if "sku" not in body or "title" not in body:
                    raise ValueError("Both 'sku' and 'title' are required")
                record = ProductRecord.from_dict(body)
                if not record.transport or record.transport == "manual":
                    record.transport = "extension_capture"
                self.server.store.upsert(record)
                gate = evaluate_publish_gates(record, self.server.policy)
            except (KeyError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(
                HTTPStatus.CREATED,
                {"product": record.to_dict(), "gate": gate.to_dict()},
            )
            return

        if parsed.path == "/api/products/gate-check":
            try:
                record = ProductRecord.from_dict(body)
                gate = evaluate_publish_gates(record, self.server.policy)
            except (KeyError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, gate.to_dict())
            return

        if parsed.path == "/api/products/optimize":
            sku = str(body.get("sku", "")).strip()
            target_locale = str(body.get("target_locale", "en-US")).strip() or "en-US"
            record = self.server.store.get(sku) if sku else None
            if record is None:
                if "title" in body and "sku" in body:
                    record = ProductRecord.from_dict(body)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"SKU '{sku}' not found"})
                    return
            try:
                result = optimize_listing_with_grok(
                    record,
                    target_locale=target_locale,
                    allow_mock_fallback=True,
                )
                record.optimized_listing = result.to_dict()
                self.server.store.upsert(record)
            except RuntimeError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, result.to_dict())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
