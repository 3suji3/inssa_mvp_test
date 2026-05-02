from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .models import AIDocument, Evaluation, Notice, Rule, Schedule


def import_normalized_data(path: str | Path = "outputs/normalized_data.json", clear: bool = True) -> dict[str, int]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if clear:
        Schedule.objects.all().delete()
        Notice.objects.all().delete()
        Rule.objects.all().delete()
        Evaluation.objects.all().delete()
        AIDocument.objects.all().delete()

    counts = {
        "notices": import_notices(data.get("notices", [])),
        "rules": import_rules(data.get("rules", [])),
        "evaluations": import_evaluations(data.get("evaluations", [])),
        "schedules": import_schedules(data.get("calendar_candidates", [])),
        "ai_documents": import_documents(data.get("ai_documents", [])),
    }
    return counts


def import_notices(rows):
    for row in rows:
        Notice.objects.update_or_create(
            original_url=row.get("url", ""),
            title=row.get("title", "")[:255],
            defaults={"content": row.get("content", ""), "image_url": first_image(row.get("images", []))},
        )
    return len(rows)


def import_rules(rows):
    for row in rows:
        Rule.objects.update_or_create(
            title=row.get("title", "")[:255],
            defaults={"content": row.get("content", ""), "images_json": row.get("images", [])},
        )
    return len(rows)


def import_evaluations(rows):
    for row in rows:
        Evaluation.objects.update_or_create(
            title=row.get("title", "")[:255],
            period=row.get("period", ""),
            defaults={
                "category": row.get("category", ""),
                "state": row.get("state", ""),
                "content": row.get("content", ""),
                "score_masked": row.get("score") == "masked",
            },
        )
    return len(rows)


def import_schedules(rows):
    for row in rows:
        start_date, start_time = split_iso(row.get("start_date"))
        end_date, end_time = split_iso(row.get("end_date"))
        category = map_category(row.get("category", ""), row.get("title", ""))
        Schedule.objects.update_or_create(
            title=row.get("title", "")[:255],
            start_date=start_date,
            source_type=row.get("source_type", ""),
            defaults={
                "category": category,
                "end_date": end_date,
                "start_time": start_time,
                "end_time": end_time,
                "description": row.get("description", ""),
                "is_important": category in {Schedule.CATEGORY_MONTHLY, Schedule.CATEGORY_SUBJECT},
                "source_notice_title": row.get("source_title", "")[:255],
                "source_notice_url": row.get("source_url", ""),
                "confidence": row.get("confidence") or 0,
                "need_review": bool(row.get("need_review", True)),
            },
        )
    return len(rows)


def import_documents(rows):
    for row in rows:
        AIDocument.objects.update_or_create(
            source_type=row.get("source_type", ""),
            title=row.get("title", "")[:255],
            defaults={"content": row.get("content", ""), "url": row.get("url", ""), "images_json": row.get("images", [])},
        )
    return len(rows)


def first_image(images):
    return images[0].get("src", "") if images else ""


def split_iso(value):
    if not value:
        return None, None
    try:
        if "T" in value:
            parsed = datetime.fromisoformat(value)
            return parsed.date(), parsed.time().replace(second=0, microsecond=0)
        return datetime.fromisoformat(value).date(), None
    except ValueError:
        return None, None


def map_category(category: str, title: str):
    text = f"{category} {title}"
    if "월말" in text:
        return Schedule.CATEGORY_MONTHLY
    if "과목" in text or "평가" in text or "Quest" in text:
        return Schedule.CATEGORY_SUBJECT
    if "특강" in text:
        return Schedule.CATEGORY_SPECIAL
    if "신청" in text or "마감" in text:
        return Schedule.CATEGORY_APPLICATION
    if "프로젝트" in text:
        return Schedule.CATEGORY_PROJECT
    return Schedule.CATEGORY_PERSONAL
