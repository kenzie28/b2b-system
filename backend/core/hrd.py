"""Server-to-server client for the hrd-system portal API.

HRD is the source of truth for employee credentials. Every request carries
settings.HRD_API_KEY in X-Api-Key; the key never reaches the browser.
"""

import json
import urllib.error
import urllib.request

from django.conf import settings

API_KEY_REJECTED = 'Invalid or missing API key.'

# Shown and stored when HRD gives no name for an employee.
UNKNOWN_NAME = '?'


def display_name(nama):
    """The employee's name from HRD, or UNKNOWN_NAME when it is blank or missing."""
    text = str(nama or '').strip()
    return text or UNKNOWN_NAME


class HrdUnavailable(Exception):
    """HRD could not be reached, failed, or rejected our API key."""


class HrdAuthError(Exception):
    """HRD rejected the request for a credential or validation reason."""

    def __init__(self, status, body):
        super().__init__(body.get('detail') or f'HRD returned HTTP {status}.')
        self.status = status
        self.body = body


def call(method, path, *, token=None, payload=None, system=False):
    """Send one request to HRD and return ``(status, body)``.

    Raises HrdUnavailable only when HRD cannot be reached at all.
    """
    if not settings.HRD_API_URL:
        raise HrdUnavailable('HRD_API_URL is not configured.')

    url = settings.HRD_API_URL.rstrip('/') + '/' + path.lstrip('/')
    headers = {'Accept': 'application/json', 'X-Api-Key': settings.HRD_API_KEY}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = f'Token {token}'
    if system:
        headers['X-System-Key'] = settings.HRD_SYSTEM_KEY

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=settings.HRD_API_TIMEOUT) as resp:
            return resp.status, _json(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _json(exc.read())
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, 'reason', exc)
        raise HrdUnavailable(f'Cannot reach HRD at {url}: {reason}') from exc


def _json(raw):
    try:
        body = json.loads(raw.decode('utf-8') or '{}')
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return body if isinstance(body, dict) else {}


def _checked(method, path, **kwargs):
    status, body = call(method, path, **kwargs)
    if 200 <= status < 300:
        return body
    if status >= 500:
        raise HrdUnavailable(f'HRD returned HTTP {status}.')
    if status == 401 and body.get('detail') == API_KEY_REJECTED:
        raise HrdUnavailable('HRD rejected HRD_API_KEY.')
    raise HrdAuthError(status, body)


def login(karyawan_id, password):
    return _checked(
        'POST',
        'portal/login/',
        payload={'karyawan_id': karyawan_id, 'password': password},
    )


def me(token):
    return _checked('GET', 'portal/me/', token=token)


def change_password(token, new_password):
    return _checked(
        'POST',
        'portal/change-password/',
        token=token,
        payload={'new_password': new_password},
    )


def karyawan(ids=None):
    """Names from HRD: {karyawan_id: {'nama', 'aktif'}}. ``ids=None`` means every active karyawan.

    Raises HrdUnavailable when HRD cannot answer (down, no HRD_SYSTEM_KEY, key rejected).
    """
    if not settings.HRD_SYSTEM_KEY:
        raise HrdUnavailable('HRD_SYSTEM_KEY is not configured.')
    path = 'system/karyawan/'
    if ids is not None:
        path += '?ids=' + ','.join(sorted(ids))
    status, body = call('GET', path, system=True)
    if status != 200:
        raise HrdUnavailable(f'HRD system/karyawan returned HTTP {status}: {body.get("detail", "")}')
    return {
        str(row.get('karyawan_id')): {'nama': row.get('nama') or '', 'aktif': bool(row.get('aktif'))}
        for row in body.get('karyawan') or []
        if isinstance(row, dict)
    }
