const CHANNEL = "GROK_ERP_COPILOT_BRIDGE";

function requestPageExtraction(timeoutMs = 5000) {
  return new Promise((resolve, reject) => {
    const requestId = `req_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const timer = setTimeout(() => {
      window.removeEventListener("message", onMessage);
      reject(new Error("Timed out waiting for main-world extractor"));
    }, timeoutMs);

    function onMessage(event) {
      if (event.source !== window || !event.data || event.data.channel !== CHANNEL) return;
      if (event.data.direction !== "to_bridge" || event.data.requestId !== requestId) return;
      clearTimeout(timer);
      window.removeEventListener("message", onMessage);
      if (event.data.ok) resolve(event.data.product);
      else reject(new Error(event.data.error || "Extraction failed"));
    }

    window.addEventListener("message", onMessage);
    window.postMessage(
      {
        channel: CHANNEL,
        direction: "to_main",
        action: "extract_product",
        requestId,
      },
      window.location.origin
    );
  });
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.action !== "extract_product") return false;
  requestPageExtraction()
    .then((product) => sendResponse({ ok: true, product }))
    .catch((err) => sendResponse({ ok: false, error: err.message }));
  return true;
});
