"""What the transformer sends in: one handler per entity. Map: map/processes/transformer-sync.md.

The transformer copies app80 and konsinyasi into b2b three times a day until the cutover,
when it and this package are removed. Every handler takes a list of rows and returns one
result per row: {key, status, warnings?, error?}. Each row runs in its own savepoint, so one
bad row never stops the rest.

Copied documents are records only (owner, 2026-12-18): nothing here posts stock, claims it or
releases pending orders. Stock is set only by Migrasi Stock (the ``stock`` and
``konsinyasi_stock`` entities). Every copied document stores its source number in
ReferenceDocument.no_sumber and is found again by it.
"""

from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import (
    Barang,
    Customer,
    CustomerPIC,
    DeliveryEdit,
    DeliveryEditDetail,
    KonsinyasiLokasi,
    KonsinyasiOrder,
    KonsinyasiOrderDetail,
    KonsinyasiPenjualan,
    KonsinyasiPenjualanDetail,
    KonsinyasiStock,
    LokasiCustomer,
    LokasiStock,
    MigrasiStock,
    MigrasiStockDetail,
    OnlineOrder,
    OnlineOrderDetail,
    OnlineStore,
    PenerimaanBarang,
    PenerimaanBarangDetail,
    PurchaseOrder,
    PurchaseOrderDetail,
    ReferenceDocument,
    SalesOrder,
    SalesOrderDetail,
    Stock,
    Supplier,
    SupplierPIC,
    SuratJalan,
    SuratJalanDetail,
    TransferOrder,
    TransferOrderDetail,
    WorkOrder,
    WorkOrderDetail,
)
from core.models.base import CorrectionReason, JenisAlamat
from core.stock import _change_row, lock_barang, post_konsinyasi

MIGRASI_USERNAME = 'MIGRASI'
MONEY_LIMIT = Decimal('10000000000000')  # money_field: 15 digits, 2 after the point
STOCK_TIPES = (LokasiStock.Tipe.RAK, LokasiStock.Tipe.LANTAI)
Doc = ReferenceDocument.DocumentType


class IngestError(Exception):
    pass


def migrasi_user():
    """The user every copied document and Migrasi Stock is made by. It cannot sign in."""
    user, created = get_user_model().objects.get_or_create(
        username=MIGRASI_USERNAME, defaults={'is_active': False},
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=['password'])
    return user


# Values -------------------------------------------------------------------------

def _text(row, key, max_length=None, *, required=False, upper=False):
    value = row.get(key)
    value = '' if value is None else str(value).strip()
    if upper:
        value = value.upper()
    if required and not value:
        raise IngestError(f'{key} wajib diisi.')
    if max_length is not None and len(value) > max_length:
        raise IngestError(f'{key} lebih dari {max_length} karakter.')
    return value


def _date(row, key, *, required=True):
    value = row.get(key)
    if value in (None, ''):
        if required:
            raise IngestError(f'{key} wajib diisi.')
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise IngestError(f'{key} bukan tanggal YYYY-MM-DD.') from exc


def _int(row, key, *, default=None, minimum=0, maximum=None):
    value = row.get(key, default)
    if value is None or isinstance(value, bool):
        raise IngestError(f'{key} wajib berupa bilangan bulat.')
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise IngestError(f'{key} wajib berupa bilangan bulat.') from exc
    if number != value and not (isinstance(value, str) and value.strip().lstrip('-').isdigit()):
        raise IngestError(f'{key} wajib berupa bilangan bulat.')
    if minimum is not None and number < minimum:
        raise IngestError(f'{key} tidak boleh di bawah {minimum}.')
    if maximum is not None and number > maximum:
        raise IngestError(f'{key} tidak boleh di atas {maximum}.')
    return number


def _money(row, key):
    value = row.get(key, 0)
    try:
        amount = Decimal(str(value if value not in (None, '') else 0)).quantize(Decimal('0.01'))
    except InvalidOperation as exc:
        raise IngestError(f'{key} bukan angka.') from exc
    if amount < 0 or amount >= MONEY_LIMIT:
        raise IngestError(f'{key} di luar batas uang.')
    return amount


def _bool(row, key, default=False):
    value = row.get(key, default)
    if isinstance(value, bool):
        return value
    if value in (0, 1, '0', '1'):
        return str(value) == '1'
    raise IngestError(f'{key} harus true atau false.')


def _clean(instance, exclude=()):
    try:
        instance.full_clean(exclude=list(exclude), validate_unique=False, validate_constraints=False)
    except ValidationError as exc:
        messages = '; '.join(f'{field}: {" ".join(errors)}' for field, errors in exc.message_dict.items())
        raise IngestError(messages) from exc


def _upsert(model, pk, values, exclude=()):
    """Create or update one row by pk. Returns (instance, created | updated | unchanged)."""
    instance = model.objects.filter(pk=pk).first()
    if instance is None:
        instance = model(pk=pk, **values)
        _clean(instance, exclude)
        instance.save(force_insert=True)
        return instance, 'created'
    changed = [name for name, value in values.items() if getattr(instance, name) != value]
    if not changed:
        return instance, 'unchanged'
    for name in changed:
        setattr(instance, name, values[name])
    _clean(instance, exclude)
    instance.save(update_fields=[name[:-3] if name.endswith('_id') else name for name in changed])
    return instance, 'updated'


def _barang(barang_id):
    if not Barang.objects.filter(pk=barang_id).exists():
        raise IngestError(f'Barang {barang_id} belum ada di b2b.')
    return barang_id


