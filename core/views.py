import asyncio
from concurrent.futures import ThreadPoolExecutor

from asgiref.sync import sync_to_async
from django.db.models import Max, Min
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from normalizer import normalize_requested_data
from ssafy_collector import close_session, extract_ssafy_data, start_login_browser, validate_login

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


def run_sync_in_thread(func, *args, **kwargs):
    """Run sync work through sync_to_async in a clean worker thread."""
    async def runner():
        return await sync_to_async(func, thread_sensitive=True)(*args, **kwargs)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(runner()))
        return future.result()


def import_and_record_sync_status(normalized_path):
    counts = import_normalized_data(normalized_path, clear=True)
    SyncStatus.objects.update_or_create(
        key='ssafy',
        defaults={
            'last_synced_at': timezone.now(),
            'counts_json': counts,
            'last_message': '최신 SSAFY 데이터 수집 및 반영이 완료되었습니다.',
        },
    )
    return counts


def build_sync_status_payload():
    status_obj, _ = SyncStatus.objects.get_or_create(key='ssafy')
    schedule_range = Schedule.objects.aggregate(min_schedule_date=Min('start_date'), max_schedule_date=Max('start_date'))
    last_synced_at = status_obj.last_synced_at
    is_data_stale = True
    if last_synced_at:
        is_data_stale = (timezone.now() - last_synced_at).days >= 1
    counts = status_obj.counts_json or {
        'notices': Notice.objects.count(),
        'rules': Rule.objects.count(),
        'evaluations': Evaluation.objects.count(),
        'schedules': Schedule.objects.count(),
        'ai_documents': AIDocument.objects.count(),
    }
    return {
        'last_synced_at': last_synced_at.isoformat() if last_synced_at else None,
        'counts': counts,
        'data_range': {
            'min_schedule_date': schedule_range['min_schedule_date'].isoformat() if schedule_range['min_schedule_date'] else None,
            'max_schedule_date': schedule_range['max_schedule_date'].isoformat() if schedule_range['max_schedule_date'] else None,
        },
        'is_data_stale': is_data_stale,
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
    queryset = Notice.objects.all().order_by('-created_at')
    serializer_class = NoticeSerializer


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

        try:
            extract_ssafy_data(session['page'], session['base_url'], 'outputs', session['login_url'])
        except Exception as exc:
            return Response(
                {
                    'success': False,
                    'message': 'SSAFY 데이터 수집 중 오류가 발생했습니다.',
                    'error': str(exc),
                },
                status=500,
            )

        try:
            run_sync_in_thread(normalize_requested_data, 'outputs/requested_data.json', 'outputs/normalized_data.json')
        except Exception as exc:
            return Response(
                {
                    'success': False,
                    'message': '데이터 정규화 중 오류가 발생했습니다.',
                    'error': str(exc),
                },
                status=500,
            )

        try:
            counts = run_sync_in_thread(import_and_record_sync_status, 'outputs/normalized_data.json')
        except Exception as exc:
            return Response(
                {
                    'success': False,
                    'message': 'DB 반영 중 오류가 발생했습니다.',
                    'error': str(exc),
                },
                status=500,
            )

        return Response(
            {
                'success': True,
                'message': '최신 SSAFY 데이터 수집 및 반영이 완료되었습니다.',
                'counts': counts,
            }
        )
    finally:
        close_session(session)
        SYNC_SESSIONS.pop(session_id, None)


@api_view(['GET'])
def sync_status(request):
    return Response(run_sync_in_thread(build_sync_status_payload))
