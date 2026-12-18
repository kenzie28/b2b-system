"""Warehouse app API. Map: map/processes/picker.md, map/processes/checker.md,
map/processes/retur-customer.md, map/processes/opname.md, map/objects/platform/akses-gudang.md.

Every view needs a warehouse sign-in (WarehouseHasChangedPassword): an admin sign-in alone
does not open it, and a warehouse sign-in does not open the admin API. Picker and Checker views
also need that module ticked on the person's warehouse list row (owner, 2026-12-18).
"""

import functools

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.access import warehouse_modul
from core.api import api, error_response, request_data
from core.errors import PostError
from core.opname import counting
from core.retur import counting as retur_counting
from core.permissions import WarehouseHasChangedPassword
from core.sales import checking, picking

# 403 with this code: signed in, but not allowed this module. The app shows the message and
# does not sign the worker out (its other 403s mean the warehouse sign-in has ended).
NO_MODULE_CODE = 'no_module_access'
NO_MODULE_DETAIL = {
    'picker': 'Anda tidak memiliki akses Picker.',
    'checker': 'Anda tidak memiliki akses Checker.',
    'retur': 'Anda tidak memiliki akses Retur.',
}


def _needs_modul(view, modul):
    @functools.wraps(view)
    def checked(request, *args, **kwargs):
        if not warehouse_modul(request.user.username)[modul]:
            return Response({'detail': NO_MODULE_DETAIL[modul], 'code': NO_MODULE_CODE}, status=status.HTTP_403_FORBIDDEN)
        return view(request, *args, **kwargs)

    return checked


def warehouse_api(methods, modul=None):
    """A warehouse app view. ``modul`` ('picker', 'checker' or 'retur'): also needs that tick."""

    def decorator(view):
        if modul:
            view = _needs_modul(view, modul)
        return api(methods, [IsAuthenticated, WarehouseHasChangedPassword])(view)

    return decorator


@warehouse_api(['GET'], modul='picker')
def picker(request):
    """The picker's work order (or none), how many wait, and the packing areas."""
    return Response(picking.current(request.user))


@warehouse_api(['POST'], modul='picker')
def picker_terima(request):
    """Terima Work Order: take the oldest waiting work order (or keep the one already taken)."""
    try:
        return Response(picking.terima(request.user))
    except PostError as exc:
        return error_response(exc)


@warehouse_api(['POST'], modul='picker')
def picker_selesai(request):
    """{work_order, packing, items: [{id, qty}]}: everything found is on the packing area."""
    data = request_data(request)
    try:
        result = picking.selesai(request.user, data.get('work_order'), data.get('packing'), data.get('items'))
    except PostError as exc:
        return error_response(exc)
    return Response(result, status=status.HTTP_201_CREATED)


@warehouse_api(['GET'], modul='checker')
def checker(request):
    """The checker's work order (who picked it, the barang, no qty), or none, and how many wait."""
    return Response(checking.current(request.user))


@warehouse_api(['POST'], modul='checker')
def checker_terima(request):
    """Check Work Order: take the oldest picked work order (or keep the one already taken)."""
    try:
        return Response(checking.terima(request.user))
    except PostError as exc:
        return error_response(exc)


@warehouse_api(['POST'], modul='checker')
def checker_selesai(request):
    """{work_order, items: [{barang, qty}], terima_selisih}: the blind count. 409 with ``selisih``
    (barang only, no qty) while a barang differs and the difference is not accepted."""
    data = request_data(request)
    try:
        result = checking.selesai(
            request.user, data.get('work_order'), data.get('items'), terima_selisih=data.get('terima_selisih') is True,
        )
    except PostError as exc:
        return error_response(exc)
    return Response(result, status=status.HTTP_201_CREATED)


@warehouse_api(['GET'], modul='retur')
def retur(request):
    """The worker's retur being counted (barang, no qty), or none, and every retur waiting."""
    return Response(retur_counting.current(request.user))


@warehouse_api(['POST'], modul='retur')
def retur_terima(request):
    """{retur}: Hitung Retur, take that retur to count (or keep the one already taken)."""
    try:
        return Response(retur_counting.terima(request.user, request_data(request).get('retur')))
    except PostError as exc:
        return error_response(exc)


@warehouse_api(['POST'], modul='retur')
def retur_selesai(request):
    """{retur, items: [{barang, qty}], terima_selisih}: the blind count. 409 with ``selisih``
    (barang only, no qty) while a barang differs and the difference is not accepted."""
    data = request_data(request)
    try:
        result = retur_counting.selesai(
            request.user, data.get('retur'), data.get('items'), terima_selisih=data.get('terima_selisih') is True,
        )
    except PostError as exc:
        return error_response(exc)
    return Response(result, status=status.HTTP_201_CREATED)


@warehouse_api(['GET'])
def opname(request):
    """This month's rak of the signed-in worker (Tugas Opname), by rak code."""
    return Response(counting.my_rak(request.user))


@warehouse_api(['GET'])
def opname_rak(request, rak):
    """One of the worker's rak: counted / total and the next barang, never its qty."""
    try:
        return Response(counting.rak(request.user, rak))
    except PostError as exc:
        return error_response(exc)


@warehouse_api(['POST'])
def opname_kirim(request, rak):
    """{barang, qty}: one try at counting a barang. Answers TERCATAT or TIDAK_SESUAI, with no qty."""
    data = request_data(request)
    try:
        return Response(counting.kirim(request.user, rak, data.get('barang'), data.get('qty')))
    except PostError as exc:
        return error_response(exc)