# Running a batch ----------------------------------------------------------------

def run_rows(rows, key_of, handle):
    """Run handle(row, warnings) per row in its own savepoint. Returns the results."""
    results = []
    for row in rows:
        if not isinstance(row, dict):
            results.append({'key': None, 'status': 'error', 'error': 'Baris harus berupa object.'})
            continue
        key = key_of(row)
        warnings = []
        try:
            with transaction.atomic():
                status = handle(row, warnings)
        except (IngestError, ValidationError, IntegrityError) as exc:
            message = '; '.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
            results.append({'key': key, 'status': 'error', 'error': message[:500]})
            continue
        result = {'key': key, 'status': status}
        if warnings:
            result['warnings'] = warnings
        results.append(result)
    return results


# Masters ------------------------------------------------------------------------

def _sync_pics(parent, pic_model, parent_field, pics):
    """Match PICs by (nama, no_hp); the first is the default. PICs no longer sent go non-aktif."""
    if not isinstance(pics, list) or not pics:
        raise IngestError('pics wajib diisi (minimal satu PIC).')
    existing = list(pic_model.objects.filter(**{parent_field: parent}))
    kept = []
    changed = False
    for raw in pics:
        if not isinstance(raw, dict):
            raise IngestError('pics harus berupa daftar object.')
        nama = _text(raw, 'nama', 150, required=True)
        no_hp = _text(raw, 'no_hp', 30)
        values = {'jabatan': _text(raw, 'jabatan', 100), 'email': _text(raw, 'email', 254), 'aktif': True}
        pic = next((item for item in existing if item.nama == nama and item.no_hp == no_hp), None)
        if pic is None:
            pic = pic_model(**{parent_field: parent}, nama=nama, no_hp=no_hp, **values)
            _clean(pic, exclude=[parent_field])
            pic.save()
            existing.append(pic)
            changed = True
        else:
            diff = [name for name, value in values.items() if getattr(pic, name) != value]
            if diff:
                for name in diff:
                    setattr(pic, name, values[name])
                _clean(pic, exclude=[parent_field])
                pic.save(update_fields=diff)
                changed = True
        if pic.pk not in kept:
            kept.append(pic.pk)
    for pic in existing:
        if pic.pk not in kept and pic.aktif:
            pic.aktif = False
            pic.save(update_fields=['aktif'])
            changed = True
    if parent.default_pic_id != kept[0]:
        parent.default_pic_id = kept[0]
        parent.save(update_fields=['default_pic'])
        changed = True
    return changed


def _partner_values(row):
    return {
        'nama': _text(row, 'nama', 200, required=True),
        'npwp': _text(row, 'npwp', 16),
        'alamat': _text(row, 'alamat'),
        'kota': _text(row, 'kota', 100),
        'no_telp': _text(row, 'no_telp', 30),
        'email': _text(row, 'email', 254),
        'termin_hari': _int(row, 'termin_hari', default=0, maximum=32767),
        'aktif': _bool(row, 'aktif', True),
        'keterangan': _text(row, 'keterangan'),
    }


def _partner(model, pic_model, parent_field, length, row, extra):
    pk = _text(row, 'id', length, required=True, upper=True)
    if len(pk) != length:
        raise IngestError(f'id harus {length} karakter.')
    values = {**_partner_values(row), **extra}
    tanggal_daftar = _date(row, 'tanggal_daftar', required=False)
    if tanggal_daftar is not None:
        values['tanggal_daftar'] = tanggal_daftar
    instance, status = _upsert(model, pk, values, exclude=['default_pic'])
    if _sync_pics(instance, pic_model, parent_field, row.get('pics')) and status == 'unchanged':
        status = 'updated'
    return status


def ingest_supplier(rows):
    return run_rows(rows, lambda row: row.get('id'), lambda row, warnings: _partner(
        Supplier, SupplierPIC, 'supplier', 4, row, {},
    ))


def ingest_customer(rows):
    return run_rows(rows, lambda row: row.get('id'), lambda row, warnings: _partner(
        Customer, CustomerPIC, 'customer', 6, row, {'limit_kredit': _money(row, 'limit_kredit')},
    ))


def _lokasi_customer(row, warnings):
    pk = _text(row, 'id', 6, required=True, upper=True)
    customer_id = _text(row, 'customer', 6, required=True, upper=True)
    if not Customer.objects.filter(pk=customer_id).exists():
        raise IngestError(f'Customer {customer_id} belum ada di b2b.')
    values = {
        'customer_id': customer_id,
        'nama': _text(row, 'nama', 200, required=True),
        'alamat_toko': _text(row, 'alamat_toko', required=True),
        'alamat_kirim': _text(row, 'alamat_kirim', required=True),
        'nama_pic': _text(row, 'nama_pic', 150, required=True),
        'jabatan_pic': _text(row, 'jabatan_pic', 100),
        'no_hp': _text(row, 'no_hp', 30),
        'email': _text(row, 'email', 254),
    }
    return _upsert(LokasiCustomer, pk, values, exclude=['customer'])[1]


def ingest_lokasi_customer(rows):
    return run_rows(rows, lambda row: row.get('id'), _lokasi_customer)


