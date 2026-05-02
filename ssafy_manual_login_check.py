"""
SSAFY manual-login session validation and data extraction PoC.

Security rules:
- No automatic login.
- No SSAFY ID/PASSWORD in code.
- No credentials read from .env.
- No cookie/session/storage-state files are saved.
- The user logs in manually in the opened browser.
- outputs/ is gitignored because HTML/JSON can contain personal information.

Success criteria:
- Protected page does not redirect to login.
- Page body is not empty.
- Page does not show obvious access-denied/session-expired text.
- At least visible text, a table, or links are saved when extraction succeeds.

Failure criteria:
- Login redirect.
- Empty page.
- Access denied/session expired.
- Extraction exception. The run continues and the error is written to
  outputs/debug_log.json and outputs/summary.json.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, sync_playwright


DEFAULT_BASE_URL = "https://edu.ssafy.com"
DEFAULT_LOGIN_PATH = "/comm/login/SecurityLoginForm.do"

CHECK_TARGETS = {
    "notice": "/edu/board/notice/list.do",
    "academic_rule": "/edu/board/rule/list.do",
    "quest_evaluation": "/edu/lectureroom/questevaluation/questEvaluationList.do",
    "grade_status": "/edu/mycampus/gradestatus/gradeStatusList.do",
}

DATA_KEYS = {
    "notice": "notices",
    "academic_rule": "academic_rules",
    "quest_evaluation": "quest_evaluations",
    "grade_status": "score_results",
}

LOGIN_URL_HINTS = ("login", "securityloginform", "loginform")

FAILURE_TEXT_PATTERNS = (
    "\uad8c\ud55c\\s*\uc5c6",
    "\uc811\uadfc\\s*\uad8c\ud55c",
    "\uc811\uadfc\uc774\\s*\uc81c\ud55c",
    "\ub85c\uadf8\uc778\uc774\\s*\ud544\uc694",
    "\uc138\uc158.*\ub9cc\ub8cc",
    r"session.*expired",
    r"access\s*denied",
    r"unauthorized",
    r"forbidden",
)

CLICK_TARGET_SELECTOR = (
    "a, button, [role='button'], [aria-expanded], [onclick], "
    "[class*='btn'], [class*='toggle'], [class*='accordion'], "
    "[class*='arrow'], [class*='fold'], [class*='open'], "
    "[class*='view'], [class*='detail']"
)

ACADEMIC_PRIORITY_WORDS = (
    "\ucd9c\uacb0",
    "\uc0dd\ud65c\uc218\uce59",
    "\uc2dc\uc0c1",
    "\uc7a5\ud559",
    "\uc815\ubcf4\ubcf4\uc548",
    "\ud3c9\uac00",
    "\uc218\ub8cc",
    "\ud1f4\uc18c",
    "\ubcf5\ub9ac\ud6c4\uc0dd",
)

MAX_TEXT_CHARS = 8_000
MAX_DETAIL_PAGES = 5
MAX_ACADEMIC_CLICKS = 20

KNOWN_SELECTOR_ANALYSIS = {
    "notice": {
        "row": "table.default-tbl tbody tr",
        "title": "td.link a[onclick*='fnDetail']",
        "detail": "td.link a[onclick*='fnDetail']",
        "detail_action": "/edu/board/notice/detail.do via fnDetail(brdItmSeq)",
    },
    "academic_rule": {
        "row": "table.accordian-list.no-script-rule.each-script tbody tr:not(.reply)",
        "title": "table.accordian-list a.faq-title",
        "accordion": "table.accordian-list a.faq-title, table.accordian-list td.btn-area button",
        "content": "tr.reply .faq-desc",
    },
    "quest_evaluation": {
        "row": "li containing .mql-infor",
        "title": ".mql-tt .tit",
        "detail": ".mql-tt .tit a[onclick*='fnDetail']",
        "content": ".mql-infor",
    },
    "grade_status": {
        "row": ".evaluation-list-table table tbody tr",
        "title": "td.t-left p",
        "content": ".evaluation-list-table table",
    },
}


@dataclass(frozen=True)
class CheckResult:
    key: str
    url: str
    final_url: str
    status: str
    success: bool
    reason: str
    count: int = 0
    html_path: Path | None = None
    screenshot_path: Path | None = None


def build_url(base_url: str, path_or_url: str) -> str:
    return urljoin(base_url.rstrip("/") + "/", path_or_url.lstrip("/"))


def same_domain(url: str, base_url: str) -> bool:
    parsed_url = urlparse(url)
    parsed_base = urlparse(base_url)
    return parsed_url.scheme in ("http", "https") and parsed_url.netloc == parsed_base.netloc


def is_login_redirect(final_url: str, login_url: str) -> bool:
    parsed_final = urlparse(final_url)
    parsed_login = urlparse(login_url)

    if parsed_final.scheme == parsed_login.scheme and parsed_final.netloc == parsed_login.netloc:
        if parsed_final.path.rstrip("/") == parsed_login.path.rstrip("/"):
            return True

    return any(hint in final_url.lower() for hint in LOGIN_URL_HINTS)


def compact_text(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def contains_failure_text(text: str) -> str | None:
    for pattern in FAILURE_TEXT_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return pattern
    return None


def safe_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", name).strip("_")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def append_error(debug_log: dict[str, Any], key: str, stage: str, exc: Exception | str) -> None:
    message = str(exc) if isinstance(exc, str) else f"{exc.__class__.__name__}: {exc}"
    debug_log.setdefault(key, {}).setdefault("errors", []).append({"stage": stage, "message": message})


def debug_print(message: str) -> None:
    print(f"[DEBUG] {message}", flush=True)


def debug_selector_count(page: Page, key: str, selector: str, debug_log: dict[str, Any]) -> int:
    try:
        count = page.locator(selector).count()
    except Exception as exc:
        count = -1
        append_error(debug_log, key, f"selector_count {selector}", exc)
    debug_print(f"target={key} selector={selector} count={count}")
    record_debug_list(
        debug_log,
        key,
        "selector_runtime_counts",
        {"selector": selector, "count": count},
    )
    if count == 0:
        append_error(debug_log, key, "selector_zero_count", f"selector {selector} returned 0")
    return count


def record_debug_list(debug_log: dict[str, Any], key: str, field: str, value: Any, limit: int = 80) -> None:
    values = debug_log.setdefault(key, {}).setdefault(field, [])
    if len(values) < limit:
        values.append(value)


def save_artifacts(page: Page, outputs_dir: Path, key: str) -> tuple[Path | None, Path | None]:
    outputs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    prefix = outputs_dir / f"{stamp}_{safe_filename(key)}"
    html_path = prefix.with_suffix(".html")
    screenshot_path = prefix.with_suffix(".png")

    html_path.write_text(page.content(), encoding="utf-8")
    page.screenshot(path=str(screenshot_path), full_page=True)
    return html_path, screenshot_path


def wait_for_page(page: Page, timeout_ms: int) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 10_000))
    except PlaywrightTimeoutError:
        pass


def evaluate_page(page: Page, login_url: str) -> tuple[bool, str]:
    if is_login_redirect(page.url, login_url):
        return False, "login_redirect"

    body_text = page.locator("body").inner_text(timeout=5_000).strip()
    if not body_text:
        return False, "empty_page"

    failure_pattern = contains_failure_text(body_text)
    if failure_pattern:
        return False, f"failure_text:{failure_pattern}"

    return True, "accessible"


def page_analysis_script() -> str:
    return """
    () => {
      const clean = (value, limit = 8000) => {
        const text = String(value || '').replace(/\\s+/g, ' ').trim();
        return text.length > limit ? text.slice(0, limit - 3).trim() + '...' : text;
      };
      const visible = (el) => {
        if (!el || !el.isConnected) return false;
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden') return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      };
      const linkOf = (a) => ({
        text: clean(a.innerText || a.getAttribute('title') || a.getAttribute('aria-label'), 300),
        href: a.href || '',
        onclick: a.getAttribute('onclick') || '',
        data_attrs: Object.fromEntries(Array.from(a.attributes || [])
          .filter((attr) => attr.name.startsWith('data-'))
          .map((attr) => [attr.name, attr.value]))
      });
      const imageOf = (img) => ({
        alt: clean(img.getAttribute('alt') || img.getAttribute('title'), 300),
        src: img.currentSrc || img.src || img.getAttribute('src') || ''
      });
      const tables = Array.from(document.querySelectorAll('table')).slice(0, 30).map((table) => {
        const headers = Array.from(table.querySelectorAll('thead th, tr:first-child th'))
          .map((cell) => clean(cell.innerText, 300));
        const rows = Array.from(table.querySelectorAll('tr')).slice(0, 200).map((tr) => {
          const cells = Array.from(tr.querySelectorAll('th, td')).map((cell) => clean(cell.innerText, 1000));
          const links = Array.from(tr.querySelectorAll('a[href]')).slice(0, 20).map(linkOf);
          const images = Array.from(tr.querySelectorAll('img')).slice(0, 20).map(imageOf);
          return { cells, links, images };
        }).filter((row) => row.cells.some(Boolean) || row.links.length || row.images.length);
        return { headers, rows };
      }).filter((table) => table.rows.length);
      const links = Array.from(document.querySelectorAll('a[href]'))
        .filter((a) => !a.closest('nav, footer, header, aside, .nav, .navbar, .footer, .header, .menu, .gnb, .lnb'))
        .slice(0, 200).map(linkOf)
        .filter((link) => link.text || link.href);
      const images = Array.from(document.querySelectorAll('img')).slice(0, 120).map(imageOf)
        .filter((image) => image.alt || image.src);
      const buttons = Array.from(document.querySelectorAll('button, [role="button"]')).slice(0, 120).map((button, index) => ({
        index,
        text: clean(button.innerText || button.getAttribute('title') || button.getAttribute('aria-label'), 300),
        aria_expanded: button.getAttribute('aria-expanded'),
        class_name: button.getAttribute('class') || ''
      })).filter((button) => button.text || button.class_name || button.aria_expanded !== null);
      const possibleClickTargets = Array.from(document.querySelectorAll(
        'a, button, [role="button"], [aria-expanded], [onclick], [class*="btn"], [class*="toggle"], [class*="accordion"], [class*="arrow"], [class*="fold"], [class*="open"], [class*="view"], [class*="detail"]'
      )).slice(0, 200).map((el, index) => ({
        index,
        tag: el.tagName.toLowerCase(),
        text: clean(el.innerText || el.getAttribute('title') || el.getAttribute('aria-label'), 300),
        href: el.href || el.getAttribute('href') || '',
        role: el.getAttribute('role') || '',
        aria_expanded: el.getAttribute('aria-expanded'),
        onclick: el.getAttribute('onclick') || '',
        class_name: el.getAttribute('class') || '',
        data_attrs: Object.fromEntries(Array.from(el.attributes || [])
          .filter((attr) => attr.name.startsWith('data-'))
          .map((attr) => [attr.name, attr.value]))
      })).filter((target) => target.text || target.href || target.onclick || target.aria_expanded !== null || target.class_name);
      const ignoredContainer = (el) => Boolean(el.closest('nav, footer, header, aside, .nav, .navbar, .footer, .header, .menu, .gnb, .lnb'));
      const meaningfulText = (text) => {
        if (!text || text.length < 2) return false;
        if (/^(home|logout|login|menu|search|prev|next)$/i.test(text)) return false;
        return true;
      };
      const blockSelector = 'main, article, section, .content, .contents, .container, .board, .board_list, .list, .detail, .view, .accordion, .faq, p, li, dt, dd, dl, ul, ol, div[class*="list"], div[class*="table"], div[class*="row"], div[class*="card"]';
      const textBlocks = Array.from(document.querySelectorAll(blockSelector))
        .filter(visible)
        .filter((el) => !ignoredContainer(el))
        .map((el) => clean(el.innerText, 1500))
        .filter(meaningfulText);
      const structuredSelector = 'li, dl, div[class*="list"] li, div[class*="table"], div[class*="row"], div[class*="card"], .card, .row, .item, .board_list li, .board-list li';
      const structuredBlocks = Array.from(document.querySelectorAll(structuredSelector))
        .filter(visible)
        .filter((el) => !ignoredContainer(el))
        .map((el, index) => {
          const text = clean(el.innerText, 1800);
          const childTexts = Array.from(el.querySelectorAll('span, strong, em, dt, dd, p'))
            .map((child) => clean(child.innerText, 500))
            .filter(meaningfulText);
          return {
            index,
            tag: el.tagName.toLowerCase(),
            class_name: el.getAttribute('class') || '',
            title: childTexts[0] || text.slice(0, 120),
            text,
            child_texts: [...new Set(childTexts)].slice(0, 30),
            links: Array.from(el.querySelectorAll('a[href]')).slice(0, 20).map(linkOf),
            images: Array.from(el.querySelectorAll('img')).slice(0, 20).map(imageOf)
          };
        })
        .filter((block) => meaningfulText(block.text));
      const uniqueTextBlocks = [...new Set(textBlocks)].slice(0, 100);
      const visibleText = clean(document.body ? document.body.innerText : '', 8000);
      return {
        title: clean(document.title, 300),
        current_url: location.href,
        visible_text: visibleText,
        text_blocks: uniqueTextBlocks,
        tables,
        links,
        images,
        buttons,
        possible_click_targets: possibleClickTargets,
        structured_blocks: structuredBlocks
      };
    }
    """


def analyze_page(page: Page, key: str, debug_log: dict[str, Any]) -> dict[str, Any]:
    try:
        data = page.evaluate(page_analysis_script())
    except Exception as exc:
        append_error(debug_log, key, "page.evaluate(page_analysis_script)", exc)
        data = {}

    if not isinstance(data, dict):
        append_error(debug_log, key, "page_analysis_result", "analysis result was not a dict")
        data = {}

    try:
        visible_text = data.get("visible_text") or page.locator("body").inner_text(timeout=5_000)
    except Exception as exc:
        append_error(debug_log, key, "fallback body.inner_text", exc)
        visible_text = ""

    return {
        "title": data.get("title", ""),
        "current_url": data.get("current_url", page.url),
        "visible_text": compact_text(visible_text),
        "text_blocks": data.get("text_blocks", []),
        "tables": data.get("tables", []),
        "links": data.get("links", []),
        "images": data.get("images", []),
        "buttons": data.get("buttons", []),
        "possible_click_targets": data.get("possible_click_targets", []),
        "structured_blocks": data.get("structured_blocks", []),
    }


def analyze_click_context(page: Page, key: str, selector_index: int, debug_log: dict[str, Any]) -> dict[str, Any]:
    script = """
    ([selector, index]) => {
      const clean = (value, limit = 8000) => {
        const text = String(value || '').replace(/\\s+/g, ' ').trim();
        return text.length > limit ? text.slice(0, limit - 3).trim() + '...' : text;
      };
      const visible = (el) => {
        if (!el || !el.isConnected) return false;
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden') return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      };
      const imageOf = (img) => ({
        alt: clean(img.getAttribute('alt') || img.getAttribute('title'), 300),
        src: img.currentSrc || img.src || img.getAttribute('src') || ''
      });
      const linkOf = (a) => ({
        text: clean(a.innerText || a.getAttribute('title') || a.getAttribute('aria-label'), 300),
        href: a.href || ''
      });
      const extractTables = (root) => Array.from(root.querySelectorAll('table')).slice(0, 10).map((table) => ({
        headers: Array.from(table.querySelectorAll('thead th, tr:first-child th')).map((cell) => clean(cell.innerText, 300)),
        rows: Array.from(table.querySelectorAll('tr')).slice(0, 100).map((tr) => ({
          cells: Array.from(tr.querySelectorAll('th, td')).map((cell) => clean(cell.innerText, 1000)),
          links: Array.from(tr.querySelectorAll('a[href]')).slice(0, 10).map(linkOf),
          images: Array.from(tr.querySelectorAll('img')).slice(0, 10).map(imageOf)
        })).filter((row) => row.cells.some(Boolean) || row.links.length || row.images.length)
      })).filter((table) => table.rows.length);
      const pickContainer = (el) => {
        let best = el;
        let bestLen = clean(el.innerText).length;
        let current = el;
        for (let depth = 0; current && depth < 6; depth += 1) {
          const textLen = clean(current.innerText).length;
          if (textLen > bestLen && textLen < 12000) {
            best = current;
            bestLen = textLen;
          }
          const next = current.nextElementSibling;
          if (next && visible(next) && clean(next.innerText).length > bestLen) {
            best = next;
            bestLen = clean(next.innerText).length;
          }
          current = current.parentElement;
        }
        return best;
      };
      const el = Array.from(document.querySelectorAll(selector))[index];
      if (!el) return { found: false, content: '', tables: [], images: [], links: [], text_blocks: [] };
      const root = pickContainer(el);
      const textBlocks = Array.from(root.querySelectorAll('p, li, dt, dd, div[class*="row"], div[class*="card"], div[class*="table"]'))
        .filter(visible)
        .map((node) => clean(node.innerText, 1500))
        .filter((text) => text.length >= 2);
      return {
        found: true,
        content: clean(root.innerText, 8000),
        tables: extractTables(root),
        images: Array.from(root.querySelectorAll('img')).slice(0, 50).map(imageOf),
        links: Array.from(root.querySelectorAll('a[href]')).slice(0, 50).map(linkOf),
        text_blocks: [...new Set(textBlocks)].slice(0, 50)
      };
    }
    """
    try:
        data = page.evaluate(script, [CLICK_TARGET_SELECTOR, selector_index])
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        append_error(debug_log, key, "analyze_click_context", exc)
        return {}


def guess_page_type(key: str, analysis: dict[str, Any]) -> str:
    table_count = len(analysis.get("tables", []))
    click_count = len(analysis.get("possible_click_targets", []))
    detail_links = find_detail_link_candidates(analysis, analysis.get("current_url", ""), key)

    if key == "academic_rule" and click_count:
        return "accordion"
    if detail_links:
        return "list_with_detail"
    if table_count:
        return "table"
    if analysis.get("text_blocks") or analysis.get("visible_text"):
        return "text"
    return "unknown"


def update_debug_counts(debug_log: dict[str, Any], key: str, analysis: dict[str, Any], page_type: str) -> None:
    debug_log[key].update(
        {
            "page_type_guess": page_type,
            "link_count": len(analysis.get("links", [])),
            "table_count": len(analysis.get("tables", [])),
            "image_count": len(analysis.get("images", [])),
            "button_count": len(analysis.get("buttons", [])),
            "click_target_count": len(analysis.get("possible_click_targets", [])),
            "structured_block_count": len(analysis.get("structured_blocks", [])),
            "selector_candidates": [
                {
                    "index": target.get("index"),
                    "tag": target.get("tag"),
                    "text": compact_text(target.get("text", ""), 120),
                    "href": target.get("href", ""),
                    "class_name": target.get("class_name", ""),
                    "onclick": compact_text(target.get("onclick", ""), 120),
                }
                for target in analysis.get("possible_click_targets", [])[:40]
            ],
        }
    )


def update_html_analysis(page: Page, key: str, debug_log: dict[str, Any]) -> None:
    html_analysis = {
        "row_selectors_found": [],
        "title_selectors_found": [],
        "accordion_selectors_found": [],
        "onclick_patterns": [],
        "iframe_count": 0,
        "data_present_in_html": False,
    }

    def add(field: str, selector: str) -> int:
        count = debug_selector_count(page, key, selector, debug_log)
        if count > 0:
            html_analysis[field].append({"selector": selector, "count": count})
        return count

    try:
        html_analysis["iframe_count"] = page.locator("iframe").count()
        onclick_count = min(page.locator("[onclick]").count(), 30)
        for index in range(onclick_count):
            onclick = page.locator("[onclick]").nth(index).get_attribute("onclick") or ""
            if onclick and onclick not in html_analysis["onclick_patterns"]:
                html_analysis["onclick_patterns"].append(onclick)

        if key == "notice":
            row_count = add("row_selectors_found", "table.default-tbl tbody tr")
            title_count = add("title_selectors_found", "table.default-tbl td.link a[onclick*='fnDetail']")
            html_analysis["data_present_in_html"] = row_count > 0 and title_count > 0
        elif key == "academic_rule":
            row_count = add("row_selectors_found", "table.accordian-list.no-script-rule.each-script tbody tr:not(.reply)")
            title_count = add("title_selectors_found", "table.accordian-list a.faq-title")
            add("accordion_selectors_found", "table.accordian-list a.faq-title")
            add("accordion_selectors_found", "table.accordian-list td.btn-area button")
            desc_count = add("accordion_selectors_found", "table.accordian-list tr.reply .faq-desc")
            html_analysis["data_present_in_html"] = row_count > 0 and title_count > 0 and desc_count > 0
        elif key == "quest_evaluation":
            row_count = add("row_selectors_found", "li:has(.mql-infor)")
            title_count = add("title_selectors_found", ".mql-tt .tit")
            html_analysis["data_present_in_html"] = row_count > 0 and title_count > 0
        elif key == "grade_status":
            row_count = add("row_selectors_found", ".evaluation-list-table table tbody tr")
            title_count = add("title_selectors_found", ".evaluation-list-table td.t-left p")
            html_analysis["data_present_in_html"] = row_count > 0 and title_count > 0
    except Exception as exc:
        append_error(debug_log, key, "update_html_analysis", exc)
    debug_log[key]["html_analysis"] = html_analysis


def make_entry_from_table_row(row: dict[str, Any], headers: list[str], list_url: str = "") -> dict[str, Any]:
    cells = row.get("cells") or []
    values = {
        headers[index] if index < len(headers) and headers[index] else f"cell_{index + 1}": cell
        for index, cell in enumerate(cells)
        if cell
    }
    return {
        "title": next((cell for cell in cells if cell), ""),
        "list_url": list_url,
        "cells": cells,
        "values": values,
        "links": row.get("links", []),
        "images": row.get("images", []),
    }


def locator_text(locator: Any, timeout_ms: int = 1_000) -> str:
    try:
        if locator.count() == 0:
            return ""
        return compact_text(locator.first.inner_text(timeout=timeout_ms), 4_000)
    except Exception:
        return ""


def locator_attr(locator: Any, name: str, timeout_ms: int = 1_000) -> str:
    try:
        if locator.count() == 0:
            return ""
        return locator.first.get_attribute(name, timeout=timeout_ms) or ""
    except Exception:
        return ""


def collect_links_from_locator(root: Any, limit: int = 80) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    try:
        anchors = root.locator("a[href]")
        for index in range(min(anchors.count(), limit)):
            anchor = anchors.nth(index)
            links.append(
                {
                    "text": locator_text(anchor),
                    "href": locator_attr(anchor, "href"),
                }
            )
    except Exception:
        pass
    return [link for link in links if link["text"] or link["href"]]


def collect_images_from_locator(root: Any, limit: int = 80) -> list[dict[str, str]]:
    images: list[dict[str, str]] = []
    try:
        imgs = root.locator("img")
        for index in range(min(imgs.count(), limit)):
            img = imgs.nth(index)
            images.append(
                {
                    "alt": locator_attr(img, "alt") or locator_attr(img, "title"),
                    "src": locator_attr(img, "src"),
                }
            )
    except Exception:
        pass
    return [image for image in images if image["alt"] or image["src"]]


def table_rows_to_entries(analysis: dict[str, Any], list_url: str = "") -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for table in analysis.get("tables", []):
        headers = table.get("headers") or []
        for row in table.get("rows", []):
            if row.get("cells"):
                entries.append(make_entry_from_table_row(row, headers, list_url))
    return entries


def structured_blocks_to_entries(analysis: dict[str, Any], list_url: str = "") -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for block in analysis.get("structured_blocks", []):
        text = compact_text(block.get("text") or "", 1800)
        title = compact_text(block.get("title") or text[:120], 300)
        if not text or text in seen:
            continue
        seen.add(text)
        entries.append(
            {
                "title": title,
                "list_url": list_url,
                "content": text,
                "fields": block.get("child_texts", []),
                "links": block.get("links", []),
                "images": block.get("images", []),
                "source": f"{block.get('tag', '')}.{block.get('class_name', '')}".strip("."),
            }
        )
    return entries


def fallback_entries(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = analysis.get("text_blocks") or []
    if blocks:
        return [{"content": block} for block in blocks if block]
    if analysis.get("visible_text"):
        return [{"content": analysis["visible_text"]}]
    if analysis.get("links"):
        return [{"links": analysis["links"]}]
    return []


def extract_url_from_target(target: dict[str, Any], base_url: str) -> str:
    raw_values = [target.get("href", ""), target.get("onclick", "")]
    raw_values.extend(str(value) for value in (target.get("data_attrs") or {}).values())
    for value in raw_values:
        if not value:
            continue
        url_match = re.search(r"['\"]([^'\"]+\.do(?:\?[^'\"]*)?)['\"]", value)
        if url_match:
            return urljoin(base_url, url_match.group(1))
        path_match = re.search(r"(/[^'\"]+\.do(?:\?[^'\"]*)?)", value)
        if path_match:
            return urljoin(base_url, path_match.group(1))
    href = target.get("href") or ""
    if href and not href.startswith(("javascript:", "#")):
        return urljoin(base_url, href)
    return ""


def looks_like_detail_candidate(text: str, hint: str, key: str) -> bool:
    text_hint = text.lower()
    detail_words = (
        "detail",
        "view",
        "read",
        "board",
        "notice",
        "quest",
        "grade",
        "\uc0c1\uc138",
        "\ubcf4\uae30",
        "\uc81c\ubaa9",
    )
    if any(word in hint for word in detail_words) or any(word in text_hint for word in detail_words):
        return True
    if key == "notice" and len(text.strip()) >= 4:
        return True
    return False


def find_detail_link_candidates(analysis: dict[str, Any], base_url: str, key: str) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    current_path = urlparse(analysis.get("current_url") or base_url).path

    for link in analysis.get("links", []):
        href = link.get("href") or ""
        text = compact_text(link.get("text") or "", 300)
        if not href or href.startswith("javascript:") or href.startswith("#"):
            continue
        absolute = urljoin(base_url, href)
        if not same_domain(absolute, base_url):
            continue
        parsed = urlparse(absolute)
        if parsed.path == current_path and not parsed.query:
            continue
        hint = f"{parsed.path}?{parsed.query}".lower()
        looks_like_file = any(token in hint for token in ("download", ".pdf", ".hwp", ".doc", ".xls", ".zip"))
        if looks_like_file:
            continue
        if not looks_like_detail_candidate(text, hint, key):
            continue
        if absolute in seen:
            continue
        seen.add(absolute)
        candidates.append({"title": text, "url": absolute, "mode": "goto"})
        if len(candidates) >= MAX_DETAIL_PAGES:
            break

    if candidates:
        return candidates

    for target in analysis.get("possible_click_targets", []):
        text = compact_text(target.get("text") or "", 300)
        resolved_url = extract_url_from_target(target, base_url)
        hint = resolved_url.lower() if resolved_url else f"{target.get('onclick', '')} {target.get('class_name', '')}".lower()
        if not looks_like_detail_candidate(text, hint, key):
            continue
        if resolved_url:
            if not same_domain(resolved_url, base_url) or resolved_url in seen:
                continue
            seen.add(resolved_url)
            candidates.append({"title": text, "url": resolved_url, "mode": "goto"})
        else:
            click_index = target.get("index")
            click_key = f"click:{click_index}:{text}"
            if click_key in seen:
                continue
            seen.add(click_key)
            candidates.append({"title": text, "url": "", "mode": "click", "click_index": click_index})
        if len(candidates) >= MAX_DETAIL_PAGES:
            return candidates

    for table in analysis.get("tables", []):
        for row in table.get("rows", []):
            title = next((cell for cell in row.get("cells", []) if cell), "")
            for link in row.get("links", []):
                href = link.get("href") or ""
                if not href or href.startswith("javascript:") or href.startswith("#"):
                    continue
                absolute = urljoin(base_url, href)
                if same_domain(absolute, base_url) and absolute not in seen:
                    candidates.append({"title": link.get("text") or title, "url": absolute, "mode": "goto"})
                    seen.add(absolute)
                    if len(candidates) >= MAX_DETAIL_PAGES:
                        return candidates
    return candidates


def detail_entry_from_analysis(title: str, list_url: str, detail_url: str, analysis: dict[str, Any]) -> dict[str, Any]:
    content = analysis.get("visible_text") or "\n".join(analysis.get("text_blocks", []))
    return {
        "title": title or analysis.get("title", ""),
        "list_url": list_url,
        "detail_url": detail_url,
        "content": compact_text(content),
        "images": analysis.get("images", []),
        "links": analysis.get("links", []),
        "tables": analysis.get("tables", []),
    }


def analyze_detail_page_known(page: Page, key: str, debug_log: dict[str, Any]) -> dict[str, Any]:
    try:
        root = page.locator(".board-wrap, .board-view, .view-wrap, .content, .section").first
        if root.count() == 0:
            root = page.locator("body").first
        title = locator_text(page.locator(".board-view .title, .view-title, .content-title, h2, h3, table.default-tbl th, table.default-tbl .link"))
        return {
            "title": title or locator_text(page.locator("title")),
            "content": locator_text(root, timeout_ms=3_000),
            "images": collect_images_from_locator(root),
            "attached_links": collect_links_from_locator(root),
        }
    except Exception as exc:
        append_error(debug_log, key, "analyze_detail_page_known", exc)
        return {}


def extract_notice_rows_known(page: Page, key: str, debug_log: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        row_locator = page.locator("table.default-tbl tbody tr")
        for index in range(row_locator.count()):
            row = row_locator.nth(index)
            link = row.locator("td.link a[onclick*='fnDetail']").first
            title = locator_text(link)
            onclick = locator_attr(link, "onclick")
            seq_match = re.search(r"fnDetail\(['\"]?([^'\")]+)['\"]?\)", onclick)
            if not title or not seq_match:
                continue
            rows.append(
                {
                    "index": index,
                    "title": title,
                    "date": locator_text(row.locator("td.date")),
                    "number": locator_text(row.locator("td.num")),
                    "onclick": onclick,
                    "brd_itm_seq": seq_match.group(1),
                }
            )
        return rows
    except Exception as exc:
        append_error(debug_log, key, "extract_notice_rows_known", exc)
        return []


def extract_notice_known(
    page: Page,
    list_url: str,
    login_url: str,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    key = "notice"
    debug_print(f"target={key} extractor=extract_notice_known started")
    debug_selector_count(page, key, "table.default-tbl tbody tr", debug_log)
    debug_selector_count(page, key, "table.default-tbl td.link a[onclick*='fnDetail']", debug_log)
    rows = extract_notice_rows_known(page, key, debug_log)
    if not rows:
        reason = "selector table.default-tbl td.link a[onclick*=fnDetail] returned no rows"
        debug_print(f"target={key} entering fallback because {reason}")
        debug_log[key]["fallback_used"] = True
        debug_log[key]["fallback_reason"] = reason
        return extract_notice(page, list_url, login_url, timeout_ms, debug_log)

    entries: list[dict[str, Any]] = []
    for row in rows[:MAX_DETAIL_PAGES]:
        try:
            page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
            wait_for_page(page, timeout_ms)
            selector = f"table.default-tbl td.link a[onclick*=\"{row['brd_itm_seq']}\"]"
            record_debug_list(debug_log, key, "clicked_elements", {"selector": selector, "title": row["title"]})
            page.locator(selector).first.click(timeout=3_000)
            wait_for_page(page, timeout_ms)
            page.wait_for_timeout(700)
            detail_url = page.url
            record_debug_list(debug_log, key, "detail_urls", detail_url)
            ok, reason = evaluate_page(page, login_url)
            if not ok:
                append_error(debug_log, key, "notice_detail_evaluate", f"{row['title']}: {reason}")
                continue
            detail = analyze_detail_page_known(page, key, debug_log)
            entries.append(
                {
                    "title": detail.get("title") or row["title"],
                    "list_url": list_url,
                    "detail_url": detail_url,
                    "content": detail.get("content", ""),
                    "images": detail.get("images", []),
                    "attached_links": detail.get("attached_links", []),
                    "date": row.get("date", ""),
                    "brd_itm_seq": row.get("brd_itm_seq", ""),
                }
            )
            record_debug_list(debug_log, key, "extracted_entry_titles", row["title"])
        except Exception as exc:
            append_error(debug_log, key, "notice_detail_click_extract", exc)
            entries.append(
                {
                    "title": row["title"],
                    "list_url": list_url,
                    "detail_url": "",
                    "content": "",
                    "images": [],
                    "attached_links": [],
                    "date": row.get("date", ""),
                    "brd_itm_seq": row.get("brd_itm_seq", ""),
                    "reason": "detail_click_failed",
                }
            )

    try:
        page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
        wait_for_page(page, timeout_ms)
    except Exception as exc:
        append_error(debug_log, key, "notice_return_to_list", exc)

    reason = "selector_notice_entries" if entries else "selector_notice_no_entries"
    debug_print(f"target={key} entries_count={len(entries)} reason={reason}")
    return {"entries": entries}, len(entries), reason


def extract_details(
    page: Page,
    key: str,
    list_url: str,
    candidates: list[dict[str, str]],
    login_url: str,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for index, candidate in enumerate(candidates[:MAX_DETAIL_PAGES], start=1):
        detail_url = candidate.get("url", "")
        try:
            response = None
            if candidate.get("mode") == "click":
                page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
                wait_for_page(page, timeout_ms)
                click_index = int(candidate.get("click_index", 0))
                locator = page.locator(CLICK_TARGET_SELECTOR).nth(click_index)
                record_debug_list(
                    debug_log,
                    key,
                    "clicked_elements",
                    {"index": click_index, "title": candidate.get("title", ""), "mode": "detail_click"},
                )
                locator.click(timeout=3_000)
                page.wait_for_timeout(800)
                detail_url = page.url
            else:
                response = page.goto(detail_url, wait_until="domcontentloaded", timeout=timeout_ms)
                record_debug_list(debug_log, key, "detail_urls", detail_url)
            wait_for_page(page, timeout_ms)
            ok, reason = evaluate_page(page, login_url)
            if not ok:
                append_error(debug_log, key, f"detail[{index}] evaluate_page", f"{detail_url}: {reason}")
                continue
            detail_analysis = analyze_page(page, key, debug_log)
            entries.append(
                detail_entry_from_analysis(candidate.get("title", ""), list_url, detail_url, detail_analysis)
            )
            record_debug_list(debug_log, key, "extracted_entry_titles", candidate.get("title", "") or detail_analysis.get("title", ""))
            if response is None and candidate.get("mode") != "click":
                append_error(debug_log, key, f"detail[{index}] response", f"{detail_url}: no response object")
        except Exception as exc:
            append_error(debug_log, key, f"detail[{index}] goto/extract", exc)
            continue
    try:
        page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
        wait_for_page(page, timeout_ms)
    except Exception as exc:
        append_error(debug_log, key, "return_to_list", exc)
    return entries


def is_priority_academic_target(target: dict[str, Any]) -> bool:
    text = target.get("text") or ""
    return any(word in text for word in ACADEMIC_PRIORITY_WORDS)


def target_sort_key(target: dict[str, Any]) -> tuple[int, int]:
    priority = 0 if is_priority_academic_target(target) else 1
    return priority, int(target.get("index", 9999))


def extract_academic_rules(
    page: Page,
    key: str,
    outputs_dir: Path,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_academic_rules started")
    known = extract_academic_rules_known(page, key, outputs_dir, timeout_ms, debug_log)
    if known[1] >= 1:
        return known
    debug_print(f"target={key} entering fallback because selector_academic_rule_entries count={known[1]}")
    debug_log[key]["fallback_used"] = True
    debug_log[key]["fallback_reason"] = f"selector_academic_rule_entries count={known[1]}"

    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_titles: set[str] = set()

    analysis = analyze_page(page, key, debug_log)
    all_targets = analysis.get("possible_click_targets", [])
    priority_targets = [target for target in all_targets if is_priority_academic_target(target)]
    targets = sorted(priority_targets or all_targets, key=target_sort_key)
    click_count = min(len(targets), MAX_ACADEMIC_CLICKS)

    for target in targets[:click_count]:
        selector_index = int(target.get("index", 0))
        title = compact_text(target.get("text") or f"item_{selector_index + 1}", 300)
        if title in seen_titles:
            continue
        seen_titles.add(title)

        try:
            locator = page.locator(CLICK_TARGET_SELECTOR).nth(selector_index)
            if not locator.is_visible(timeout=1_000):
                continue

            before_len = len(page.locator("body").inner_text(timeout=3_000))
            expanded = (locator.get_attribute("aria-expanded") or "").lower() == "true"
            if not expanded:
                locator.click(timeout=3_000)
                page.wait_for_timeout(700)
                record_debug_list(
                    debug_log,
                    key,
                    "clicked_elements",
                    {"index": selector_index, "title": title, "mode": "accordion"},
                )
            after_len = len(page.locator("body").inner_text(timeout=3_000))

            context_analysis = analyze_click_context(page, key, selector_index, debug_log)
            after_analysis = analyze_page(page, key, debug_log) if not context_analysis.get("content") else {}
            content = context_analysis.get("content") or after_analysis.get("visible_text", "")
            entries.append(
                {
                    "title": title,
                    "content": content,
                    "tables": context_analysis.get("tables", []) or after_analysis.get("tables", []),
                    "images": context_analysis.get("images", []) or after_analysis.get("images", []),
                    "links": context_analysis.get("links", []) or after_analysis.get("links", []),
                    "text_blocks": context_analysis.get("text_blocks", []),
                    "expanded_text_length_delta": after_len - before_len,
                }
            )
            record_debug_list(debug_log, key, "extracted_entry_titles", title)
        except AttributeError as exc:
            message = f"{title}: AttributeError at academic click/extract"
            errors.append(message)
            append_error(debug_log, key, message, exc)
            continue
        except Exception as exc:
            message = f"{title}: click_or_extract"
            errors.append(f"{message}:{exc.__class__.__name__}")
            append_error(debug_log, key, message, exc)
            continue

    if not entries:
        fallback = analyze_page(page, key, debug_log)
        entries = fallback_entries(fallback)
        if entries:
            errors.append("accordion_fallback_text")
            debug_log[key]["fallback_used"] = True

    try:
        save_artifacts(page, outputs_dir, "academic_rule_expanded")
    except Exception as exc:
        append_error(debug_log, key, "save expanded academic artifacts", exc)

    reason = "; ".join(errors)
    return {"entries": entries}, len(entries), reason


def extract_academic_rules_known(
    page: Page,
    key: str,
    outputs_dir: Path,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_academic_rules_known started")
    debug_selector_count(page, key, "table.accordian-list.no-script-rule.each-script tbody tr:not(.reply)", debug_log)
    debug_selector_count(page, key, "table.accordian-list a.faq-title", debug_log)
    debug_selector_count(page, key, "table.accordian-list tr.reply .faq-desc", debug_log)
    entries: list[dict[str, Any]] = []
    try:
        titles = page.locator("table.accordian-list a.faq-title")
        descs = page.locator("table.accordian-list tr.reply .faq-desc")
        for index in range(min(titles.count(), descs.count())):
            title = locator_text(titles.nth(index))
            desc = descs.nth(index)
            if not title:
                continue
            entries.append(
                {
                    "index": index,
                    "title": title,
                    "content": locator_text(desc, timeout_ms=2_000),
                    "tables": [],
                    "images": collect_images_from_locator(desc),
                    "links": collect_links_from_locator(desc),
                }
            )
    except Exception as exc:
        append_error(debug_log, key, "extract_academic_rules_known locator", exc)
        return {"entries": []}, 0, "academic_known_selector_failed"
    clicked = 0
    for index, entry in enumerate(entries[:MAX_ACADEMIC_CLICKS]):
        try:
            locator = page.locator("table.accordian-list.no-script-rule.each-script a.faq-title").nth(index)
            if locator.is_visible(timeout=1_000):
                locator.click(timeout=3_000)
                page.wait_for_timeout(600)
                clicked += 1
                record_debug_list(
                    debug_log,
                    key,
                    "clicked_elements",
                    {"selector": "table.accordian-list a.faq-title", "index": index, "title": entry.get("title", "")},
                )
        except Exception as exc:
            append_error(debug_log, key, "academic_known_click", exc)
            continue

    for entry in entries:
        record_debug_list(debug_log, key, "extracted_entry_titles", entry.get("title", ""))

    try:
        save_artifacts(page, outputs_dir, "academic_rule_expanded")
    except Exception as exc:
        append_error(debug_log, key, "save expanded academic artifacts", exc)

    reason = "selector_academic_rule_entries" if entries else "academic_known_selector_no_entries"
    if clicked == 0 and entries:
        append_error(debug_log, key, "academic_known_click", "entries extracted from HTML but click count was 0")
    debug_print(f"target={key} entries_count={len(entries)} reason={reason}")
    return {"entries": entries}, len(entries), reason


def extract_notice(
    page: Page,
    list_url: str,
    login_url: str,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    key = "notice"
    debug_print(f"target={key} extractor=extract_notice fallback_path started")
    analysis = analyze_page(page, key, debug_log)
    candidates = find_detail_link_candidates(analysis, list_url, key)
    debug_log[key]["detail_urls"] = [candidate.get("url") or f"click:{candidate.get('click_index')}" for candidate in candidates]
    entries: list[dict[str, Any]] = []
    reason = ""

    if candidates:
        entries = extract_details(page, key, list_url, candidates, login_url, timeout_ms, debug_log)
        if len(entries) < len(candidates):
            reason = "some_detail_pages_failed"

    if not entries:
        entries = table_rows_to_entries(analysis, list_url) or structured_blocks_to_entries(analysis, list_url)
        if not entries:
            debug_print(f"target={key} entering fallback because detail/table/structured extraction produced 0 entries")
            entries = fallback_entries(analysis)
            reason = reason or "detail_fallback_list_data"
            debug_log[key]["fallback_used"] = True
            debug_log[key]["fallback_reason"] = "detail/table/structured extraction produced 0 entries"
        else:
            reason = reason or "list_entries_without_detail"

    normalized = []
    for entry in entries:
        title = entry.get("title", "")
        if title:
            record_debug_list(debug_log, key, "extracted_entry_titles", title)
        normalized.append(
            {
                "title": title,
                "list_url": entry.get("list_url", list_url),
                "detail_url": entry.get("detail_url", ""),
                "content": entry.get("content", "") or compact_text(" ".join(entry.get("cells", []))),
                "images": entry.get("images", []),
                "attached_links": entry.get("links", []),
            }
        )
    debug_print(f"target={key} entries_count={len(normalized)} reason={reason}")
    return {"entries": normalized}, len(normalized), reason


def extract_table_text_or_details(
    page: Page,
    key: str,
    list_url: str,
    login_url: str,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_table_text_or_details started")
    if key == "quest_evaluation":
        known = extract_quest_evaluation_known(page, key, debug_log)
        if known[1] >= 1:
            return known
        debug_print(f"target={key} entering fallback because selector_quest_entries count={known[1]}")
        debug_log[key]["fallback_used"] = True
        debug_log[key]["fallback_reason"] = f"selector_quest_entries count={known[1]}"
    if key == "grade_status":
        known = extract_grade_status_known(page, key, debug_log)
        if known[1] >= 1:
            return known
        debug_print(f"target={key} entering fallback because selector_grade_entries count={known[1]}")
        debug_log[key]["fallback_used"] = True
        debug_log[key]["fallback_reason"] = f"selector_grade_entries count={known[1]}"

    analysis = analyze_page(page, key, debug_log)
    candidates = find_detail_link_candidates(analysis, list_url, key)
    detail_entries = extract_details(page, key, list_url, candidates, login_url, timeout_ms, debug_log) if candidates else []

    reason = ""
    if key == "grade_status":
        tables = analysis.get("tables", [])
        structured_entries = structured_blocks_to_entries(analysis, list_url)
        payload: dict[str, Any] = {"tables": tables, "entries": structured_entries}
        if detail_entries:
            payload["details"] = detail_entries
        if not tables:
            payload["text_blocks"] = analysis.get("text_blocks") or ([analysis["visible_text"]] if analysis.get("visible_text") else [])
            payload["links"] = analysis.get("links", [])
            payload["images"] = analysis.get("images", [])
            if not structured_entries:
                debug_print(f"target={key} entering fallback because no tables and no structured_entries")
                reason = "no_table_fallback_text"
                debug_log[key]["fallback_used"] = True
                debug_log[key]["fallback_reason"] = "no tables and no structured_entries"
        count = len(tables) or len(structured_entries) or len(payload.get("text_blocks", [])) or len(detail_entries)
        for entry in structured_entries[:40]:
            record_debug_list(debug_log, key, "extracted_entry_titles", entry.get("title", ""))
        debug_print(f"target={key} entries_count={count} reason={reason}")
        return payload, count, reason

    entries = table_rows_to_entries(analysis, list_url)
    if detail_entries:
        entries.extend(detail_entries)
    if not entries:
        entries = structured_blocks_to_entries(analysis, list_url)
    if not entries:
        debug_print(f"target={key} entering fallback because no table/detail/structured entries")
        entries = fallback_entries(analysis)
        reason = "no_table_fallback_text"
        debug_log[key]["fallback_used"] = True
        debug_log[key]["fallback_reason"] = "no table/detail/structured entries"
    for entry in entries[:40]:
        record_debug_list(debug_log, key, "extracted_entry_titles", entry.get("title", "") or entry.get("content", "")[:80])
    debug_print(f"target={key} entries_count={len(entries)} reason={reason}")
    return {"entries": entries}, len(entries), reason


def extract_quest_evaluation_known(
    page: Page,
    key: str,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_quest_evaluation_known started")
    debug_selector_count(page, key, "li .mql-infor", debug_log)
    debug_selector_count(page, key, "li:has(.mql-infor)", debug_log)
    debug_selector_count(page, key, ".mql-tt .tit", debug_log)
    entries: list[dict[str, Any]] = []
    try:
        rows = page.locator("li:has(.mql-infor)")
        for index in range(rows.count()):
            row = rows.nth(index)
            detail = row.locator(".mql-tt .tit a[onclick*='fnDetail']").first
            onclick = locator_attr(detail, "onclick")
            seq_match = re.search(r"fnDetail\(['\"]?([^'\",)]+)['\"]?\s*,\s*['\"]?([^'\")]+)['\"]?\)", onclick)
            entries.append(
                {
                    "index": index,
                    "category": locator_text(row.locator(".quest-cate-q, .quest-cate-t")),
                    "state": locator_text(row.locator("[class*='icon-circle-state']")),
                    "title": locator_text(row.locator(".mql-tt .tit")),
                    "period": locator_text(row.locator(".mql-tt .txt")),
                    "point_label": locator_text(row.locator(".mql-point dt")),
                    "point": locator_text(row.locator(".mql-point dd")),
                    "result": locator_text(row.locator(".result-pass, .result-fail")),
                    "score": locator_text(row.locator(".txt-score")),
                    "status_text": locator_text(row.locator(".txt-mql")),
                    "task_seq": seq_match.group(1) if seq_match else "",
                    "tp_clfc_cd": seq_match.group(2) if seq_match else "",
                    "content": locator_text(row, timeout_ms=2_000),
                }
            )
    except Exception as exc:
        append_error(debug_log, key, "extract_quest_evaluation_known locator", exc)
        return {"entries": []}, 0, "quest_known_selector_failed"
    entries = [entry for entry in entries if entry.get("title") or entry.get("content")]
    for entry in entries[:40]:
        record_debug_list(debug_log, key, "extracted_entry_titles", entry.get("title", ""))
    reason = "selector_quest_entries" if entries else "quest_current_screen_no_display_rows"
    debug_print(f"target={key} entries_count={len(entries)} reason={reason}")
    return {"entries": entries}, len(entries), reason


def extract_grade_status_known(
    page: Page,
    key: str,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_grade_status_known started")
    debug_selector_count(page, key, ".evaluation-list-table table tbody tr", debug_log)
    debug_selector_count(page, key, ".section-header-wrap", debug_log)
    debug_selector_count(page, key, ".evaluation-list-table td.t-left p", debug_log)
    sections: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []
    try:
        tables = page.locator(".evaluation-list-table table")
        headers = page.locator(".section-header-wrap")
        for table_index in range(tables.count()):
            header = headers.nth(table_index) if table_index < headers.count() else page.locator("body").first
            section_title = locator_text(header.locator("h3")) or locator_text(header)
            section_summary = locator_text(header.locator(".total-num"))
            rows_data: list[dict[str, Any]] = []
            rows = tables.nth(table_index).locator("tbody tr")
            for row_index in range(rows.count()):
                row = rows.nth(row_index)
                cells = [locator_text(row.locator("td").nth(i)) for i in range(row.locator("td").count())]
                entry = {
                    "section_title": section_title,
                    "section_summary": section_summary,
                    "type": cells[0] if len(cells) > 0 else "",
                    "title": locator_text(row.locator("td.t-left p")),
                    "period": locator_text(row.locator("td.t-left em")),
                    "score": cells[2] if len(cells) > 2 else "",
                    "self_evaluation_score": cells[3] if len(cells) > 3 else "",
                    "cells": cells,
                }
                if entry["title"] or any(cells):
                    rows_data.append(entry)
                    entries.append(entry)
            sections.append(
                {
                    "section_title": section_title,
                    "summary": section_summary,
                    "rows": rows_data,
                }
            )
    except Exception as exc:
        append_error(debug_log, key, "extract_grade_status_known locator", exc)
        return {"tables": [], "entries": []}, 0, "grade_known_selector_failed"
    for entry in entries[:40]:
        record_debug_list(debug_log, key, "extracted_entry_titles", entry.get("title", ""))
    reason = "selector_grade_entries" if entries else "grade_current_screen_no_display_rows"
    debug_print(f"target={key} entries_count={len(entries)} reason={reason}")
    return {"sections": sections, "entries": entries}, len(entries), reason


def make_requested_data() -> dict[str, Any]:
    return {
        "notices": {"entries": []},
        "academic_rules": {"entries": []},
        "quest_evaluations": {"entries": []},
        "score_results": {"tables": []},
    }


def make_summary() -> dict[str, dict[str, Any]]:
    return {key: {"success": False, "count": 0, "reason": "not_checked"} for key in CHECK_TARGETS}


def make_debug_log() -> dict[str, dict[str, Any]]:
    return {
        key: {
            "page_type_guess": "not_checked",
            "link_count": 0,
            "table_count": 0,
            "image_count": 0,
            "button_count": 0,
            "click_target_count": 0,
            "structured_block_count": 0,
            "selector_candidates": [],
            "clicked_elements": [],
            "extracted_entry_titles": [],
            "detail_urls": [],
            "fallback_used": False,
            "fallback_reason": "",
            "selector_runtime_counts": [],
            "html_analysis": {
                "row_selectors_found": [],
                "title_selectors_found": [],
                "accordion_selectors_found": [],
                "onclick_patterns": [],
                "iframe_count": 0,
                "data_present_in_html": False,
            },
            "errors": [],
        }
        for key in CHECK_TARGETS
    }


def extract_for_target(
    page: Page,
    key: str,
    target_url: str,
    login_url: str,
    outputs_dir: Path,
    timeout_ms: int,
    debug_log: dict[str, Any],
) -> tuple[dict[str, Any], int, str]:
    debug_print(f"target={key} extractor=extract_for_target dispatcher started")
    debug_print(f"target={key} dispatcher_key_match={key in CHECK_TARGETS}")
    analysis = analyze_page(page, key, debug_log)
    page_type = guess_page_type(key, analysis)
    update_debug_counts(debug_log, key, analysis, page_type)
    update_html_analysis(page, key, debug_log)
    debug_log[key]["known_selectors"] = KNOWN_SELECTOR_ANALYSIS.get(key, {})

    if key == "notice":
        return extract_notice_known(page, target_url, login_url, timeout_ms, debug_log)
    if key == "academic_rule":
        return extract_academic_rules(page, key, outputs_dir, timeout_ms, debug_log)
    return extract_table_text_or_details(page, key, target_url, login_url, timeout_ms, debug_log)


def check_and_extract_target(
    page: Page,
    key: str,
    target_url: str,
    login_url: str,
    outputs_dir: Path,
    timeout_ms: int,
    requested_data: dict[str, Any],
    summary: dict[str, dict[str, Any]],
    debug_log: dict[str, Any],
) -> CheckResult:
    response_status = "n/a"

    try:
        response = page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
        if response is not None:
            response_status = str(response.status)
        wait_for_page(page, timeout_ms)
    except Exception as exc:
        reason = f"navigation_exception:{exc.__class__.__name__}"
        append_error(debug_log, key, "page.goto", exc)
        summary[key] = {"success": False, "count": 0, "reason": reason}
        return CheckResult(key, target_url, page.url if not page.is_closed() else "n/a", response_status, False, reason)

    try:
        success, reason = evaluate_page(page, login_url)
    except Exception as exc:
        success = False
        reason = f"evaluate_exception:{exc.__class__.__name__}"
        append_error(debug_log, key, "evaluate_page", exc)

    html_path: Path | None = None
    screenshot_path: Path | None = None
    try:
        html_path, screenshot_path = save_artifacts(page, outputs_dir, key)
    except Exception as exc:
        append_error(debug_log, key, "save_artifacts", exc)

    count = 0
    final_reason = reason
    if success:
        try:
            extracted, count, extract_reason = extract_for_target(
                page, key, target_url, login_url, outputs_dir, timeout_ms, debug_log
            )
            requested_data[DATA_KEYS[key]] = extracted
            final_reason = extract_reason
            summary[key] = {"success": True, "count": count, "reason": extract_reason}
            debug_print(f"target={key} final_count={count} final_reason={extract_reason}")
        except AttributeError as exc:
            final_reason = f"extract_exception:AttributeError"
            append_error(debug_log, key, "extract_for_target AttributeError", exc)
            summary[key] = {"success": False, "count": 0, "reason": final_reason}
            debug_print(f"target={key} final_count=0 final_reason={final_reason}")
            success = False
        except Exception as exc:
            final_reason = f"extract_exception:{exc.__class__.__name__}"
            append_error(debug_log, key, "extract_for_target", exc)
            summary[key] = {"success": False, "count": 0, "reason": final_reason}
            debug_print(f"target={key} final_count=0 final_reason={final_reason}")
            success = False
    else:
        summary[key] = {"success": False, "count": 0, "reason": reason}
        debug_print(f"target={key} final_count=0 final_reason={reason}")

    return CheckResult(
        key=key,
        url=target_url,
        final_url=page.url,
        status=response_status,
        success=success,
        reason=final_reason,
        count=count,
        html_path=html_path,
        screenshot_path=screenshot_path,
    )


def print_results(results: Iterable[CheckResult]) -> None:
    rows = [
        (
            result.key,
            "SUCCESS" if result.success else "FAIL",
            str(result.count),
            result.status,
            result.reason,
            result.final_url,
            str(result.html_path) if result.html_path else "-",
            str(result.screenshot_path) if result.screenshot_path else "-",
        )
        for result in results
    ]
    headers = ("target", "result", "count", "http", "reason", "final_url", "html", "screenshot")
    widths = [max(len(str(row[index])) for row in (headers, *rows)) for index in range(len(headers))]

    def render(row: tuple[str, ...]) -> str:
        return " | ".join(str(value).ljust(widths[index]) for index, value in enumerate(row))

    print()
    print(render(headers))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(render(row))
    print()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate SSAFY protected pages and extract minimized data using a manual login session."
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"default: {DEFAULT_BASE_URL}")
    parser.add_argument("--login-url", default=None, help=f"default: <base-url>{DEFAULT_LOGIN_PATH}")
    parser.add_argument("--outputs-dir", default="outputs", help="directory for JSON/HTML/screenshots")
    parser.add_argument("--timeout-ms", type=int, default=30_000, help="page navigation timeout")
    parser.add_argument(
        "--login-wait-seconds",
        type=int,
        default=120,
        help="fallback wait time when stdin is unavailable; log in manually before it expires",
    )
    parser.add_argument("--keep-open", action="store_true", help="keep the browser open after checks")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    base_url = args.base_url
    login_url = args.login_url or build_url(base_url, DEFAULT_LOGIN_PATH)
    outputs_dir = Path(args.outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    requested_data = make_requested_data()
    summary = make_summary()
    debug_log = make_debug_log()
    target_urls = {key: build_url(base_url, path) for key, path in CHECK_TARGETS.items()}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        print(f"Opening SSAFY login page: {login_url}")
        page.goto(login_url, wait_until="domcontentloaded", timeout=args.timeout_ms)
        print("Please log in directly in the opened browser window.")
        try:
            input("After login is complete, press Enter here to start validation and extraction...")
        except EOFError:
            print(
                f"stdin is unavailable; waiting {args.login_wait_seconds} seconds for manual login...",
                flush=True,
            )
            time.sleep(args.login_wait_seconds)

        results = [
            check_and_extract_target(
                page=page,
                key=key,
                target_url=target_url,
                login_url=login_url,
                outputs_dir=outputs_dir,
                timeout_ms=args.timeout_ms,
                requested_data=requested_data,
                summary=summary,
                debug_log=debug_log,
            )
            for key, target_url in target_urls.items()
        ]

        requested_data_path = outputs_dir / "requested_data.json"
        summary_path = outputs_dir / "summary.json"
        debug_log_path = outputs_dir / "debug_log.json"
        for key in CHECK_TARGETS:
            item = summary.get(key, {})
            debug_print(
                f"target={key} final_count={item.get('count', 0)} final_reason={item.get('reason', '')}"
            )
        write_json(requested_data_path, requested_data)
        write_json(summary_path, summary)
        write_json(debug_log_path, debug_log)

        print_results(results)
        print(f"Saved extracted data: {requested_data_path}")
        print(f"Saved summary: {summary_path}")
        print(f"Saved debug log: {debug_log_path}")

        all_success = all(result.success for result in results)
        if args.keep_open:
            input("Press Enter to close the browser...")

        context.close()
        browser.close()

    return 0 if all_success else 1


if __name__ == "__main__":
    raise SystemExit(main())
