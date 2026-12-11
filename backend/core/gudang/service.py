"""In-warehouse stock admin: Pindah barang, Belum di rak, Stock per lokasi, Cetak Barcode.

Map: map/processes/pindah-barang.md and cetak-barcode.md. Every stock change goes through the posting layer in
core.sales.stock: lock_barang first, then post_log, so a row never goes below 0 and
two posts on one barang run one after the other.
"""

import re
from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.utils import timezone

from core.models import (
    Barang,
    BarangPindah,
    BarcodeHistori,
    Kunci,
    LokasiStock,
    ReferenceDocument,
    ReservasiPacking,
    Stock,
    StockLog,
)
from core.registration.parsing import as_text, field_error
from core.sales.stock import (
    DLV01,
    OUT01,
    RSK01,
    PostError,
    lock_barang,
    open_sisa_by_row,
    post_log,
)

MAX_LINES = 100
INT_RE = re.compile(r'\d+')
# Stock on the gudang floor longer than this is red on Belum di rak.
UMUR_MERAH = timedelta(hours=24)

# Roles a lokasi can play inside the warehouse.
GUDANG = 'GUDANG'
RAK = 'RAK'
RAK_NONAKTIF = 'RAK_NONAKTIF'
PACKING = 'PACKING'
RUSAK = 'RUSAK'

ROLE_LABEL = {
    GUDANG: 'Gudang (belum di rak)',
    RAK: 'Rak',
    RAK_NONAKTIF: 'Rak nonaktif',
    PACKING: 'Area packing',
    RUSAK: 'Barang rusak',
}

# dari role -> ke roles allowed. See map/processes/pindah-barang.md.
ALLOWED = {
    GUDANG: {RAK, RUSAK},
    RAK: {RAK, GUDANG, RUSAK},
    RAK_NONAKTIF: {RAK, GUDANG, RUSAK},
    PACKING: {RAK, GUDANG, RUSAK},
    RUSAK: {RAK, GUDANG},
}
# Roles whose stock counts as computer stock. A move from outside into these runs the waiting retry.
SELLABLE_ROLES = {GUDANG, RAK}


def _new_document(code, user):
    try:
        return ReferenceDocument.buat(code, user)
    except ValueError as exc:
        raise PostError(str(exc)) from exc


def _raise_if(errors, message='Periksa isian yang ditandai.'):
    if errors:
        raise PostError(message, errors=errors)


def role_of(lokasi):
    """The role a LokasiStock plays inside the warehouse, or None when it is outside it."""
    if lokasi is None:
        return None
    if lokasi.pk == settings.GUDANG_ID:
        return GUDANG if lokasi.aktif and lokasi.tipe == LokasiStock.Tipe.GUDANG else None
    if lokasi.pk == RSK01:
        return RUSAK if lokasi.aktif else None
    if lokasi.tipe == LokasiStock.Tipe.RAK:
        return RAK if lokasi.aktif else RAK_NONAKTIF
    if lokasi.tipe == LokasiStock.Tipe.DELIVERY and lokasi.pk not in (DLV01, OUT01):
        return PACKING if lokasi.aktif else None
    return None


def warehouse_lokasi():
    """Every lokasi that plays a role inside the warehouse, with that role, in id order."""
    rows = LokasiStock.objects.filter(
        Q(pk=settings.GUDANG_ID) | Q(pk=RSK01) | Q(tipe=LokasiStock.Tipe.RAK) | Q(tipe=LokasiStock.Tipe.DELIVERY)
    ).order_by('pk')
    result = []
    for row in rows:
        role = role_of(row)
        if role is not None:
            result.append((row, role))
    return result


# Pindah barang -------------------------------------------------------------------

def _parse_lines(raw_lines):
    if not isinstance(raw_lines, list):
        raise PostError('Baris pindah tidak valid.')
    lines = []
    errors = []
    for index, raw in enumerate(raw_lines):
        raw = raw if isinstance(raw, dict) else {}
        barang_id = as_text(raw.get('barang'))
        dari_id = as_text(raw.get('dari')).upper()
        ke_id = as_text(raw.get('ke')).upper()
        qty_text = as_text(raw.get('qty'))
        if not (barang_id or dari_id or ke_id or qty_text):
            continue  # A blank line is dropped.
        qty = int(qty_text) if INT_RE.fullmatch(qty_text) else 0
        if qty < 1:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', field='qty', index=index))
        lines.append({'index': index, 'barang': barang_id, 'dari': dari_id, 'ke': ke_id, 'qty': qty})
    if not lines:
        raise PostError('Isi paling sedikit satu baris.')
    if len(lines) > MAX_LINES:
        raise PostError(f'Paling banyak {MAX_LINES} baris.')
    _raise_if(errors)
    return lines


