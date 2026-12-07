"""CSV batch catalog loader and audit report exporter."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from .gates import GateReport
from .models import PackagingSpec, ProductRecord


def _parse_bool(raw: str | None) -> bool:
    return str(raw or "").strip().lower() in ("1", "true", "yes", "y")


def load_catalog_csv(path: str | Path) -> list[ProductRecord]:
    """Load product records from a flat CSV file with explicit provenance fields."""
    records: list[ProductRecord] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            sku = (row.get("sku") or "").strip()
            if not sku:
                continue
            images_raw = row.get("images") or ""
            images = [u.strip() for u in images_raw.split("|") if u.strip()]
            packaging = PackagingSpec(
                weight_g=float(row.get("weight_g") or 0.0),
                length_cm=float(row.get("length_cm") or 0.0),
                width_cm=float(row.get("width_cm") or 0.0),
                height_cm=float(row.get("height_cm") or 0.0),
                provenance=(row.get("provenance") or "estimated").strip().lower(),  # type: ignore[arg-type]
                evidence_note=(row.get("evidence_note") or "").strip(),
                operator_confirmed=_parse_bool(row.get("operator_confirmed")),
            )
            records.append(
                ProductRecord(
                    sku=sku,
                    title=(row.get("title") or "").strip(),
                    source_url=(row.get("source_url") or "").strip(),
                    category=(row.get("category") or "General").strip() or "General",
                    brand=(row.get("brand") or "Generic").strip() or "Generic",
                    source_cost=float(row.get("source_cost") or 0.0),
                    domestic_shipping=float(row.get("domestic_shipping") or 0.0),
                    packaging=packaging,
                    images=images,
                    transport="csv_batch",
                )
            )
    return records


def export_audit_csv(reports: Iterable[GateReport], out_path: str | Path) -> Path:
    """Write pre-publish gate and pricing breakdown results to a spreadsheet-ready CSV."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "sku",
        "status",
        "ready_to_publish",
        "currency",
        "landed_cost",
        "break_even_price",
        "recommended_price",
        "net_profit",
        "net_margin_pct",
        "roi_pct",
        "freight_tier",
        "billable_weight_g",
        "findings",
    ]
    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for report in reports:
            p = report.pricing or {}
            writer.writerow(
                {
                    "sku": report.sku,
                    "status": report.status,
                    "ready_to_publish": report.ready_to_publish,
                    "currency": p.get("currency", ""),
                    "landed_cost": p.get("landed_cost", ""),
                    "break_even_price": p.get("break_even_price", ""),
                    "recommended_price": p.get("recommended_price", ""),
                    "net_profit": p.get("net_profit", ""),
                    "net_margin_pct": round(p["net_margin"] * 100, 2) if "net_margin" in p else "",
                    "roi_pct": round(p["roi"] * 100, 2) if "roi" in p else "",
                    "freight_tier": p.get("freight_tier", ""),
                    "billable_weight_g": p.get("billable_weight_g", ""),
                    "findings": "; ".join(f.code for f in report.findings) or "OK",
                }
            )
    return target
