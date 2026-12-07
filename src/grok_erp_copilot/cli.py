"""Command-line interface for grok-erp-copilot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .gates import evaluate_publish_gates
from .grok_client import optimize_listing_with_grok
from .io_csv import export_audit_csv, load_catalog_csv
from .models import PricingPolicy, ProductRecord
from .pricing import margin_sensitivity_table, solve_unit_economics
from .server import WorkbenchServer
from .storage import CatalogStore


def _load_policy(path: str | None) -> PricingPolicy:
    if not path:
        return PricingPolicy()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return PricingPolicy.from_dict(data)


def _load_catalog(path: str) -> list[ProductRecord]:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return load_catalog_csv(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = [raw]
    return [ProductRecord.from_dict(item) for item in raw]


def cmd_audit(args: argparse.Namespace) -> int:
    policy = _load_policy(args.policy)
    products = _load_catalog(args.catalog)
    currency = (args.currency or policy.currency).upper()
    gate_objs = [evaluate_publish_gates(p, policy, target_currency=currency) for p in products]
    reports = [g.to_dict() for g in gate_objs]

    if args.csv_out:
        out_path = export_audit_csv(gate_objs, args.csv_out)
        if not args.json:
            print(f"Exported CSV audit report to {out_path}")

    if args.json:
        print(
            json.dumps(
                {"policy": policy.policy_name, "currency": currency, "reports": reports},
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    print(f"Policy: {policy.policy_name} ({currency}, target margin {policy.target_net_margin:.0%})")
    print("-" * 90)
    print(f"{'SKU':<16} {'STATUS':<17} {'LANDED':>10} {'PRICE':>10} {'MARGIN':>8}  NOTES")
    print("-" * 90)
    for rep in reports:
        pricing = rep.get("pricing") or {}
        landed = f"{pricing['landed_cost']:.2f} {currency}" if pricing else "—"
        price = f"{pricing['recommended_price']:.2f} {currency}" if pricing else "—"
        margin = f"{pricing['net_margin']*100:.1f}%" if pricing else "—"
        summary = "; ".join(f["code"] for f in rep["findings"]) or "OK"
        print(f"{rep['sku']:<16} {rep['status']:<17} {landed:>10} {price:>10} {margin:>8}  {summary}")
    return 0


def cmd_price(args: argparse.Namespace) -> int:
    policy = _load_policy(args.policy)
    products = _load_catalog(args.catalog)
    target = next((p for p in products if p.sku == args.sku), products[0])
    currency = (args.currency or policy.currency).upper()
    breakdown = solve_unit_economics(
        target,
        policy,
        selling_price_override=args.price,
        target_currency=currency,
    )
    sensitivity = margin_sensitivity_table(target, policy, target_currency=currency)
    print(
        json.dumps(
            {"breakdown": breakdown.to_dict(), "sensitivity": sensitivity},
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_optimize(args: argparse.Namespace) -> int:
    products = _load_catalog(args.catalog)
    target = next((p for p in products if p.sku == args.sku), products[0])
    result = optimize_listing_with_grok(
        target,
        target_locale=args.locale,
        model=args.model,
        allow_mock_fallback=not args.strict_live,
    )
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    policy = _load_policy(args.policy)
    store = CatalogStore(args.db)
    if args.seed:
        for rec in _load_catalog(args.seed):
            store.upsert(rec)
    server = WorkbenchServer((args.host, args.port), store, policy, capture_token=args.token)
    print(f"Grok ERP Copilot workbench running at http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-erp",
        description="AI-native cross-border e-commerce pricing, publish-gate, and Grok listing toolkit.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Run pre-publish provenance and margin gates on a JSON or CSV catalog.")
    p_audit.add_argument("catalog", help="Path to catalog JSON or CSV file.")
    p_audit.add_argument("--policy", help="Optional pricing policy JSON path.")
    p_audit.add_argument("--currency", help="Target output currency (e.g. USD, EUR, GBP, CNY, RUB, JPY).")
    p_audit.add_argument("--csv-out", help="Optional path to export spreadsheet-ready CSV audit report.")
    p_audit.add_argument("--json", action="store_true", help="Output structured JSON.")
    p_audit.set_defaults(func=cmd_audit)

    p_price = sub.add_parser("price", help="Solve unit economics and price sensitivity for a SKU.")
    p_price.add_argument("catalog", help="Path to catalog JSON or CSV file.")
    p_price.add_argument("--sku", help="SKU to price (defaults to first item).")
    p_price.add_argument("--policy", help="Optional pricing policy JSON path.")
    p_price.add_argument("--currency", help="Target output currency (e.g. USD, EUR, GBP, CNY, RUB, JPY).")
    p_price.add_argument("--price", type=float, help="Optional fixed selling price override.")
    p_price.set_defaults(func=cmd_price)

    p_opt = sub.add_parser("optimize", help="Optimize a SKU listing using xAI Grok API (or mock mode).")
    p_opt.add_argument("catalog", help="Path to catalog JSON file.")
    p_opt.add_argument("--sku", help="SKU to optimize (defaults to first item).")
    p_opt.add_argument("--locale", default="en-US", help="Target marketplace locale (default: en-US).")
    p_opt.add_argument("--model", help="xAI Grok model name (default: grok-3-mini).")
    p_opt.add_argument("--strict-live", action="store_true", help="Fail if XAI_API_KEY is missing.")
    p_opt.set_defaults(func=cmd_optimize)

    p_serve = sub.add_parser("serve", help="Start the local HTTP workbench & Chrome extension capture API.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--db", default="workbench.db", help="SQLite DB path (or :memory:).")
    p_serve.add_argument("--policy", help="Optional pricing policy JSON path.")
    p_serve.add_argument("--seed", help="Optional catalog JSON file to preload.")
    p_serve.add_argument("--token", help="Optional Bearer token required for /api/products/capture.")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