def _check_ends(lines):
    lokasi_ids = {line['dari'] for line in lines} | {line['ke'] for line in lines}
    lokasi = {row.pk: row for row in LokasiStock.objects.filter(pk__in=lokasi_ids)}
    barang = {row.pk: row for row in Barang.objects.filter(pk__in={line['barang'] for line in lines})}
    errors = []
    for line in lines:
        index = line['index']
        if line['barang'] not in barang:
            errors.append(field_error('Barang tidak dikenal.', field='barang', index=index))
        dari_role = role_of(lokasi.get(line['dari']))
        ke_role = role_of(lokasi.get(line['ke']))
        if dari_role is None:
            errors.append(field_error(
                'Asal harus gudang, rak, area packing, atau RSK01.', field='dari', index=index,
            ))
        if ke_role is None or ke_role not in ALLOWED.get(dari_role, set()):
            errors.append(field_error(
                'Tujuan tidak boleh untuk asal ini. Rak tujuan harus aktif.', field='ke', index=index,
            ))
        elif line['dari'] == line['ke']:
            errors.append(field_error('Asal dan tujuan harus berbeda.', field='ke', index=index))
        line['dari_role'] = dari_role
        line['ke_role'] = ke_role
    _raise_if(errors)


def available_on(barang_ids, lokasi_ids):
    """{(barang, lokasi): Stock.qty minus open claims} for these rows."""
    qty = {
        (b, l): q
        for b, l, q in Stock.objects.filter(barang_id__in=barang_ids, lokasi_id__in=lokasi_ids)
        .values_list('barang_id', 'lokasi_id', 'qty')
    }
    sisa = open_sisa_by_row(barang_ids)
    return {key: qty.get(key, 0) - sisa.get(key, 0) for key in {*qty, *sisa}}


def pindah(raw_lines, user):
    """Post Pindah barang: one BarangPindah and one StockLog per line, all or nothing."""
    from core.sales import reserve

    lines = _parse_lines(raw_lines)
    _check_ends(lines)
    barang_ids = sorted({line['barang'] for line in lines})
    # Barang whose computer stock goes up: a move from outside it into it.
    increasing = sorted({
        line['barang'] for line in lines
        if line['ke_role'] in SELLABLE_ROLES and line['dari_role'] not in SELLABLE_ROLES
    })
    with transaction.atomic():
        lock_barang(barang_ids)
        candidates = reserve.waiting_candidates(increasing) if increasing else []
        available = available_on(barang_ids, {line['dari'] for line in lines})
        packing = {line['dari'] for line in lines if line['dari_role'] == PACKING}
        if packing:
            # Packed qty waiting for its load stays on the packing area: only the left-over moves.
            for key, waiting in _packed_waiting(packing).items():
                if key in available:
                    available[key] -= waiting
        errors = []
        for line in lines:
            key = (line['barang'], line['dari'])
            left = available.get(key, 0)
            if line['qty'] > left:
                errors.append(field_error(f'Tersedia {max(left, 0)}.', field='qty', index=line['index']))
            available[key] = left - line['qty']
        if errors:
            raise PostError('Stock tidak cukup. Jumlah tersedia sudah diperbarui.', errors=errors)
        moves = []
        for line in lines:
            dokumen = _new_document('BP', user)
            move = BarangPindah(
                dokumen=dokumen, barang_id=line['barang'], dari_id=line['dari'], ke_id=line['ke'], qty=line['qty'],
            )
            move.save()
            post_log(
                barang_id=line['barang'], dari_id=line['dari'], ke_id=line['ke'],
                qty=line['qty'], reference_doc=dokumen, user=user,
            )
            moves.append(move)
        work_orders = []
        if candidates:
            try:
                with transaction.atomic():
                    work_orders = reserve.run_waiting_retry(candidates, user)
            except PostError:
                work_orders = []  # The moves stand; the order waits for the next increase.
    return moves, work_orders


def last_rak(barang_ids):
    """{barang: the rak that last received it through a BarangPindah}."""
    result = {}
    rows = (
        BarangPindah.objects.filter(barang_id__in=barang_ids, ke__tipe=LokasiStock.Tipe.RAK, ke__aktif=True)
        .order_by('-dokumen__dibuat')
        .values_list('barang_id', 'ke_id')
    )
    for barang_id, ke_id in rows:
        result.setdefault(barang_id, ke_id)
    return result


def serialize_move(move):
    return {
        'id': move.pk,
        'tanggal': move.dokumen.dibuat.isoformat(),
        'user': move.dokumen.user.username,
        'barang': move.barang_id,
        'nama': move.barang.nama,
        'dari': move.dari_id,
        'ke': move.ke_id,
        'qty': move.qty,
    }


# Belum di rak ----------------------------------------------------------------------