def _konsinyasi_lokasi(row, warnings):
    pk = _text(row, 'id', 5, required=True, upper=True)
    lokasi_id = _text(row, 'customer_lokasi', 6, required=True, upper=True)
    if not LokasiCustomer.objects.filter(pk=lokasi_id).exists():
        raise IngestError(f'Lokasi customer {lokasi_id} belum ada di b2b.')
    values = {
        'nama': _text(row, 'nama', 100, required=True),
        'customer_lokasi_id': lokasi_id,
        'aktif': _bool(row, 'aktif', True),
    }
    return _upsert(KonsinyasiLokasi, pk, values, exclude=['customer_lokasi'])[1]


def ingest_konsinyasi_lokasi(rows):
    return run_rows(rows, lambda row: row.get('id'), _konsinyasi_lokasi)


def _lokasi_stock(row, warnings):
    pk = _text(row, 'id', 5, required=True, upper=True)
    tipe = _text(row, 'tipe', upper=True) or LokasiStock.Tipe.RAK
    existing = LokasiStock.objects.filter(pk=pk).first()
    if existing is not None and existing.tipe != tipe:
        raise IngestError(f'Lokasi {pk} sudah ada dengan tipe {existing.tipe}.')
    values = {'nama': _text(row, 'nama', 100, required=True), 'tipe': tipe}
    if existing is None:
        values['aktif'] = True
    return _upsert(LokasiStock, pk, values)[1]


def ingest_lokasi_stock(rows):
    return run_rows(rows, lambda row: row.get('id'), _lokasi_stock)


def _barang_row(row, warnings):
    pk = _text(row, 'id', 7, required=True)
    supplier_id = _text(row, 'supplier_default', 4, required=True, upper=True)
    if not Supplier.objects.filter(pk=supplier_id).exists():
        raise IngestError(f'Supplier {supplier_id} belum ada di b2b.')
    blokir = _int(row, 'blokir', default=0, maximum=32767)
    values = {
        'barcode': _text(row, 'barcode', 50) or None,
        'nama': _text(row, 'nama', 200, required=True),
        'supplier_default_id': supplier_id,
        'keterangan': _text(row, 'keterangan'),
        'blokir': blokir,
        # Owner, 2026-12-18: every barang comes over; a blocked one is non-aktif.
        'aktif': blokir == 0,
    }
    tanggal_didaftar = _date(row, 'tanggal_didaftar', required=False)
    if tanggal_didaftar is not None:
        values['tanggal_didaftar'] = tanggal_didaftar
    terakhir = _date(row, 'tanggal_terakhir_datang', required=False)
    if terakhir is not None:
        pertama = Barang.objects.filter(pk=pk).values_list('tanggal_pertama_datang', flat=True).first()
        if pertama is not None and terakhir < pertama:
            warnings.append(f'tanggal_terakhir_datang {terakhir} sebelum tanggal_pertama_datang {pertama}; dipakai {pertama}.')
            terakhir = pertama
        values['tanggal_terakhir_datang'] = terakhir
    return _upsert(Barang, pk, values, exclude=['supplier_default', 'supplier_terakhir'])[1]


def ingest_barang(rows):
    return run_rows(rows, lambda row: row.get('id'), _barang_row)


def online_store_by_name(name, platform):
    store = OnlineStore.objects.filter(name=name).first()
    if store is not None:
        return store
    taken = set(OnlineStore.objects.values_list('pk', flat=True))
    free = next((f'{number:02d}' for number in range(1, 100) if f'{number:02d}' not in taken), None)
    if free is None:
        raise IngestError('Tidak ada id online store yang kosong.')
    if platform not in OnlineStore.Platform.values:
        raise IngestError(f'Platform {platform} tidak dikenal.')
    return OnlineStore.objects.create(pk=free, name=name, platform=platform)


# Stock --------------------------------------------------------------------------

def _new_migrasi(user, keterangan):
    dokumen = ReferenceDocument.buat(Doc.MIGRASI_STOCK, user)
    return MigrasiStock.objects.create(dokumen=dokumen, keterangan=keterangan[:200])


def _drop_if_empty(migrasi):
    if not migrasi.details.exists() and not migrasi.dokumen.konsinyasi_stock_logs.exists():
        dokumen = migrasi.dokumen
        migrasi.delete()
        dokumen.delete()
        return None
    return migrasi


