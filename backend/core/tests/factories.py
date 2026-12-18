"""Test data builders. Not test cases: Django's runner only collects test*.py."""
from django.db import transaction

from core.errors import PostError
from core.sales.orders import _Errors, insert_order, parse_header, parse_line
from core.sales.reserve import place_order
from core.stock import lock_barang, lokasi_available_stock


def create_order(kind, header_raw, lines_raw, user):
    """Insert one order and allocate it (or leave it PENDING), the way a CSV confirm does.

    Orders are only ever created from CSV (core.sales.csv_import.confirm_orders); this builds
    one from a header dict and line dicts without writing a file. Blank lines are left out.
    """
    errors = _Errors()
    header = parse_header(kind, header_raw, errors)
    cache = {}
    lines = [
        parse_line(kind, raw, errors, index=index, barang_cache=cache)
        for index, raw in enumerate(lines_raw)
        if any(str(value).strip() for value in raw.values())
    ]
    if errors.items:
        raise PostError('Order tidak valid.', errors=errors.items)
    with transaction.atomic():
        lock_barang([line['barang'].pk for line in lines])
        order = insert_order(kind, header, lines, user)
        place_order(kind, order, user, lokasi_available_stock())
    return order
