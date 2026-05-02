"""
Reusable SSAFY manual-login collector for the local MVP.

This is intentionally local-development only. For production, replace this
browser-in-server flow with a Chrome Extension or a local agent. The server never
receives or stores SSAFY ID/PASSWORD, cookies, or Playwright storage state.
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from playwright.sync_api import sync_playwright

import ssafy_manual_login_check as manual_collector
from ssafy_manual_login_check import (
    CHECK_TARGETS,
    DATA_KEYS,
    DEFAULT_BASE_URL,
    DEFAULT_LOGIN_PATH,
    analyze_detail_page_known,
    build_url,
    check_and_extract_target,
    compact_text,
    evaluate_page,
    extract_notice_rows_known,
    make_debug_log,
    make_requested_data,
    make_summary,
    record_debug_list,
    wait_for_page,
    write_json,
)


def start_login_browser(base_url: str = DEFAULT_BASE_URL) -> dict[str, Any]:
    playwright = sync_playwright().start()
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    login_url = build_url(base_url, DEFAULT_LOGIN_PATH)
    page.goto(login_url, wait_until="domcontentloaded", timeout=30_000)
    return {
        "session_id": str(uuid4()),
        "playwright": playwright,
        "browser": browser,
        "context": context,
        "page": page,
        "base_url": base_url,
        "login_url": login_url,
    }


def validate_login(page: Any, base_url: str = DEFAULT_BASE_URL, login_url: str | None = None) -> tuple[bool, str]:
    login_url = login_url or build_url(base_url, DEFAULT_LOGIN_PATH)
    notice_url = build_url(base_url, CHECK_TARGETS["notice"])
    page.goto(notice_url, wait_until="domcontentloaded", timeout=30_000)
    wait_for_page(page, 30_000)
    return evaluate_page(page, login_url)


def extract_ssafy_data(
    page: Any,
    base_url: str = DEFAULT_BASE_URL,
    outputs_dir: str | Path = "outputs",
    login_url: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    outputs_path = Path(outputs_dir)
    outputs_path.mkdir(parents=True, exist_ok=True)
    login_url = login_url or build_url(base_url, DEFAULT_LOGIN_PATH)

    requested_data = make_requested_data()
    summary = make_summary()
    debug_log = make_debug_log()

    for key, path in CHECK_TARGETS.items():
        target_url = build_url(base_url, path)
        check_and_extract_target(
            page=page,
            key=key,
            target_url=target_url,
            login_url=login_url,
            outputs_dir=outputs_path,
            timeout_ms=30_000,
            requested_data=requested_data,
            summary=summary,
            debug_log=debug_log,
        )

    save_requested_data(requested_data, summary, debug_log, outputs_path)
    return requested_data, summary, debug_log


def extract_ssafy_data_incremental(
    page: Any,
    base_url: str = DEFAULT_BASE_URL,
    outputs_dir: str | Path = "outputs",
    login_url: str | None = None,
    *,
    existing_notice_ids: set[str] | None = None,
    collect_academic_rules: bool = True,
    force_rules: bool = False,
    sync_mode: str = "incremental",
    max_notice_pages: int = 3,
    max_notices: int = 30,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Collect only data that is expected to change often.

    Local MVP policy:
    - notices: full scans bounded pages; incremental stops after known rows
    - academic rules: collect once, unless force_rules=True
    - quest/grade: refresh on every sync
    """
    outputs_path = Path(outputs_dir)
    outputs_path.mkdir(parents=True, exist_ok=True)
    login_url = login_url or build_url(base_url, DEFAULT_LOGIN_PATH)

    requested_data = make_requested_data()
    summary = make_summary()
    debug_log = make_debug_log()
    existing_notice_ids = existing_notice_ids or set()

    notice_url = build_url(base_url, CHECK_TARGETS["notice"])
    notice_payload, notice_count, notice_reason = extract_new_notices(
        page=page,
        list_url=notice_url,
        login_url=login_url,
        outputs_dir=outputs_path,
        timeout_ms=30_000,
        debug_log=debug_log,
        existing_notice_ids=existing_notice_ids,
        sync_mode=sync_mode,
        max_pages=max_notice_pages,
        max_notices=max_notices,
    )
    requested_data[DATA_KEYS["notice"]] = notice_payload
    summary["notice"] = {"success": True, "count": notice_count, "reason": notice_reason}

    targets = ["quest_evaluation", "grade_status"]
    if collect_academic_rules or force_rules:
        targets.insert(0, "academic_rule")
    else:
        summary["academic_rule"] = {"success": True, "count": 0, "reason": "skipped_existing_rules"}
        debug_log["academic_rule"]["sync_policy"] = "skipped because Rule rows already exist"

    for key in targets:
        target_url = build_url(base_url, CHECK_TARGETS[key])
        check_and_extract_target(
            page=page,
            key=key,
            target_url=target_url,
            login_url=login_url,
            outputs_dir=outputs_path,
            timeout_ms=30_000,
            requested_data=requested_data,
            summary=summary,
            debug_log=debug_log,
        )

    save_requested_data(requested_data, summary, debug_log, outputs_path)
    return requested_data, summary, debug_log