def ingest_stock(rows):
    """Rows {barang, lokasi, qty}: each barang's whole RAK and LANTAI stock becomes what is sent.

    A barang's RAK / LANTAI rows that are not sent go to 0. One Migrasi Stock per batch holds
    every change. Rows of one barang succeed or fail together.
    """
    user = migrasi_user()
    wanted = defaultdict(dict)
    order = []
    results = []
    for row in rows:
        if not isinstance(row, dict):
            results.append({'key': None, 'status': 'error', 'error': 'Baris harus berupa object.'})
            continue
        barang_id = str(row.get('barang', '')).strip()
        if barang_id not in wanted:
            order.append(barang_id)
        try:
            lokasi_id = _text(row, 'lokasi', 5, required=True, upper=True)
            wanted[barang_id][lokasi_id] = wanted[barang_id].get(lokasi_id, 0) + _int(row, 'qty')
        except IngestError as exc:
            wanted[barang_id][None] = str(exc)
    with transaction.atomic():
        migrasi = _new_migrasi(user, f'Stock app80, {len(order)} barang')
        today = timezone.localdate()
        for barang_id in order:
            target = wanted[barang_id]
            try:
                with transaction.atomic():
                    if None in target:
                        raise IngestError(target[None])
                    _barang(barang_id)
                    lokasi_tipe = dict(LokasiStock.objects.filter(pk__in=list(target)).values_list('pk', 'tipe'))
                    for lokasi_id in target:
                        if lokasi_tipe.get(lokasi_id) not in STOCK_TIPES:
                            raise IngestError(f'Lokasi {lokasi_id} bukan RAK atau LANTAI yang terdaftar.')
                    lock_barang([barang_id])
                    current = dict(
                        Stock.objects.filter(barang_id=barang_id, lokasi__tipe__in=STOCK_TIPES)
                        .values_list('lokasi_id', 'qty')
                    )
                    changes = []
                    for lokasi_id in sorted(set(current) | set(target)):
                        before, after = current.get(lokasi_id, 0), target.get(lokasi_id, 0)
                        if before != after:
                            changes.append((lokasi_id, before, after))
                    # Decreases first, so a move between rak never needs stock that is not there yet.
                    for lokasi_id, before, after in sorted(changes, key=lambda item: item[2] - item[1]):
                        _change_row(barang_id, lokasi_id, after - before, today)
                    MigrasiStockDetail.objects.bulk_create([
                        MigrasiStockDetail(
                            migrasi=migrasi, barang_id=barang_id, lokasi_id=lokasi_id,
                            qty_sebelum=before, qty_sesudah=after,
                        )
                        for lokasi_id, before, after in changes
                    ])
            except IngestError as exc:
                results.append({'key': barang_id, 'status': 'error', 'error': str(exc)})
                continue
            results.append({'key': barang_id, 'status': 'updated' if changes else 'unchanged'})
        migrasi = _drop_if_empty(migrasi)
    return results


def ingest_konsinyasi_stock(rows):
    """Rows {barang, konsinyasi_lokasi, qty}: that one KonsinyasiStock row becomes qty."""
    user = migrasi_user()
    with transaction.atomic():
        migrasi = _new_migrasi(user, 'Stock konsinyasi')

        def handle(row, warnings):
            barang_id = _barang(_text(row, 'barang', 7, required=True))
            lokasi_id = _text(row, 'konsinyasi_lokasi', 5, required=True, upper=True)
            if not KonsinyasiLokasi.objects.filter(pk=lokasi_id).exists():
                raise IngestError(f'Konsinyasi lokasi {lokasi_id} belum ada di b2b.')
            qty = _int(row, 'qty')
            lock_barang([barang_id])
            before = (
                KonsinyasiStock.objects.filter(barang_id=barang_id, lokasi_id=lokasi_id)
                .values_list('qty', flat=True).first() or 0
            )
            if before == qty:
                return 'unchanged'
            post_konsinyasi(
                barang_id=barang_id, lokasi_id=lokasi_id, qty=qty - before,
                reference_doc=migrasi.dokumen, user=user,
            )
            MigrasiStockDetail.objects.create(
                migrasi=migrasi, barang_id=barang_id, konsinyasi_lokasi_id=lokasi_id,
                qty_sebelum=before, qty_sesudah=qty,
            )
            return 'updated'

        results = run_rows(rows, lambda row: f"{row.get('barang')}@{row.get('konsinyasi_lokasi')}", handle)
        _drop_if_empty(migrasi)
    return results


# Documents ----------------------------------------------------------------------

def _no_sumber(row, key='no_sumber'):
    return _text(row, key, 40, required=True)


def _find(document_type, no_sumber):
    return ReferenceDocument.objects.filter(document_type=document_type, no_sumber=no_sumber).first()


def _new_doc(document_type, user, tanggal, no_sumber, status):
    dokumen = ReferenceDocument.buat(
        document_type, user, tanggal=tanggal, no_sumber=no_sumber, status_sumber=status[:20],
    )
    dibuat = timezone.make_aware(datetime.combine(tanggal, time(12)))
    ReferenceDocument.objects.filter(pk=dokumen.pk).update(dibuat=dibuat)
    dokumen.dibuat = dibuat
    return dokumen


def _set_status(dokumen, status):
    if dokumen.status_sumber != status[:20]:
        dokumen.status_sumber = status[:20]
        dokumen.save(update_fields=['status_sumber'])


def _lines(row, key, fields, warnings, *, merge=('qty',), skip_zero=None):
    """Parse a document's lines. A barang sent twice is merged (its ``merge`` fields summed)."""
    raw_lines = row.get(key)
    if not isinstance(raw_lines, list):
        raise IngestError(f'{key} harus berupa daftar.')
    merged = {}
    for raw in raw_lines:
        if not isinstance(raw, dict):
            raise IngestError(f'{key} harus berupa daftar object.')
        barang_id = _text(raw, 'barang', 7, required=True)
        values = {}
        for name, kind in fields.items():
            if kind == 'money':
                values[name] = _money(raw, name)
            else:
                values[name] = _int(raw, name, default=0, minimum=None if kind == 'signed' else 0)
        if barang_id in merged:
            warnings.append(f'Barang {barang_id} muncul lebih dari sekali; qty dijumlah.')
            for name in merge:
                merged[barang_id][name] += values[name]
        else:
            merged[barang_id] = values
    if skip_zero:
        for barang_id in [b for b, values in merged.items() if values[skip_zero] <= 0]:
            warnings.append(f'Barang {barang_id} dengan {skip_zero} 0 dilewati.')
            del merged[barang_id]
    missing = sorted(set(merged) - set(Barang.objects.filter(pk__in=list(merged)).values_list('pk', flat=True)))
    if missing:
        raise IngestError(f'Barang belum ada di b2b: {", ".join(missing[:10])}.')
    return merged


