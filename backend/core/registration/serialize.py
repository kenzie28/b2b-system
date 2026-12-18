"""Master rows and the master schema as JSON for the admin app, and the failure body of a rejected save."""

from django.utils import timezone

from .parsing import NOT_SAVED
from .registry import MASTER_KEYS, SPECS, csv_spec


def json_value(column, value):
    if column.kind == 'boolean':
        return bool(value)
    if column.kind == 'money':
        return f'{value:.2f}'
    if column.kind == 'date':
        return value.isoformat() if value else None
    if column.kind in ('termin', 'blokir'):
        return int(value)
    return value


def kemasan_rincian(tier, tiers, base_satuan):
    """A tier's isi in units of the next smaller tier: BOX 120 over PACK 12 is '10 PACK'."""
    below = max((item for item in tiers if item.isi < tier.isi), key=lambda item: item.isi, default=None)
    if below is None:
        return f'{tier.isi} {base_satuan}'
    return f'{tier.isi // below.isi} {below.satuan}'


def serialize(spec, instance, *, detail=False):
    data = {}
    for column in spec.columns:
        data[column.name] = json_value(column, getattr(instance, column.field_name))
    if not spec.business_id:
        data['id'] = instance.pk
    if spec.key in ('supplier', 'customer'):
        data['default_pic'] = instance.default_pic_id
    if spec.key == 'customer_lokasi' and getattr(instance, 'customer_id', None):
        data['customer_nama'] = instance.customer.nama
    if not detail:
        return data
    if spec.key == 'barang_kemasan':
        data['rincian'] = kemasan_rincian(instance, instance.barang.kemasan.all(), instance.barang.satuan)
    if spec.key == 'supplier':
        data['pics'] = [
            serialize(SPECS['supplier_pic'], pic)
            for pic in instance.pics.order_by('id')
        ]
    elif spec.key == 'customer':
        data['pics'] = [
            serialize(SPECS['customer_pic'], pic)
            for pic in instance.pics.order_by('id')
        ]
        data['lokasi'] = [
            serialize(SPECS['customer_lokasi'], lokasi)
            for lokasi in instance.lokasi.select_related('customer').order_by('id')
        ]
    elif spec.key == 'barang':
        data['supplier_terakhir'] = instance.supplier_terakhir_id
        data['supplier_history'] = [
            {
                'supplier': link.supplier_id,
                'tanggal_pertama': link.tanggal_pertama.isoformat() if link.tanggal_pertama else None,
                'tanggal_terakhir': (
                    link.tanggal_terakhir.isoformat() if link.tanggal_terakhir else None
                ),
                'hrg_beli_terakhir': f'{link.hrg_beli_terakhir:.2f}',
            }
            for link in instance.supplier_links.order_by('supplier_id')
        ]
        tiers = list(instance.kemasan.order_by('isi'))
        data['kemasan'] = [
            {
                **serialize(SPECS['barang_kemasan'], tier),
                'rincian': kemasan_rincian(tier, tiers, instance.satuan),
            }
            for tier in tiers
        ]
    return data


def column_json(column):
    return {
        'name': column.name,
        'kind': column.kind,
        'required': column.required,
        'max_length': column.max_length,
        'length': column.length,
        'default': column.default,
        'choices': list(column.choices),
        'long_text': column.long_text,
        'nullable': column.nullable,
        'immutable': column.immutable,
        'locked_after_create': column.locked_after_create,
    }


def schema_payload():
    masters = []
    for key in MASTER_KEYS:
        spec = SPECS[key]
        masters.append({
            'key': spec.key,
            'label': spec.label,
            'path': spec.path,
            'business_id': spec.business_id,
            'columns': [column_json(column) for column in spec.columns],
            # The CSV file's columns: the master's own plus pic_<name> when it has a PIC child.
            'csv_columns': [column_json(column) for column in csv_spec(spec).columns],
            'list_columns': list(spec.list_columns),
            'filters': list(spec.filters),
            'read_only': list(spec.read_only),
            'children': [
                {
                    'key': SPECS[child_key].key,
                    'label': SPECS[child_key].label,
                    'path': SPECS[child_key].path,
                    'parent_field': SPECS[child_key].parent_field,
                    'form_key': SPECS[child_key].form_key,
                    'columns': [column_json(column) for column in SPECS[child_key].columns],
                    'tab_label': SPECS[child_key].tab_label or SPECS[child_key].label,
                    'read_only': list(SPECS[child_key].read_only),
                    'deletable': SPECS[child_key].deletable,
                }
                for child_key in spec.children
            ],
        })
    return {'today': timezone.localdate().isoformat(), 'masters': masters}



def failure_body(errors):
    return {'detail': NOT_SAVED, 'errors': errors}