def belum_di_rak(now=None):
    """Rows of qty on the gudang floor, oldest first, with age and the red flag."""
    now = now or timezone.now()
    rows = list(
        Stock.objects.filter(lokasi_id=settings.GUDANG_ID, qty__gt=0)
        .select_related('barang')
        .order_by('masuk_sejak', 'barang_id')
    )
    barang_ids = [row.barang_id for row in rows]
    sisa = open_sisa_by_row(barang_ids)
    saran = last_rak(barang_ids)
    result = []
    for row in rows:
        claimed = sisa.get((row.barang_id, row.lokasi_id), 0)
        umur = (now - row.masuk_sejak) if row.masuk_sejak else None
        result.append({
            'barang': row.barang_id,
            'nama': row.barang.nama,
            'barcode': row.barang.barcode or '',
            'lokasi': row.lokasi_id,
            'qty': row.qty,
            'diklaim': claimed,
            'tersedia': row.qty - claimed,
            'masuk_sejak': row.masuk_sejak.isoformat() if row.masuk_sejak else None,
            'umur_jam': int(umur.total_seconds() // 3600) if umur is not None else None,
            'merah': bool(umur is not None and umur > UMUR_MERAH),
            'saran_rak': saran.get(row.barang_id),
        })
    return result


def jumlah_merah(now=None):
    now = now or timezone.now()
    return Stock.objects.filter(
        lokasi_id=settings.GUDANG_ID, qty__gt=0, masuk_sejak__lt=now - UMUR_MERAH,
    ).count()


# Stock per lokasi ---------------------------------------------------------------------

def _packed_waiting(lokasi_ids):
    """{(barang, packing lokasi): qty packed there for work orders that are not loaded yet}."""
    loaded = StockLog.objects.filter(
        reference_doc_id=OuterRef('stock_reservasi__work_order_detail__work_order_id'),
        ke_id=DLV01,
        qty__gt=0,
    )
    rows = (
        ReservasiPacking.objects.filter(lokasi_id__in=lokasi_ids, qty__gt=0)
        .annotate(loaded=Exists(loaded))
        .filter(loaded=False)
        .values('stock_reservasi__work_order_detail__barang_id', 'lokasi_id')
        .annotate(total=Sum('qty'))
    )
    return {
        (row['stock_reservasi__work_order_detail__barang_id'], row['lokasi_id']): row['total'] for row in rows
    }


def stock_per_lokasi(barang_id=None, lokasi_id=None):
    """Stock rows inside the warehouse, filtered by barang and/or lokasi."""
    roles = {row.pk: (row, role) for row, role in warehouse_lokasi()}
    qs = Stock.objects.filter(lokasi_id__in=list(roles), qty__gt=0).select_related('barang')
    if barang_id:
        qs = qs.filter(barang_id=barang_id)
    if lokasi_id:
        qs = qs.filter(lokasi_id=lokasi_id)
    rows = list(qs.order_by('lokasi_id', 'barang_id')[:2000])
    barang_ids = sorted({row.barang_id for row in rows})
    sisa = open_sisa_by_row(barang_ids)
    packing_ids = [pk for pk, (_, role) in roles.items() if role == PACKING]
    waiting = _packed_waiting(packing_ids) if packing_ids else {}
    result = []
    for row in rows:
        lokasi, role = roles[row.lokasi_id]
        claimed = sisa.get((row.barang_id, row.lokasi_id), 0)
        entry = {
            'barang': row.barang_id,
            'nama': row.barang.nama,
            'barcode': row.barang.barcode or '',
            'lokasi': row.lokasi_id,
            'lokasi_nama': lokasi.nama,
            'peran': role,
            'peran_label': ROLE_LABEL[role],
            'qty': row.qty,
            'diklaim': claimed,
            'tersedia': row.qty - claimed,
            'masuk_sejak': row.masuk_sejak.isoformat() if row.masuk_sejak else None,
            'sisa_packing': None,
        }
        if role == PACKING:
            # Qty here that no unloaded work order is waiting for: put it back on a rak.
            entry['sisa_packing'] = max(row.qty - waiting.get((row.barang_id, row.lokasi_id), 0), 0)
            entry['tersedia'] = entry['sisa_packing']
        result.append(entry)
    return result


def lokasi_options():
    return [
        {'id': row.pk, 'nama': row.nama, 'peran': role, 'peran_label': ROLE_LABEL[role], 'aktif': row.aktif}
        for row, role in warehouse_lokasi()
    ]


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


def warehouse_qty(barang_id):
    """Qty on the gudang floor plus every rak. The default label count."""
    rak_ids = LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).values_list('pk', flat=True)
    total = Stock.objects.filter(
        barang_id=barang_id, lokasi_id__in=[settings.GUDANG_ID, *rak_ids],
    ).aggregate(total=Sum('qty'))['total']
    return total or 0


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