def _replace_lines(manager, model, fk_name, owner, lines, compare):
    """Make owner's lines equal to ``lines`` ({barang: values}). Returns True when anything changed."""
    current = {
        row['barang_id']: tuple(row[name] for name in compare)
        for row in manager.values('barang_id', *compare)
    }
    wanted = {barang_id: tuple(values[name] for name in compare) for barang_id, values in lines.items()}
    if current == wanted:
        return False
    manager.all().delete()
    model.objects.bulk_create([
        model(**{fk_name: owner}, barang_id=barang_id, **values) for barang_id, values in lines.items()
    ])
    return True


def _delete_document(header):
    dokumen = header.dokumen
    header.delete()
    dokumen.delete()


def _delete_surat_jalan(work_order):
    try:
        surat_jalan = work_order.surat_jalan
    except SuratJalan.DoesNotExist:
        surat_jalan = None
    if surat_jalan is not None:
        _delete_document(surat_jalan)
    _delete_document(work_order)


# Purchase Order and Penerimaan Barang ---------------------------------------------

def _purchase_order(row, warnings, user):
    no_sumber = _no_sumber(row)
    status = _text(row, 'status', 20)
    dokumen = _find(Doc.PURCHASE_ORDER, no_sumber)
    if _bool(row, 'batal'):
        if dokumen is None:
            return 'skipped'
        order = dokumen.purchase_order
        _set_status(dokumen, status)
        if order.batal:
            return 'unchanged'
        order.batal = True
        order.save(update_fields=['batal'])
        return 'batal'
    supplier_id = _text(row, 'supplier', 4, required=True, upper=True)
    if not Supplier.objects.filter(pk=supplier_id).exists():
        raise IngestError(f'Supplier {supplier_id} belum ada di b2b.')
    tanggal = _date(row, 'tanggal')
    lines = _lines(row, 'lines', {'qty': 'int', 'dpp': 'money', 'ppn': 'money'}, warnings,
                   merge=('qty', 'dpp', 'ppn'), skip_zero='qty')
    if not lines:
        raise IngestError('PO tanpa baris.')
    header = {
        'supplier_id': supplier_id,
        'tanggal': tanggal,
        'dpp': sum((line['dpp'] for line in lines.values()), Decimal('0')),
        'ppn': sum((line['ppn'] for line in lines.values()), Decimal('0')),
        'batal': False,
    }
    if dokumen is None:
        dokumen = _new_doc(Doc.PURCHASE_ORDER, user, tanggal, no_sumber, status)
        order = PurchaseOrder.objects.create(dokumen=dokumen, **header)
        _replace_lines(order.details, PurchaseOrderDetail, 'purchase_order', order, lines, ('qty', 'dpp', 'ppn'))
        return 'created'
    order = dokumen.purchase_order
    _set_status(dokumen, status)
    changed = [name for name, value in header.items() if getattr(order, name) != value]
    if changed:
        for name in changed:
            setattr(order, name, header[name])
        order.save()
    lines_changed = _replace_lines(order.details, PurchaseOrderDetail, 'purchase_order', order, lines, ('qty', 'dpp', 'ppn'))
    return 'updated' if changed or lines_changed else 'unchanged'


def ingest_purchase_order(rows):
    user = migrasi_user()
    return run_rows(rows, lambda row: row.get('no_sumber'), lambda row, warnings: _purchase_order(row, warnings, user))


def _penerimaan(row, warnings, user):
    no_sumber = _no_sumber(row)
    status = _text(row, 'status', 20)
    dokumen = _find(Doc.PENERIMAAN_BARANG, no_sumber)
    if _bool(row, 'batal'):
        if dokumen is None:
            return 'skipped'
        _delete_document(dokumen.penerimaan_barang)
        return 'deleted'
    po_sumber = _no_sumber(row, 'purchase_order')
    po_doc = _find(Doc.PURCHASE_ORDER, po_sumber)
    if po_doc is None:
        raise IngestError(f'PO {po_sumber} belum ada di b2b.')
    order = po_doc.purchase_order
    tanggal = _date(row, 'tanggal')
    lines = _lines(row, 'lines', {'qty': 'int', 'dpp': 'money', 'ppn': 'money'}, warnings,
                   merge=('qty', 'dpp', 'ppn'), skip_zero='qty')
    if not lines:
        raise IngestError('Penerimaan tanpa baris.')
    totals = {
        'dpp_final': sum((line['dpp'] for line in lines.values()), Decimal('0')),
        'ppn_final': sum((line['ppn'] for line in lines.values()), Decimal('0')),
    }
    if dokumen is None:
        other = PenerimaanBarang.objects.filter(purchase_order=order).first()
        if other is not None:
            raise IngestError(f'PO {po_sumber} sudah punya penerimaan {other.dokumen.no_sumber or other.pk}.')
        dokumen = _new_doc(Doc.PENERIMAAN_BARANG, user, tanggal, no_sumber, status)
        penerimaan = PenerimaanBarang.objects.create(dokumen=dokumen, purchase_order=order, **totals)
        _replace_lines(penerimaan.details, PenerimaanBarangDetail, 'penerimaan', penerimaan, lines, ('qty', 'dpp', 'ppn'))
        return 'created'
    penerimaan = dokumen.penerimaan_barang
    if penerimaan.purchase_order_id != order.pk:
        raise IngestError('Penerimaan tidak boleh pindah PO.')
    _set_status(dokumen, status)
    changed = [name for name, value in totals.items() if getattr(penerimaan, name) != value]
    if changed:
        for name in changed:
            setattr(penerimaan, name, totals[name])
        penerimaan.save()
    lines_changed = _replace_lines(penerimaan.details, PenerimaanBarangDetail, 'penerimaan', penerimaan, lines, ('qty', 'dpp', 'ppn'))
    return 'updated' if changed or lines_changed else 'unchanged'


