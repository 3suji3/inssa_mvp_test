from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from django.utils import timezone

from .models import AIDocument, Evaluation, Notice, Rule, Schedule


def import_normalized_data(
    path: str | Path = "outputs/normalized_data.json",
    clear: bool = True,
    *,
    refresh_dynamic: bool = False,
    skip_existing_rules: bool = False,
    detailed: bool = False,
) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if clear:
        Schedule.objects.all().delete()
        Notice.objects.all().delete()
        Rule.objects.all().delete()
        Evaluation.objects.all().delete()
        AIDocument.objects.all().delete()

    stats = empty_stats()
    merge_stats(stats, import_notices(data.get("notices", [])), "notices")
    if skip_existing_rules and Rule.objects.exists():
        stats["skipped_rules"] = len(data.get("rules", []))
    else:
        merge_stats(stats, import_rules(data.get("rules", [])), "rules")
    merge_stats(stats, import_evaluations(data.get("evaluations", [])), "evaluations")
    merge_stats(stats, import_schedules(data.get("calendar_candidates", [])), "schedules")
    merge_stats(stats, import_documents(data.get("ai_documents", [])), "ai_documents")

    if detailed:
        stats["totals"] = current_totals()
        return stats

    return {
        "notices": stats["new_notices"] + stats["updated_notices"] + stats["skipped_notices"],
        "rules": stats["new_rules"] + stats["updated_rules"] + stats["skipped_rules"],
        "evaluations": stats["new_evaluations"] + stats["updated_evaluations"] + stats["skipped_evaluations"],
        "schedules": stats["new_schedules"] + stats["updated_schedules"] + stats["skipped_schedules"],
        "ai_documents": stats["new_ai_documents"] + stats["updated_ai_documents"] + stats["skipped_ai_documents"],
    }


def empty_stats() -> dict[str, int]:
    return {
        "new_notices": 0,
        "updated_notices": 0,
        "skipped_notices": 0,
        "new_rules": 0,
        "updated_rules": 0,
        "skipped_rules": 0,
        "new_evaluations": 0,
        "updated_evaluations": 0,
        "skipped_evaluations": 0,
        "new_schedules": 0,
        "updated_schedules": 0,
        "skipped_schedules": 0,
        "new_ai_documents": 0,
        "updated_ai_documents": 0,
        "skipped_ai_documents": 0,
    }


def merge_stats(total: dict[str, int], partial: dict[str, int], suffix: str) -> None:
    total[f"new_{suffix}"] += partial.get("new", 0)
    total[f"updated_{suffix}"] += partial.get("updated", 0)
    total[f"skipped_{suffix}"] += partial.get("skipped", 0)


def import_notices(rows) -> dict[str, int]:
    stats = {"new": 0, "updated": 0, "skipped": 0}
    for row in rows:
        lookup = notice_lookup(row)
        if not lookup:
            stats["skipped"] += 1
            continue
        defaults = {
            "title": row.get("title", "")[:255],
            "content": row.get("content", ""),
            "image_url": first_image(row.get("images", [])),
            "original_url": row.get("url", ""),
            "detail_url": row.get("url", ""),
            "external_id": row.get("external_id") or None,
            "published_at": parse_published_at(row.get("date", "")),
        }
        _, created, changed = upsert_one(Notice, lookup, defaults)
        stats["new" if created else "updated" if changed else "skipped"] += 1
    return stats


def import_rules(rows) -> dict[str, int]:
    stats = {"new": 0, "updated": 0, "skipped": 0}
    for row in rows:
        _, created, changed = upsert_one(
            Rule,
            {"title": row.get("title", "")[:255]},
            {"content": row.get("content", ""), "images_json": row.get("images", [])},
        )
        stats["new" if created else "updated" if changed else "skipped"] += 1
    return stats


def import_evaluations(rows) -> dict[str, int]:
    stats = {"new": 0, "updated": 0, "skipped": 0}
    for row in rows:
        raw_hash = stable_hash(
            row.get("title", ""),
            row.get("category", ""),
            row.get("period", ""),
            row.get("content", ""),
        )
        lookup = {"raw_hash": raw_hash} if raw_hash else {
            "title": row.get("title", "")[:255],
            "category": row.get("category", ""),
            "period": row.get("period", ""),
        }
        _, created, changed = upsert_one(
            Evaluation,
            lookup,
            {
                "title": row.get("title", "")[:255],
                "category": row.get("category", ""),
                "state": row.get("state", ""),
                "period": row.get("period", ""),
                "content": row.get("content", ""),
                "raw_hash": raw_hash,
                "score_masked": row.get("score") == "masked",
            },
        )
        stats["new" if created else "updated" if changed else "skipped"] += 1
    return stats


