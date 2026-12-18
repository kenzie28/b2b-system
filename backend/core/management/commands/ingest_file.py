"""Load a transformer export file into b2b, as POST /api/ingest/<entity>/ would.

For the first load when HTTP is too slow: the transformer writes one JSON (or .json.gz) file
per entity with {"rows": [...]}. Removed with the transformer at cutover.

    python manage.py ingest_file barang /path/barang.json.gz
"""

import gzip
import json
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from core.ingest.entities import HANDLERS

BATCH = 500


class Command(BaseCommand):
    help = 'Load a transformer export file (rows of one entity) into b2b.'

    def add_arguments(self, parser):
        parser.add_argument('entity', choices=sorted(HANDLERS))
        parser.add_argument('path')
        parser.add_argument('--errors', help='Write the rows that failed to this JSON file.')

    def handle(self, entity, path, errors=None, **options):
        opener = gzip.open if path.endswith('.gz') else open
        try:
            with opener(path, 'rt', encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            raise CommandError(f'Cannot read {path}: {exc}') from exc
        rows = data.get('rows') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise CommandError('The file must hold {"rows": [...]}.')
        counts = Counter()
        failed = []
        for start in range(0, len(rows), BATCH):
            for result in HANDLERS[entity](rows[start:start + BATCH]):
                counts[result['status']] += 1
                if result['status'] == 'error':
                    failed.append(result)
            self.stdout.write(f'{entity}: {min(start + BATCH, len(rows))}/{len(rows)} {dict(counts)}')
        if errors:
            with open(errors, 'w', encoding='utf-8') as handle:
                json.dump(failed, handle, ensure_ascii=False, indent=1)
        for result in failed[:20]:
            self.stderr.write(f"  {result['key']}: {result['error']}")
        self.stdout.write(self.style.SUCCESS(f'{entity}: done {dict(counts)}'))
