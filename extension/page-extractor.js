(() => {
  const CHANNEL = "GROK_ERP_COPILOT_BRIDGE";

  function parseNumericPrice(raw) {
    if (typeof raw === "number" && Number.isFinite(raw)) return raw;
    if (typeof raw !== "string") return 0;
    const m = raw.replace(/,/g, "").match(/(\d+(?:\.\d+)?)/);
    return m ? Number(m[1]) : 0;
  }

  function flattenNodes(parsed) {
    if (!parsed) return [];
    if (Array.isArray(parsed)) return parsed.flatMap(flattenNodes);
    if (typeof parsed === "object") {
      if (Array.isArray(parsed["@graph"])) return flattenNodes(parsed["@graph"]);
      return [parsed];
    }
    return [];
  }

  function readMetaMap() {
    const out = {};
    document.querySelectorAll("meta[property], meta[name]").forEach((el) => {
      const key = el.getAttribute("property") || el.getAttribute("name");
      const val = el.getAttribute("content");
      if (key && val && !(key in out)) out[key] = val;
    });
    return out;
  }

  function collectProduct() {
    const scripts = Array.from(
      document.querySelectorAll('script[type="application/ld+json"]')
    );
    let productNode = null;
    for (const s of scripts) {
      try {
        const parsed = JSON.parse(s.textContent || "");
        const hit = flattenNodes(parsed).find((node) => {
          const t = node && node["@type"];
          return Array.isArray(t) ? t.includes("Product") : t === "Product";
        });
        if (hit) {
          productNode = hit;
          break;
        }
      } catch (_) {}
    }

    const meta = readMetaMap();
    const offers = productNode && productNode.offers
      ? Array.isArray(productNode.offers) ? productNode.offers[0] : productNode.offers
      : null;

    const images = [];
    if (productNode && productNode.image) {
      const list = Array.isArray(productNode.image) ? productNode.image : [productNode.image];
      for (const item of list) {
        if (typeof item === "string") images.push(item);
        else if (item && typeof item.url === "string") images.push(item.url);
      }
    }
    if (meta["og:image"]) images.push(meta["og:image"]);

    const uniqueImages = Array.from(
      new Set(images.filter((u) => /^https:\/\//i.test(u)))
    ).slice(0, 10);

    const brand = productNode && productNode.brand
      ? typeof productNode.brand === "string"
        ? productNode.brand
        : productNode.brand.name || "Generic"
      : "Generic";

    const sku = (productNode && (productNode.sku || productNode.mpn || productNode.gtin13))
      || `WEB-${Date.now().toString(36).toUpperCase()}`;

    return {
      sku: String(sku).trim(),
      title: String((productNode && productNode.name) || meta["og:title"] || document.title || "").trim(),
      source_url: window.location.href,
      brand: String(brand).trim() || "Generic",
      category: String((productNode && productNode.category) || "General").trim() || "General",
      source_cost: parseNumericPrice((offers && offers.price) ?? meta["product:price:amount"] ?? 0),
      domestic_shipping: 0,
      images: uniqueImages,
      attributes: {
        currency: String((offers && offers.priceCurrency) || meta["product:price:currency"] || "USD"),
        source_host: window.location.hostname,
      },
      packaging: {
        weight_g: 0,
        length_cm: 0,
        width_cm: 0,
        height_cm: 0,
        provenance: "missing",
        evidence_note: "Captured via Chrome MV3 extension; dimensions require confirmation.",
        operator_confirmed: false,
      },
      transport: "extension_mv3",
    };
  }

  window.addEventListener("message", (event) => {
    if (event.source !== window || !event.data || event.data.channel !== CHANNEL) return;
    if (event.data.direction !== "to_main" || event.data.action !== "extract_product") return;
    try {
      const product = collectProduct();
      window.postMessage(
        {
          channel: CHANNEL,
          direction: "to_bridge",
          requestId: event.data.requestId,
          ok: true,
          product,
        },
        window.location.origin
      );
    } catch (err) {
      window.postMessage(
        {
          channel: CHANNEL,
          direction: "to_bridge",
          requestId: event.data.requestId,
          ok: false,
          error: String(err),
        },
        window.location.origin
      );
    }
  });
})();
