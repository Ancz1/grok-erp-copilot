# Grok ERP Copilot

AI-native cross-border e-commerce listing pipeline, landed-cost margin engine, and Chrome Manifest V3 product capture toolkit powered by **xAI Grok**.

Built with zero external Python runtime dependencies (Python 3.11+ stdlib + standard Chrome MV3) so operators and developers can run deterministic pre-publish gates locally and plug directly into `https://api.x.ai/v1/chat/completions`.

## Architecture

```mermaid
flowchart LR
    Tab["Product Page (Schema.org / OG)"] --> Main["MAIN World Extractor"]
    Main -- postMessage --> Bridge["Isolated Content Bridge"]
    Bridge --> SW["MV3 Service Worker"]
    SW -- "POST /api/products/capture" --> API["Local Workbench Server (SQLite)"]
    API --> Pricing["Unit Economics & Freight Solver"]
    API --> Gates["Provenance & Publish Gate Engine"]
    API --> Grok["xAI Grok API (Structured JSON)"]
    API --> UI["Browser Workbench Dashboard"]
```

## Key Features

- **Cross-Border Unit Economics Engine**: Solves landed cost, volumetric vs. actual weight freight tiers, break-even price, target-margin selling price, ROI, and ±10% margin sensitivity tables.
- **Strict Packaging Provenance & Publish Gates**: Tracks `measured` vs. `estimated` vs. `missing` dimensions so unverified estimates can never silently masquerade as physically measured specs before publishing.
- **xAI Grok Listing Optimizer**: Generates structured multilingual SEO titles, bullet points, attribute suggestions, and trademark compliance notes via `https://api.x.ai/v1/chat/completions` (with deterministic offline mock mode when `XAI_API_KEY` is unset).
- **Local Workbench Web UI + REST API**: SQLite-backed HTTP server (`grok-erp serve`) with interactive margin simulation, catalog gate inspection, and bearer-authenticated extension capture endpoint.
- **Chrome Manifest V3 Capture Extension (`extension/`)**: Clean MAIN-world + isolated-world `postMessage` bridge that reads standard Schema.org JSON-LD and OpenGraph metadata and sends structured records to the local workbench.

## Quickstart

### 1. Run CLI Catalog Audit & Pricing

```bash
# Optional editable install
pip install -e .

# Audit sample catalog against pre-publish provenance & margin gates
PYTHONPATH=src python -m grok_erp_copilot audit examples/sample_catalog.json --policy config/policy.example.json

# Solve full unit economics & sensitivity table for a single SKU
PYTHONPATH=src python -m grok_erp_copilot price examples/sample_catalog.json --sku HOME-LED-001

# Optimize listing copy via xAI Grok API (falls back to deterministic mock if XAI_API_KEY is unset)
export XAI_API_KEY="xai-..."
PYTHONPATH=src python -m grok_erp_copilot optimize examples/sample_catalog.json --sku HOME-LED-001 --locale en-US
```

### 2. Launch the Local Workbench UI

```bash
PYTHONPATH=src python -m grok_erp_copilot serve \
  --port 8765 \
  --seed examples/sample_catalog.json \
  --policy config/policy.example.json
```

Open `http://127.0.0.1:8765/` in your browser to simulate landed costs, review publish gates, and run Grok listing optimizations.

### 3. Load the Chrome MV3 Capture Extension

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the `extension/` directory.
3. Open any product page with Schema.org JSON-LD or OpenGraph metadata, click the extension popup, confirm your local workbench URL (`http://127.0.0.1:8765`), and click **Capture Current Product Page**.

## Running Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
node tests/test_extension.mjs
```

## License

MIT — see [LICENSE](LICENSE).
