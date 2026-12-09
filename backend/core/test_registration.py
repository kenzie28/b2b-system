from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from core import hrd
from core.models import (
    Barang,
    BarangSupplier,
    Customer,
    LokasiCustomer,
    LokasiStock,
    PendingMasterFile,
    ReferenceDocument,
    Stock,
    Supplier,
    SupplierPIC,
)
from core.registration.parsing import TOO_MANY_ROWS


def _karyawan(karyawan_id='0000003', must_change=False):
    return {
        'karyawan_id': karyawan_id,
        'nama': 'Budi',
        'level': 3,
        'must_change_password': must_change,
    }


def _login_ok(karyawan_id='0000003', must_change=False, token='tok-1'):
    return {
        'token': token,
        'must_change_password': must_change,
        'karyawan': _karyawan(karyawan_id, must_change),
    }


@override_settings(B2B_LOGIN_ALLOWLIST=['0000003'])
class RegistrationApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self._login()

    def _csrf(self):
        response = self.client.get('/api/auth/csrf/')
        self.assertEqual(response.status_code, 200)
        return self.client.cookies['csrftoken'].value

    def _post(self, path, payload=None, **extra):
        return self.client.post(
            path,
            data=payload if payload is not None else {},
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self._csrf(),
            **extra,
        )

    def _patch(self, path, payload):
        return self.client.patch(
            path,
            data=payload,
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self._csrf(),
        )

    def _login(self, **kwargs):
        with mock.patch.object(hrd, 'login', return_value=_login_ok(**kwargs)):
            return self._post(
                '/api/auth/login/',
                {'karyawan_id': kwargs.get('karyawan_id', '0000003'), 'password': '123'},
            )

    def _upload(self, path, text, filename='data.csv'):
        return self.client.post(
            path,
            {'file': SimpleUploadedFile(filename, text.encode('utf-8'), content_type='text/csv')},
            HTTP_X_CSRFTOKEN=self._csrf(),
        )

    def test_auth_gates(self):
        self.client.logout()
        self.assertEqual(self.client.get('/api/masters/schema/').status_code, 403)
        logged_in = self._login(must_change=True)
        self.assertEqual(logged_in.status_code, 200)
        response = self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'A'})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Supplier.objects.exists())

    def test_create_supplier_defaults_children_and_npwp(self):
        response = self._post(
            '/api/masters/suppliers/',
            {
                'id': 'ab12',
                'nama': 'PT Sumber',
                'npwp': '01.234.567.8-901.000',
                'pics': [
                    {'aktif': True},
                    {'jabatan': 'Mgr'},
                    {'nama': 'Ana', 'no_hp': '0812'},
                ],
            },
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Supplier.objects.exists())

        response = self._post(
            '/api/masters/suppliers/',
            {
                'id': 'ab12',
                'nama': 'PT Sumber',
                'npwp': '01.234.567.8-901.000',
                'pics': [
                    {'aktif': True},
                    {'nama': 'Ana', 'no_hp': '0812'},
                ],
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['id'], 'AB12')
        self.assertEqual(body['npwp'], '012345678901000')
        self.assertEqual(body['termin_hari'], 0)
        self.assertTrue(body['aktif'])
        self.assertEqual(body['tanggal_daftar'], timezone.localdate().isoformat())
        self.assertEqual(len(body['pics']), 1)
        self.assertEqual(body['pics'][0]['nama'], 'Ana')
        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(ReferenceDocument.objects.count(), 0)

    def test_bulk_is_all_or_nothing_and_capped(self):
        response = self._post(
            '/api/masters/suppliers/bulk/',
            {'rows': [{'id': 'SUP1', 'nama': 'A'}, {'id': 'NO', 'nama': 'B'}]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Supplier.objects.exists())
        self.assertTrue(any('Harus tepat 4' in item['message'] for item in response.json()['errors']))

        rows = [{'id': f'S{index:03d}', 'nama': 'A'} for index in range(101)]
        response = self._post('/api/masters/suppliers/bulk/', {'rows': rows})
        self.assertEqual(response.status_code, 400)
        self.assertIn('100', response.json()['errors'][0]['message'])
        self.assertFalse(Supplier.objects.exists())

    def test_edit_rejects_id_change_and_unknown_history_columns(self):
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber', 'pics': [{'nama': 'Budi'}]})
        response = self._patch('/api/masters/suppliers/SUP1/', {'id': 'SUP2', 'nama': 'Baru'})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Supplier.objects.filter(pk='SUP1', nama='Sumber').exists())

        self._post('/api/masters/suppliers/', {'id': 'SUP2', 'nama': 'Lain', 'pics': [{'nama': 'Sari'}]})
        created = self._post(
            '/api/masters/barang/',
            {'id': '0001234', 'nama': 'Kertas', 'supplier_default': 'sup1'},
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()['supplier_default'], 'SUP1')
        self.assertIsNone(created.json()['supplier_terakhir'])
        self.assertEqual(created.json()['supplier_history'], [])
        self.assertEqual(Stock.objects.count(), 0)

        rejected = self._patch(
            '/api/masters/barang/0001234/',
            {'supplier_terakhir': 'SUP2'},
        )
        self.assertEqual(rejected.status_code, 400)
        cleared = self._patch('/api/masters/barang/0001234/', {'supplier_default': ''})
        self.assertEqual(cleared.status_code, 400)
        moved = self._patch('/api/masters/barang/0001234/', {'supplier_default': 'SUP2'})
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.json()['supplier_default'], 'SUP2')
        self.assertFalse(
            Barang.objects.get(pk='0001234').tanggal_terakhir_datang
        )

        BarangSupplier.objects.create(
            barang_id='0001234',
            supplier_id='SUP1',
            hrg_beli_terakhir=Decimal('45000'),
            hrg_beli_rata_rata=Decimal('44500.50'),
        )
        history = self.client.get('/api/masters/barang/0001234/').json()['supplier_history']
        self.assertEqual(history[0]['hrg_beli_terakhir'], '45000.00')
        self.assertEqual(history[0]['hrg_beli_rata_rata'], '44500.50')

    def test_lokasi_rules_and_reference_download(self):
        customer = self._post('/api/masters/customers/', {'id': 'CUST01', 'nama': 'Toko', 'pics': [{'nama': 'Rina'}]})
        self.assertEqual(customer.status_code, 201, customer.content)
        lokasi = self._post(
            '/api/masters/customers/CUST01/lokasi/',
            {'rows': [{'alamat_toko': 'Toko A', 'alamat_kirim': 'Kirim A', 'nama_pic': 'Ani'}]},
        )
        self.assertEqual(lokasi.status_code, 201, lokasi.content)
        lokasi_id = LokasiCustomer.objects.get().pk

        again = self._post(
            '/api/masters/customers/CUST01/lokasi/',
            {'rows': [{'alamat_toko': 'Toko A', 'alamat_kirim': 'Kirim A', 'nama_pic': 'Ani'}]},
        )
        self.assertEqual(again.status_code, 400)
        self.assertEqual(LokasiCustomer.objects.count(), 1)

        created = self._post(
            '/api/masters/lokasi-stock/bulk/',
            {'rows': [
                {'id': 'rak01', 'nama': 'Rak'},
                {'id': 'TOK01', 'nama': 'Toko', 'tipe': 'TOKO', 'customer_lokasi': str(lokasi_id)},
                {'id': 'HIL01', 'nama': 'Hilang', 'tipe': 'HILANG'},
            ]},
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(LokasiStock.objects.get(pk='RAK01').tipe, 'RAK')

        schema = self.client.get('/api/masters/schema/').json()
        self.assertNotIn('gudang', str(schema))
        self.assertNotIn('GUDANG', str(schema))

        second = self._post('/api/masters/lokasi-stock/', {'id': 'GDG02', 'nama': 'Gudang 2', 'tipe': 'GUDANG'})
        self.assertEqual(second.status_code, 400)
        retyped = self._patch('/api/masters/lokasi-stock/RAK01/', {'tipe': 'GUDANG'})
        self.assertEqual(retyped.status_code, 400)
        self.assertEqual(LokasiStock.objects.filter(tipe='GUDANG').count(), 1)

        renamed = self._patch('/api/masters/lokasi-stock/GDG01/', {'nama': 'Gudang utama'})
        self.assertEqual(renamed.status_code, 200, renamed.content)
        self.assertEqual(renamed.json()['nama'], 'Gudang utama')
        self.assertEqual(renamed.json()['tipe'], 'GUDANG')
        full_form = self._patch(
            '/api/masters/lokasi-stock/GDG01/',
            {'nama': 'Gudang', 'tipe': 'GUDANG', 'customer_lokasi': '', 'aktif': True},
        )
        self.assertEqual(full_form.status_code, 200, full_form.content)
        moved = self._patch('/api/masters/lokasi-stock/GDG01/', {'tipe': 'TOKO'})
        self.assertEqual(moved.status_code, 400)
        off = self._patch('/api/masters/lokasi-stock/GDG01/', {'aktif': False})
        self.assertEqual(off.status_code, 400)
        gudang = LokasiStock.objects.get(pk='GDG01')
        self.assertEqual((gudang.tipe, gudang.aktif), ('GUDANG', True))

        download = self.client.get('/api/masters/customer-lokasi/reference/')
        self.assertEqual(download.status_code, 200)
        self.assertIn(f'{lokasi_id},CUST01,', download.content.decode())

    def test_csv_rules_preview_and_confirm(self):
        template = self.client.get('/api/masters/suppliers/template/')
        self.assertEqual(template.content.decode(), 'id,nama,npwp,alamat,kota,no_telp,email,tanggal_daftar,aktif,keterangan,termin_hari\n')

        semicolon = self._upload('/api/masters/suppliers/import/', 'id;nama\nSUP1,Nama\n')
        self.assertEqual(semicolon.status_code, 200)
        self.assertFalse(semicolon.json()['can_confirm'])
        self.assertTrue(all(item['row'] is None for item in semicolon.json()['errors']))
        self.assertIn('koma', semicolon.json()['errors'][0]['message'])

        reordered = self._upload('/api/masters/suppliers/import/', 'nama,id\nSumber,SUP1\n')
        self.assertIn('Urutan', reordered.json()['errors'][0]['message'])
        self.assertTrue(all(item['row'] is None for item in reordered.json()['errors']))

        unknown = self._upload(
            '/api/masters/barang/import/',
            'id,nama,supplier_default,supplier_terakhir\n0001234,Kertas,SUP1,\n',
        )
        self.assertIn('supplier_terakhir', unknown.json()['errors'][0]['message'])

        bom = self._upload('/api/masters/suppliers/import/', '\ufeffid,nama\r\nsup1,Sumber\r\n\r\n')
        self.assertTrue(bom.json()['can_confirm'], bom.json())
        self.assertEqual(bom.json()['data_rows'], 1)
        confirmed = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(confirmed.status_code, 201, confirmed.content)
        self.assertEqual(Supplier.objects.get().pk, 'SUP1')
        self.assertFalse(PendingMasterFile.objects.filter(model_key='supplier').exists())

        quoted = self._upload(
            '/api/masters/suppliers/import/',
            'id,nama,alamat,kesalahan\nSUP2,Lain,"Jl. A, B",abaikan\n',
        )
        self.assertTrue(quoted.json()['can_confirm'], quoted.json())
        self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(Supplier.objects.get(pk='SUP2').alamat, 'Jl. A, B')

        empty = self._upload('/api/masters/suppliers/import/', 'id,nama\n')
        self.assertEqual(empty.json()['data_rows'], 0)
        self.assertEqual(empty.json()['errors'], [])
        self.assertFalse(empty.json()['can_confirm'])
        refused = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(refused.status_code, 400)
        self.assertIn('Tidak ada baris', refused.json()['detail'])

        mixed = self._upload('/api/masters/suppliers/import/', 'id,nama\nSUP3,Baru\nNO,Rusak\n')
        self.assertFalse(mixed.json()['can_confirm'])
        self.assertEqual(self._post('/api/masters/suppliers/import/confirm/', {}).status_code, 400)
        self.assertFalse(Supplier.objects.filter(pk='SUP3').exists())
        errors = self.client.get('/api/masters/suppliers/import/errors/')
        self.assertEqual(errors.status_code, 200)
        text = errors.content.decode()
        self.assertIn('kesalahan', text.splitlines()[0])
        self.assertIn('SUP3,Baru,', text)
        self.assertTrue(text.strip().splitlines()[1].endswith(','))

        self._upload('/api/masters/suppliers/import/', 'id,nama\nSUP8,Baru\n')
        cancelled = self.client.delete(
            '/api/masters/suppliers/import/',
            HTTP_X_CSRFTOKEN=self._csrf(),
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertFalse(PendingMasterFile.objects.filter(model_key='supplier').exists())

    def test_confirm_sees_id_taken_after_preview(self):
        uploaded = self._upload('/api/masters/suppliers/import/', 'id,nama\nSUP1,Satu\nSUP2,Dua\n')
        self.assertTrue(uploaded.json()['can_confirm'])
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Lebih dulu', 'pics': [{'nama': 'Budi'}]})
        confirmed = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(confirmed.status_code, 400)
        self.assertFalse(Supplier.objects.filter(pk='SUP2').exists())
        self.assertTrue(Supplier.objects.filter(pk='SUP1', nama='Lebih dulu').exists())

    def test_child_file_and_lokasi_csv(self):
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber', 'pics': [{'nama': 'Budi'}]})
        missing = self._upload(
            '/api/masters/supplier-pics/import/',
            'supplier,nama\nSUP9,Ana\n',
        )
        self.assertFalse(missing.json()['can_confirm'])
        duplicate = self._upload(
            '/api/masters/supplier-pics/import/',
            'supplier,nama,no_hp\nSUP1,Ana,\nSUP1,Ana,\n',
        )
        self.assertFalse(duplicate.json()['can_confirm'])
        self._upload('/api/masters/supplier-pics/import/', 'supplier,nama\nSUP1,Ana\n')
        self.assertEqual(self._post('/api/masters/supplier-pics/import/confirm/', {}).status_code, 201)
        self.assertEqual(SupplierPIC.objects.count(), 2)
        again = self._upload('/api/masters/supplier-pics/import/', 'supplier,nama,no_hp\nSUP1,Ana,\n')
        self.assertFalse(again.json()['can_confirm'])

        old_column = self._upload(
            '/api/masters/lokasi-stock/import/',
            'id,nama,tipe,gudang\nRAK01,Rak,RAK,GDG01\n',
        )
        self.assertFalse(old_column.json()['can_confirm'])
        second_gudang = self._upload(
            '/api/masters/lokasi-stock/import/',
            'id,nama,tipe\nGDG02,Gudang 2,GUDANG\nRAK01,Rak,RAK\n',
        )
        self.assertFalse(second_gudang.json()['can_confirm'])
        self.assertEqual(second_gudang.json()['errors'][0]['field'], 'tipe')
        shelves = self._upload(
            '/api/masters/lokasi-stock/import/',
            'id,nama,tipe\nRAK01,Rak,RAK\nRAK02,Rak 2,RAK\n',
        )
        self.assertTrue(shelves.json()['can_confirm'], shelves.json())
        self.assertEqual(self._post('/api/masters/lokasi-stock/import/confirm/', {}).status_code, 201)
        self.assertEqual(LokasiStock.objects.filter(tipe='RAK').count(), 2)

    def test_file_over_row_limit_is_rejected_before_insert(self):
        lines = ''.join(f'S{index:03d},Nama\n' for index in range(50_001))
        response = self._upload('/api/masters/suppliers/import/', f'id,nama\n{lines}')
        self.assertFalse(response.json()['can_confirm'])
        self.assertEqual(response.json()['errors'][0]['message'], TOO_MANY_ROWS)
        self.assertFalse(Supplier.objects.exists())

    def test_invalid_id_and_npwp_use_validator_messages(self):
        response = self._post('/api/masters/suppliers/', {'id': 'ab!', 'nama': 'A', 'npwp': '123'})
        messages = [item['message'] for item in response.json()['errors']]
        self.assertIn('Harus tepat 4 karakter huruf besar atau angka.', messages)
        self.assertIn('NPWP harus 15 atau 16 digit angka.', messages)

    def test_barang_dates_and_online_store(self):
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber', 'pics': [{'nama': 'Budi'}]})
        response = self._post(
            '/api/masters/barang/',
            {
                'id': '0001234',
                'nama': 'Kertas',
                'supplier_default': 'SUP1',
                'tanggal_pertama_datang': '2026-02-02',
                'tanggal_terakhir_datang': '2026-01-01',
                'barcode': '899',
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Barang.objects.exists())
        response = self._post(
            '/api/masters/barang/bulk/',
            {'rows': [
                {'id': '0001234', 'nama': 'Kertas', 'supplier_default': 'SUP1', 'barcode': '899'},
                {'id': '0001235', 'nama': 'Lain', 'supplier_default': 'SUP1', 'barcode': '899'},
            ]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Barang.objects.exists())

        store = self._post('/api/masters/online-stores/', {'id': '1', 'name': 'Shop', 'platform': 'SHOPEE'})
        self.assertEqual(store.status_code, 400)
        store = self._post('/api/masters/online-stores/', {'id': '01', 'name': 'Shop', 'platform': 'SHOPEE'})
        self.assertEqual(store.status_code, 201, store.content)
        self.assertEqual(store.json()['id'], '01')

    def test_customer_is_listed(self):
        self._post(
            '/api/masters/customers/',
            {'id': 'CUST01', 'nama': 'Toko', 'limit_kredit': '1500.5', 'pics': [{'nama': 'Rina'}]},
        )
        listed = self.client.get('/api/masters/customers/?q=toko')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()['count'], 1)
        self.assertEqual(listed.json()['results'][0]['limit_kredit'], '1500.50')
        self.assertEqual(Customer.objects.get().limit_kredit, Decimal('1500.50'))

    def test_supplier_and_customer_require_pic_and_set_default_pic(self):
        no_pic_sup = self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber'})
        self.assertEqual(no_pic_sup.status_code, 400)
        self.assertFalse(Supplier.objects.exists())

        no_pic_cust = self._post('/api/masters/customers/', {'id': 'CUST01', 'nama': 'Toko'})
        self.assertEqual(no_pic_cust.status_code, 400)
        self.assertFalse(Customer.objects.exists())

        sup = self._post(
            '/api/masters/suppliers/',
            {
                'id': 'SUP1',
                'nama': 'Sumber',
                'pics': [
                    {'nama': 'Budi', 'no_hp': '0811'},
                    {'nama': 'Sari', 'no_hp': '0812'},
                ],
            },
        )
        self.assertEqual(sup.status_code, 201, sup.content)
        pics = sup.json()['pics']
        self.assertEqual(sup.json()['default_pic'], pics[0]['id'])

        other_sup = self._post(
            '/api/masters/suppliers/',
            {'id': 'SUP2', 'nama': 'Lain', 'pics': [{'nama': 'Andi'}]},
        )
        other_pic_id = other_sup.json()['pics'][0]['id']

        bad_patch = self._patch('/api/masters/suppliers/SUP1/', {'default_pic': other_pic_id})
        self.assertEqual(bad_patch.status_code, 400)

        clear_patch = self._patch('/api/masters/suppliers/SUP1/', {'default_pic': None})
        self.assertEqual(clear_patch.status_code, 400)

        good_patch = self._patch('/api/masters/suppliers/SUP1/', {'default_pic': pics[1]['id']})
        self.assertEqual(good_patch.status_code, 200, good_patch.content)
        self.assertEqual(good_patch.json()['default_pic'], pics[1]['id'])

        cust = self._post(
            '/api/masters/customers/',
            {
                'id': 'CUST01',
                'nama': 'Toko',
                'pics': [
                    {'nama': 'Rina', 'no_hp': '0821'},
                    {'nama': 'Dedi', 'no_hp': '0822'},
                ],
            },
        )
        self.assertEqual(cust.status_code, 201, cust.content)
        cust_pics = cust.json()['pics']
        self.assertEqual(cust.json()['default_pic'], cust_pics[0]['id'])

        cust_patch = self._patch('/api/masters/customers/CUST01/', {'default_pic': cust_pics[1]['id']})
        self.assertEqual(cust_patch.status_code, 200, cust_patch.content)
        self.assertEqual(cust_patch.json()['default_pic'], cust_pics[1]['id'])
