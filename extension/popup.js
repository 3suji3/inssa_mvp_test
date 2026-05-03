const DEFAULT_SERVER_URL = "https://your-backend.onrender.com";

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
  if (stored.lastSyncError) message.textContent = `최근 오류: ${stored.lastSyncError}`;
  await refreshPageStatus(stored);
  await checkServer();
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function refreshPageStatus(fallback = {}) {
  const tab = await getActiveTab();
  if (!tab.url?.startsWith("https://edu.ssafy.com/")) {
    pageType.textContent = "SSAFY 아님";
    entryCount.textContent = "0개";
    message.textContent = "edu.ssafy.com 페이지에서 사용할 수 있습니다.";
    return;
  }
  try {
    const response = await chrome.tabs.sendMessage(tab.id, { type: "GET_PAGE_STATUS" });
    if (!response?.ok) throw new Error(response?.error || "상태 확인 실패");
    const data = response.pageData;
    pageType.textContent = labelPageType(data.page_type);
    entryCount.textContent = `${data.data.entries.length}개`;
  } catch {
    pageType.textContent = fallback.currentPageTypeLabel || "확인 필요";
    entryCount.textContent = `${fallback.currentEntryCount || 0}개`;
  }
}

async function manualSync() {
  const tab = await getActiveTab();
  if (!tab.url?.startsWith("https://edu.ssafy.com/")) {
    message.textContent = "SSAFY 페이지에서만 동기화할 수 있습니다.";
    return;
  }
  try {
    message.textContent = "수동 동기화 중...";
    const response = await chrome.tabs.sendMessage(tab.id, { type: "MANUAL_SYNC" });
    if (!response?.ok) throw new Error(response?.error || "동기화 실패");
    pageType.textContent = labelPageType(response.pageData.page_type);
    entryCount.textContent = `${response.pageData.data.entries.length}개`;
    lastSync.textContent = formatDateTime(new Date().toISOString());
    serverStatus.textContent = "연결됨";
    message.textContent = "서버에 반영되었습니다.";
  } catch (error) {
    serverStatus.textContent = "오류";
    message.textContent = `동기화 실패: ${error.message}`;
  }
}

async function checkServer() {
  const baseUrl = (serverUrlInput.value || DEFAULT_SERVER_URL).replace(/\/$/, "");
  try {
    const response = await fetch(`${baseUrl}/api/sync/status/`);
    serverStatus.textContent = response.ok ? "연결됨" : `오류 ${response.status}`;
  } catch {
    serverStatus.textContent = "연결 실패";
  }
}

function labelPageType(value) {
  return {
    notice: "공지",
    academic_rule: "학사규정",
    quest_evaluation: "Quest/평가",
    grade_status: "교육현황",
    unknown: "알 수 없음",
  }[value] || value;
}

function formatDateTime(value) {
  if (!value) return "없음";
  return new Date(value).toLocaleString("ko-KR", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
