from __future__ import annotations

import os
import re
from datetime import date, datetime
from typing import Any

from django.db.models import Q
from django.utils import timezone

from .models import AIDocument, Notice, Schedule


def parse_datetime_text(text: str) -> dict[str, Any]:
    text = re.sub(r'\s+', ' ', text or '').strip()
    match = re.search(
        r'(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?\s*~\s*'
        r'(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?',
        text,
    )
    if match:
        return {
            'start_date': make_date(match.group(1), match.group(2), match.group(3)),
            'start_time': make_time(match.group(4), match.group(5)),
            'end_date': make_date(match.group(6), match.group(7), match.group(8)),
            'end_time': make_time(match.group(9), match.group(10)),
            'need_review': False,
            'confidence': 0.85,
        }

    single = re.search(r'(\d{4})[.-](\d{1,2})[.-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?', text)
    if single:
        return {
            'start_date': make_date(single.group(1), single.group(2), single.group(3)),
            'start_time': make_time(single.group(4), single.group(5)),
            'end_date': None,
            'end_time': None,
            'need_review': True,
            'confidence': 0.55,
        }

    return {'start_date': None, 'start_time': None, 'end_date': None, 'end_time': None, 'need_review': True, 'confidence': 0.2}


def make_date(year: str | None, month: str | None, day: str | None):
    if not year or not month or not day:
        return None
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def make_time(hour: str | None, minute: str | None):
    if not hour or not minute:
        return None
    try:
        return datetime.strptime(f'{hour}:{minute}', '%H:%M').time()
    except ValueError:
        return None


def infer_category(title: str, text: str = '') -> str:
    haystack = f'{title} {text}'
    if '월말' in haystack:
        return Schedule.CATEGORY_MONTHLY
    if '과목' in haystack or '평가' in haystack or 'Quest' in haystack:
        return Schedule.CATEGORY_SUBJECT
    if '특강' in haystack or '라이브' in haystack:
        return Schedule.CATEGORY_SPECIAL
    if '신청' in haystack or '마감' in haystack:
        return Schedule.CATEGORY_APPLICATION
    if '프로젝트' in haystack or '관통' in haystack:
        return Schedule.CATEGORY_PROJECT
    return Schedule.CATEGORY_PERSONAL


def build_schedule_draft_from_text(text: str) -> dict[str, Any]:
    first_line = next((line.strip() for line in (text or '').splitlines() if line.strip()), '')
    title = first_line[:80] or 'OCR 일정 초안'
    parsed = parse_datetime_text(text)
    return {
        'title': title,
        'category': infer_category(title, text),
        'start_date': parsed['start_date'],
        'end_date': parsed['end_date'],
        'start_time': parsed['start_time'],
        'end_time': parsed['end_time'],
        'description': text,
        'is_important': infer_category(title, text) in {Schedule.CATEGORY_MONTHLY, Schedule.CATEGORY_SUBJECT},
        'source_notice_title': 'OCR 업로드',
        'source_notice_url': '',
        'confidence': parsed['confidence'],
        'need_review': True,
    }


def retrieve_sources(message: str) -> list[dict[str, Any]]:
    terms = [term for term in re.split(r'\s+', message.strip()) if len(term) >= 2]
    schedule_query = Q()
    doc_query = Q()
    notice_query = Q()
    for term in terms:
        schedule_query |= Q(title__icontains=term) | Q(description__icontains=term)
        doc_query |= Q(title__icontains=term) | Q(content__icontains=term)
        notice_query |= Q(title__icontains=term) | Q(content__icontains=term)

    schedules = Schedule.objects.filter(schedule_query).order_by('start_date')[:5] if terms else Schedule.objects.order_by('start_date')[:5]
    documents = AIDocument.objects.filter(doc_query).order_by('-created_at')[:5] if terms else AIDocument.objects.order_by('-created_at')[:3]
    notices = Notice.objects.filter(notice_query).order_by('-created_at')[:3] if terms else Notice.objects.order_by('-created_at')[:3]

    sources: list[dict[str, Any]] = []
    sources.extend(
        {
            'type': 'schedule',
            'title': schedule.title,
            'date': schedule.start_date.isoformat() if schedule.start_date else None,
            'content': schedule.description,
        }
        for schedule in schedules
    )
    sources.extend({'type': 'document', 'title': doc.title, 'date': None, 'content': doc.content} for doc in documents)
    sources.extend({'type': 'notice', 'title': notice.title, 'date': notice.created_at.date().isoformat(), 'content': notice.content} for notice in notices)
    return sources[:8]


def build_local_answer(message: str, sources: list[dict[str, Any]]) -> tuple[str, bool]:
    if not sources:
        return '저장된 SSAFY 일정/공지 데이터에서 근거를 찾지 못했습니다. 확인 필요합니다. 지금은 공지 또는 일정을 먼저 등록해 주세요.', True

    schedule_sources = [source for source in sources if source['type'] == 'schedule']
    lines = []
    if schedule_sources:
        lines.append(f'확인된 일정은 {len(schedule_sources)}개입니다.')
        for index, source in enumerate(schedule_sources, start=1):
            date_text = source.get('date') or '날짜 확인 필요'
            lines.append(f'{index}. {source["title"]}: {date_text}')
        lines.append('가까운 일정과 시험/평가 일정은 우선 확인해 주세요.')
    else:
        lines.append('일정 근거는 부족하지만 관련 공지/문서를 찾았습니다. 확인 필요합니다.')

    lines.append('')
    lines.append('근거:')
    for source in sources[:5]:
        lines.append(f'- {source["title"]}')
    return '\n'.join(lines), False


def generate_ai_answer(message: str, sources: list[dict[str, Any]]) -> tuple[str, bool]:
    api_key = os.getenv('OPENAI_API_KEY')
    if not api_key:
        return build_local_answer(message, sources)

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        context = '\n'.join(f'[{source["type"]}] {source["title"]}: {source.get("content", "")[:500]}' for source in sources)
        response = client.responses.create(
            model=os.getenv('OPENAI_MODEL', 'gpt-4.1-mini'),
            input=[
                {
                    'role': 'system',
                    'content': '저장된 SSAFY 일정/공지 데이터 안에서만 답하세요. 근거가 부족하면 확인 필요라고 말하고, 사용자가 지금 할 행동을 포함하세요.',
                },
                {'role': 'user', 'content': f'질문: {message}\n\n근거 데이터:\n{context}'},
            ],
        )
        answer = response.output_text
        return answer, not bool(sources)
    except Exception:
        return build_local_answer(message, sources)