def import_schedules(rows) -> dict[str, int]:
    stats = {"new": 0, "updated": 0, "skipped": 0}
    for row in rows:
        start_date, start_time = split_iso(row.get("start_date"))
        end_date, end_time = split_iso(row.get("end_date"))
        category = map_category(row.get("category", ""), row.get("title", ""))
        lookup = {
            "title": row.get("title", "")[:255],
            "start_date": start_date,
            "start_time": start_time,
            "source_notice_url": row.get("source_url", ""),
        }
        defaults = {
            "category": category,
            "end_date": end_date,
            "end_time": end_time,
            "description": row.get("description", ""),
            "is_important": category in {Schedule.CATEGORY_MONTHLY, Schedule.CATEGORY_SUBJECT},
            "source_notice_title": row.get("source_title", "")[:255],
            "confidence": row.get("confidence") or 0,
            "need_review": bool(row.get("need_review", True)),
            "source_type": row.get("source_type", ""),
        }
        _, created, changed = upsert_one(Schedule, lookup, defaults)
        stats["new" if created else "updated" if changed else "skipped"] += 1
    return stats


def import_documents(rows) -> dict[str, int]:
    stats = {"new": 0, "updated": 0, "skipped": 0}
    for row in rows:
        content_hash = stable_hash(row.get("content", ""))
        _, created, changed = upsert_one(
            AIDocument,
            {
                "source_type": row.get("source_type", ""),
                "title": row.get("title", "")[:255],
                "url": row.get("url", ""),
                "content_hash": content_hash,
            },
            {
                "content": row.get("content", ""),
                "content_hash": content_hash,
                "url": row.get("url", ""),
                "images_json": row.get("images", []),
            },
        )
        stats["new" if created else "updated" if changed else "skipped"] += 1
    return stats


def upsert_one(model, lookup: dict[str, Any], defaults: dict[str, Any]):
    matches = model.objects.filter(**lookup).order_by("id")
    obj = matches.first()
    if obj is None:
        return model.objects.create(**{**defaults, **lookup}), True, True

    changed = False
    for field, value in defaults.items():
        if getattr(obj, field) != value:
            setattr(obj, field, value)
            changed = True
    if changed:
        obj.save()

    duplicate_ids = list(matches.values_list("id", flat=True)[1:])
    if duplicate_ids:
        model.objects.filter(id__in=duplicate_ids).delete()
    return obj, False, changed


def current_totals() -> dict[str, int]:
    return {
        "notices": Notice.objects.count(),
        "rules": Rule.objects.count(),
        "evaluations": Evaluation.objects.count(),
        "schedules": Schedule.objects.count(),
        "ai_documents": AIDocument.objects.count(),
    }


def stable_hash(*parts: Any) -> str:
    text = "\n".join(str(part or "") for part in parts)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def first_image(images):
    return images[0].get("src", "") if images else ""


def notice_lookup(row: dict[str, Any]) -> dict[str, Any]:
    external_id = row.get("external_id")
    detail_url = row.get("url")
    published_at = parse_published_at(row.get("date", ""))
    title = row.get("title", "")[:255]
    if external_id:
        return {"external_id": external_id}
    if detail_url:
        return {"detail_url": detail_url}
    if title and published_at:
        return {"title": title, "published_at": published_at}
    if title:
        return {"title": title}
    return {}


def parse_published_at(value):
    if not value:
        return None
    text = str(value).strip()
    formats = ("%Y.%m.%d", "%Y-%m-%d", "%Y/%m/%d", "%y.%m.%d", "%y-%m-%d")
    for fmt in formats:
        try:
            parsed = datetime.strptime(text, fmt)
            return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed
        except ValueError:
            continue
    return None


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
    if "?붾쭚" in text or "월말" in text:
        return Schedule.CATEGORY_MONTHLY
    if "怨쇰ぉ" in text or "?됯?" in text or "Quest" in text or "평가" in text:
        return Schedule.CATEGORY_SUBJECT
    if "?밴컯" in text or "특강" in text:
        return Schedule.CATEGORY_SPECIAL
    if "?좎껌" in text or "留덇컧" in text or "신청" in text or "마감" in text:
        return Schedule.CATEGORY_APPLICATION
    if "?꾨줈?앺듃" in text or "프로젝트" in text:
        return Schedule.CATEGORY_PROJECT
    return Schedule.CATEGORY_PERSONAL
