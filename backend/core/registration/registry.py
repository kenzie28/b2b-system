from dataclasses import dataclass, replace

from core.models import (
    Barang,
    Customer,
    CustomerPIC,
    KonsinyasiLokasi,
    LokasiCustomer,
    LokasiStock,
    OnlineStore,
    Supplier,
    SupplierPIC,
)


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    required: bool = False
    max_length: int | None = None
    length: int | None = None
    default: str | None = None
    choices: tuple[str, ...] = ()
    model_field: str | None = None
    long_text: bool = False
    nullable: bool = False
    immutable: bool = False
    locked_after_create: bool = False

    @property
    def field_name(self):
        return self.model_field or self.name


@dataclass(frozen=True)
class Spec:
    key: str
    label: str
    path: str
    model: type
    columns: tuple[Column, ...]
    parent_field: str | None = None
    form_key: str | None = None
    duplicate_fields: tuple[str, ...] = ()
    search_fields: tuple[str, ...] = ()
    filters: tuple[str, ...] = ()
    list_columns: tuple[str, ...] = ()
    read_only: tuple[str, ...] = ()
    business_id: bool = True
    children: tuple[str, ...] = ()
    # The required PIC child (owner, 2026-12-13: a supplier or customer always has at least one PIC).
    # Its columns ride along in the parent's CSV and Add Many rows as pic_<name>, one PIC per row.
    pic_child: str | None = None
    # A child's tab on its parent's detail page (Detail, PIC, Lokasi).
    tab_label: str | None = None
    select_related: tuple[str, ...] = ()
    prefetch: tuple[str, ...] = ()

    def column_names(self):
        return tuple(column.name for column in self.columns)

    def required_names(self):
        return tuple(column.name for column in self.columns if column.required)


def _col(name, kind, **kwargs):
    return Column(name=name, kind=kind, **kwargs)


def _partner_columns(id_length):
    return (
        _col('id', 'alnum_id', required=True, length=id_length, max_length=id_length, immutable=True),
        _col('nama', 'text', required=True, max_length=200),
        _col('npwp', 'npwp', max_length=16),
        _col('alamat', 'text', long_text=True),
        _col('kota', 'text', max_length=100),
        _col('no_telp', 'text', max_length=30),
        _col('email', 'email'),
        _col('tanggal_daftar', 'date', default='TODAY'),
        _col('aktif', 'boolean', default='1'),
        _col('keterangan', 'text', long_text=True),
        _col('termin_hari', 'termin', default='0'),
    )


def _pic_columns(parent_name, parent_kind, parent_length):
    return (
        _col(
            parent_name,
            parent_kind,
            required=True,
            length=parent_length,
            max_length=parent_length,
            model_field=f'{parent_name}_id',
            locked_after_create=True,  # moving a PIC could leave its old parent with none
        ),
        _col('nama', 'text', required=True, max_length=150),
        _col('jabatan', 'text', max_length=100),
        _col('no_hp', 'text', max_length=30),
        _col('email', 'email'),
        _col('aktif', 'boolean', default='1'),
    )


