from rest_framework import serializers

from .models import AIDocument, AIChatLog, Evaluation, Notice, OCRResult, Rule, Schedule


class NoticeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notice
        fields = [
            'id',
            'title',
            'content',
            'image_url',
            'original_url',
            'external_id',
            'detail_url',
            'published_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class RuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rule
        fields = ['id', 'title', 'content', 'images_json', 'created_at']
        read_only_fields = ['id', 'created_at']


class EvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evaluation
        fields = ['id', 'title', 'category', 'state', 'period', 'content', 'raw_hash', 'score_masked', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class ScheduleSerializer(serializers.ModelSerializer):
    d_day = serializers.SerializerMethodField()
    exam_alert = serializers.SerializerMethodField()

    class Meta:
        model = Schedule
        fields = [
            'id',
            'title',
            'category',
            'start_date',
            'end_date',
            'start_time',
            'end_time',
            'description',
            'is_important',
            'source_notice_title',
            'source_notice_url',
            'confidence',
            'need_review',
            'source_type',
            'created_at',
            'updated_at',
            'd_day',
            'exam_alert',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'd_day', 'exam_alert']

    def get_d_day(self, obj):
        if not obj.start_date:
            return None
        from django.utils import timezone

        return (obj.start_date - timezone.localdate()).days

    def get_exam_alert(self, obj):
        if obj.category not in {Schedule.CATEGORY_MONTHLY, Schedule.CATEGORY_SUBJECT} or not obj.start_date:
            return ''
        d_day = self.get_d_day(obj)
        label = obj.get_category_display()
        if d_day == 0:
            return f'오늘 {label} 일정이 있습니다. 시험 일정은 과락에 영향을 줄 수 있으므로 확인이 필요합니다.'
        if d_day in {1, 3, 7}:
            return f'{label}까지 {d_day}일 남았습니다. 시험 일정은 과락에 영향을 줄 수 있으므로 확인이 필요합니다.'
        return ''


class OCRResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = OCRResult
        fields = ['id', 'image', 'extracted_text', 'corrected_text', 'created_at']
        read_only_fields = ['id', 'created_at']


class AIDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIDocument
        fields = ['id', 'source_type', 'title', 'content', 'content_hash', 'url', 'images_json', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class AIChatLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIChatLog
        fields = ['id', 'user_message', 'ai_answer', 'sources_json', 'need_verification', 'created_at']
        read_only_fields = ['id', 'created_at']
