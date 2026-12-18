"""Saran Purchase Order: what Order Ditolak lines did not get, as suggestions to buy.

Map: map/objects/inbound/saran-purchase-order.md.

- Written with every OrderDitolak (``create_for``), one per OrderDitolakDetail: barang and
  qty = qty_ditolak, copied. It is not a document.
- ``status`` (never deleted): PENDING until a Purchase Order is made from it (DALAM_PROSES;
  back to PENDING if that PO is cancelled or drops its barang), then FULFILLED when the PO's
  Penerimaan Barang is created; or until someone on the System Controls dismiss list sets a
  PENDING one aside (DISMISSED, with who, when and why).
- A Penerimaan Barang Edit that lowers a received qty writes NEW PENDING saran for the
  shortfall (``remake_after_edit``); the fulfilled ones stay FULFILLED.
- An opname reprocess that makes an OD line refuse more raises its PENDING saran, or adds a
  NEW PENDING one for the growth (``grow``).
- Grouped by the barang's supplier_default, the admin makes one Purchase Order per supplier
  from PENDING saran (``link`` runs inside create_po); the PO form can still change qty and prices.
"""

from collections import defaultdict

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from core.access import may_dismiss_saran
from core.errors import PostError
from core.models import OrderDitolakDetail, SaranPurchaseOrder, Supplier
from core.registration.parsing import field_error

Status = SaranPurchaseOrder.Status
PENDING = Status.PENDING
DALAM_PROSES = Status.DALAM_PROSES
FULFILLED = Status.FULFILLED
DISMISSED = Status.DISMISSED
ALL = 'ALL'
MAX_ALASAN = 200


def create_for(order_ditolak, lines=None):
    """One PENDING saran per line of an OrderDitolak: every line of a just-written OD, or the
    ``lines`` just added to an existing one. Same transaction as the OD."""
    if lines is None:
        lines = OrderDitolakDetail.objects.filter(order_ditolak=order_ditolak, qty_ditolak__gt=0)
    SaranPurchaseOrder.objects.bulk_create([
        SaranPurchaseOrder(order_ditolak_detail=line, barang_id=line.barang_id, qty=line.qty_ditolak)
        for line in lines
    ])


def grow(line, extra):
    """An OD line now refuses ``extra`` more (an opname reprocess, owner 2026-12-17).

    Its newest PENDING saran is raised by ``extra``; when it has none (each was made into a
    Purchase Order, fulfilled or dismissed), a NEW PENDING saran is added for ``extra``, with
    ``asal`` = the line's original saran. Nothing else of the line changes.
    """
    if extra <= 0:
        return
    rows = SaranPurchaseOrder.objects.select_for_update().filter(order_ditolak_detail=line)
    pending = rows.filter(status=PENDING).order_by('-pk').first()
    if pending is not None:
        pending.qty += extra
        pending.save(update_fields=['qty'])
        return
    original = rows.filter(asal__isnull=True).first()
    if original is None:
        SaranPurchaseOrder.objects.create(order_ditolak_detail=line, barang_id=line.barang_id, qty=extra)
        return
    SaranPurchaseOrder.objects.create(order_ditolak_detail=line, barang_id=line.barang_id, qty=extra, asal=original)


def queryset(params):
    """Saran for the list: ``status`` PENDING (default), DALAM_PROSES, FULFILLED, DISMISSED or ALL;
    ``supplier`` = the barang's default supplier; ``q`` = barang or order id."""
    qs = SaranPurchaseOrder.objects.select_related(
        'barang', 'barang__supplier_default', 'purchase_order', 'dismissed_by',
        'order_ditolak_detail', 'order_ditolak_detail__order_ditolak',
    )
    status = (params.get('status') or PENDING).upper()
    if status in Status.values:
        qs = qs.filter(status=status)
    elif status != ALL:
        qs = qs.none()
    supplier = (params.get('supplier') or '').strip().upper()
    if supplier:
        qs = qs.filter(barang__supplier_default_id=supplier)
    query = (params.get('q') or '').strip()
    if query:
        qs = qs.filter(
            Q(barang_id__icontains=query) | Q(barang__nama__icontains=query)
            | Q(order_ditolak_detail__order_ditolak__order_id__icontains=query)
            | Q(penerimaan_barang_edit_id__icontains=query)
        )
    return qs.order_by('-dibuat', '-pk')