def ingest_penerimaan_barang(rows):
    user = migrasi_user()
    return run_rows(rows, lambda row: row.get('no_sumber'), lambda row, warnings: _penerimaan(row, warnings, user))


# Outbound orders, with their Surat Jalan, Work Order and Delivery Edit ------------

ORDER_KINDS = {
    'sales_order': (Doc.SALES_ORDER, SalesOrder, SalesOrderDetail, 'sales_order',
                    {'qty_diminta': 'int', 'min_qty_diminta': 'int', 'msrp': 'money', 'diskon': 'money'}),
    'konsinyasi_order': (Doc.KONSINYASI_ORDER, KonsinyasiOrder, KonsinyasiOrderDetail, 'konsinyasi_order',
                         {'qty_diminta': 'int', 'min_qty_diminta': 'int'}),
    'transfer_order': (Doc.TRANSFER_ORDER, TransferOrder, TransferOrderDetail, 'transfer_order',
                       {'qty_diminta': 'int', 'min_qty_diminta': 'int'}),
}


def _allocate(lines, row, sent, warnings):
    """Fill qty_komputer / qty_alokasi. Not allocated: both NULL (PENDING).

    Allocated: qty_alokasi is the line's own qty_alokasi when sent, else the Surat Jalan qty
    (0 when the barang is not on it), kept within the order's checks.
    """
    allocated = _bool(row, 'allocated')
    for barang_id, line in lines.items():
        if not allocated:
            line['qty_komputer'] = line['qty_alokasi'] = None
            continue
        alokasi = sent.get(barang_id, {}).get('qty_alokasi')
        if alokasi is None:
            alokasi = sent.get(barang_id, {}).get('qty_sj', 0)
        if alokasi > line['qty_diminta']:
            warnings.append(f'Barang {barang_id}: alokasi {alokasi} melebihi qty_diminta {line["qty_diminta"]}; dipakai qty_diminta.')
            alokasi = line['qty_diminta']
        if 0 < alokasi < line['min_qty_diminta']:
            warnings.append(f'Barang {barang_id}: alokasi {alokasi} di bawah min {line["min_qty_diminta"]}; min diturunkan.')
            line['min_qty_diminta'] = alokasi
        line['qty_komputer'] = line['qty_alokasi'] = alokasi
    return allocated


def _work_order_and_surat_jalan(order_doc, sj_row, status, user, warnings):
    """Make the order's copied Surat Jalan (and its finished Work Order) match sj_row, or remove it."""
    work_order = WorkOrder.objects.filter(order=order_doc).select_related('dokumen').first()
    if work_order is not None and not work_order.dokumen.disinkron:
        raise IngestError(f'Order {order_doc.pk} sudah punya work order b2b.')
    if sj_row is None:
        if work_order is None:
            return False
        _delete_surat_jalan(work_order)
        return True
    if not isinstance(sj_row, dict):
        raise IngestError('surat_jalan harus berupa object.')
    no_sumber = _no_sumber(sj_row)
    tanggal = _date(sj_row, 'tanggal')
    lines = _lines(sj_row, 'lines', {'qty': 'int'}, warnings, skip_zero='qty')
    if work_order is not None and work_order.dokumen.no_sumber != no_sumber:
        _delete_surat_jalan(work_order)
        work_order = None
    if not lines:
        if work_order is not None:
            _delete_surat_jalan(work_order)
            return True
        return False
    wo_lines = {barang_id: {'qty_order': line['qty'], 'qty_dipick': line['qty'], 'qty_ketemu': line['qty']}
                for barang_id, line in lines.items()}
    if work_order is None:
        # A finished work order with no picker or checker (owner, 2026-12-18); its state comes
        # from status_sumber (core/sales/state.py), as a copied one never posts stock.
        wo_doc = _new_doc(Doc.WORK_ORDER, user, tanggal, no_sumber, status)
        work_order = WorkOrder.objects.create(dokumen=wo_doc, order=order_doc, tanggal=tanggal)
        _replace_lines(work_order.details, WorkOrderDetail, 'work_order', work_order, wo_lines,
                       ('qty_order', 'qty_dipick', 'qty_ketemu'))
        sj_doc = _new_doc(Doc.SURAT_JALAN, user, tanggal, no_sumber, status)
        surat_jalan = SuratJalan.objects.create(dokumen=sj_doc, work_order=work_order, tanggal=tanggal)
        _replace_lines(surat_jalan.details, SuratJalanDetail, 'surat_jalan', surat_jalan, lines, ('qty',))
        return True
    changed = False
    _set_status(work_order.dokumen, status)
    surat_jalan = work_order.surat_jalan
    for header in (work_order, surat_jalan):
        if header.tanggal != tanggal:
            header.tanggal = tanggal
            header.save(update_fields=['tanggal'])
            changed = True
    changed |= _replace_lines(work_order.details, WorkOrderDetail, 'work_order', work_order, wo_lines,
                              ('qty_order', 'qty_dipick', 'qty_ketemu'))
    changed |= _replace_lines(surat_jalan.details, SuratJalanDetail, 'surat_jalan', surat_jalan, lines, ('qty',))
    return changed


