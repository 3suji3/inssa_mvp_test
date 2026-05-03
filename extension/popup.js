const DEFAULT_SERVER_URL = "https://inssa-backend.onrender.com";

const pageType = document.getElementById("pageType");
const entryCount = document.getElementById("entryCount");
const lastSync = document.getElementById("lastSync");
const serverStatus = document.getElementById("serverStatus");
const message = document.getElementById("message");
const serverUrlInput = document.getElementById("serverUrl");
const serverField = document.getElementById("serverField");

document.getElementById("manualSync").addEventListener("click", manualSync);
document.getElementById("toggleSettings").addEventListener("click", () => {
  serverField.classList.toggle("hidden");
});
serverUrlInput.addEventListener("change", async () => {
  await chrome.storage.local.set({ serverUrl: serverUrlInput.value || DEFAULT_SERVER_URL });
  await checkServer();
});

init();

async function init() {
  const stored = await chrome.storage.local.get([
    "serverUrl",
    "lastSyncAt",
    "lastSyncError",
    "currentPageTypeLabel",
    "currentEntryCount",
  ]);
  serverUrlInput.value = stored.serverUrl || DEFAULT_SERVER_URL;
  lastSync.textContent = formatDateTime(stored.lastSyncAt);
  if (stored.lastSyncError) message.textContent = `Last error: ${stored.lastSyncError}`;
  await refreshPageStatus(stored);
  await checkServer();
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function refreshPageStatus(fallback = {}) {
  const tab = await getActiveTab();
  if (!tab?.url?.startsWith("https://edu.ssafy.com/")) {
    pageType.textContent = "Not SSAFY";
    entryCount.textContent = "0";
    message.textContent = "Open an edu.ssafy.com page to sync.";
    return;
  }
  try {
    const response = await chrome.tabs.sendMessage(tab.id, { type: "GET_PAGE_STATUS" });
    if (!response?.ok) throw new Error(response?.error || "Status check failed");
    const data = response.pageData;
    pageType.textContent = labelPageType(data.page_type);
    entryCount.textContent = String(data.data.entries.length);
  } catch (error) {
    pageType.textContent = fallback.currentPageTypeLabel || "Needs refresh";
    entryCount.textContent = String(fallback.currentEntryCount || 0);
    message.textContent = `Content script is not ready yet: ${error.message || "try reloading the page"}`;
  }
}

async function manualSync() {
  const tab = await getActiveTab();
  if (!tab?.url?.startsWith("https://edu.ssafy.com/")) {
    message.textContent = "Manual sync is available only on edu.ssafy.com pages.";
    return;
  }
  try {
    message.textContent = "Manual sync is running...";
    const response = await chrome.tabs.sendMessage(tab.id, { type: "MANUAL_SYNC" });
    if (!response?.ok) throw new Error(response?.error || "Sync failed");
    pageType.textContent = labelPageType(response.pageData.page_type);
    entryCount.textContent = String(response.pageData.data.entries.length);
    lastSync.textContent = formatDateTime(new Date().toISOString());
    serverStatus.textContent = "Connected";
    message.textContent = "Data was sent to inSSa.";
  } catch (error) {
    serverStatus.textContent = "Error";
    message.textContent = `Sync failed: ${error.message}`;
  }
}

async function checkServer() {
  const baseUrl = (serverUrlInput.value || DEFAULT_SERVER_URL).replace(/\/$/, "");
  try {
    const response = await fetch(`${baseUrl}/api/sync/status/`);
    serverStatus.textContent = response.ok ? "Connected" : `Error ${response.status}`;
  } catch {
    serverStatus.textContent = "Disconnected";
  }
}

function labelPageType(value) {
  return {
    notice: "Notice",
    academic_rule: "Academic rules",
    quest_evaluation: "Quest/Evaluation",
    grade_status: "Grade status",
    unknown: "Unknown",
  }[value] || value;
}

function formatDateTime(value) {
  if (!value) return "Never";
  return new Date(value).toLocaleString(undefined, {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