def counts():
    """{status: number of saran}, every status present."""
    result = {value: 0 for value in Status.values}
    for row in SaranPurchaseOrder.objects.values('status').annotate(total=Count('pk')):
        result[row['status']] = row['total']
    return result


def serialize(saran):
    from .service import last_buy_price

    od_line = saran.order_ditolak_detail
    barang = saran.barang
    return {
        'id': saran.pk,
        'barang': barang.pk,
        'nama': barang.nama,
        'satuan': barang.satuan,
        'aktif': barang.aktif,
        'supplier': barang.supplier_default_id,
        'supplier_nama': barang.supplier_default.nama,
        'last_price': str(last_buy_price(barang.supplier_default_id, barang)),
        'qty': saran.qty,
        'alasan': od_line.alasan,
        'order_ditolak': od_line.order_ditolak_id,
        'order': od_line.order_ditolak.order_id,
        'dibuat': saran.dibuat.isoformat(),
        'status': saran.status,
        'purchase_order': saran.purchase_order_id,
        'dismissed_by': saran.dismissed_by.username if saran.dismissed_by_id else None,
        'dismissed_at': saran.dismissed_at.isoformat() if saran.dismissed_at else None,
        'alasan_dismiss': saran.alasan_dismiss,
        'asal': saran.asal_id,
        'penerimaan_barang_edit': saran.penerimaan_barang_edit_id,
    }


def suppliers():
    """PENDING saran per supplier (the barang's supplier_default): items and total qty."""
    totals = defaultdict(lambda: {'items': 0, 'qty': 0, 'barang': set()})
    for supplier_id, barang_id, qty in SaranPurchaseOrder.objects.filter(status=PENDING).values_list(
        'barang__supplier_default_id', 'barang_id', 'qty'
    ):
        row = totals[supplier_id]
        row['items'] += 1
        row['qty'] += qty
        row['barang'].add(barang_id)
    names = {s.pk: s for s in Supplier.objects.filter(pk__in=list(totals))}
    return [
        {
            'supplier': supplier_id,
            'nama': names[supplier_id].nama,
            'aktif': names[supplier_id].aktif,
            'saran': row['items'],
            'barang': len(row['barang']),
            'qty': row['qty'],
        }
        for supplier_id, row in sorted(totals.items())
    ]


def parse_ids(raw):
    if raw in (None, ''):
        return [], []
    if not isinstance(raw, list):
        return [], [field_error('Saran harus daftar id.', field='saran')]
    ids, errors = [], []
    for item in raw:
        text = str(item).strip()
        if not text.isdigit():
            errors.append(field_error(f'Saran {text} tidak dikenal.', field='saran'))
            continue
        ids.append(int(text))
    return sorted(set(ids)), errors


def link(po, saran_ids):
    """Mark these saran DALAM_PROSES on ``po``. Each must be PENDING, for the PO's supplier, and on a PO line.

    Runs inside create_po's transaction; the rows are locked so two POs cannot take one saran.
    """
    if not saran_ids:
        return
    rows = {
        row.pk: row
        for row in SaranPurchaseOrder.objects.select_for_update(of=('self',))
        .select_related('barang')
        .filter(pk__in=saran_ids)
    }
    po_barang = set(po.details.values_list('barang_id', flat=True))
    errors = []
    for saran_id in saran_ids:
        row = rows.get(saran_id)
        if row is None:
            errors.append(field_error(f'Saran {saran_id} tidak ditemukan.', field='saran'))
        elif row.status == DISMISSED:
            errors.append(field_error(f'Saran {saran_id} sudah di-dismiss.', field='saran'))
        elif row.status != PENDING:
            errors.append(field_error(f'Saran {saran_id} sudah dipakai {row.purchase_order_id}.', field='saran'))
        elif row.barang.supplier_default_id != po.supplier_id:
            errors.append(field_error(f'Saran {saran_id}: barang {row.barang_id} bukan dari supplier ini.', field='saran'))
        elif row.barang_id not in po_barang:
            errors.append(field_error(f'Saran {saran_id}: barang {row.barang_id} tidak ada di purchase order.', field='saran'))
    if errors:
        raise PostError('Saran purchase order tidak dapat dipakai.', errors=errors, status=409)
    SaranPurchaseOrder.objects.filter(pk__in=saran_ids).update(status=DALAM_PROSES, purchase_order=po)


