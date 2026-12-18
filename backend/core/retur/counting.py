"""Retur on the warehouse app (owner, 2026-12-18). Map: map/processes/retur-customer.md.

A worker with the Retur tick sees every customer retur not counted yet (SR / OR / KR / TR), picks
the one whose goods are in front of them (Hitung Retur) and counts it blind: the barang are
listed, never the qty the admin entered. Kirim compares the count with ``qty_diajukan``, like
the Checker: a barang that differs is named with no qty and no direction, and the worker counts
again (Hitung Ulang) or sends the count as it is (Terima Hitungan). A count above the retur is
never accepted: the extra units are set aside for the admin, who enters another retur.

An accepted count is final, in one transaction: each line's ``qty_diterima``; a StockLog
OUT01 -> lantai (settings.GUDANG_ID) per barang under the retur's document, so the units are in
Belum di rak; for a KR the same qty leaves the KonsinyasiStock of its lokasi; then the pending
release, since computer stock went up. Declared units that did not arrive move nothing.
"""

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.errors import PostError
from core.models import LokasiStock
from core.stock import OUT01, lock_barang, post_konsinyasi, post_log, require_lokasi

from .customer import DIAJUKAN, KINDS, SEDANG_DIHITUNG, load, load_sumber, retur_state, tujuan

MAX_QTY = 1_000_000


def _tujuan(kind, header):
    return tujuan(kind, load_sumber(kind, getattr(header, f'{kind.sumber}_id')))


def _waiting_row(kind, header):
    """One retur in the list a worker chooses from: who it is from and how many barang, no qty."""
    return {
        'id': header.pk,
        'type': kind.code,
        'type_label': kind.label,
        'tujuan': _tujuan(kind, header),
        'tanggal': header.tanggal.isoformat(),
        'barang': header.details.count(),
    }


def _active(user):
    """(kind, retur) this worker took and has not counted, or (None, None)."""
    for kind in KINDS.values():
        header = (
            kind.header_model.objects.select_related('dokumen', 'penghitung')
            .filter(penghitung=user, batal=False, dihitung__isnull=True)
            .order_by('diterima', 'pk')
            .first()
        )
        if header is not None:
            return kind, header
    return None, None


def _retur_json(kind, header):
    """What the worker counts: who it comes back from and the barang. Never a qty (blind count)."""
    lines = header.details.select_related('barang').order_by('barang__nama', 'barang_id')
    return {
        'id': header.pk,
        'type': kind.code,
        'type_label': kind.label,
        'tujuan': _tujuan(kind, header),
        'tanggal': header.tanggal.isoformat(),
        'barang': [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'satuan': line.barang.satuan,
                'barcode': line.barang.barcode or '',
            }
            for line in lines
        ],
    }


def current(user):
    """The Retur screen: the worker's own retur (or None) and every retur waiting to be counted."""
    kind, header = _active(user)
    waiting = []
    for each in KINDS.values():
        rows = each.header_model.objects.filter(batal=False, dihitung__isnull=True, penghitung__isnull=True)
        waiting.extend(_waiting_row(each, row) for row in rows)
    waiting.sort(key=lambda row: (row['tanggal'], row['id']))
    return {
        'retur': _retur_json(kind, header) if header is not None else None,
        'antrian': waiting,
    }


def terima(user, doc_id):
    """Hitung Retur: take one retur to count. A guarded update, so two workers never take the
    same one; a worker counts one retur at a time."""
    doc_id = str(doc_id or '').strip()
    with transaction.atomic():
        _, active = _active(user)
        if active is not None and active.pk != doc_id:
            raise PostError(f'Selesaikan dulu retur {active.pk}.', status=409)
        if active is None:
            kind, header = load(doc_id)
            state = retur_state(header)
            if state != DIAJUKAN:
                raise PostError(
                    'Retur ini sedang dihitung orang lain.' if state == SEDANG_DIHITUNG
                    else 'Retur ini tidak menunggu dihitung.',
                    status=409,
                )
            taken = kind.header_model.objects.filter(
                pk=doc_id, penghitung__isnull=True, batal=False, dihitung__isnull=True,
            ).update(penghitung=user, diterima=timezone.now())
            if not taken:
                raise PostError('Retur ini sedang dihitung orang lain.', status=409)
        return current(user)


