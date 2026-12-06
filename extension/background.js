const DEFAULT_ENDPOINT = "http://127.0.0.1:8765";

async function captureActiveTab(endpoint, token) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id) {
    throw new Error("No active browser tab found");
  }
  const extracted = await chrome.tabs.sendMessage(tab.id, { action: "extract_product" });
  if (!extracted || !extracted.ok) {
    throw new Error((extracted && extracted.error) || "Page extraction failed");
  }

  const base = (endpoint || DEFAULT_ENDPOINT).replace(/\/+$/, "");
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const resp = await fetch(`${base}/api/products/capture`, {
    method: "POST",
    headers,
    body: JSON.stringify(extracted.product),
  });
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error || `Workbench HTTP ${resp.status}`);
  }
  return data;
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.action !== "capture_to_workbench") return false;
  captureActiveTab(message.endpoint, message.token)
    .then((data) => sendResponse({ ok: true, data }))
    .catch((err) => sendResponse({ ok: false, error: err.message }));
  return true;
});
