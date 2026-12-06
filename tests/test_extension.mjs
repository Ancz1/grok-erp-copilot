import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { extractProductFromSignals, parseNumericPrice } from "../extension/extractor-core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const manifestPath = path.join(__dirname, "..", "extension", "manifest.json");

const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
assert.equal(manifest.manifest_version, 3);
assert.equal(manifest.background.service_worker, "background.js");
assert.equal(manifest.content_scripts.length, 2);
assert.equal(manifest.content_scripts[0].world, "MAIN");

assert.equal(parseNumericPrice("$19.95"), 19.95);
assert.equal(parseNumericPrice("1,249.50 USD"), 1249.5);
assert.equal(parseNumericPrice(null), 0);

const extracted = extractProductFromSignals({
  url: "https://shop.example.com/products/led-bar-40",
  title: "Fallback Page Title",
  jsonLdBlocks: [
    JSON.stringify({
      "@context": "https://schema.org",
      "@type": "Product",
      sku: "LED-40-PRO",
      name: "Magnetic Motion Sensor LED Bar 40cm",
      brand: { "@type": "Brand", name: "LumaHome" },
      image: ["https://cdn.example.com/a.jpg", "http://insecure.example.com/b.jpg"],
      offers: { "@type": "Offer", price: "12.50", priceCurrency: "USD" },
    }),
  ],
  meta: {
    "og:image": "https://cdn.example.com/og.jpg",
  },
});

assert.equal(extracted.sku, "LED-40-PRO");
assert.equal(extracted.title, "Magnetic Motion Sensor LED Bar 40cm");
assert.equal(extracted.brand, "LumaHome");
assert.equal(extracted.source_cost, 12.5);
assert.deepEqual(extracted.images, [
  "https://cdn.example.com/a.jpg",
  "https://cdn.example.com/og.jpg",
]);
assert.equal(extracted.packaging.provenance, "missing");
assert.equal(extracted.transport, "extension_mv3");

console.log("Extension MV3 manifest and extractor tests passed.");
