/**
 * Pure structured product extraction helpers shared with Node tests.
 * Reads Schema.org Product JSON-LD and OpenGraph metadata without site-specific scraping hacks.
 */

export function parseNumericPrice(raw) {
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return raw;
  }
  if (typeof raw !== "string") {
    return 0;
  }
  const match = raw.replace(/,/g, "").match(/(\d+(?:\.\d+)?)/);
  return match ? Number(match[1]) : 0;
}

export function flattenJsonLdNodes(parsed) {
  if (!parsed) return [];
  if (Array.isArray(parsed)) {
    return parsed.flatMap(flattenJsonLdNodes);
  }
  if (typeof parsed === "object") {
    if (Array.isArray(parsed["@graph"])) {
      return flattenJsonLdNodes(parsed["@graph"]);
    }
    return [parsed];
  }
  return [];
}

export function extractProductFromSignals({ url = "", title = "", jsonLdBlocks = [], meta = {} }) {
  let productNode = null;
  for (const rawBlock of jsonLdBlocks) {
    try {
      const parsed = typeof rawBlock === "string" ? JSON.parse(rawBlock) : rawBlock;
      const nodes = flattenJsonLdNodes(parsed);
      const found = nodes.find((node) => {
        const t = node && node["@type"];
        if (Array.isArray(t)) return t.includes("Product");
        return t === "Product";
      });
      if (found) {
        productNode = found;
        break;
      }
    } catch {
      // Ignore malformed JSON-LD blocks on third-party pages.
    }
  }

  const offers = productNode && productNode.offers
    ? Array.isArray(productNode.offers) ? productNode.offers[0] : productNode.offers
    : null;

  const rawImages = [];
  if (productNode && productNode.image) {
    const imgs = Array.isArray(productNode.image) ? productNode.image : [productNode.image];
    for (const img of imgs) {
      if (typeof img === "string") rawImages.push(img);
      else if (img && typeof img.url === "string") rawImages.push(img.url);
    }
  }
  if (meta["og:image"]) {
    rawImages.push(meta["og:image"]);
  }
  const uniqueImages = [...new Set(rawImages.filter((u) => /^https:\/\//i.test(u)))].slice(0, 10);

  const brandVal = productNode && productNode.brand
    ? typeof productNode.brand === "string"
      ? productNode.brand
      : productNode.brand.name || "Generic"
    : "Generic";

  const skuBase = (productNode && (productNode.sku || productNode.mpn || productNode.gtin13))
    || `CAP-${Math.abs(hashString(url || title)).toString(36).toUpperCase().slice(0, 8)}`;

  const resolvedTitle = String(
    (productNode && productNode.name) || meta["og:title"] || title || "Untitled Product"
  ).trim();

  const resolvedPrice = parseNumericPrice(
    (offers && offers.price) ?? meta["product:price:amount"] ?? 0
  );

  return {
    sku: String(skuBase).trim(),
    title: resolvedTitle,
    source_url: url,
    brand: String(brandVal).trim() || "Generic",
    category: String((productNode && productNode.category) || "General").trim() || "General",
    source_cost: resolvedPrice,
    domestic_shipping: 0,
    images: uniqueImages,
    attributes: {
      currency: String((offers && offers.priceCurrency) || meta["product:price:currency"] || "USD"),
      source_host: extractHost(url),
    },
    packaging: {
      weight_g: 0,
      length_cm: 0,
      width_cm: 0,
      height_cm: 0,
      provenance: "missing",
      evidence_note: "Captured from browser metadata; physical or confirmed dimensions required before publish.",
      operator_confirmed: false,
    },
    transport: "extension_mv3",
  };
}

function extractHost(url) {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

function hashString(input) {
  let hash = 0;
  for (let i = 0; i < input.length; i += 1) {
    hash = ((hash << 5) - hash + input.charCodeAt(i)) | 0;
  }
  return hash;
}
