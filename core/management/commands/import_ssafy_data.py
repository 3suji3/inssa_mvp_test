from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.importer import import_normalized_data


class Command(BaseCommand):
    help = 'Import outputs/normalized_data.json into the MVP database.'

    def add_arguments(self, parser):
        parser.add_argument('--path', default='outputs/normalized_data.json', help='Path to normalized_data.json')
        parser.add_argument('--clear', action='store_true', help='Clear imported MVP data before importing')

    def handle(self, *args, **options):
        path = Path(options['path'])
        if not path.exists():
            raise CommandError(f'File not found: {path}')
        counts = import_normalized_data(path, clear=options['clear'])
        self.stdout.write(
            self.style.SUCCESS(
                'Imported '
                + ', '.join(f'{key}={value}' for key, value in counts.items())
            )
        )
