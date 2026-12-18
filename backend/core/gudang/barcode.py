"""Cetak Barcode (give a barang a barcode no other barang has) and Barcode ganda (codes shared by several barang).

Map: map/processes/cetak-barcode.md, map/objects/gudang/barcode-histori.md.
"""

import re
from collections import defaultdict

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum

from core.errors import PostError
from core.models import Barang, BarcodeHistori, Kunci, LokasiStock, Stock
from core.registration.parsing import as_text, field_error


# Cetak Barcode -------------------------------------------------------------------------

BARCODE_RE = re.compile(r'[!-~]{1,50}')  # printable ASCII, no spaces
EAN13_RE = re.compile(r'\d{13}')
OTOMATIS_PREFIX = '20'


def ean13_check_digit(first12):
    total = sum(int(ch) * (1 if index % 2 == 0 else 3) for index, ch in enumerate(first12))
    return str((10 - total % 10) % 10)


def barcode_problem(code):
    """Why ``code`` is not a valid barcode shape, or None."""
    if not code:
        return 'Barcode wajib diisi.'
    if not BARCODE_RE.fullmatch(code):
        return 'Barcode 1 sampai 50 karakter ASCII yang terlihat, tanpa spasi.'
    if EAN13_RE.fullmatch(code) and ean13_check_digit(code[:12]) != code[12]:
        return 'Check digit EAN-13 salah.'
    return None


def holders(code, exclude=None):
    qs = Barang.objects.filter(barcode=code)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return list(qs.order_by('pk').values('id', 'nama', 'aktif'))


def generate_barcode(barang_id):
    """Internal EAN-13: 20 + barang id + a 3-digit counter + check digit. First free code wins."""
    for counter in range(1000):
        first12 = f'{OTOMATIS_PREFIX}{barang_id}{counter:03d}'
        code = first12 + ean13_check_digit(first12)
        if not Barang.objects.filter(barcode=code).exists():
            return code
    raise PostError('Tidak ada barcode otomatis yang bebas untuk barang ini.')


def cetak_barcode(barang_id, raw, user):
    """Give a barang a new barcode that no other barang has. Writes one BarcodeHistori row."""
    raw = raw if isinstance(raw, dict) else {}
    otomatis = raw.get('otomatis') in (True, 1, '1', 'true')
    with transaction.atomic():
        # One Cetak Barcode at a time: the clash would be with another barang we have not locked.
        Kunci.ambil('barcode')
        barang = Barang.objects.select_for_update().filter(pk=barang_id).first()
        if barang is None:
            raise PostError('Barang tidak ditemukan.', status=404)
        code = generate_barcode(barang.pk) if otomatis else as_text(raw.get('barcode'))
        problem = barcode_problem(code)
        if problem:
            raise PostError(problem, errors=[field_error(problem, field='barcode')])
        if code == (barang.barcode or ''):
            message = 'Barcode sama dengan barcode sekarang.'
            raise PostError(message, errors=[field_error(message, field='barcode')])
        clash = holders(code, exclude=barang.pk)
        if clash:
            names = ', '.join(f"{row['id']} {row['nama']}" for row in clash)
            message = f'Barcode {code} sudah dipakai: {names}.'
            raise PostError(message, errors=[field_error(message, field='barcode')], payload={'holders': clash})
        lama = barang.barcode or ''
        barang.barcode = code
        barang.save(update_fields=['barcode'])
        BarcodeHistori.objects.create(
            barang=barang,
            barcode_lama=lama,
            barcode_baru=code,
            sumber=BarcodeHistori.Sumber.OTOMATIS if otomatis else BarcodeHistori.Sumber.MANUAL,
            user=user,
        )
    return barang


def barang_barcode_detail(barang):
    rak_ids = set(LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).values_list('pk', flat=True))
    stock = [
        {'lokasi': lokasi_id, 'qty': qty}
        for lokasi_id, qty in Stock.objects.filter(barang_id=barang.pk, qty__gt=0)
        .order_by('lokasi_id').values_list('lokasi_id', 'qty')
        if lokasi_id == settings.GUDANG_ID or lokasi_id in rak_ids
    ]
    histori = [
        {
            'barcode_lama': row.barcode_lama,
            'barcode_baru': row.barcode_baru,
            'sumber': row.sumber,
            'user': row.user.username,
            'waktu': row.waktu.isoformat(),
        }
        for row in barang.barcode_histori.select_related('user')[:20]
    ]
    return {
        'id': barang.pk,
        'nama': barang.nama,
        'barcode': barang.barcode or '',
        'aktif': barang.aktif,
        'stock': stock,
        'qty_gudang': sum(row['qty'] for row in stock),
        'ganda': holders(barang.barcode, exclude=barang.pk) if barang.barcode else [],
        'histori': histori,
    }


# Barcode ganda --------------------------------------------------------------------------

def _shared_codes():
    return (
        Barang.objects.exclude(barcode__isnull=True).exclude(barcode='')
        .values('barcode').annotate(n=Count('pk')).filter(n__gt=1)
        .values_list('barcode', flat=True)
    )


def barcode_ganda():
    codes = sorted(_shared_codes())
    rows = list(Barang.objects.filter(barcode__in=codes).order_by('barcode', 'pk'))
    qty = defaultdict(int)
    rak_ids = list(LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).values_list('pk', flat=True))
    for barang_id, total in (
        Stock.objects.filter(barang_id__in=[row.pk for row in rows], lokasi_id__in=[settings.GUDANG_ID, *rak_ids])
        .values_list('barang_id').annotate(total=Sum('qty'))
    ):
        qty[barang_id] = total or 0
    groups = []
    for code in codes:
        groups.append({
            'barcode': code,
            'barang': [
                {
                    'id': row.pk,
                    'nama': row.nama,
                    'aktif': row.aktif,
                    'stock': qty.get(row.pk, 0),
                    'tanggal_terakhir_datang': (
                        row.tanggal_terakhir_datang.isoformat() if row.tanggal_terakhir_datang else None
                    ),
                }
                for row in rows if row.barcode == code
            ],
        })
    return groups


def jumlah_ganda():
    return _shared_codes().count()
