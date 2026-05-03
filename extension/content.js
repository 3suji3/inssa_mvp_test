(() => {
  const SYNC_INTERVAL_MS = 60 * 60 * 1000;
  const PAGE_TYPES = {
    notice: "/edu/board/notice/list.do",
    academic_rule: "/edu/board/rule/list.do",
    quest_evaluation: "/edu/lectureroom/questevaluation/questEvaluationList.do",
    grade_status: "/edu/mycampus/gradestatus/gradeStatusList.do",
  };

  function cleanText(text) {
    return String(text || "").replace(/\s+/g, " ").trim();
  }

  function getPageType() {
    const path = window.location.pathname;
    if (path.includes(PAGE_TYPES.notice)) return "notice";
    if (path.includes(PAGE_TYPES.academic_rule)) return "academic_rule";
    if (path.includes(PAGE_TYPES.quest_evaluation)) return "quest_evaluation";
    if (path.includes(PAGE_TYPES.grade_status)) return "grade_status";
    if (document.querySelector("table.default-tbl")) return "notice";
    if (document.querySelector("table.accordian-list")) return "academic_rule";
    if (document.querySelector("li .mql-infor")) return "quest_evaluation";
    if (document.querySelector(".evaluation-list-table")) return "grade_status";
    return "unknown";
  }

  function pageTypeLabel(pageType) {
    return {
      notice: "공지",
      academic_rule: "학사규정",
      quest_evaluation: "Quest/평가",
      grade_status: "교육현황",
      unknown: "알 수 없음",
    }[pageType] || pageType;
  }

  function extractTables(root = document) {
    return Array.from(root.querySelectorAll("table")).map((table) =>
      Array.from(table.querySelectorAll("tr")).map((tr) =>
        Array.from(tr.querySelectorAll("th, td")).map((cell) => cleanText(cell.innerText))
      )
    );
  }

  function extractImages(root = document) {
    return Array.from(root.querySelectorAll("img")).map((img) => img.src).filter(Boolean);
  }

  function extractLinks(root = document) {
    return Array.from(root.querySelectorAll("a"))
      .map((a) => ({ text: cleanText(a.innerText), href: a.href }))
      .filter((link) => link.text || link.href);
  }

  function extractExternalId(row) {
    const clickable = row.querySelector("[onclick*='fnDetail'], a[onclick], button[onclick]");
    const onclick = clickable?.getAttribute("onclick") || "";
    const fnDetail = onclick.match(/fnDetail\(['"]?([^'",)]+)['"]?/);
    if (fnDetail) return fnDetail[1];
    const hidden = row.querySelector("input[type='hidden'][value], [data-brd-itm-seq], [data-id], [data-seq]");
    return hidden?.value || hidden?.dataset?.brdItmSeq || hidden?.dataset?.id || hidden?.dataset?.seq || "";
  }

  function extractDateText(root) {
    const text = cleanText(root.innerText);
    return text.match(/\d{4}[.-]\d{1,2}[.-]\d{1,2}/)?.[0] || "";
  }

  function maskSensitiveScore(text) {
    return cleanText(text).replace(/\b\d{1,3}\s*(점|P|pt|points?)\b/gi, "[score masked]");
  }

  function extractNotices() {
    const rows = Array.from(document.querySelectorAll("table.default-tbl tbody tr"));
    const entries = rows.map((row) => {
      const linkCell = row.querySelector("td.link, a[onclick*='fnDetail'], a");
      const externalId = extractExternalId(row);
      return {
        external_id: externalId,
        title: cleanText(linkCell?.innerText),
        published_at: extractDateText(row),
        detail_url: externalId ? `${location.origin}${location.pathname}#brdItmSeq=${encodeURIComponent(externalId)}` : null,
        raw_text: cleanText(row.innerText),
      };
    }).filter((entry) => entry.title || entry.raw_text);

    const detailRoot = document.querySelector(".board-view, .view-wrap, .board-wrap, main, .content");
    if (!rows.length || detailRoot) {
      const root = detailRoot || document.body;
      const content = cleanText(root.innerText);
      if (content) {
        entries.push({
          title: cleanText(document.querySelector("h1, h2, h3, .title, .view-title")?.innerText) || document.title,
          content,
          images: extractImages(root),
          links: extractLinks(root),
          detail_url: location.href,
          raw_text: content,
        });
      }
    }
    return entries;
  }

  async function extractAcademicRules() {
    const titles = Array.from(document.querySelectorAll("table.accordian-list a.faq-title"));
    for (const title of titles) {
      try {
        title.click();
        await new Promise((resolve) => setTimeout(resolve, 300));
      } catch (_) {
        // Already-expanded or non-clickable rule rows are handled below.
      }
    }
    const descs = Array.from(document.querySelectorAll("table.accordian-list tr.reply .faq-desc"));
    return titles.map((title, index) => {
      const desc = descs[index] || title.closest("tr")?.nextElementSibling || title.closest("tr") || title;
      return {
        title: cleanText(title.innerText),
        content: cleanText(desc.innerText),
        images: extractImages(desc),
        links: extractLinks(desc),
        raw_text: cleanText(desc.innerText),
      };
    }).filter((entry) => entry.title || entry.content || entry.images.length);
  }

  function extractQuestEvaluations() {
    const rows = Array.from(document.querySelectorAll("li:has(.mql-infor), li .mql-infor"));
    return rows.map((row) => {
      const root = row.matches(".mql-infor") ? row.closest("li") || row : row;
      return {
        title: cleanText(root.querySelector(".mql-tt .tit")?.innerText),
        category: cleanText(root.querySelector(".quest-cate-q, .quest-cate-t")?.innerText),
        status: cleanText(root.querySelector("[class*='icon-circle-state'], .txt-mql, .result-pass, .result-fail")?.innerText),
        masked_score: root.querySelector(".txt-score, .mql-point dd") ? "masked" : "",
        period: cleanText(root.querySelector(".mql-tt .txt")?.innerText),
        raw_text: maskSensitiveScore(root.innerText),
      };
    }).filter((entry) => entry.title || entry.raw_text);
  }

  function extractGradeStatus() {
    const rows = Array.from(document.querySelectorAll(".evaluation-list-table table tbody tr"));
    return rows.map((row) => {
      const cells = Array.from(row.querySelectorAll("td")).map((td) => cleanText(td.innerText));
      return {
        title: cleanText(row.querySelector("td.t-left p")?.innerText) || cells[1] || cells[0],
        category: cells[0] || cleanText(document.querySelector(".section-header-wrap h3")?.innerText),
        result_status: cells.slice(2).some(Boolean) ? "masked" : "",
        score_masked: cells.slice(2).some(Boolean),
        period: cleanText(row.querySelector("td.t-left em")?.innerText),
        raw_text: cells.map((cell, index) => (index >= 2 && cell ? "[score masked]" : cell)).join(" "),
      };
    }).filter((entry) => entry.title || entry.raw_text);
  }

  async function extractCurrentPage() {
    const pageType = getPageType();
    let entries = [];
    if (pageType === "notice") entries = extractNotices();
    if (pageType === "academic_rule") entries = await extractAcademicRules();
    if (pageType === "quest_evaluation") entries = extractQuestEvaluations();
    if (pageType === "grade_status") entries = extractGradeStatus();

    return {
      source: "chrome_extension",
      collected_at: new Date().toISOString(),
      page_type: pageType,
      url: location.href,
      data: {
        entries,
        tables: extractTables(),
        images: extractImages(),
        links: extractLinks(),
        raw_text: maskSensitiveScore(document.body?.innerText || ""),
      },
    };
  }

  async function shouldAutoSync(pageData) {
    if (pageData.page_type === "unknown" || !pageData.data.entries.length) return false;
    const key = `autoSync:${pageData.page_type}:${location.pathname}:${location.search}`;
    const stored = await chrome.storage.local.get(["autoSyncHistory"]);
    const history = stored.autoSyncHistory || {};
    const lastSyncedAt = Number(history[key] || 0);
    if (Date.now() - lastSyncedAt < SYNC_INTERVAL_MS) return false;
    history[key] = Date.now();
    await chrome.storage.local.set({ autoSyncHistory: history });
    return true;
  }

  async function uploadPageData(pageData, mode = "auto") {
    const payload = {
      source: "chrome_extension",
      collected_at: new Date().toISOString(),
      mode,
      pages: [pageData],
    };
    const response = await chrome.runtime.sendMessage({ type: "UPLOAD_EXTENSION_DATA", payload });
    if (!response?.ok) throw new Error(response?.error || "서버 전송 실패");
    await chrome.storage.local.set({
      lastSyncAt: new Date().toISOString(),
      lastSyncPageType: pageData.page_type,
      lastSyncUrl: pageData.url,
      lastSyncResult: response.result,
    });
    console.log("[inSSa] SSAFY DOM synced", response.result);
    return response.result;
  }

  async function autoSyncCurrentPage() {
    try {
      const pageData = await extractCurrentPage();
      await chrome.storage.local.set({
        currentPageType: pageData.page_type,
        currentPageTypeLabel: pageTypeLabel(pageData.page_type),
        currentUrl: pageData.url,
        currentEntryCount: pageData.data.entries.length,
      });
      if (await shouldAutoSync(pageData)) {
        await uploadPageData(pageData, "auto");
      }
    } catch (error) {
      await chrome.storage.local.set({ lastSyncError: error.message });
      console.warn("[inSSa] auto sync skipped", error);
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "GET_PAGE_STATUS") {
      Promise.resolve(extractCurrentPage())
        .then((pageData) => sendResponse({ ok: true, pageData }))
        .catch((error) => sendResponse({ ok: false, error: error.message }));
      return true;
    }
    if (message?.type === "MANUAL_SYNC") {
      Promise.resolve(extractCurrentPage())
        .then((pageData) => uploadPageData(pageData, "manual").then((result) => sendResponse({ ok: true, pageData, result })))
        .catch((error) => sendResponse({ ok: false, error: error.message }));
      return true;
    }
    return false;
  });

  window.inSSaExtractor = {
    getPageType,
    extractCurrentPage,
    extractNotices,
    extractAcademicRules,
    extractQuestEvaluations,
    extractGradeStatus,
    extractTables,
    extractImages,
    extractLinks,
    cleanText,
  };

  autoSyncCurrentPage();
})();
