"""What every JSON view shares: its decorator, paging, the request body, errors, CSV replies, uploads.

A flow's views stay in its own package (core/sales/views.py and so on); they import these.
"""

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.authentication import SessionAuthentication
from core.models import PendingMasterFile
from core.permissions import HasChangedPassword
from core.registration.parsing import decode_csv, field_error

# Largest CSV upload, unless a view passes its own limit.
MAX_UPLOAD_BYTES = 32 * 1024 * 1024


# Decorators -----------------------------------------------------------------------

def api(methods, permissions):
    """A view behind a session sign-in: DRF's api_view with SessionAuthentication and ``permissions``."""

    def decorator(view):
        view = permission_classes(permissions)(view)
        view = authentication_classes([SessionAuthentication])(view)
        return api_view(methods)(view)

    return decorator


def admin_api(methods):
    """An admin app view: signed in to the admin app and off the default password."""
    return api(methods, [IsAuthenticated, HasChangedPassword])


class Pagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# Requests and responses -----------------------------------------------------------

def request_data(request):
    """The JSON body when it is an object, else {}."""
    return request.data if isinstance(request.data, dict) else {}


def error_response(exc):
    """The reply for a PostError."""
    return Response(exc.body(), status=exc.status)


def csv_response(filename, text):
    response = HttpResponse(text, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def read_csv_upload(request, max_bytes=MAX_UPLOAD_BYTES):
    """(text, None) for the uploaded CSV in ``file``, or (None, a 400 Response)."""
    upload = request.FILES.get('file')
    if upload is None:
        return None, Response({'detail': 'File wajib diisi.', 'errors': [field_error('File wajib diisi.', field='file')]}, status=400)
    raw = upload.read()
    if len(raw) > max_bytes:
        return None, Response({'detail': 'File terlalu besar.', 'errors': [field_error('File terlalu besar.')]}, status=400)
    text, errors = decode_csv(raw)
    if errors:
        return None, Response({'detail': errors[0]['message'], 'errors': errors}, status=400)
    return text, None


# Pending CSV files (held between preview and confirm) -----------------------------

def store_pending(user, key, text):
    PendingMasterFile.objects.update_or_create(
        user=user, model_key=key, defaults={'body': text, 'created_at': timezone.now()}
    )


def pending_file(user, key):
    return PendingMasterFile.objects.filter(user=user, model_key=key).first()


def discard_pending(user, key):
    """Delete the user's pending file under ``key``. Returns how many rows went (0 or 1)."""
    deleted, _ = PendingMasterFile.objects.filter(user=user, model_key=key).delete()
    return deleted
