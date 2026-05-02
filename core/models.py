from django.db import models


class Notice(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    original_url = models.URLField(blank=True)
    external_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    detail_url = models.URLField(blank=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['title', 'published_at']),
        ]

    def __str__(self) -> str:
        return self.title


class Rule(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True)
    images_json = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.title


class Evaluation(models.Model):
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    period = models.CharField(max_length=255, blank=True)
    content = models.TextField(blank=True)
    raw_hash = models.CharField(max_length=64, blank=True, db_index=True)
    score_masked = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.title


class Schedule(models.Model):
    CATEGORY_MONTHLY = 'monthly_exam'
    CATEGORY_SUBJECT = 'subject_exam'
    CATEGORY_SPECIAL = 'special_lecture'
    CATEGORY_APPLICATION = 'application'
    CATEGORY_PROJECT = 'project'
    CATEGORY_PERSONAL = 'personal'

    CATEGORY_CHOICES = [
        (CATEGORY_MONTHLY, '월말평가'),
        (CATEGORY_SUBJECT, '과목평가'),
        (CATEGORY_SPECIAL, '특강'),
        (CATEGORY_APPLICATION, '신청'),
        (CATEGORY_PROJECT, '프로젝트'),
        (CATEGORY_PERSONAL, '개인 일정'),
    ]

    title = models.CharField(max_length=255)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default=CATEGORY_PERSONAL)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    description = models.TextField(blank=True)
    is_important = models.BooleanField(default=False)
    source_notice_title = models.CharField(max_length=255, blank=True)
    source_notice_url = models.URLField(blank=True)
    confidence = models.FloatField(default=0.0)
    need_review = models.BooleanField(default=True)
    source_type = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_date', 'start_time', 'id']

    def __str__(self) -> str:
        return self.title


class OCRResult(models.Model):
    image = models.FileField(upload_to='ocr_uploads/', null=True, blank=True)
    extracted_text = models.TextField(blank=True)
    corrected_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AIDocument(models.Model):
    source_type = models.CharField(max_length=100)
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True)
    content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    url = models.URLField(blank=True)
    images_json = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'{self.source_type}: {self.title}'


class AIChatLog(models.Model):
    user_message = models.TextField()
    ai_answer = models.TextField()
    sources_json = models.JSONField(default=list, blank=True)
    need_verification = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SyncStatus(models.Model):
    key = models.CharField(max_length=50, unique=True, default='ssafy')
    last_synced_at = models.DateTimeField(null=True, blank=True)
    counts_json = models.JSONField(default=dict, blank=True)
    last_message = models.CharField(max_length=255, blank=True)

    def __str__(self) -> str:
        return self.key
