"""Employee names, read from HRD (the source of truth) with a short cache.

If HRD cannot answer, names fall back to the local User mirror (people who have
signed in here), so screens still work without HRD.
"""

import logging
import re

from django.contrib.auth import get_user_model
from django.core.cache import cache

from . import hrd

logger = logging.getLogger(__name__)

KARYAWAN_RE = re.compile(r'\d{7}')
CACHE_SECONDS = 600
HRD_BATCH = 500
_KEY = 'hrd-karyawan:{}'
_ALL_KEY = 'hrd-karyawan:all'
_MISSING = {'nama': '', 'aktif': None, 'di_hrd': False}


def _local(ids):
    rows = get_user_model().objects.filter(username__in=list(ids)).values_list('username', 'first_name')
    return {username: nama for username, nama in rows}


def lookup(ids):
    """{karyawan_id: {'nama', 'aktif', 'di_hrd'}} for every id asked.

    ``di_hrd`` is True or False when HRD answered, None when HRD could not be asked.
    """
    asked = {str(value) for value in ids if value}
    ids = {pk for pk in asked if KARYAWAN_RE.fullmatch(pk)}
    # HRD ids are 7 digits; anything else can only be a local name.
    local_only = asked - ids
    result = {}
    if local_only:
        local = _local(local_only)
        result.update({pk: {'nama': local.get(pk, ''), 'aktif': None, 'di_hrd': False} for pk in local_only})
    if not ids:
        return result
    cached = cache.get_many([_KEY.format(pk) for pk in ids])
    result.update({pk: cached[_KEY.format(pk)] for pk in ids if _KEY.format(pk) in cached})
    missing = sorted(ids - set(result))
    try:
        fresh = {}
        for start in range(0, len(missing), HRD_BATCH):
            batch = missing[start:start + HRD_BATCH]
            found = hrd.karyawan(batch)
            for pk in batch:
                row = found.get(pk)
                fresh[pk] = {**row, 'di_hrd': True} if row else dict(_MISSING)
        if fresh:
            cache.set_many({_KEY.format(pk): row for pk, row in fresh.items()}, CACHE_SECONDS)
        result.update(fresh)
    except hrd.HrdUnavailable as exc:
        logger.warning('Employee names from HRD unavailable: %s', exc)
        local = _local(missing)
        for pk in missing:
            result[pk] = {'nama': local.get(pk, ''), 'aktif': None, 'di_hrd': None}
    return result


def names(ids):
    """{karyawan_id: nama}; '' when unknown."""
    return {pk: row['nama'] for pk, row in lookup(ids).items()}


def options():
    """Every active karyawan as [{karyawan_id, nama}], for pickers. Local sign-ins if HRD cannot answer."""
    rows = cache.get(_ALL_KEY)
    if rows is None:
        try:
            found = hrd.karyawan()
        except hrd.HrdUnavailable as exc:
            logger.warning('Employee list from HRD unavailable: %s', exc)
            local = get_user_model().objects.order_by('username').values_list('username', 'first_name')
            return [{'karyawan_id': pk, 'nama': nama} for pk, nama in local if KARYAWAN_RE.fullmatch(pk or '')]
        rows = [{'karyawan_id': pk, 'nama': row['nama']} for pk, row in sorted(found.items()) if row['aktif']]
        cache.set(_ALL_KEY, rows, CACHE_SECONDS)
    return rows
