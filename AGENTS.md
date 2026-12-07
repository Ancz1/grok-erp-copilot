# AGENTS.md — Grok ERP Copilot

Instructions for coding agents (Grok Build, Claude Code, Cursor, etc.) contributing to this repository.

## Project Overview

`grok-erp-copilot` is a zero-dependency Python 3.11+ cross-border e-commerce pricing engine, pre-publish provenance gate evaluator, xAI Grok listing optimizer, local HTTP workbench, and Chrome Manifest V3 capture extension.

## Non-Negotiable Domain Invariants

1. **Packaging Provenance Honesty**: Never auto-upgrade `estimated` packaging specs to `measured`, and never zero-fill missing dimensions (`weight_g`, `length_cm`, `width_cm`, `height_cm` must all be `> 0` before passing publish gates).
2. **Zero External Python Runtime Dependencies**: Keep `src/grok_erp_copilot/` strictly on the Python 3.11+ standard library (`urllib`, `sqlite3`, `http.server`, `csv`, `json`).
3. **Extension Boundary**: `extension/` reads only standard Schema.org JSON-LD and OpenGraph metadata through a clean MAIN-world → isolated-world `postMessage` bridge. Never add anti-bot bypasses or credential scraping.
4. **Live vs. Mock Grok Calls**: Calls to `https://api.x.ai/v1/chat/completions` must remain deterministic-testable when `XAI_API_KEY` is absent (`allow_mock_fallback=True` by default, `--strict-live` for strict API execution).

## Development & Verification Commands

```bash
# Run all Python unit and HTTP integration tests
PYTHONPATH=src python -m unittest discover -s tests -v

# Run Chrome MV3 manifest & extractor tests
node tests/test_extension.mjs

# Smoke-test CLI audit (JSON and CSV)
PYTHONPATH=src python -m grok_erp_copilot audit examples/sample_catalog.json --policy config/policy.example.json
PYTHONPATH=src python -m grok_erp_copilot audit examples/sample_catalog.csv --currency EUR
```

## Layout

- `src/grok_erp_copilot/pricing.py` — Volumetric freight tiers, FX conversion, target net-margin solver.
- `src/grok_erp_copilot/gates.py` — Deterministic pre-publish provenance & profitability gate checks.
- `src/grok_erp_copilot/grok_client.py` — xAI Grok Chat Completions structured JSON client + offline mock.
- `src/grok_erp_copilot/io_csv.py` — Batch CSV catalog import and audit report export.
- `src/grok_erp_copilot/server.py` — Local SQLite HTTP workbench and CORS-enabled extension endpoint.
- `extension/` — Loadable Chrome Manifest V3 capture bridge and popup.
- `docs/index.html` — Static interactive GitHub Pages demo.
