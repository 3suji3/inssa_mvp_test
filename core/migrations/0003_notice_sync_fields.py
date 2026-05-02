from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_syncstatus'),
    ]

    operations = [
        migrations.AddField(
            model_name='notice',
            name='detail_url',
            field=models.URLField(blank=True, db_index=True),
        ),
        migrations.AddField(
            model_name='notice',
            name='external_id',
            field=models.CharField(blank=True, db_index=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name='notice',
            name='published_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name='notice',
            index=models.Index(fields=['title', 'published_at'], name='core_notice_title_922633_idx'),
        ),
    ]
