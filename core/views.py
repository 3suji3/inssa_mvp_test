import asyncio
import hashlib
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from asgiref.sync import sync_to_async
from django.db.models import Max, Min, Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from normalizer import normalize_requested_data
from ssafy_collector import close_session, extract_ssafy_data_incremental, start_login_browser, validate_login

from .importer import import_normalized_data
from .models import AIDocument, AIChatLog, Evaluation, Notice, OCRResult, Rule, Schedule, SyncStatus
from .serializers import (
    AIDocumentSerializer,
    AIChatLogSerializer,
    EvaluationSerializer,
    NoticeSerializer,
    OCRResultSerializer,
    RuleSerializer,
    ScheduleSerializer,
)
from .utils import build_schedule_draft_from_text, generate_ai_answer, retrieve_sources


SYNC_SESSIONS = {}
OUTPUTS_DIR = Path('outputs')
SYNC_STATE_PATH = OUTPUTS_DIR / 'sync_state.json'


def run_sync_in_thread(func, *args, **kwargs):
    """Run sync work through sync_to_async in a clean worker thread."""
    async def runner():
        return await sync_to_async(func, thread_sensitive=True)(*args, **kwargs)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(runner()))
        return future.result()


def get_sync_collection_policy(force_rules=False):
    existing_notice_ids = set()
    for notice in Notice.objects.all().only('external_id', 'detail_url', 'title', 'published_at'):
        if notice.external_id:
            existing_notice_ids.add(str(notice.external_id))
        if notice.detail_url:
            existing_notice_ids.add(notice.detail_url)
        if notice.title and notice.published_at:
            existing_notice_ids.add(f"{notice.title}|{notice.published_at.date().isoformat()}")
            existing_notice_ids.add(f"{notice.title}|{notice.published_at.strftime('%Y.%m.%d')}")

    has_rules = Rule.objects.exists()
    return {
        'existing_notice_ids': existing_notice_ids,
        'collect_academic_rules': force_rules or not has_rules,
        'skip_existing_rules': has_rules and not force_rules,
        'has_initial_data': bool(Notice.objects.exists() or Schedule.objects.exists() or Evaluation.objects.exists() or Rule.objects.exists()),
    }


def import_and_record_sync_status(normalized_path, *, mode='incremental', skip_existing_rules=False):
    import_stats = import_normalized_data(
        normalized_path,
        clear=False,
        refresh_dynamic=False,
        skip_existing_rules=skip_existing_rules,
        detailed=True,
    )
    totals = current_db_counts()
    write_sync_state(mode)
    SyncStatus.objects.update_or_create(
        key='ssafy',
        defaults={
            'last_synced_at': timezone.now(),
            'counts_json': totals,
            'last_message': f'최신 SSAFY 데이터 수집 및 반영이 완료되었습니다. mode={mode}',
        },
    )
    return public_sync_counts(import_stats, totals)


def current_db_counts():
    return {
        'notices': Notice.objects.count(),
        'rules': Rule.objects.count(),
        'evaluations': Evaluation.objects.count(),
        'schedules': Schedule.objects.count(),
        'ai_documents': AIDocument.objects.count(),
    }


def default_sync_state():
    return {
        'last_full_sync_at': None,
        'last_incremental_sync_at': None,
        'known_notice_ids': [],
        'known_notice_urls': [],
        'known_evaluation_hashes': [],
        'known_schedule_hashes': [],
    }


def load_sync_state():
    if not SYNC_STATE_PATH.exists():
        return default_sync_state()
    try:
        return {**default_sync_state(), **json.loads(SYNC_STATE_PATH.read_text(encoding='utf-8'))}
    except (OSError, json.JSONDecodeError):
        return default_sync_state()


