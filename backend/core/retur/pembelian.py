"""Purchase retur (PR): goods we send back to a supplier. Map: map/processes/retur-pembelian.md.

Owner, 2026-12-18: posted directly by the admin, with no picking, for now (a picking step comes
later), and undamaged goods only. A posted PR is final: no edit, no cancel.

Each line takes its qty the way a receipt correction (PE) lowers stock: from the lantai
(settings.GUDANG_ID) first, then unclaimed qty on any rak, which is moved to the lantai with a
StockLog under the PR; then the lantai row goes down directly, the mirror of a PB, so the PR
itself is the trail. Only qty no order has claimed is taken, so the cap is that unclaimed qty.
Barang and BarangSupplier prices, the moving average and Saran Purchase Order are untouched:
dpp and ppn on a line are what the Nota Retur Pembelian asks back from the supplier.

A PR is not a PE: a PE corrects a receipt when it arrives; a PR sends back goods that were
already in stock, as their own document, and may name barang from any receipt of the supplier.
"""

import csv
import io

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.errors import PostError
from core.models import AlasanRetur, Barang, BarangSupplier, PurchaseRetur, PurchaseReturDetail, ReferenceDocument, Stock, Supplier
from core.purchasing.service import MONEY_LIMIT, MONEY_MESSAGE, ZERO, _money, drawable_rows, last_buy_price, the_gudang
from core.registration.parsing import as_text, field_error
from core.stock import lock_barang, post_log, round_money

MAX_LINES = 100
MAX_QTY = 1_000_000


def _supplied_by(supplier_id, barang_ids):
    """Barang ids this supplier supplies: a BarangSupplier link, or the barang's default supplier."""
    linked = set(
        BarangSupplier.objects.filter(supplier_id=supplier_id, barang_id__in=list(barang_ids)).values_list('barang_id', flat=True)
    )
    default = set(
        Barang.objects.filter(supplier_default_id=supplier_id, pk__in=list(barang_ids)).values_list('pk', flat=True)
    )
    return linked | default


def tersedia(barang_id, gudang_id):
    """Unclaimed qty a PR may take: the lantai and every rak, minus open claims."""
    return sum(available for _, available in drawable_rows(barang_id, gudang_id))


def validate(header_raw, lines_raw, *, lock=False):
    """(supplier, header values, lines, errors)."""
    header_raw = header_raw if isinstance(header_raw, dict) else {}
    errors = []
    text = {name: as_text(header_raw.get(name)) for name in ('supplier', 'tanggal', 'alasan', 'keterangan')}
    supplier = None
    if not text['supplier']:
        errors.append(field_error('Wajib diisi.', field='supplier'))
    else:
        qs = Supplier.objects.all()
        if lock:
            qs = qs.select_for_update()
        supplier = qs.filter(pk=text['supplier'].upper()).first()
        if supplier is None:
            errors.append(field_error('Supplier tidak dikenal.', field='supplier'))
    tanggal = timezone.localdate()
    if text['tanggal']:
        from core.sales.orders import parse_date

        tanggal, message = parse_date(text['tanggal'])
        if message:
            errors.append(field_error(message, field='tanggal'))
    if text['alasan'] not in AlasanRetur.values:
        errors.append(field_error('Pilih alasan SALAH_KIRIM, TIDAK_LAKU, atau LAINNYA.', field='alasan'))
    if len(text['keterangan']) > 200:
        errors.append(field_error('Paling banyak 200 karakter.', field='keterangan'))
    header = {'tanggal': tanggal, 'alasan': text['alasan'], 'keterangan': text['keterangan']}

    if lines_raw is None:
        lines_raw = []
    if not isinstance(lines_raw, list):
        raise PostError('Lines harus berupa daftar.')
    rows = []
    for index, raw in enumerate(lines_raw):
        raw = raw if isinstance(raw, dict) else {}
        values = {name: as_text(raw.get(name)) for name in ('barang', 'qty', 'dpp', 'ppn')}
        if any(values.values()):
            rows.append((index, values))
    if not rows:
        errors.append(field_error('Retur harus punya paling sedikit satu baris.', field='lines'))
    if len(rows) > MAX_LINES:
        errors.append(field_error(f'Paling banyak {MAX_LINES} baris.', field='lines'))
        rows = rows[:MAX_LINES]

    ids = {values['barang'] for _, values in rows}
    if lock:
        lock_barang(ids)
    barang_by_id = Barang.objects.in_bulk(list(ids))
    supplied = _supplied_by(supplier.pk, ids) if supplier is not None else set()
    gudang_id = the_gudang().pk
    lines, seen = [], set()
    for index, values in rows:
        barang = barang_by_id.get(values['barang'])
        if barang is None:
            errors.append(field_error('Barang tidak dikenal.', index=index, field='barang'))
            continue
        if barang.pk in seen:
            errors.append(field_error('Barang yang sama hanya satu baris.', index=index, field='barang'))
            continue
        seen.add(barang.pk)
        if supplier is not None and barang.pk not in supplied:
            errors.append(field_error(f'Barang ini bukan dari supplier {supplier.pk}.', index=index, field='barang'))
        qty_text = values['qty']
        if not qty_text.isdigit() or not 1 <= int(qty_text) <= MAX_QTY:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', index=index, field='qty'))
            continue
        qty = int(qty_text)
        available = tersedia(barang.pk, gudang_id)
        if qty > available:
            errors.append(field_error(f'Stock yang belum direservasi hanya {available}.', index=index, field='qty'))
        if values['dpp']:
            dpp = _money(values['dpp'])
        else:
            dpp = round_money(last_buy_price(supplier.pk, barang) * qty) if supplier is not None else ZERO
        ppn = _money(values['ppn']) if values['ppn'] else ZERO
        if dpp is None or dpp >= MONEY_LIMIT:
            errors.append(field_error(MONEY_MESSAGE, index=index, field='dpp'))
            continue
        if ppn is None or ppn >= MONEY_LIMIT:
            errors.append(field_error(MONEY_MESSAGE, index=index, field='ppn'))
            continue
        lines.append({'barang': barang, 'qty': qty, 'dpp': dpp, 'ppn': ppn, 'tersedia': available})
    if lines and (sum(line['dpp'] for line in lines) >= MONEY_LIMIT or sum(line['ppn'] for line in lines) >= MONEY_LIMIT):
        errors.append(field_error('Total dpp atau ppn melewati batas uang.', field='lines'))
    return supplier, header, lines, errors