def extract_new_notices(
    *,
    page: Any,
    list_url: str,
    login_url: str,
    outputs_dir: Path,
    timeout_ms: int,
    debug_log: dict[str, Any],
    existing_notice_ids: set[str],
    sync_mode: str,
    max_pages: int,
    max_notices: int,
) -> tuple[dict[str, Any], int, str]:
    key = "notice"
    rows, pagination = collect_notice_rows(
        page,
        list_url,
        timeout_ms,
        debug_log,
        existing_notice_ids=existing_notice_ids,
        sync_mode=sync_mode,
        max_pages=max_pages,
        max_notices=max_notices,
    )
    debug_log[key]["sync_policy"] = {
        "mode": sync_mode,
        "max_pages": max_pages,
        "max_notices": max_notices,
        "known_notice_keys": len(existing_notice_ids),
        "rows_checked": len(rows),
    }
    debug_log["notice_pagination"] = pagination
    if not rows:
        return {"entries": []}, 0, "notice_list_empty_or_selector_failed"

    entries: list[dict[str, Any]] = []
    skipped = 0
    for row in rows[:max_notices]:
        unique_keys = notice_unique_keys(row)
        if sync_mode != "full" and unique_keys & existing_notice_ids:
            skipped += 1
            continue
        try:
            page.goto(row.get("list_url") or list_url, wait_until="domcontentloaded", timeout=timeout_ms)
            wait_for_page(page, timeout_ms)
            selector = f"table.default-tbl td.link a[onclick*=\"{row['brd_itm_seq']}\"]"
            record_debug_list(debug_log, key, "clicked_elements", {"selector": selector, "title": row.get("title", "")})
            page.locator(selector).first.click(timeout=3_000)
            wait_for_page(page, timeout_ms)
            page.wait_for_timeout(500)
            detail_url = page.url
            record_debug_list(debug_log, key, "detail_urls", detail_url)
            ok, reason = evaluate_page(page, login_url)
            if not ok:
                manual_collector.append_error(debug_log, key, "notice_detail_evaluate", f"{row.get('title', '')}: {reason}")
                continue
            detail = analyze_detail_page_known(page, key, debug_log)
            images = detail.get("images", [])
            entries.append(
                {
                    "title": detail.get("title") or row.get("title", ""),
                    "list_url": row.get("list_url") or list_url,
                    "detail_url": detail_url,
                    "content": detail.get("content", ""),
                    "images": images,
                    "attached_links": detail.get("attached_links", []),
                    "date": row.get("date", ""),
                    "brd_itm_seq": row.get("brd_itm_seq", ""),
                    "ocr_hook": mock_ocr_for_notice_images(images, detail.get("content", "")),
                }
            )
            record_debug_list(debug_log, key, "extracted_entry_titles", row.get("title", ""))
            polite_wait(page)
        except Exception as exc:
            manual_collector.append_error(debug_log, key, "notice_incremental_detail", exc)
            continue

    try:
        page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
        wait_for_page(page, timeout_ms)
        manual_collector.save_artifacts(page, outputs_dir, key)
    except Exception as exc:
        manual_collector.append_error(debug_log, key, "notice_incremental_return_or_artifacts", exc)

    reason = f"{sync_mode}_notice_entries checked={len(rows)} collected={len(entries)} skipped_existing={skipped}"
    return {"entries": entries}, len(entries), reason