def write_sync_state(mode):
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    state = load_sync_state()
    now = timezone.now().isoformat()
    if mode == 'full':
        state['last_full_sync_at'] = now
    else:
        state['last_incremental_sync_at'] = now
    state['known_notice_ids'] = sorted(str(value) for value in Notice.objects.exclude(external_id__isnull=True).exclude(external_id='').values_list('external_id', flat=True))
    state['known_notice_urls'] = sorted(str(value) for value in Notice.objects.exclude(detail_url='').values_list('detail_url', flat=True))
    state['known_evaluation_hashes'] = sorted(str(value) for value in Evaluation.objects.exclude(raw_hash='').values_list('raw_hash', flat=True))
    state['known_schedule_hashes'] = sorted(
        stable_hash(schedule.title, schedule.start_date, schedule.start_time, schedule.source_notice_url)
        for schedule in Schedule.objects.all().only('title', 'start_date', 'start_time', 'source_notice_url')
    )
    SYNC_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    return state


def stable_hash(*parts):
    return hashlib.sha256('\n'.join(str(part or '') for part in parts).encode('utf-8')).hexdigest()


def public_sync_counts(import_stats, totals):
    return {
        'new_notices': import_stats.get('new_notices', 0),
        'updated_notices': import_stats.get('updated_notices', 0),
        'new_schedules': import_stats.get('new_schedules', 0),
        'updated_schedules': import_stats.get('updated_schedules', 0),
        'new_evaluations': import_stats.get('new_evaluations', 0),
        'updated_evaluations': import_stats.get('updated_evaluations', 0),
        'new_ai_documents': import_stats.get('new_ai_documents', 0),
        'updated_ai_documents': import_stats.get('updated_ai_documents', 0),
        'totals': totals,
    }


def validate_normalized_payload(payload):
    required_keys = {'notices', 'rules', 'evaluations', 'calendar_candidates', 'ai_documents'}
    if not isinstance(payload, dict):
        return False
    if not required_keys.issubset(payload.keys()):
        return False
    return all(isinstance(payload.get(key), list) for key in required_keys)


def extension_payload_to_normalized(payload):
    pages = payload.get('pages')
    if pages is None:
        pages = [payload]
    if not isinstance(pages, list):
        raise ValueError('pages must be a list')

    normalized = {
        'notices': [],
        'rules': [],
        'evaluations': [],
        'calendar_candidates': [],
        'ai_documents': [],
    }
    for page in pages:
        if not isinstance(page, dict):
            continue
        page_type = page.get('page_type') or 'unknown'
        url = page.get('url', '')
        data = page.get('data') or {}
        entries = data.get('entries') or []
        raw_text = data.get('raw_text') or ''
        if page_type == 'notice':
            for entry in entries:
                title = entry.get('title') or entry.get('raw_text', '')[:120] or 'SSAFY 공지'
                content = entry.get('content') or entry.get('raw_text') or raw_text
                normalized['notices'].append(
                    {
                        'title': title,
                        'date': entry.get('published_at', ''),
                        'content': content,
                        'url': entry.get('detail_url') or url,
                        'external_id': entry.get('external_id', ''),
                        'images': [{'src': src, 'alt': ''} for src in entry.get('images', [])],
                    }
                )
                normalized['ai_documents'].append(ai_doc_from_extension('notice', title, content, entry.get('detail_url') or url, entry.get('images', [])))
        elif page_type == 'academic_rule':
            for entry in entries:
                title = entry.get('title') or '학사규정'
                content = entry.get('content') or entry.get('raw_text') or raw_text
                normalized['rules'].append(
                    {
                        'title': title,
                        'content': content,
                        'images': [{'src': src, 'alt': ''} for src in entry.get('images', [])],
                        'links': [link.get('href') for link in entry.get('links', []) if link.get('href')],
                    }
                )
                normalized['ai_documents'].append(ai_doc_from_extension('academic_rule', title, content, url, entry.get('images', [])))
        elif page_type in {'quest_evaluation', 'grade_status'}:
            source_type = 'evaluation' if page_type == 'quest_evaluation' else 'grade_status'
            for entry in entries:
                title = entry.get('title') or source_type
                content = entry.get('raw_text') or entry.get('content') or raw_text
                normalized['evaluations'].append(
                    {
                        'title': title,
                        'category': entry.get('category') or source_type,
                        'state': entry.get('status') or entry.get('result_status') or '',
                        'period': entry.get('period') or entry.get('date') or '',
                        'score': 'masked' if entry.get('masked_score') or entry.get('score_masked') else '',
                        'content': content,
                        'source_type': source_type,
                    }
                )
                normalized['ai_documents'].append(ai_doc_from_extension(source_type, title, content, url, []))

    return normalized


