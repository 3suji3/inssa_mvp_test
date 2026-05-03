from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AIDocumentViewSet,
    EvaluationViewSet,
    NoticeViewSet,
    OCRResultViewSet,
    RuleViewSet,
    ScheduleViewSet,
    ai_chat,
    ocr_extract,
    schedule_from_ocr,
    sync_latest_confirm,
    sync_latest_start,
    sync_status,
    sync_upload_extension_data,
    sync_upload_json,
)

router = DefaultRouter()
router.register('schedules', ScheduleViewSet, basename='schedule')
router.register('notices', NoticeViewSet, basename='notice')
router.register('rules', RuleViewSet, basename='rule')
router.register('evaluations', EvaluationViewSet, basename='evaluation')
router.register('ai-documents', AIDocumentViewSet, basename='ai-document')
router.register('ocr-results', OCRResultViewSet, basename='ocr-result')

urlpatterns = [
    path('ocr/extract/', ocr_extract),
    path('schedules/from-ocr/', schedule_from_ocr),
    path('ai/chat/', ai_chat),
    path('sync/latest/start/', sync_latest_start),
    path('sync/latest/confirm/', sync_latest_confirm),
    path('sync/status/', sync_status),
    path('sync/upload-json/', sync_upload_json),
    path('sync/upload-extension-data/', sync_upload_extension_data),
    path('', include(router.urls)),
]
