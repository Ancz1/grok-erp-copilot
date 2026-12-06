const endpointEl = document.getElementById("endpoint");
const tokenEl = document.getElementById("token");
const outputEl = document.getElementById("output");
const captureBtn = document.getElementById("captureBtn");

chrome.storage.local.get(["workbenchEndpoint", "workbenchToken"], (stored) => {
  if (stored.workbenchEndpoint) endpointEl.value = stored.workbenchEndpoint;
  if (stored.workbenchToken) tokenEl.value = stored.workbenchToken;
});

captureBtn.addEventListener("click", () => {
  const endpoint = endpointEl.value.trim() || "http://127.0.0.1:8765";
  const token = tokenEl.value.trim();
  chrome.storage.local.set({ workbenchEndpoint: endpoint, workbenchToken: token });
  outputEl.textContent = "Capturing product metadata...";

  chrome.runtime.sendMessage(
    { action: "capture_to_workbench", endpoint, token },
    (resp) => {
      if (chrome.runtime.lastError) {
        outputEl.textContent = `Error: ${chrome.runtime.lastError.message}`;
        return;
      }
      if (!resp || !resp.ok) {
        outputEl.textContent = `Capture failed: ${(resp && resp.error) || "Unknown error"}`;
        return;
      }
      const { product, gate } = resp.data;
      outputEl.textContent = JSON.stringify(
        {
          sku: product.sku,
          title: product.title,
          gate_status: gate.status,
          findings: gate.findings.map((f) => f.code),
        },
        null,
        2
      );
    }
  );
});