def ai_doc_from_extension(source_type, title, content, url, images):
    return {
        'source_type': source_type,
        'title': title,
        'content': content,
        'url': url,
        'images': [{'src': src, 'alt': ''} for src in images],
        'created_at': timezone.now().isoformat(),
    }


def build_sync_status_payload():
    status_obj, _ = SyncStatus.objects.get_or_create(key='ssafy')
    schedule_range = Schedule.objects.aggregate(min_schedule_date=Min('start_date'), max_schedule_date=Max('start_date'))
    last_synced_at = status_obj.last_synced_at
    is_data_stale = True
    if last_synced_at:
        is_data_stale = (timezone.now() - last_synced_at).days >= 1
    return {
        'last_synced_at': last_synced_at.isoformat() if last_synced_at else None,
        'counts': status_obj.counts_json or current_db_counts(),
        'data_range': {
            'min_schedule_date': schedule_range['min_schedule_date'].isoformat() if schedule_range['min_schedule_date'] else None,
            'max_schedule_date': schedule_range['max_schedule_date'].isoformat() if schedule_range['max_schedule_date'] else None,
        },
        'is_data_stale': is_data_stale,
        'has_sync_state': SYNC_STATE_PATH.exists(),
        'sync_state': load_sync_state(),
    }


class ScheduleViewSet(viewsets.ModelViewSet):
    queryset = Schedule.objects.all()
    serializer_class = ScheduleSerializer

    def get_queryset(self):
        queryset = Schedule.objects.all()
        category = self.request.query_params.get('category')
        date_value = self.request.query_params.get('date')
        if category:
            queryset = queryset.filter(category=category)
        if date_value:
            queryset = queryset.filter(start_date=date_value)
        return queryset

    @action(detail=False, methods=['get'])
    def today(self, request):
        queryset = self.get_queryset().filter(start_date=timezone.localdate()).order_by('-is_important', 'start_time')
        return Response(self.get_serializer(queryset, many=True).data)


