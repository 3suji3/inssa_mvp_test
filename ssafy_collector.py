"""
Reusable SSAFY manual-login collector for the local MVP.

This is intentionally local-development only. For production, replace this
browser-in-server flow with a Chrome Extension or a local agent. The server never
receives or stores SSAFY ID/PASSWORD, cookies, or Playwright storage state.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from playwright.sync_api import sync_playwright

from ssafy_manual_login_check import (
    CHECK_TARGETS,
    DATA_KEYS,
    DEFAULT_BASE_URL,
    DEFAULT_LOGIN_PATH,
    build_url,
    check_and_extract_target,
    evaluate_page,
    make_debug_log,
    make_requested_data,
    make_summary,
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
