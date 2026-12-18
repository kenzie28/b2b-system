"""POST /api/ingest/<entity>/: the transformer's rows in, one result per row out.

Off (404) while settings.TRANSFORMER_KEY is blank. Needs X-Transformer-Key on top of the
X-Api-Key every /api/ request needs. The body is JSON {"rows": [...]}, gzip-compressed when
Content-Encoding is gzip.
"""

import hmac
import json
import logging
import zlib

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .entities import HANDLERS

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 64 * 1024 * 1024


class BodyError(Exception):
    pass


def read_rows(request):
    body = request.read(MAX_BODY_BYTES + 1)
    if len(body) > MAX_BODY_BYTES:
        raise BodyError('Body terlalu besar.')
    if request.headers.get('Content-Encoding', '').lower() == 'gzip':
        inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            body = inflater.decompress(body, MAX_BODY_BYTES + 1)
        except zlib.error as exc:
            raise BodyError('Body gzip rusak.') from exc
        if len(body) > MAX_BODY_BYTES or inflater.unconsumed_tail:
            raise BodyError('Body terlalu besar.')
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, ValueError) as exc:
        raise BodyError('Body bukan JSON.') from exc
    rows = data.get('rows') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise BodyError('Body harus {"rows": [...]}.')
    return rows


@csrf_exempt
def ingest_view(request, entity):
    expected = settings.TRANSFORMER_KEY
    if not expected:
        return JsonResponse({'detail': 'Not found.'}, status=404)
    provided = request.headers.get('X-Transformer-Key', '')
    if not provided or not hmac.compare_digest(provided.encode(), expected.encode()):
        return JsonResponse({'detail': 'Invalid or missing transformer key.'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'detail': 'Method not allowed.'}, status=405)
    handler = HANDLERS.get(entity)
    if handler is None:
        return JsonResponse({'detail': f'Unknown entity {entity}.', 'entities': list(HANDLERS)}, status=404)
    try:
        rows = read_rows(request)
    except BodyError as exc:
        return JsonResponse({'detail': str(exc)}, status=400)
    results = handler(rows)
    counts = {}
    for result in results:
        counts[result['status']] = counts.get(result['status'], 0) + 1
    logger.info('ingest %s: %s rows %s', entity, len(rows), counts)
    return JsonResponse({'entity': entity, 'counts': counts, 'results': results})