SPECS = {
    'supplier': Spec(
        key='supplier',
        label='Supplier',
        path='suppliers',
        model=Supplier,
        columns=_partner_columns(4),
        search_fields=('id', 'nama'),
        filters=('aktif',),
        list_columns=('id', 'nama', 'kota', 'aktif'),
        children=('supplier_pic',),
        pic_child='supplier_pic',
        prefetch=('pics',),
    ),
    'supplier_pic': Spec(
        key='supplier_pic',
        label='Supplier PIC',
        path='supplier-pics',
        model=SupplierPIC,
        columns=_pic_columns('supplier', 'supplier', 4),
        parent_field='supplier',
        form_key='pics',
        tab_label='PIC',
        duplicate_fields=('supplier', 'nama', 'no_hp'),
        business_id=False,
        select_related=('supplier',),
    ),
    'customer': Spec(
        key='customer',
        label='Customer',
        path='customers',
        model=Customer,
        columns=_partner_columns(6) + (
            _col('limit_kredit', 'money', default='0'),
        ),
        search_fields=('id', 'nama'),
        filters=('aktif',),
        list_columns=('id', 'nama', 'kota', 'aktif'),
        children=('customer_pic', 'customer_lokasi'),
        pic_child='customer_pic',
        prefetch=('pics', 'lokasi'),
    ),
    'customer_pic': Spec(
        key='customer_pic',
        label='Customer PIC',
        path='customer-pics',
        model=CustomerPIC,
        columns=_pic_columns('customer', 'customer', 6),
        parent_field='customer',
        form_key='pics',
        tab_label='PIC',
        duplicate_fields=('customer', 'nama', 'no_hp'),
        business_id=False,
        select_related=('customer',),
    ),
    'customer_lokasi': Spec(
        key='customer_lokasi',
        label='Lokasi Customer',
        path='customer-lokasi',
        model=LokasiCustomer,
        columns=(
            _col('customer', 'customer', required=True, length=6, max_length=6, model_field='customer_id'),
            _col('alamat_toko', 'text', required=True, long_text=True),
            _col('alamat_kirim', 'text', required=True, long_text=True),
            _col('nama_pic', 'text', required=True, max_length=150),
            _col('jabatan_pic', 'text', max_length=100),
            _col('no_hp', 'text', max_length=30),
            _col('email', 'email'),
        ),
        parent_field='customer',
        form_key='lokasi',
        tab_label='Lokasi',
        duplicate_fields=('customer', 'alamat_toko', 'alamat_kirim', 'nama_pic'),
        search_fields=('customer__id', 'customer__nama', 'nama_pic', 'alamat_toko', 'alamat_kirim'),
        business_id=False,
        select_related=('customer',),
    ),
    'barang': Spec(
        key='barang',
        label='Barang',
        path='barang',
        model=Barang,
        columns=(
            _col('id', 'numeric_id', required=True, length=7, max_length=7, immutable=True),
            _col('barcode', 'text', max_length=50, nullable=True),
            _col('nama', 'text', required=True, max_length=200),
            _col('satuan', 'text', max_length=10, default='PCS'),
            _col('tanggal_didaftar', 'date', default='TODAY'),
            _col('tanggal_pertama_datang', 'date', nullable=True),
            _col('tanggal_terakhir_datang', 'date', nullable=True),
            _col('is_import', 'boolean', default='0'),
            _col(
                'supplier_default',
                'supplier',
                required=True,
                length=4,
                max_length=4,
                model_field='supplier_default_id',
            ),
            _col('hrg_beli_terakhir', 'money', default='0'),
            _col('hrg_beli_rata_rata', 'money', default='0'),
            _col('hrg_retail', 'money', default='0'),
            _col('aktif', 'boolean', default='1'),
            _col('keterangan', 'text', long_text=True),
        ),
        search_fields=('id', 'nama', 'barcode'),
        filters=('aktif',),
        list_columns=('id', 'nama', 'supplier_default', 'aktif'),
        read_only=('supplier_terakhir', 'supplier_history'),
        select_related=('supplier_default', 'supplier_terakhir'),
        prefetch=('supplier_links',),
    ),
    'lokasi_stock': Spec(
        key='lokasi_stock',
        label='Stock Lokasi',
        path='lokasi-stock',
        model=LokasiStock,
        columns=(
            _col('id', 'alnum_id', required=True, length=5, max_length=5, immutable=True),
            _col('nama', 'text', required=True, max_length=100),
            _col('tipe', 'choice', default='RAK', choices=tuple(LokasiStock.Tipe.values)),
            _col('aktif', 'boolean', default='1'),
        ),
        search_fields=('id', 'nama'),
        filters=('aktif', 'tipe'),
        list_columns=('id', 'nama', 'tipe', 'aktif'),
    ),
    'konsinyasi_lokasi': Spec(
        key='konsinyasi_lokasi',
        label='Konsinyasi Lokasi',
        path='konsinyasi-lokasi',
        model=KonsinyasiLokasi,
        columns=(
            _col('id', 'alnum_id', required=True, length=5, max_length=5, immutable=True),
            _col('nama', 'text', required=True, max_length=100),
            _col('customer_lokasi', 'lokasi_customer', required=True, model_field='customer_lokasi_id'),
            _col('aktif', 'boolean', default='1'),
        ),
        search_fields=('id', 'nama'),
        filters=('aktif',),
        list_columns=('id', 'nama', 'customer_lokasi', 'aktif'),
        select_related=('customer_lokasi',),
    ),
    'online_store': Spec(
        key='online_store',
        label='Online Store',
        path='online-stores',
        model=OnlineStore,
        columns=(
            _col('id', 'numeric_id', required=True, length=2, max_length=2, immutable=True),
            _col('name', 'text', required=True, max_length=200),
            _col('platform', 'choice', required=True, choices=tuple(OnlineStore.Platform.values)),
        ),
        search_fields=('id', 'name'),
        list_columns=('id', 'name', 'platform'),
    ),
}

MASTER_KEYS = ('supplier', 'customer', 'barang', 'lokasi_stock', 'konsinyasi_lokasi', 'online_store')


PIC_PREFIX = 'pic_'


@dataclass(frozen=True)
class CsvSpec:
    """The columns of one CSV file / Add Many row: a master's own, plus pic_<name> for its PIC child."""

    columns: tuple[Column, ...]

    def column_names(self):
        return tuple(column.name for column in self.columns)

    def required_names(self):
        return tuple(column.name for column in self.columns if column.required)


def pic_columns(spec):
    """The PIC child's columns as pic_<name>, without the parent link (it is the row's id)."""
    if not spec.pic_child:
        return ()
    child = SPECS[spec.pic_child]
    return tuple(
        replace(column, name=PIC_PREFIX + column.name, model_field=column.field_name)
        for column in child.columns
        if column.name != child.parent_field
    )


def csv_spec(spec):
    return CsvSpec(spec.columns + pic_columns(spec)) if spec.pic_child else spec


def get_spec(key):
    try:
        return SPECS[key]
    except KeyError as exc:
        raise KeyError(key) from exc