def _delivery_edit(order_doc, de_row, user, warnings):
    existing = DeliveryEdit.objects.filter(order=order_doc).select_related('dokumen').first()
    if existing is not None and not existing.dokumen.disinkron:
        raise IngestError(f'Order {order_doc.pk} sudah punya delivery edit b2b.')
    if de_row is None:
        if existing is None:
            return False
        _delete_document(existing)
        return True
    if not isinstance(de_row, dict):
        raise IngestError('delivery_edit harus berupa object.')
    no_sumber = _no_sumber(de_row)
    tanggal = _date(de_row, 'tanggal')
    alasan = _text(de_row, 'alasan', 20) or CorrectionReason.SALAH_KIRIM
    if alasan not in CorrectionReason.values:
        raise IngestError(f'alasan {alasan} tidak dikenal.')
    lines = _lines(de_row, 'lines', {'qty_asli': 'int', 'qty_selisih': 'signed'}, warnings,
                   merge=('qty_asli', 'qty_selisih'))
    if existing is not None and existing.dokumen.no_sumber != no_sumber:
        _delete_document(existing)
        existing = None
    if existing is None:
        dokumen = _new_doc(Doc.DELIVERY_EDIT, user, tanggal, no_sumber, '')
        edit = DeliveryEdit.objects.create(dokumen=dokumen, order=order_doc, tanggal=tanggal, alasan=alasan)
        _replace_lines(edit.details, DeliveryEditDetail, 'delivery_edit', edit, lines, ('qty_asli', 'qty_selisih'))
        return True
    changed = False
    if existing.tanggal != tanggal or existing.alasan != alasan:
        existing.tanggal, existing.alasan = tanggal, alasan
        existing.save(update_fields=['tanggal', 'alasan'])
        changed = True
    changed |= _replace_lines(existing.details, DeliveryEditDetail, 'delivery_edit', existing, lines,
                              ('qty_asli', 'qty_selisih'))
    return changed


def _outbound_order(entity, row, warnings, user):
    document_type, header_model, detail_model, fk_name, fields = ORDER_KINDS[entity]
    no_sumber = _no_sumber(row)
    status = _text(row, 'status', 20)
    dokumen = _find(document_type, no_sumber)
    if _bool(row, 'batal'):
        # Owner, 2026-12-18: a doc already cancelled never comes over; a copied one turns batal.
        if dokumen is None:
            return 'skipped'
        order = getattr(dokumen, fk_name)
        _set_status(dokumen, status)
        if order.batal:
            return 'unchanged'
        order.batal = True
        order.save(update_fields=['batal'])
        return 'batal'
    lokasi_id = _text(row, 'customer_lokasi', 6, required=True, upper=True)
    if not LokasiCustomer.objects.filter(pk=lokasi_id).exists():
        raise IngestError(f'Lokasi customer {lokasi_id} belum ada di b2b.')
    jenis_alamat = _text(row, 'jenis_alamat', 12) or JenisAlamat.ALAMAT_KIRIM
    if jenis_alamat not in JenisAlamat.values:
        raise IngestError(f'jenis_alamat {jenis_alamat} tidak dikenal.')
    tanggal = _date(row, 'tanggal')
    lines = _lines(row, 'lines', fields, warnings, merge=('qty_diminta', 'min_qty_diminta'))
    if not lines:
        raise IngestError('Order tanpa baris.')
    sent = {}
    for raw in row.get('lines', []):
        if isinstance(raw, dict) and raw.get('qty_alokasi') is not None:
            sent.setdefault(str(raw.get('barang')).strip(), {})['qty_alokasi'] = _int(raw, 'qty_alokasi')
    sj_row = row.get('surat_jalan')
    if isinstance(sj_row, dict):
        for raw in sj_row.get('lines', []) if isinstance(sj_row.get('lines'), list) else []:
            if isinstance(raw, dict):
                barang_id = str(raw.get('barang')).strip()
                sent.setdefault(barang_id, {})
                sent[barang_id]['qty_sj'] = sent[barang_id].get('qty_sj', 0) + _int(raw, 'qty', default=0)
        extra = sorted(set(barang for barang, values in sent.items() if values.get('qty_sj')) - set(lines))
        if extra:
            warnings.append(f'Barang di surat jalan tetapi tidak di order: {", ".join(extra[:10])}.')
    _allocate(lines, row, sent, warnings)
    header = {
        'tanggal': tanggal,
        'customer_lokasi_id': lokasi_id,
        'jenis_alamat': jenis_alamat,
        'min_qty_ditunggu': _bool(row, 'min_qty_ditunggu'),
        'batal': False,
    }
    compare = tuple(fields) + ('qty_komputer', 'qty_alokasi')
    if dokumen is None:
        dokumen = _new_doc(document_type, user, tanggal, no_sumber, status)
        order = header_model.objects.create(dokumen=dokumen, **header)
        _replace_lines(order.details, detail_model, fk_name, order, lines, compare)
        status_out = 'created'
    else:
        order = getattr(dokumen, fk_name)
        _set_status(dokumen, status)
        changed = [name for name, value in header.items() if getattr(order, name) != value]
        if changed:
            for name in changed:
                setattr(order, name, header[name])
            order.save()
        lines_changed = _replace_lines(order.details, detail_model, fk_name, order, lines, compare)
        status_out = 'updated' if changed or lines_changed else 'unchanged'
    touched = _work_order_and_surat_jalan(dokumen, sj_row, status, user, warnings)
    touched |= _delivery_edit(dokumen, row.get('delivery_edit'), user, warnings)
    if touched and status_out == 'unchanged':
        status_out = 'updated'
    return status_out