def collect_notice_rows(
    page: Any,
    list_url: str,
    timeout_ms: int,
    debug_log: dict[str, Any],
    *,
    existing_notice_ids: set[str],
    sync_mode: str,
    max_pages: int,
    max_notices: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicate_count = 0
    stop_after_current_page = False
    pagination = {
        "mode": sync_mode,
        "visited_pages": [],
        "page_row_counts": {},
        "new_notice_count": 0,
        "duplicate_notice_count": 0,
        "stopped_reason": "",
    }
    for page_index in range(max_pages):
        try:
            if page_index == 0:
                page.goto(list_url, wait_until="domcontentloaded", timeout=timeout_ms)
                wait_for_page(page, timeout_ms)
                polite_wait(page)
            current_url = page.url
            page_no = page_index + 1
            page_rows = extract_notice_rows_known(page, "notice", debug_log)
            pagination["visited_pages"].append(page_no)
            pagination["page_row_counts"][str(page_no)] = len(page_rows)
            page_new_count = 0
            for row in page_rows:
                key = row.get("brd_itm_seq") or f"{row.get('title', '')}|{row.get('date', '')}"
                if not key or key in seen:
                    continue
                seen.add(key)
                row["list_url"] = current_url
                unique_keys = notice_unique_keys(row)
                is_duplicate = bool(unique_keys & existing_notice_ids)
                if is_duplicate:
                    duplicate_count += 1
                    if sync_mode == "incremental":
                        stop_after_current_page = True
                else:
                    page_new_count += 1
                rows.append(row)
                if len(rows) >= max_notices:
                    pagination["stopped_reason"] = "max_notices_reached"
                    pagination["new_notice_count"] = len(rows) - duplicate_count
                    pagination["duplicate_notice_count"] = duplicate_count
                    return rows, pagination
            if sync_mode == "incremental" and stop_after_current_page:
                pagination["stopped_reason"] = "known_notice_seen"
                break
            if page_index >= max_pages - 1:
                pagination["stopped_reason"] = "max_pages_reached"
                break
            if not move_to_next_notice_page(page, page_index + 2, list_url):
                pagination["stopped_reason"] = "next_page_not_found"
                break
            wait_for_page(page, timeout_ms)
            polite_wait(page)
        except Exception as exc:
            manual_collector.append_error(debug_log, "notice", f"notice_page[{page_index + 1}]", exc)
            pagination["stopped_reason"] = f"exception:{exc.__class__.__name__}"
            break
    if not pagination["stopped_reason"]:
        pagination["stopped_reason"] = "last_page_reached"
    pagination["new_notice_count"] = len(rows) - duplicate_count
    pagination["duplicate_notice_count"] = duplicate_count
    return rows, pagination


def move_to_next_notice_page(page: Any, next_page_number: int, list_url: str) -> bool:
    before_text = current_notice_table_text(page)
    try:
        anchors = page.locator("a[href], a[onclick]")
        wanted = str(next_page_number)
        for index in range(min(anchors.count(), 80)):
            anchor = anchors.nth(index)
            text = compact_text(anchor.inner_text(timeout=500), 40)
            if text != wanted:
                continue
            try:
                anchor.click(timeout=2_000)
                wait_for_notice_page_change(page, before_text)
                return True
            except Exception:
                break
        for label in ("다음", ">", "»", "Next", "next"):
            target = page.locator(f"a:has-text('{label}'), button:has-text('{label}')").first
            if target.count() and target.is_visible(timeout=500):
                try:
                    target.click(timeout=2_000)
                    wait_for_notice_page_change(page, before_text)
                    return True
                except Exception:
                    pass
    except Exception:
        pass
    if try_notice_js_page_move(page, next_page_number, before_text):
        return True
    return try_notice_url_page_move(page, list_url, next_page_number, before_text)


def try_notice_js_page_move(page: Any, next_page_number: int, before_text: str) -> bool:
    for fn_name in ("fnPage", "goPage", "movePage", "fnSearch"):
        try:
            result = page.evaluate(
                """([fnName, pageNo]) => {
                    if (typeof window[fnName] === 'function') {
                        window[fnName](pageNo);
                        return true;
                    }
                    return false;
                }""",
                [fn_name, next_page_number],
            )
            if result:
                wait_for_notice_page_change(page, before_text)
                return True
        except Exception:
            continue
    return False


def try_notice_url_page_move(page: Any, list_url: str, next_page_number: int, before_text: str) -> bool:
    separator = "&" if "?" in list_url else "?"
    for param in ("page", "pageNo", "pageIndex", "currentPage"):
        try:
            page.goto(f"{list_url}{separator}{param}={next_page_number}", wait_until="domcontentloaded", timeout=30_000)
            wait_for_notice_page_change(page, before_text)
            if current_notice_table_text(page) != before_text:
                return True
        except Exception:
            continue
    return False


def current_notice_table_text(page: Any) -> str:
    try:
        return compact_text(page.locator("table.default-tbl tbody").inner_text(timeout=1_000), 2_000)
    except Exception:
        return ""


def wait_for_notice_page_change(page: Any, before_text: str) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=3_000)
    except Exception:
        pass
    try:
        page.wait_for_function(
            """before => {
                const node = document.querySelector('table.default-tbl tbody');
                return node && node.innerText.trim() !== before.trim();
            }""",
            before_text,
            timeout=2_000,
        )
    except Exception:
        page.wait_for_timeout(500)


