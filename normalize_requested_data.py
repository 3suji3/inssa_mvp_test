"""
Normalize outputs/requested_data.json for MVP backend usage.

This script does not modify requested_data.json. It creates:
- outputs/normalized_data.json

Privacy/minimization rules:
- Remove sensitive URL query parameters such as _csrf.
- Do not expose raw scores from evaluations or grade status.
- Keep uncertain calendar dates as null and mark need_review=true.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


INPUT_PATH = Path("outputs/requested_data.json")
OUTPUT_PATH = Path("outputs/normalized_data.json")

SENSITIVE_QUERY_KEYS = {"_csrf", "csrf", "token", "session", "jsessionid"}
SCORE_KEYS = {"score", "self_evaluation_score", "result"}


def clean_text(value: Any, limit: int = 4000) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def sanitize_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in SENSITIVE_QUERY_KEYS
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def sanitize_images(images: list[dict[str, Any]]) -> list[dict[str, str]]:
    return [
        {
            "alt": clean_text(image.get("alt", ""), 300),
            "src": sanitize_url(str(image.get("src", ""))),
        }
        for image in images or []
        if image.get("src")
    ]


def parse_date_text(date_text: str) -> tuple[str | None, str | None, float, bool]:
    text = clean_text(date_text, 500)
    if not text:
        return None, None, 0.0, True

    full_range = re.search(
        r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?\s*~\s*"
        r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?",
        text,
    )
    if full_range:
        start = build_iso(full_range.group(1, 2, 3, 4, 5))
        end = build_iso(full_range.group(6, 7, 8, 9, 10))
        return start, end, 0.85, False

    same_year_range = re.search(
        r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?\s*~\s*"
        r"(\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?",
        text,
    )
    if same_year_range:
        year = same_year_range.group(1)
        start = build_iso(same_year_range.group(1, 2, 3, 4, 5))
        end = build_iso((year, *same_year_range.group(6, 7, 8, 9)))
        return start, end, 0.75, True

    single_date = re.search(r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?", text)
    if single_date:
        start = build_iso(single_date.group(1, 2, 3, 4, 5))
        return start, None, 0.55, True

    return None, None, 0.2, True


def build_iso(parts: tuple[str | None, ...]) -> str | None:
    year, month, day, hour, minute = parts
    try:
        if hour and minute:
            return datetime(int(year), int(month), int(day), int(hour), int(minute)).isoformat()
        return datetime(int(year), int(month), int(day)).date().isoformat()
    except (TypeError, ValueError):
        return None


def calendar_candidate(
    *,
    title: str,
    category: str,
    date_text: str,
    description: str,
    source_type: str,
    source_title: str,
    source_url: str,
) -> dict[str, Any]:
    start_date, end_date, confidence, need_review = parse_date_text(date_text)
    if not start_date:
        need_review = True
        confidence = min(confidence, 0.25)

    return {
        "title": clean_text(title, 300),
        "category": clean_text(category, 100),
        "date_text": clean_text(date_text, 500),
        "start_date": start_date,
        "end_date": end_date,
        "description": clean_text(description, 1200),
        "source_type": source_type,
        "source_title": clean_text(source_title, 300),
        "source_url": sanitize_url(source_url),
        "confidence": confidence,
        "need_review": need_review,
    }


def ai_document(source_type: str, title: str, content: str, url: str = "", images: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "source_type": source_type,
        "title": clean_text(title, 300),
        "content": clean_text(content, 6000),
        "url": sanitize_url(url),
        "images": sanitize_images(images or []),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }


def normalize_notice(entry: dict[str, Any]) -> dict[str, Any]:
    content = clean_text(entry.get("content", ""))
    title = derive_title(entry.get("title", ""), content)
    ocr_texts = [
        clean_text(item.get("text", ""), 1200)
        for item in entry.get("ocr_hook", [])
        if item.get("text")
    ]
    return {
        "title": title,
        "date": clean_text(entry.get("date", ""), 100),
        "content": content,
        "url": sanitize_url(entry.get("detail_url", "")),
        "images": sanitize_images(entry.get("images", [])),
        "external_id": clean_text(entry.get("brd_itm_seq", ""), 100),
        "ocr_text": clean_text(" ".join(ocr_texts), 2000),
    }


def derive_title(title: str, content: str) -> str:
    raw_title = clean_text(title, 300)
    if raw_title and "상세" not in raw_title and "怨듭" not in raw_title:
        return raw_title
    bracket = re.search(r"(\[[^\]]+\]\s*[^?]{2,120})", content)
    if bracket:
        return clean_text(bracket.group(1), 300)
    return raw_title or clean_text(content[:120], 300)


def normalize_rule(entry: dict[str, Any]) -> dict[str, Any]:
    title = re.sub(r"^\d+\s+\d+\.\s*", "", clean_text(entry.get("title", ""), 300))
    content = clean_text(entry.get("content", ""))
    if not content and entry.get("images"):
        content = "Rule content is image-based; see images."
    return {
        "title": title,
        "content": content,
        "images": sanitize_images(entry.get("images", [])),
        "links": [sanitize_url(link.get("href", "")) for link in entry.get("links", []) if link.get("href")],
    }


def normalize_evaluation(entry: dict[str, Any]) -> dict[str, Any]:
    date_text = clean_text(entry.get("period", ""))
    return {
        "title": clean_text(entry.get("title", ""), 300),
        "category": clean_text(entry.get("category", ""), 100),
        "state": clean_text(entry.get("state", ""), 100),
        "period": date_text,
        "point": "masked" if entry.get("point") else "",
        "score": "masked" if any(entry.get(key) for key in SCORE_KEYS) else "",
        "content": remove_score_fragments(clean_text(entry.get("content", ""), 1200)),
        "task_seq": "masked" if entry.get("task_seq") else "",
    }


def remove_score_fragments(text: str) -> str:
    text = re.sub(r"\b(PASS|FAIL)\b", "[result masked]", text, flags=re.IGNORECASE)
    text = re.sub(r"\b\d{1,3}\s*(?:점|P|pt|points?)\b", "[score masked]", text, flags=re.IGNORECASE)
    return clean_text(text, 1200)


def normalize_grade_entry(entry: dict[str, Any]) -> dict[str, Any]:
    minimized = {
        "section_title": clean_text(entry.get("section_title", ""), 200),
        "section_summary": clean_text(entry.get("section_summary", ""), 200),
        "type": clean_text(entry.get("type", ""), 100),
        "title": clean_text(entry.get("title", ""), 300),
        "period": clean_text(entry.get("period", ""), 300),
        "score": "masked" if entry.get("score") else "",
        "self_evaluation_score": "masked" if entry.get("self_evaluation_score") else "",
    }
    return minimized


def main() -> int:
    source = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    notices = [normalize_notice(entry) for entry in source.get("notices", {}).get("entries", [])]
    rules = [normalize_rule(entry) for entry in source.get("academic_rules", {}).get("entries", [])]
    evaluations = [
        normalize_evaluation(entry)
        for entry in source.get("quest_evaluations", {}).get("entries", [])
    ]
    grade_entries = [
        normalize_grade_entry(entry)
        for entry in source.get("score_results", {}).get("entries", [])
    ]
    evaluations.extend(
        {
            "title": grade.get("title", ""),
            "category": grade.get("section_title", "grade_status"),
            "state": "",
            "period": grade.get("period", ""),
            "point": "",
            "score": "masked" if grade.get("score") or grade.get("self_evaluation_score") else "",
            "content": clean_text(f"{grade.get('section_title', '')} {grade.get('type', '')} {grade.get('title', '')} {grade.get('period', '')}", 1200),
            "task_seq": "",
            "source_type": "grade_status",
        }
        for grade in grade_entries
    )

    calendar_candidates: list[dict[str, Any]] = []
    for notice in notices:
        notice_text = f"{notice.get('content', '')} {notice.get('ocr_text', '')}"
        if notice.get("date") or re.search(r"\d{4}[.-]\d{1,2}[.-]\d{1,2}", notice_text):
            calendar_candidates.append(
                calendar_candidate(
                    title=notice["title"],
                    category="notice",
                    date_text=notice.get("date") or notice_text,
                    description=notice_text,
                    source_type="notice",
                    source_title=notice["title"],
                    source_url=notice.get("url", ""),
                )
            )

    for evaluation in evaluations:
        if evaluation.get("period"):
            calendar_candidates.append(
                calendar_candidate(
                    title=evaluation["title"],
                    category=evaluation.get("category", "evaluation"),
                    date_text=evaluation["period"],
                    description=evaluation.get("content", ""),
                    source_type="evaluation",
                    source_title=evaluation["title"],
                    source_url="",
                )
            )

    for grade in grade_entries:
        if grade.get("period"):
            calendar_candidates.append(
                calendar_candidate(
                    title=grade["title"],
                    category=grade.get("section_title", "grade_status"),
                    date_text=grade["period"],
                    description=f"{grade.get('section_title', '')} {grade.get('type', '')}",
                    source_type="grade_status",
                    source_title=grade["title"],
                    source_url="",
                )
            )

    ai_documents = []
    ai_documents.extend(
        ai_document("notice", notice["title"], f"{notice['content']} {notice.get('ocr_text', '')}", notice.get("url", ""), notice.get("images", []))
        for notice in notices
        if notice.get("content") or notice.get("ocr_text") or notice.get("images")
    )
    ai_documents.extend(
        ai_document("academic_rule", rule["title"], rule["content"], images=rule.get("images", []))
        for rule in rules
        if rule.get("content") or rule.get("images")
    )
    ai_documents.extend(
        ai_document("evaluation", evaluation["title"], evaluation["content"])
        for evaluation in evaluations
        if evaluation.get("content")
    )

    normalized = {
        "notices": notices,
        "rules": rules,
        "evaluations": evaluations,
        "calendar_candidates": calendar_candidates,
        "ai_documents": ai_documents,
    }

    OUTPUT_PATH.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {OUTPUT_PATH}")
    print(
        "Counts: "
        f"notices={len(notices)}, rules={len(rules)}, evaluations={len(evaluations)}, "
        f"calendar_candidates={len(calendar_candidates)}, ai_documents={len(ai_documents)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
