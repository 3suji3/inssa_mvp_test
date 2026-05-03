const DEFAULT_SERVER_URL = "https://inssa-backend.onrender.com";

chrome.runtime.onInstalled.addListener(async () => {
  const stored = await chrome.storage.local.get(["serverUrl"]);
  if (!stored.serverUrl) {
    await chrome.storage.local.set({ serverUrl: DEFAULT_SERVER_URL });
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "UPLOAD_EXTENSION_DATA") {
    uploadExtensionData(message.payload, message.serverUrl)
      .then((result) => sendResponse({ ok: true, result }))
      .catch((error) => {
        console.error("[inSSa] Upload failed:", error);
        sendResponse({ ok: false, error: error.message });
      });
    return true;
  }
  return false;
});

async function uploadExtensionData(payload, explicitServerUrl) {
  const stored = await chrome.storage.local.get(["serverUrl"]);
  const baseUrl = (explicitServerUrl || stored.serverUrl || DEFAULT_SERVER_URL).replace(/\/$/, "");
  const endpoint = `${baseUrl}/api/sync/upload-extension-data/`;

  console.log("[inSSa] Uploading extension data:", {
    endpoint,
    pageCount: payload?.pages?.length || 0,
    mode: payload?.mode || "unknown",
  });

  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok || body.success === false) {
    throw new Error(body.message || `Server response error: ${response.status}`);
  }
  console.log("[inSSa] Upload success:", body);
  return body;
}