class NoticeViewSet(viewsets.ModelViewSet):
    queryset = Notice.objects.all().order_by('-published_at', '-created_at')
    serializer_class = NoticeSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        search = request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(content__icontains=search))

        try:
            page = max(int(request.query_params.get('page', 1)), 1)
        except ValueError:
            page = 1
        try:
            page_size = int(request.query_params.get('page_size', 10))
        except ValueError:
            page_size = 10
        page_size = min(max(page_size, 1), 50)

        count = queryset.count()
        total_pages = max((count + page_size - 1) // page_size, 1)
        if page > total_pages:
            page = total_pages
        start = (page - 1) * page_size
        end = start + page_size
        serializer = self.get_serializer(queryset[start:end], many=True)
        return Response(
            {
                'count': count,
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'results': serializer.data,
            }
        )


class RuleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Rule.objects.all().order_by('id')
    serializer_class = RuleSerializer


class EvaluationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Evaluation.objects.all().order_by('-created_at')
    serializer_class = EvaluationSerializer


class AIDocumentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AIDocument.objects.all().order_by('-created_at')
    serializer_class = AIDocumentSerializer


class OCRResultViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = OCRResult.objects.all().order_by('-created_at')
    serializer_class = OCRResultSerializer


@api_view(['POST'])
def ocr_extract(request):
    mock_text = request.data.get(
        'mock_text',
        '월말평가 안내\n2026.05.03 09:00 ~ 2026.05.03 11:00\n시험 일정은 반드시 확인해 주세요.',
    )
    result = OCRResult.objects.create(image=request.FILES.get('image'), extracted_text=mock_text)
    return Response({'id': result.id, 'text': result.extracted_text})


@api_view(['POST'])
def schedule_from_ocr(request):
    text = request.data.get('text', '')
    draft = build_schedule_draft_from_text(text)
    serializer = ScheduleSerializer(data=draft)
    serializer.is_valid(raise_exception=False)
    return Response({'draft': draft, 'serializer_errors': serializer.errors})


@api_view(['POST'])
def ai_chat(request):
    message = request.data.get('message', '').strip()
    if not message:
        return Response({'detail': 'message is required'}, status=status.HTTP_400_BAD_REQUEST)
    sources = retrieve_sources(message)
    answer, need_verification = generate_ai_answer(message, sources)
    public_sources = [{k: v for k, v in source.items() if k != 'content'} for source in sources]
    AIChatLog.objects.create(
        user_message=message,
        ai_answer=answer,
        sources_json=public_sources,
        need_verification=need_verification,
    )
    return Response({'answer': answer, 'sources': public_sources, 'need_verification': need_verification})


@api_view(['POST'])
def sync_latest_start(request):
    # Local MVP only. Production should use a Chrome Extension or local agent
    # instead of launching a Playwright browser from the web server process.
    session = start_login_browser()
    session_id = session['session_id']
    SYNC_SESSIONS[session_id] = session
    return Response(
        {
            'session_id': session_id,
            'message': '브라우저가 열렸습니다. SSAFY에 직접 로그인한 뒤, 로그인 완료 버튼을 눌러주세요.',
        }
    )


@api_view(['POST'])
def sync_latest_confirm(request):
    session_id = request.data.get('session_id')
    force_rules = bool(request.data.get('force') or request.data.get('force_rules'))
    requested_mode = request.data.get('mode', 'incremental')
    mode = requested_mode if requested_mode in {'full', 'incremental'} else 'incremental'
    session = SYNC_SESSIONS.get(session_id)
    if not session:
        return Response({'success': False, 'message': '대기 중인 세션을 찾을 수 없습니다. 로그인 창을 다시 열어주세요.'}, status=404)

    try:
        ok, reason = validate_login(session['page'], session['base_url'], session['login_url'])
        if not ok:
            return Response(
                {
                    'success': False,
                    'message': 'SSAFY 로그인 상태를 확인할 수 없습니다. 브라우저에서 로그인 후 다시 시도해 주세요.',
                    'reason': reason,
                },
                status=400,
            )

        policy = run_sync_in_thread(get_sync_collection_policy, force_rules)
        if mode == 'incremental' and not SYNC_STATE_PATH.exists():
            return Response(
                {
                    'success': False,
                    'mode': mode,
                    'message': '초기 데이터가 없습니다. 먼저 전체 SSAFY 데이터 가져오기를 실행해 주세요.',
                },
                status=400,
            )

        collect_rules = mode == 'full' or policy['collect_academic_rules']
        max_notice_pages = 30 if mode == 'full' else 3
        max_notices = 500 if mode == 'full' else 50

        try:
            extract_ssafy_data_incremental(
                session['page'],
                session['base_url'],
                'outputs',
                session['login_url'],
                existing_notice_ids=policy['existing_notice_ids'],
                collect_academic_rules=collect_rules,
                force_rules=force_rules,
                sync_mode=mode,
                max_notice_pages=max_notice_pages,
                max_notices=max_notices,
            )
        except Exception as exc:
            return Response({'success': False, 'message': 'SSAFY 데이터 수집 중 오류가 발생했습니다.', 'error': str(exc)}, status=500)

        try:
            run_sync_in_thread(normalize_requested_data, 'outputs/requested_data.json', 'outputs/normalized_data.json')
        except Exception as exc:
            return Response({'success': False, 'message': '데이터 정규화 중 오류가 발생했습니다.', 'error': str(exc)}, status=500)

        try:
            counts = run_sync_in_thread(
                import_and_record_sync_status,
                'outputs/normalized_data.json',
                mode=mode,
                skip_existing_rules=(mode == 'incremental' and policy['skip_existing_rules'] and not force_rules),
            )
        except Exception as exc:
            return Response({'success': False, 'message': 'DB 반영 중 오류가 발생했습니다.', 'error': str(exc)}, status=500)

        return Response(
            {
                'success': True,
                'mode': mode,
                'message': '최신 SSAFY 데이터 반영이 완료되었습니다.',
                'counts': counts,
                'policy': {
                    'notices_checked_limit': max_notices,
                    'notice_pages_limit': max_notice_pages,
                    'academic_rules': 'refreshed' if collect_rules else 'skipped_existing_rules',
                    'quest_evaluation': 'refreshed',
                    'grade_status': 'refreshed_masked',
                },
            }
        )
    finally:
        close_session(session)
        SYNC_SESSIONS.pop(session_id, None)


@api_view(['GET'])
def sync_status(request):
    return Response(run_sync_in_thread(build_sync_status_payload))


@api_view(['POST'])
def sync_upload_json(request):
    """Admin common-data upload API.

    Common SSAFY notices/schedules are collected by an administrator in a local
    environment and uploaded as normalized_data.json. The server never stores
    SSAFY ID/PASSWORD, SSAFY session cookies, or logs in to SSAFY on behalf of
    users. TODO: require administrator authentication/authorization.
    """
    uploaded = request.FILES.get('file')
    if not uploaded:
        return Response({'success': False, 'message': '업로드할 normalized_data.json 파일이 필요합니다.'}, status=400)
    if not uploaded.name.lower().endswith('.json'):
        return Response({'success': False, 'message': 'JSON 파일만 업로드할 수 있습니다.'}, status=400)
    if uploaded.size > 10 * 1024 * 1024:
        return Response({'success': False, 'message': '파일 크기는 10MB 이하여야 합니다.'}, status=400)

    temp_path = None
    try:
        raw = uploaded.read()
        try:
            payload = json.loads(raw.decode('utf-8-sig'))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Response({'success': False, 'message': 'JSON을 읽을 수 없습니다. 파일 내용을 확인해 주세요.'}, status=400)
        if not validate_normalized_payload(payload):
            return Response({'success': False, 'message': 'normalized_data.json 형식이 올바르지 않습니다.'}, status=400)

        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as temp_file:
            temp_path = temp_file.name
            json.dump(payload, temp_file, ensure_ascii=False)

        counts = run_sync_in_thread(import_and_record_sync_status, temp_path, mode='full', skip_existing_rules=False)
        return Response(
            {
                'success': True,
                'message': '업로드한 SSAFY 데이터가 DB에 반영되었습니다.',
                'counts': counts.get('totals', counts),
                'import_counts': counts,
            }
        )
    except Exception as exc:
        return Response({'success': False, 'message': '업로드한 JSON 반영 중 오류가 발생했습니다.', 'error': str(exc)}, status=500)
    finally:
        if temp_path:
            try:
                os.remove(temp_path)
            except OSError:
                pass


@api_view(['POST'])
def sync_upload_extension_data(request):
    """Optional advanced-user personal sync API.

    Chrome Extension data comes from the DOM that the user can already see
    after logging in to SSAFY directly in their own browser. The extension and
    server must not store SSAFY ID/PASSWORD, cookies, or session tokens.
    TODO: associate imported personal data with the authenticated user via FK.
    Until authentication is added, this MVP temporarily imports through the
    shared upsert path.
    """
    payload = request.data
    if not isinstance(payload, dict) or payload.get('source') != 'chrome_extension':
        return Response({'success': False, 'message': 'Chrome Extension 데이터 형식이 올바르지 않습니다.'}, status=400)

    temp_path = None
    try:
        normalized = extension_payload_to_normalized(payload)
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as temp_file:
            temp_path = temp_file.name
            json.dump(normalized, temp_file, ensure_ascii=False)

        counts = run_sync_in_thread(import_and_record_sync_status, temp_path, mode='incremental', skip_existing_rules=False)
        return Response(
            {
                'success': True,
                'message': '확장 프로그램 데이터가 반영되었습니다.',
                'counts': counts.get('totals', counts),
                'import_counts': counts,
            }
        )
    except ValueError as exc:
        return Response({'success': False, 'message': str(exc)}, status=400)
    except Exception as exc:
        return Response({'success': False, 'message': '확장 프로그램 데이터 반영 중 오류가 발생했습니다.', 'error': str(exc)}, status=500)
    finally:
        if temp_path:
            try:
                os.remove(temp_path)
            except OSError:
                pass