def polite_wait(page: Any) -> None:
    page.wait_for_timeout(random.randint(300, 500))


def notice_unique_keys(row: dict[str, Any]) -> set[str]:
    keys = set()
    if row.get("brd_itm_seq"):
        keys.add(str(row["brd_itm_seq"]))
    if row.get("detail_url"):
        keys.add(str(row["detail_url"]))
    title_date = f"{row.get('title', '')}|{row.get('date', '')}".strip("|")
    if title_date:
        keys.add(title_date)
    return keys


def mock_ocr_for_notice_images(images: list[dict[str, Any]], fallback_text: str = "") -> list[dict[str, str]]:
    """OCR hook placeholder. Replace with OCR API later; do not store credentials/cookies."""
    results = []
    for image in images or []:
        src = image.get("src", "")
        if not src:
            continue
        results.append(
            {
                "image_src": src,
                "text": compact_text(fallback_text, 1200),
                "engine": "mock",
            }
        )
    return results


def save_requested_data(
    requested_data: dict[str, Any],
    summary: dict[str, Any],
    debug_log: dict[str, Any],
    outputs_dir: str | Path = "outputs",
) -> None:
    outputs_path = Path(outputs_dir)
    write_json(outputs_path / "requested_data.json", requested_data)
    write_json(outputs_path / "summary.json", summary)
    write_json(outputs_path / "debug_log.json", debug_log)


def close_session(session: dict[str, Any]) -> None:
    for key in ("context", "browser"):
        try:
            session[key].close()
        except Exception:
            pass
    try:
        session["playwright"].stop()
    except Exception:
        pass
