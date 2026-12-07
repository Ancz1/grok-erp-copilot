"""Domain data models with explicit provenance tracking for e-commerce catalog items."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

ProvenanceKind = Literal["measured", "estimated", "missing"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(slots=True)
class PackagingSpec:
    """Physical package specs with explicit provenance so estimates never pass as facts."""

    weight_g: float
    length_cm: float
    width_cm: float
    height_cm: float
    provenance: ProvenanceKind = "estimated"
    evidence_note: str = ""
    operator_confirmed: bool = False

    def volumetric_weight_g(self, divisor: float = 6000.0) -> float:
        if divisor <= 0:
            raise ValueError("volumetric divisor must be positive")
        cm3 = self.length_cm * self.width_cm * self.height_cm
        return (cm3 / divisor) * 1000.0

    def billable_weight_g(self, divisor: float = 6000.0) -> float:
        return max(self.weight_g, self.volumetric_weight_g(divisor))

    def is_valid_dimensions(self) -> bool:
        return (
            self.weight_g > 0
            and self.length_cm > 0
            and self.width_cm > 0
            and self.height_cm > 0
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "PackagingSpec":
        if not data:
            return cls(
                weight_g=0.0,
                length_cm=0.0,
                width_cm=0.0,
                height_cm=0.0,
                provenance="missing",
            )
        provenance = str(data.get("provenance", "estimated")).lower()
        if provenance not in ("measured", "estimated", "missing"):
            provenance = "estimated"
        return cls(
            weight_g=float(data.get("weight_g", 0.0)),
            length_cm=float(data.get("length_cm", 0.0)),
            width_cm=float(data.get("width_cm", 0.0)),
            height_cm=float(data.get("height_cm", 0.0)),
            provenance=provenance,  # type: ignore[arg-type]
            evidence_note=str(data.get("evidence_note", "")),
            operator_confirmed=bool(data.get("operator_confirmed", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FreightTier:
    name: str
    max_weight_g: float
    base_fee: float
    per_100g_fee: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FreightTier":
        return cls(
            name=str(data["name"]),
            max_weight_g=float(data["max_weight_g"]),
            base_fee=float(data["base_fee"]),
            per_100g_fee=float(data["per_100g_fee"]),
        )


@dataclass(slots=True)
class PricingPolicy:
    policy_name: str = "cross-border-standard-v1"
    currency: str = "USD"
    target_net_margin: float = 0.18
    min_net_margin: float = 0.12
    platform_commission_rate: float = 0.12
    payment_fee_rate: float = 0.025
    fixed_handling_fee: float = 1.25
    volumetric_divisor: float = 6000.0
    freight_tiers: list[FreightTier] = field(
        default_factory=lambda: [
            FreightTier("small-parcel-economy", 500.0, 2.4, 0.65),
            FreightTier("standard-air", 2000.0, 4.2, 0.58),
            FreightTier("heavy-line", 10000.0, 8.5, 0.45),
        ]
    )
    default_stock: int = 10
    require_measured_packaging_for_auto_publish: bool = False
    allow_confirmed_estimated_packaging: bool = True
    fx_rates_from_base: dict[str, float] = field(
        default_factory=lambda: {
            "USD": 1.0,
            "EUR": 0.92,
            "GBP": 0.79,
            "CNY": 7.24,
            "RUB": 96.5,
            "JPY": 154.0,
        }
    )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PricingPolicy":
        tiers = [FreightTier.from_dict(item) for item in data.get("freight_tiers", [])]
        policy = cls(
            policy_name=str(data.get("policy_name", "custom")),
            currency=str(data.get("currency", "USD")).upper(),
            target_net_margin=float(data.get("target_net_margin", 0.18)),
            min_net_margin=float(data.get("min_net_margin", 0.12)),
            platform_commission_rate=float(data.get("platform_commission_rate", 0.12)),
            payment_fee_rate=float(data.get("payment_fee_rate", 0.025)),
            fixed_handling_fee=float(data.get("fixed_handling_fee", 1.25)),
            volumetric_divisor=float(data.get("volumetric_divisor", 6000.0)),
            default_stock=int(data.get("default_stock", 10)),
            require_measured_packaging_for_auto_publish=bool(
                data.get("require_measured_packaging_for_auto_publish", False)
            ),
            allow_confirmed_estimated_packaging=bool(
                data.get("allow_confirmed_estimated_packaging", True)
            ),
        )
        if tiers:
            policy.freight_tiers = tiers
        if isinstance(data.get("fx_rates_from_base"), dict):
            policy.fx_rates_from_base.update(
                {str(k).upper(): float(v) for k, v in data["fx_rates_from_base"].items()}
            )
        return policy


@dataclass(slots=True)
class ProductRecord:
    sku: str
    title: str
    source_cost: float
    domestic_shipping: float = 0.0
    source_url: str = ""
    category: str = "General"
    brand: str = "Generic"
    packaging: PackagingSpec = field(
        default_factory=lambda: PackagingSpec(0.0, 0.0, 0.0, 0.0, "missing")
    )
    images: list[str] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)
    captured_at: str = field(default_factory=utc_now_iso)
    transport: str = "manual"
    optimized_listing: dict[str, Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProductRecord":
        return cls(
            sku=str(data["sku"]).strip(),
            title=str(data["title"]).strip(),
            source_cost=float(data.get("source_cost", 0.0)),
            domestic_shipping=float(data.get("domestic_shipping", 0.0)),
            source_url=str(data.get("source_url", "")).strip(),
            category=str(data.get("category", "General")).strip() or "General",
            brand=str(data.get("brand", "Generic")).strip() or "Generic",
            packaging=PackagingSpec.from_dict(data.get("packaging")),
            images=[str(u).strip() for u in data.get("images", []) if str(u).strip()],
            attributes={
                str(k): str(v) for k, v in dict(data.get("attributes", {})).items()
            },
            captured_at=str(data.get("captured_at") or utc_now_iso()),
            transport=str(data.get("transport", "manual")),
            optimized_listing=data.get("optimized_listing"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "title": self.title,
            "source_cost": self.source_cost,
            "domestic_shipping": self.domestic_shipping,
            "source_url": self.source_url,
            "category": self.category,
            "brand": self.brand,
            "packaging": self.packaging.to_dict(),
            "images": list(self.images),
            "attributes": dict(self.attributes),
            "captured_at": self.captured_at,
            "transport": self.transport,
            "optimized_listing": self.optimized_listing,
        }
