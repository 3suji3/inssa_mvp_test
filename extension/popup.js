const TARGET_URLS = {
  notice: "https://edu.ssafy.com/edu/board/notice/list.do",
  quest_evaluation: "https://edu.ssafy.com/edu/lectureroom/questevaluation/questEvaluationList.do",
  grade_status: "https://edu.ssafy.com/edu/mycampus/gradestatus/gradeStatusList.do",
};

const pageStatus = document.getElementById("pageStatus");
const message = document.getElementById("message");
const summary = document.getElementById("summary");
const serverUrlInput = document.getElementById("serverUrl");

document.getElementById("collectCurrent").addEventListener("click", () => collectCurrentPage());
document.getElementById("collectNotice").addEventListener("click", () => openTarget("notice"));
document.getElementById("collectQuest").addEventListener("click", () => openTarget("quest_evaluation"));
document.getElementById("collectGrade").addEventListener("click", () => openTarget("grade_status"));
document.getElementById("sendServer").addEventListener("click", sendToServer);
serverUrlInput.addEventListener("change", () => chrome.storage.local.set({ serverUrl: serverUrlInput.value }));

init();

async function init() {
  const stored = await chrome.storage.local.get(["serverUrl", "pages"]);
  serverUrlInput.value = stored.serverUrl || "http://127.0.0.1:8010";
  const tab = await getActiveTab();
  pageStatus.textContent = tab.url?.startsWith("https://edu.ssafy.com/")
    ? "SSAFY 페이지가 열려 있습니다."
    : "edu.ssafy.com 페이지에서 수집할 수 있습니다.";
  renderSummary(stored.pages || []);
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function openTarget(pageType) {
  const tab = await getActiveTab();
  await chrome.tabs.update(tab.id, { url: TARGET_URLS[pageType] });
  message.textContent = "지정한 SSAFY 페이지를 열었습니다. 페이지가 로드되면 현재 페이지 수집을 눌러주세요.";
}

async function collectCurrentPage() {
  const tab = await getActiveTab();
  if (!tab.url?.startsWith("https://edu.ssafy.com/")) {
    message.textContent = "SSAFY 페이지에서만 수집할 수 있습니다.";
    return;
  }
  try {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
    const [result] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => window.inSSaExtractor.extractCurrentPage(),
    });
    const pageData = result.result;
    const stored = await chrome.storage.local.get(["pages"]);
    const pages = stored.pages || [];
    pages.push(pageData);
    await chrome.storage.local.set({ pages });
    message.textContent = `${pageData.page_type} 페이지에서 ${pageData.data.entries.length}개 항목을 수집했습니다.`;
    renderSummary(pages);
  } catch (error) {
    message.textContent = `수집 실패: ${error.message}`;
  }
}

async function sendToServer() {
  const stored = await chrome.storage.local.get(["pages"]);
  const pages = stored.pages || [];
  if (!pages.length) {
    message.textContent = "먼저 SSAFY 페이지를 수집해 주세요.";
    return;
  }
  const baseUrl = serverUrlInput.value.replace(/\/$/, "");
  await chrome.storage.local.set({ serverUrl: serverUrlInput.value });
  try {
    message.textContent = "서버로 전송 중...";
    const response = await fetch(`${baseUrl}/api/sync/upload-extension-data/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source: "chrome_extension",
        collected_at: new Date().toISOString(),
        pages,
      }),
    });
    const body = await response.json();
    if (!response.ok || !body.success) throw new Error(body.message || "서버 반영 실패");
    message.textContent = body.message;
    await chrome.storage.local.set({ pages: [] });
    renderSummary([]);
  } catch (error) {
    message.textContent = `전송 실패: ${error.message}`;
  }
}

function renderSummary(pages) {
  summary.textContent = JSON.stringify(
    {
      pages: pages.length,
      entries: pages.reduce((sum, page) => sum + (page.data?.entries?.length || 0), 0),
      page_types: pages.map((page) => page.page_type),
    },
    null,
    2
  );
}