def _line_json(line):
    return {
        'barang': line['barang'].pk,
        'nama': line['barang'].nama,
        'satuan': line['barang'].satuan,
        'qty': line['qty'],
        'dpp': format(line['dpp'], 'f'),
        'ppn': format(line['ppn'], 'f'),
        'tersedia': line['tersedia'],
    }


def preview(header_raw, lines_raw):
    supplier, header, lines, errors = validate(header_raw, lines_raw)
    return {
        'supplier': supplier.pk if supplier else None,
        'supplier_nama': supplier.nama if supplier else None,
        'lines': [_line_json(line) for line in lines],
        'errors': errors,
        'can_post': not errors,
    }


def _take(barang_id, gudang_id, qty, dokumen, user, when):
    """Take ``qty`` unclaimed units off the gudang: rak qty is moved to the lantai first."""
    rows = drawable_rows(barang_id, gudang_id)
    if sum(available for _, available in rows) < qty:
        raise PostError(f'Stock {barang_id} yang belum direservasi tidak cukup untuk retur {qty}.')
    needed = qty
    for lokasi_id, available in rows:
        if needed <= 0:
            break
        take = min(available, needed)
        if lokasi_id != gudang_id:
            post_log(barang_id=barang_id, dari_id=lokasi_id, ke_id=gudang_id, qty=take, reference_doc=dokumen, user=user, when=when)
        needed -= take
    row = Stock.objects.select_for_update().get(barang_id=barang_id, lokasi_id=gudang_id)
    row.qty -= qty
    row.update_terakhir = timezone.localdate(when)
    row.save()


def create(header_raw, lines_raw, user):
    """Post a PR: the document and its lines, and the stock leaves the gudang, in one transaction."""
    with transaction.atomic():
        gudang = the_gudang()
        supplier, header, lines, errors = validate(header_raw, lines_raw, lock=True)
        if errors:
            raise PostError('Retur pembelian tidak dapat disimpan.', errors=errors)
        doc = ReferenceDocument.buat('PR', user)
        retur = PurchaseRetur.objects.create(dokumen=doc, supplier=supplier, **header)
        PurchaseReturDetail.objects.bulk_create([
            PurchaseReturDetail(retur=retur, barang=line['barang'], qty=line['qty'], dpp=line['dpp'], ppn=line['ppn'])
            for line in lines
        ])
        now = timezone.now()
        for line in lines:
            _take(line['barang'].pk, gudang.pk, line['qty'], doc, user, now)
        return doc.pk


def load(doc_id):
    retur = (
        PurchaseRetur.objects.select_related('dokumen', 'dokumen__user', 'supplier')
        .filter(pk=str(doc_id or '').strip())
        .first()
    )
    if retur is None:
        raise PostError('Retur pembelian tidak ditemukan.', status=404)
    return retur


def serialize(retur, *, detail=False):
    lines = list(retur.details.select_related('barang').order_by('barang_id'))
    data = {
        'id': retur.pk,
        'supplier': retur.supplier_id,
        'supplier_nama': retur.supplier.nama,
        'tanggal': retur.tanggal.isoformat(),
        'alasan': retur.alasan,
        'keterangan': retur.keterangan,
        'user': retur.dokumen.user.username,
        'dibuat': retur.dokumen.dibuat.isoformat(),
        'qty': sum(line.qty for line in lines),
        'dpp': format(sum((line.dpp for line in lines), ZERO), 'f'),
        'ppn': format(sum((line.ppn for line in lines), ZERO), 'f'),
    }
    if detail:
        data['lines'] = [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'satuan': line.barang.satuan,
                'qty': line.qty,
                'dpp': format(line.dpp, 'f'),
                'ppn': format(line.ppn, 'f'),
            }
            for line in lines
        ]
    return data


def list_queryset(query=''):
    qs = PurchaseRetur.objects.select_related('dokumen', 'dokumen__user', 'supplier')
    query = (query or '').strip()
    if query:
        qs = qs.filter(Q(dokumen__id__icontains=query) | Q(supplier__id__icontains=query) | Q(supplier__nama__icontains=query))
    return qs.order_by('-dokumen__dibuat')


NOTA_COLUMNS = ('retur_id', 'tanggal', 'supplier', 'supplier_nama', 'alasan', 'barang', 'nama', 'qty', 'dpp', 'ppn', 'total')


def nota_csv(doc_id):
    """(filename, text): the Nota Retur Pembelian, what the supplier owes us back."""
    retur = load(doc_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(NOTA_COLUMNS)
    for line in retur.details.select_related('barang').order_by('barang_id'):
        writer.writerow([
            retur.pk, retur.tanggal.isoformat(), retur.supplier_id, retur.supplier.nama, retur.alasan,
            line.barang_id, line.barang.nama, line.qty, format(line.dpp, 'f'), format(line.ppn, 'f'),
            format(line.dpp + line.ppn, 'f'),
        ])
    return f'nota-retur-pembelian-{retur.pk}.csv', buffer.getvalue()