def _order_ingester(entity):
    def ingest(rows):
        user = migrasi_user()
        return run_rows(rows, lambda row: row.get('no_sumber'),
                        lambda row, warnings: _outbound_order(entity, row, warnings, user))
    return ingest


# Online Order and Konsinyasi Penjualan -----------------------------------------------

def _online_order(row, warnings, user):
    no_sumber = _no_sumber(row)
    dokumen = _find(Doc.ONLINE_ORDER, no_sumber)
    if _bool(row, 'batal'):
        if dokumen is None:
            return 'skipped'
        _delete_document(dokumen.online_order)
        return 'deleted'
    store = online_store_by_name(
        _text(row, 'online_store', 200, required=True), _text(row, 'platform', 10, upper=True),
    )
    tanggal = _date(row, 'tanggal')
    lines = _lines(row, 'lines', {'qty_diminta': 'int', 'hrg_jual': 'money', 'diskon_nominal': 'money'},
                   warnings, merge=('qty_diminta',), skip_zero='qty_diminta')
    if not lines:
        raise IngestError('Online order tanpa baris.')
    # A struk is a finished sale: allocated in full, no work order, so it reads CLOSED.
    for line in lines.values():
        line['qty_komputer'] = line['qty_alokasi'] = line['qty_diminta']
    compare = ('qty_diminta', 'hrg_jual', 'diskon_nominal', 'qty_komputer', 'qty_alokasi')
    status = _text(row, 'status', 20)
    if dokumen is None:
        dokumen = _new_doc(Doc.ONLINE_ORDER, user, tanggal, no_sumber, status)
        order = OnlineOrder.objects.create(dokumen=dokumen, tanggal=tanggal, online_store=store)
        _replace_lines(order.details, OnlineOrderDetail, 'online_order', order, lines, compare)
        return 'created'
    order = dokumen.online_order
    changed = order.tanggal != tanggal or order.online_store_id != store.pk
    if changed:
        order.tanggal, order.online_store = tanggal, store
        order.save()
    changed |= _replace_lines(order.details, OnlineOrderDetail, 'online_order', order, lines, compare)
    return 'updated' if changed else 'unchanged'


def ingest_online_order(rows):
    user = migrasi_user()
    return run_rows(rows, lambda row: row.get('no_sumber'), lambda row, warnings: _online_order(row, warnings, user))


def _konsinyasi_penjualan(row, warnings, user):
    no_sumber = _no_sumber(row)
    dokumen = _find(Doc.KONSINYASI_PENJUALAN, no_sumber)
    if _bool(row, 'batal'):
        if dokumen is None:
            return 'skipped'
        _delete_document(dokumen.konsinyasi_penjualan)
        return 'deleted'
    periode = _date(row, 'periode')
    if periode.day != 1:
        raise IngestError('periode harus tanggal 1.')
    lokasi_id = _text(row, 'konsinyasi_lokasi', 5, required=True, upper=True)
    if not KonsinyasiLokasi.objects.filter(pk=lokasi_id).exists():
        raise IngestError(f'Konsinyasi lokasi {lokasi_id} belum ada di b2b.')
    lines = _lines(row, 'lines', {'qty': 'int'}, warnings, skip_zero='qty')
    if not lines:
        raise IngestError('Penjualan tanpa baris.')
    if dokumen is None:
        dokumen = _new_doc(Doc.KONSINYASI_PENJUALAN, user, periode, no_sumber, 'pending')
        penjualan = KonsinyasiPenjualan.objects.create(dokumen=dokumen, periode=periode, lokasi_id=lokasi_id)
        _replace_lines(penjualan.details, KonsinyasiPenjualanDetail, 'konsinyasi_penjualan', penjualan, lines, ('qty',))
        return 'created'
    penjualan = dokumen.konsinyasi_penjualan
    changed = penjualan.periode != periode or penjualan.lokasi_id != lokasi_id
    if changed:
        penjualan.periode, penjualan.lokasi_id = periode, lokasi_id
        penjualan.save()
    changed |= _replace_lines(penjualan.details, KonsinyasiPenjualanDetail, 'konsinyasi_penjualan', penjualan,
                              lines, ('qty',))
    return 'updated' if changed else 'unchanged'


def ingest_konsinyasi_penjualan(rows):
    user = migrasi_user()
    return run_rows(rows, lambda row: row.get('no_sumber'),
                    lambda row, warnings: _konsinyasi_penjualan(row, warnings, user))


# In dependency order: the transformer sends masters before stock, stock before documents.
HANDLERS = {
    'lokasi_stock': ingest_lokasi_stock,
    'supplier': ingest_supplier,
    'customer': ingest_customer,
    'lokasi_customer': ingest_lokasi_customer,
    'konsinyasi_lokasi': ingest_konsinyasi_lokasi,
    'barang': ingest_barang,
    'stock': ingest_stock,
    'konsinyasi_stock': ingest_konsinyasi_stock,
    'purchase_order': ingest_purchase_order,
    'penerimaan_barang': ingest_penerimaan_barang,
    'sales_order': _order_ingester('sales_order'),
    'transfer_order': _order_ingester('transfer_order'),
    'konsinyasi_order': _order_ingester('konsinyasi_order'),
    'online_order': ingest_online_order,
    'konsinyasi_penjualan': ingest_konsinyasi_penjualan,
}
