import logging

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import hrd
from .models import AksesB2B, SaranDismissAkses
from .authentication import SessionAuthentication
from .permissions import SESSION_HRD_TOKEN, SESSION_KARYAWAN, SESSION_MUST_CHANGE_PASSWORD

logger = logging.getLogger(__name__)

HRD_UNAVAILABLE_DETAIL = 'Server HRD tidak dapat dihubungi. Coba lagi nanti.'
NO_ACCESS_DETAIL = 'Akun Anda tidak memiliki akses ke B2B System.'
SESSION_EXPIRED_DETAIL = 'Sesi Anda telah berakhir. Silakan masuk kembali.'


def health(request):
    return JsonResponse({'status': 'ok'})


def is_system_admin_id(karyawan_id):
    return bool(settings.SYSTEM_ADMIN_ID) and str(karyawan_id) == settings.SYSTEM_ADMIN_ID


def _is_allowed(karyawan_id):
    karyawan_id = str(karyawan_id)
    return (
        is_system_admin_id(karyawan_id)
        or karyawan_id in settings.B2B_LOGIN_ALLOWLIST
        or AksesB2B.objects.filter(pk=karyawan_id).exists()
    )


def _user_payload(karyawan, must_change_password):
    return {
        'karyawan_id': karyawan.get('karyawan_id'),
        'nama': hrd.display_name(karyawan.get('nama')),
        'level': karyawan.get('level'),
        'must_change_password': bool(must_change_password),
        'is_system_admin': is_system_admin_id(karyawan.get('karyawan_id')),
        # Pembelian → Saran Purchase Order: may dismiss (System Controls list, or the system admin).
        'can_dismiss_saran': is_system_admin_id(karyawan.get('karyawan_id'))
        or SaranDismissAkses.objects.filter(pk=str(karyawan.get('karyawan_id'))).exists(),
    }


def _hrd_unavailable(exc):
    logger.warning('HRD request failed: %s', exc)
    return Response({'detail': HRD_UNAVAILABLE_DETAIL}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


def _expired(request):
    logout(request)
    return Response({'detail': SESSION_EXPIRED_DETAIL}, status=status.HTTP_401_UNAUTHORIZED)


def _mirror_user(karyawan_id, nama):
    """Local User row for sessions and audit; HRD keeps the real password."""
    user_model = get_user_model()
    user, created = user_model.objects.get_or_create(username=karyawan_id)
    if created:
        user.set_unusable_password()
    name = str(nama or '').strip()
    if name:
        user.first_name = name[:150]
    elif not user.first_name.strip():
        # Keep a name HRD gave earlier; otherwise store the unknown marker.
        user.first_name = hrd.UNKNOWN_NAME
    user.save()
    return user


def _store_session(request, token, karyawan, must_change_password):
    request.session[SESSION_HRD_TOKEN] = token
    request.session[SESSION_KARYAWAN] = karyawan
    request.session[SESSION_MUST_CHANGE_PASSWORD] = bool(must_change_password)


@ensure_csrf_cookie
@api_view(['GET'])
@permission_classes([AllowAny])
def csrf(request):
    return Response({'detail': 'CSRF cookie set.'})


@api_view(['POST'])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def login_view(request):
    # SessionAuthentication only checks CSRF after a session user exists.
    # Login is anonymous, so enforce it here.
    SessionAuthentication().enforce_csrf(request)

    karyawan_id = str(request.data.get('karyawan_id') or '').strip()
    password = request.data.get('password') or ''
    if not karyawan_id:
        return Response(
            {'detail': 'Masukkan ID karyawan.', 'field': 'karyawan_id', 'code': 'missing_username'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not password:
        return Response(
            {'detail': 'Masukkan kata sandi.', 'field': 'password', 'code': 'missing_password'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        data = hrd.login(karyawan_id, password)
    except hrd.HrdAuthError as exc:
        return Response(exc.body or {'detail': str(exc)}, status=exc.status)
    except hrd.HrdUnavailable as exc:
        return _hrd_unavailable(exc)

    karyawan = data.get('karyawan') or {}
    hrd_id = str(karyawan.get('karyawan_id') or karyawan_id)
    karyawan['karyawan_id'] = hrd_id
    if not _is_allowed(hrd_id):
        return Response({'detail': NO_ACCESS_DETAIL}, status=status.HTTP_403_FORBIDDEN)

    must_change = data.get('must_change_password', karyawan.get('must_change_password', True))
    user = _mirror_user(hrd_id, karyawan.get('nama'))
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    _store_session(request, data.get('token'), karyawan, must_change)
    return Response(_user_payload(karyawan, must_change))


@api_view(['POST'])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response({'detail': 'Logged out.'})


@api_view(['GET'])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def me(request):
    token = request.session.get(SESSION_HRD_TOKEN)
    if not token:
        return _expired(request)

    # Re-check HRD so password resets and token rotation apply immediately.
    try:
        karyawan = hrd.me(token)
    except hrd.HrdAuthError:
        return _expired(request)
    except hrd.HrdUnavailable as exc:
        return _hrd_unavailable(exc)

    if not _is_allowed(karyawan.get('karyawan_id')):
        logout(request)
        return Response({'detail': NO_ACCESS_DETAIL}, status=status.HTTP_403_FORBIDDEN)

    must_change = karyawan.get('must_change_password', True)
    _store_session(request, token, karyawan, must_change)
    return Response(_user_payload(karyawan, must_change))


@api_view(['POST'])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def change_password_view(request):
    token = request.session.get(SESSION_HRD_TOKEN)
    if not token:
        return _expired(request)

    new_password = request.data.get('new_password') or ''
    if not new_password:
        return Response(
            {'detail': 'Masukkan kata sandi baru.', 'field': 'new_password'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        data = hrd.change_password(token, new_password)
    except hrd.HrdAuthError as exc:
        if exc.status == status.HTTP_401_UNAUTHORIZED:
            return _expired(request)
        return Response(exc.body or {'detail': str(exc)}, status=exc.status)
    except hrd.HrdUnavailable as exc:
        return _hrd_unavailable(exc)

    karyawan = dict(request.session.get(SESSION_KARYAWAN) or {})
    karyawan['must_change_password'] = False
    # HRD rotates the token on every password change.
    _store_session(request, data.get('token'), karyawan, False)
    return Response(_user_payload(karyawan, False))