def _parse_counts(raw, by_barang):
    """{barang_id: qty counted} from [{barang, qty}]. A barang not listed counts as 0."""
    if not isinstance(raw, list):
        return {}, ['Hitungan tidak terbaca.']
    counts, errors = {}, []
    for item in raw:
        item = item if isinstance(item, dict) else {}
        barang_id = str(item.get('barang') or '').strip()
        text = str(item.get('qty') if item.get('qty') is not None else '').strip()
        if not barang_id:
            continue
        if barang_id not in by_barang:
            errors.append(f'Barang {barang_id} tidak ada di retur ini.')
        elif barang_id in counts:
            errors.append(f'Barang {barang_id} dikirim dua kali.')
        elif not text.isdigit() or int(text) > MAX_QTY:
            errors.append(f'Jumlah {by_barang[barang_id].barang.nama} harus angka 0 atau lebih.')
        else:
            counts[barang_id] = int(text)
    return counts, errors


def selesai(user, doc_id, raw_counts, terima_selisih=False):
    """Finish the count. One transaction; nothing is written while a barang differs and
    ``terima_selisih`` (Terima Hitungan) is not given, or while any barang is counted above the retur."""
    from core.sales.reserve import pending_candidates, release_pending

    with transaction.atomic():
        kind, header = load(str(doc_id or '').strip(), lock=True)
        if header.batal:
            raise PostError('Retur ini sudah dibatalkan admin.', status=409)
        if header.dihitung is not None:
            raise PostError('Retur ini sudah selesai dihitung.', status=409)
        if header.penghitung_id != user.pk:
            raise PostError('Retur ini tidak sedang Anda hitung.', status=403)
        lines = list(header.details.select_related('barang').order_by('barang_id'))
        lock_barang([line.barang_id for line in lines])
        by_barang = {line.barang_id: line for line in lines}
        counts, errors = _parse_counts(raw_counts, by_barang)
        if errors:
            raise PostError('Hitungan belum dapat disimpan.', errors=[{'message': e} for e in errors])

        selisih = [
            {'barang': line.barang_id, 'nama': line.barang.nama, 'satuan': line.barang.satuan}
            for line in lines if counts.get(line.barang_id, 0) != line.qty_diajukan
        ]
        lebih = any(counts.get(line.barang_id, 0) > line.qty_diajukan for line in lines)
        if selisih and (lebih or not terima_selisih):
            raise PostError(
                'Jumlah belum sesuai dengan retur.',
                payload={'selisih': selisih, 'bisa_terima': not lebih},
                status=409,
            )

        returned = [line for line in lines if counts.get(line.barang_id, 0) > 0]
        if returned:
            require_lokasi(settings.GUDANG_ID, LokasiStock.Tipe.LANTAI)
            require_lokasi(OUT01, LokasiStock.Tipe.DELIVERY)
        candidates = pending_candidates([line.barang_id for line in returned])
        now = timezone.now()
        for line in lines:
            counted = counts.get(line.barang_id, 0)
            line.qty_diterima = counted
            line.save(update_fields=['qty_diterima'])
            if counted <= 0:
                continue
            post_log(
                barang_id=line.barang_id, dari_id=OUT01, ke_id=settings.GUDANG_ID, qty=counted,
                reference_doc=header.dokumen, user=user, when=now,
            )
            if kind.code == 'KR':
                post_konsinyasi(
                    barang_id=line.barang_id, lokasi_id=header.lokasi_id, qty=-counted,
                    reference_doc=header.dokumen, user=user, when=now,
                )
        header.dihitung = now
        header.save(update_fields=['dihitung'])
        released = release_pending(candidates, user)
        return {
            'retur': header.pk,
            'dihitung': sum(line.qty_diterima for line in lines),
            'work_orders_created': released,
        }
