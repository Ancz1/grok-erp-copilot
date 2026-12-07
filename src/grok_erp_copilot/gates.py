"""Pre-publish quality, provenance, and profitability gate checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

from .models import PricingPolicy, ProductRecord
from .pricing import PricingBreakdown, solve_unit_economics


@dataclass(slots=True)
class GateFinding:
    code: str
    severity: str  # "blocker" | "warning"
    message: str


@dataclass(slots=True)
class GateReport:
    sku: str
    ready_to_publish: bool
    status: str  # "PASS" | "REVIEW_REQUIRED" | "BLOCKED"
    findings: list[GateFinding]
    pricing: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "ready_to_publish": self.ready_to_publish,
            "status": self.status,
            "findings": [asdict(f) for f in self.findings],
            "pricing": self.pricing,
        }


def is_safe_https_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    if not parsed.netloc or parsed.username or parsed.password:
        return False
    return True


def evaluate_publish_gates(
    product: ProductRecord,
    policy: PricingPolicy,
    selling_price_override: float | None = None,
    target_currency: str | None = None,
) -> GateReport:
    """Enforce deterministic pre-publish gates before a draft SKU can enter outbox."""
    findings: list[GateFinding] = []

    if not product.sku or len(product.sku) < 3:
        findings.append(GateFinding("SKU_INVALID", "blocker", "SKU must be at least 3 characters."))
    if not product.title or len(product.title) < 8:
        findings.append(GateFinding("TITLE_TOO_SHORT", "blocker", "Product title must be at least 8 characters."))
    if product.source_url and not is_safe_https_url(product.source_url):
        findings.append(
            GateFinding(
                "SOURCE_URL_UNSAFE",
                "blocker",
                "Source URL must be a clean https:// URL without embedded credentials.",
            )
        )

    if not product.images:
        findings.append(GateFinding("IMAGES_MISSING", "blocker", "At least one valid HTTPS product image is required."))
    else:
        invalid_imgs = [u for u in product.images if not is_safe_https_url(u)]
        if invalid_imgs:
            findings.append(
                GateFinding(
                    "IMAGE_URL_INVALID",
                    "blocker",
                    f"Found {len(invalid_imgs)} non-HTTPS or malformed image URL(s).",
                )
            )

    pkg = product.packaging
    if not pkg.is_valid_dimensions():
        findings.append(
            GateFinding(
                "PACKAGING_INCOMPLETE",
                "blocker",
                "Weight, length, width, and height must all be positive numbers (never zero-fill missing specs).",
            )
        )
    elif pkg.provenance == "missing":
        findings.append(
            GateFinding(
                "PACKAGING_PROVENANCE_MISSING",
                "blocker",
                "Packaging provenance must be explicitly tagged as 'measured' or 'estimated'.",
            )
        )
    elif pkg.provenance == "estimated":
        if policy.require_measured_packaging_for_auto_publish:
            findings.append(
                GateFinding(
                    "PACKAGING_NOT_MEASURED",
                    "blocker",
                    "Policy requires measured packaging dimensions before publishing.",
                )
            )
        elif not pkg.operator_confirmed or not pkg.evidence_note.strip():
            findings.append(
                GateFinding(
                    "ESTIMATED_PACKAGING_UNCONFIRMED",
                    "blocker",
                    "Estimated packaging requires both an evidence note and explicit operator confirmation.",
                )
            )
        else:
            findings.append(
                GateFinding(
                    "PACKAGING_ESTIMATED_CONFIRMED",
                    "warning",
                    "Using operator-confirmed ESTIMATED packaging; do not upgrade to measured without physical verification.",
                )
            )

    pricing_result: PricingBreakdown | None = None
    if pkg.is_valid_dimensions():
        try:
            pricing_result = solve_unit_economics(
                product,
                policy,
                selling_price_override=selling_price_override,
                target_currency=target_currency,
            )
            if pricing_result.net_margin < policy.min_net_margin:
                findings.append(
                    GateFinding(
                        "MARGIN_BELOW_FLOOR",
                        "blocker",
                        f"Net margin {pricing_result.net_margin:.1%} is below minimum floor {policy.min_net_margin:.1%}.",
                    )
                )
            for warn in pricing_result.warnings:
                if "Volumetric weight" in warn:
                    findings.append(GateFinding("VOLUMETRIC_WEIGHT_HIGH", "warning", warn))
                elif "ESTIMATED packaging" in warn:
                    continue
                else:
                    findings.append(GateFinding("PRICING_WARNING", "warning", warn))
        except ValueError as exc:
            findings.append(GateFinding("PRICING_ERROR", "blocker", str(exc)))

    blockers = [f for f in findings if f.severity == "blocker"]
    warnings = [f for f in findings if f.severity == "warning"]

    if blockers:
        status = "BLOCKED"
        ready = False
    elif warnings:
        status = "REVIEW_REQUIRED"
        ready = True
    else:
        status = "PASS"
        ready = True

    return GateReport(
        sku=product.sku,
        ready_to_publish=ready,
        status=status,
        findings=findings,
        pricing=pricing_result.to_dict() if pricing_result else None,
    )
