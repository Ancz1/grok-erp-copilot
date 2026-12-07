"""Cross-border unit economics, freight tiering, and net-margin solver."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from .models import FreightTier, PackagingSpec, PricingPolicy, ProductRecord


@dataclass(slots=True)
class PricingBreakdown:
    sku: str
    currency: str
    source_cost: float
    domestic_shipping: float
    international_freight: float
    freight_tier: str
    billable_weight_g: float
    volumetric_weight_g: float
    fixed_handling_fee: float
    landed_cost: float
    break_even_price: float
    recommended_price: float
    platform_commission: float
    payment_fee: float
    net_profit: float
    net_margin: float
    roi: float
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_freight_tier(weight_g: float, policy: PricingPolicy) -> FreightTier:
    if weight_g <= 0:
        raise ValueError("billable weight must be positive")
    sorted_tiers = sorted(policy.freight_tiers, key=lambda t: t.max_weight_g)
    for tier in sorted_tiers:
        if weight_g <= tier.max_weight_g:
            return tier
    raise ValueError(
        f"billable weight {weight_g:.1f}g exceeds max supported tier "
        f"{sorted_tiers[-1].max_weight_g:.1f}g"
    )


def estimate_freight(packaging: PackagingSpec, policy: PricingPolicy) -> tuple[float, FreightTier, float, float]:
    vol_g = packaging.volumetric_weight_g(policy.volumetric_divisor)
    billable_g = max(packaging.weight_g, vol_g)
    tier = select_freight_tier(billable_g, policy)
    units_100g = math.ceil(billable_g / 100.0)
    freight = round(tier.base_fee + units_100g * tier.per_100g_fee, 2)
    return freight, tier, round(billable_g, 2), round(vol_g, 2)


def convert_currency(amount: float, target_currency: str, policy: PricingPolicy) -> tuple[float, str, float]:
    """Convert an amount in policy base currency into target_currency using policy FX table."""
    code = target_currency.upper().strip() or policy.currency.upper()
    if code == policy.currency.upper():
        return round(amount, 2), code, 1.0
    rate = policy.fx_rates_from_base.get(code)
    if rate is None or rate <= 0:
        raise ValueError(f"Unsupported target currency '{code}'; available: {sorted(policy.fx_rates_from_base)}")
    return round(amount * rate, 2), code, rate


def solve_unit_economics(
    product: ProductRecord,
    policy: PricingPolicy,
    selling_price_override: float | None = None,
    target_currency: str | None = None,
) -> PricingBreakdown:
    """Compute break-even and target-margin selling price from landed unit cost."""
    if product.source_cost < 0 or product.domestic_shipping < 0:
        raise ValueError("costs must be non-negative")
    if not product.packaging.is_valid_dimensions():
        raise ValueError("valid positive packaging weight and dimensions are required")

    variable_fee_rate = policy.platform_commission_rate + policy.payment_fee_rate
    if variable_fee_rate >= 1.0:
        raise ValueError("combined commission and payment fee rate must be < 1.0")
    if variable_fee_rate + policy.target_net_margin >= 1.0:
        raise ValueError("commission + payment fee + target margin must be < 1.0")

    freight, tier, billable_g, vol_g = estimate_freight(product.packaging, policy)
    out_currency = (target_currency or policy.currency).upper().strip()
    _, out_currency, fx_rate = convert_currency(1.0, out_currency, policy)

    source_cost_out = round(product.source_cost * fx_rate, 2)
    domestic_out = round(product.domestic_shipping * fx_rate, 2)
    freight_out = round(freight * fx_rate, 2)
    handling_out = round(policy.fixed_handling_fee * fx_rate, 2)
    landed_cost = round(source_cost_out + domestic_out + freight_out + handling_out, 2)

    break_even_price = round(landed_cost / (1.0 - variable_fee_rate), 2)
    target_price = round(
        landed_cost / (1.0 - variable_fee_rate - policy.target_net_margin),
        2,
    )
    final_price = (
        round(selling_price_override, 2)
        if selling_price_override is not None
        else target_price
    )
    if final_price <= 0:
        raise ValueError("selling price must be positive")

    platform_commission = round(final_price * policy.platform_commission_rate, 2)
    payment_fee = round(final_price * policy.payment_fee_rate, 2)
    net_profit = round(final_price - landed_cost - platform_commission - payment_fee, 2)
    net_margin = round(net_profit / final_price, 4)
    roi = round(net_profit / landed_cost, 4) if landed_cost > 0 else 0.0

    warnings: list[str] = []
    if vol_g > product.packaging.weight_g * 1.25:
        warnings.append(
            f"Volumetric weight ({vol_g:.0f}g) exceeds actual weight "
            f"({product.packaging.weight_g:.0f}g) by >25%; consider tighter packaging."
        )
    if net_margin < policy.min_net_margin:
        warnings.append(
            f"Net margin {net_margin:.1%} is below policy floor {policy.min_net_margin:.1%}."
        )
    if product.packaging.provenance == "estimated":
        warnings.append(
            "Freight calculated from ESTIMATED packaging specs; re-verify once measured."
        )

    return PricingBreakdown(
        sku=product.sku,
        currency=out_currency,
        source_cost=source_cost_out,
        domestic_shipping=domestic_out,
        international_freight=freight_out,
        freight_tier=tier.name,
        billable_weight_g=billable_g,
        volumetric_weight_g=vol_g,
        fixed_handling_fee=handling_out,
        landed_cost=landed_cost,
        break_even_price=break_even_price,
        recommended_price=final_price,
        platform_commission=platform_commission,
        payment_fee=payment_fee,
        net_profit=net_profit,
        net_margin=net_margin,
        roi=roi,
        warnings=warnings,
    )


def margin_sensitivity_table(
    product: ProductRecord,
    policy: PricingPolicy,
    deltas: tuple[float, ...] = (-0.10, -0.05, 0.0, 0.05, 0.10),
    target_currency: str | None = None,
) -> list[dict[str, float]]:
    """Simulate margin and ROI across +/- price adjustments around the target price."""
    base = solve_unit_economics(product, policy, target_currency=target_currency)
    rows: list[dict[str, float]] = []
    for delta in deltas:
        price = round(base.recommended_price * (1.0 + delta), 2)
        sim = solve_unit_economics(
            product,
            policy,
            selling_price_override=price,
            target_currency=target_currency,
        )
        rows.append(
            {
                "price_delta_pct": round(delta * 100, 1),
                "selling_price": sim.recommended_price,
                "net_profit": sim.net_profit,
                "net_margin_pct": round(sim.net_margin * 100, 2),
                "roi_pct": round(sim.roi * 100, 2),
            }
        )
    return rows