def unlink_removed(po):
    """After a PO edit: saran whose barang left the PO go back to PENDING."""
    SaranPurchaseOrder.objects.filter(purchase_order=po, status=DALAM_PROSES).exclude(
        barang_id__in=po.details.values_list('barang_id', flat=True)
    ).update(status=PENDING, purchase_order=None)


def release_po(po):
    """After a PO is cancelled: its saran go back to PENDING."""
    SaranPurchaseOrder.objects.filter(purchase_order=po, status=DALAM_PROSES).update(status=PENDING, purchase_order=None)


def fulfil(po):
    """After the PO's Penerimaan Barang is created: its saran are FULFILLED (owner, 2026-12-12)."""
    SaranPurchaseOrder.objects.filter(purchase_order=po, status=DALAM_PROSES).update(status=FULFILLED)


def remake_after_edit(po, edit, lines):
    """After a PE on ``po``: new PENDING saran for what a lowered qty no longer covers.

    ``lines``: [(barang_id, qty_before, qty_after)]. Per barang, S = the qty of the PO's
    FULFILLED saran; the shortfall is max(0, S - qty) before and after the PE, and only its
    growth is remade, so a PO that bought more than the saran asked only remakes once the
    received qty drops below S. The new saran are split over the fulfilled ones (newest first),
    each capped at what was not yet remade from it. A later increase does not cancel them.
    """
    for barang_id, qty_before, qty_after in lines:
        if qty_after >= qty_before:
            continue
        fulfilled = list(
            SaranPurchaseOrder.objects.select_for_update()
            .filter(purchase_order=po, barang_id=barang_id, status=FULFILLED)
            .order_by('-pk')
        )
        total = sum(row.qty for row in fulfilled)
        need = max(0, total - qty_after) - max(0, total - qty_before)
        remade = {
            row['asal']: row['qty']
            for row in SaranPurchaseOrder.objects.filter(asal__in=fulfilled, penerimaan_barang_edit__isnull=False)
            .values('asal').annotate(qty=Sum('qty'))
        }
        new_rows = []
        for row in fulfilled:
            if need <= 0:
                break
            qty = min(need, row.qty - remade.get(row.pk, 0))
            if qty > 0:
                new_rows.append(SaranPurchaseOrder(
                    order_ditolak_detail_id=row.order_ditolak_detail_id, barang_id=barang_id, qty=qty,
                    asal=row, penerimaan_barang_edit=edit,
                ))
                need -= qty
        SaranPurchaseOrder.objects.bulk_create(new_rows)


def for_po(po):
    return list(SaranPurchaseOrder.objects.filter(purchase_order=po).order_by('pk').values_list('pk', flat=True))


# Dismiss ------------------------------------------------------------------------------

def can_dismiss(user):
    """The system admin, or a karyawan on the System Controls dismiss list."""
    if user is None or not user.is_authenticated:
        return False
    return may_dismiss_saran(user.username)


def dismiss(raw_ids, alasan, user):
    """Set PENDING saran aside: status DISMISSED, who, when, why. All or nothing. Nothing is deleted."""
    if not can_dismiss(user):
        raise PostError('Anda tidak boleh dismiss saran purchase order. Minta akses di System Controls.', status=403)
    ids, errors = parse_ids(raw_ids)
    alasan = str(alasan or '').strip()
    if not ids and not errors:
        errors.append(field_error('Pilih minimal satu saran.', field='saran'))
    if not alasan:
        errors.append(field_error('Alasan wajib diisi.', field='alasan'))
    elif len(alasan) > MAX_ALASAN:
        errors.append(field_error(f'Alasan maksimal {MAX_ALASAN} karakter.', field='alasan'))
    if errors:
        raise PostError('Saran tidak dapat di-dismiss.', errors=errors)
    with transaction.atomic():
        rows = {row.pk: row for row in SaranPurchaseOrder.objects.select_for_update().filter(pk__in=ids)}
        for saran_id in ids:
            row = rows.get(saran_id)
            if row is None:
                errors.append(field_error(f'Saran {saran_id} tidak ditemukan.', field='saran'))
            elif row.status != PENDING:
                errors.append(field_error(f'Saran {saran_id} sudah {row.get_status_display()}.', field='saran'))
        if errors:
            raise PostError('Hanya saran Pending yang dapat di-dismiss.', errors=errors, status=409)
        SaranPurchaseOrder.objects.filter(pk__in=ids).update(
            status=DISMISSED, dismissed_by=user, dismissed_at=timezone.now(), alasan_dismiss=alasan,
        )
    return ids

