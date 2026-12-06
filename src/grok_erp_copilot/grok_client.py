"""Zero-dependency xAI Grok API client for structured listing optimization."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .models import ProductRecord

DEFAULT_XAI_BASE_URL = "https://api.x.ai/v1"
DEFAULT_GROK_MODEL = "grok-3-mini"


@dataclass(slots=True)
class GrokOptimizationResult:
    sku: str
    target_locale: str
    model: str
    mode: str  # "live" | "mock"
    seo_title: str
    bullet_points: list[str]
    suggested_attributes: dict[str, str]
    compliance_notes: list[str]
    usage: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "target_locale": self.target_locale,
            "model": self.model,
            "mode": self.mode,
            "seo_title": self.seo_title,
            "bullet_points": self.bullet_points,
            "suggested_attributes": self.suggested_attributes,
            "compliance_notes": self.compliance_notes,
            "usage": self.usage,
        }


def build_listing_messages(product: ProductRecord, target_locale: str = "en-US") -> list[dict[str, str]]:
    system_prompt = (
        "You are a cross-border e-commerce merchandising specialist. "
        "Respond strictly with a single valid JSON object containing keys: "
        "seo_title (string, <= 120 chars), bullet_points (array of 4 concise strings), "
        "suggested_attributes (object of string key-value pairs), and compliance_notes (array of strings). "
        "Never fabricate certifications, brand names, or unverified technical specs."
    )
    user_payload = {
        "target_locale": target_locale,
        "sku": product.sku,
        "raw_title": product.title,
        "category": product.category,
        "brand": product.brand,
        "attributes": product.attributes,
        "packaging_provenance": product.packaging.provenance,
    }
    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "Generate an optimized, compliant marketplace listing from this product record:\n"
                + json.dumps(user_payload, ensure_ascii=False, indent=2)
            ),
        },
    ]


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Model output did not contain a JSON object")
    return json.loads(cleaned[start : end + 1])


def optimize_listing_mock(
    product: ProductRecord,
    target_locale: str = "en-US",
    model: str = DEFAULT_GROK_MODEL,
) -> GrokOptimizationResult:
    """Deterministic offline optimizer for local testing and CI."""
    base_title = " ".join(product.title.split())
    seo_title = base_title[:115]
    attrs = dict(product.attributes)
    bullets = [
        f"Category-ready listing tailored for {product.category} buyers ({target_locale}).",
        f"Brand declared as '{product.brand}' to prevent unauthorized trademark claims.",
        (
            f"Key specifications: {', '.join(f'{k}: {v}' for k, v in list(attrs.items())[:3])}."
            if attrs
            else "Structured specifications verified against supplier capture record."
        ),
        (
            f"Packaging dimensions tagged as {product.packaging.provenance.upper()} "
            f"({product.packaging.weight_g:.0f}g, {product.packaging.length_cm}x"
            f"{product.packaging.width_cm}x{product.packaging.height_cm}cm)."
        ),
    ]
    notes = [
        "No trademarked brand terms inserted.",
        f"Packaging provenance preserved as '{product.packaging.provenance}'.",
    ]
    if not attrs:
        notes.append("Consider enriching marketplace attributes (material, power, dimensions).")

    return GrokOptimizationResult(
        sku=product.sku,
        target_locale=target_locale,
        model=model,
        mode="mock",
        seo_title=seo_title,
        bullet_points=bullets,
        suggested_attributes=attrs,
        compliance_notes=notes,
        usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    )


def optimize_listing_with_grok(
    product: ProductRecord,
    target_locale: str = "en-US",
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    timeout_s: float = 30.0,
    allow_mock_fallback: bool = True,
) -> GrokOptimizationResult:
    """Call xAI Grok Chat Completions API to generate structured marketplace copy."""
    resolved_model = model or os.environ.get("XAI_MODEL", DEFAULT_GROK_MODEL)
    resolved_key = api_key or os.environ.get("XAI_API_KEY", "").strip()
    resolved_base = (base_url or os.environ.get("XAI_BASE_URL", DEFAULT_XAI_BASE_URL)).rstrip("/")

    if not resolved_key:
        if allow_mock_fallback:
            return optimize_listing_mock(product, target_locale=target_locale, model=resolved_model)
        raise RuntimeError("XAI_API_KEY is not set and mock fallback is disabled.")

    payload = {
        "model": resolved_model,
        "temperature": 0.2,
        "messages": build_listing_messages(product, target_locale=target_locale),
        "response_format": {"type": "json_object"},
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url=f"{resolved_base}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {resolved_key}",
            "User-Agent": "grok-erp-copilot/0.2.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"xAI API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to reach xAI API: {exc.reason}") from exc

    content = raw["choices"][0]["message"]["content"]
    parsed = _extract_json_object(content)
    usage_raw = raw.get("usage", {})

    return GrokOptimizationResult(
        sku=product.sku,
        target_locale=target_locale,
        model=str(raw.get("model", resolved_model)),
        mode="live",
        seo_title=str(parsed.get("seo_title", product.title))[:120],
        bullet_points=[str(x) for x in parsed.get("bullet_points", [])][:6],
        suggested_attributes={
            str(k): str(v) for k, v in dict(parsed.get("suggested_attributes", {})).items()
        },
        compliance_notes=[str(x) for x in parsed.get("compliance_notes", [])],
        usage={
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
            "total_tokens": int(usage_raw.get("total_tokens", 0)),
        },
    )
