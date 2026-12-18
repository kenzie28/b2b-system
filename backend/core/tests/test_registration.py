from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from core import hrd
from core.models import (
    Barang,
    BarangKemasan,
    Customer,
    KonsinyasiLokasi,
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
            {'rows': [{'id': 'SUP1', 'nama': 'A', 'pic_nama': 'Ana'}, {'id': 'NO', 'nama': 'B', 'pic_nama': 'Ani'}]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Supplier.objects.exists())
        self.assertTrue(any('Harus tepat 4' in item['message'] for item in response.json()['errors']))

        rows = [{'id': f'S{index:03d}', 'nama': 'A'} for index in range(101)]
        response = self._post('/api/masters/suppliers/bulk/', {'rows': rows})
        self.assertEqual(response.status_code, 400)
        self.assertIn('100', response.json()['errors'][0]['message'])
        self.assertFalse(Supplier.objects.exists())

    def test_supplier_and_customer_always_get_a_pic(self):
        """Owner 2026-12-13: at least one PIC per supplier/customer; the CSV and Add Many carry one per row."""
        missing_column = self._upload('/api/masters/suppliers/import/', 'id,nama\nSUP1,Satu\n')
        self.assertIn('pic_nama', missing_column.json()['errors'][0]['message'])
        blank = self._upload('/api/masters/suppliers/import/', 'id,nama,pic_nama,pic_email\nSUP1,Satu,,x\n')
        self.assertFalse(blank.json()['can_confirm'])
        self.assertEqual({item['field'] for item in blank.json()['errors']}, {'pic_nama', 'pic_email'})
        self.assertEqual(self._post('/api/masters/suppliers/bulk/', {'rows': [{'id': 'SUP1', 'nama': 'A'}]}).status_code, 400)
        self.assertFalse(Supplier.objects.exists())

        response = self._post('/api/masters/suppliers/bulk/', {'rows': [
            {'id': 'SUP1', 'nama': 'A', 'pic_nama': 'Ana', 'pic_no_hp': '0812'}, {'id': 'SUP2', 'nama': 'B', 'pic_nama': 'Budi'},
        ]})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            sorted(Supplier.objects.values_list('pk', 'default_pic__nama', 'default_pic__no_hp')),
            [('SUP1', 'Ana', '0812'), ('SUP2', 'Budi', '')],
        )
        customers = self._upload('/api/masters/customers/import/', 'id,nama,pic_nama\nCUST01,Toko,Sari\n')
        self.assertTrue(customers.json()['can_confirm'], customers.json())
        self.assertEqual(self._post('/api/masters/customers/import/confirm/', {}).status_code, 201)
        self.assertEqual(Customer.objects.get(pk='CUST01').default_pic.nama, 'Sari')

        # A PIC cannot be moved to another supplier: that could leave the first with none.
        pic = Supplier.objects.get(pk='SUP1').default_pic
        moved = self._patch(f'/api/masters/supplier-pics/{pic.pk}/', {'supplier': 'SUP2'})
        self.assertEqual(moved.status_code, 400)
        self.assertEqual(self._patch(f'/api/masters/supplier-pics/{pic.pk}/', {'supplier': 'sup1', 'jabatan': 'Sales'}).status_code, 200)

        schema = {item['key']: item for item in self.client.get('/api/masters/schema/').json()['masters']}
        self.assertEqual([c['tab_label'] for c in schema['customer']['children']], ['PIC', 'Lokasi'])
        self.assertIn('pic_nama', [c['name'] for c in schema['supplier']['csv_columns']])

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

    def test_lokasi_rules(self):
        customer = self._post('/api/masters/customers/', {'id': 'CUST01', 'nama': 'Toko', 'pics': [{'nama': 'Rina'}]})
        self.assertEqual(customer.status_code, 201, customer.content)
        row = {'id': 'cust11', 'nama': 'Toko A', 'alamat_toko': 'Toko A', 'alamat_kirim': 'Kirim A', 'nama_pic': 'Ani'}
        lokasi = self._post('/api/masters/customers/CUST01/lokasi/', {'rows': [row]})
        self.assertEqual(lokasi.status_code, 201, lokasi.content)
        lokasi_id = LokasiCustomer.objects.get().pk
        self.assertEqual(lokasi_id, 'CUST11')  # a 6-char code (owner, 2026-12-18), upper-cased

        again = self._post('/api/masters/customers/CUST01/lokasi/', {'rows': [{**row, 'id': 'CUST12'}]})
        self.assertEqual(again.status_code, 400)
        taken = self._post('/api/masters/customers/CUST01/lokasi/', {'rows': [{**row, 'nama_pic': 'Budi'}]})
        self.assertEqual(taken.status_code, 400)
        no_code = self._post('/api/masters/customers/CUST01/lokasi/', {'rows': [{**row, 'id': '', 'nama_pic': 'Budi'}]})
        self.assertEqual(no_code.status_code, 400)
        self.assertEqual(LokasiCustomer.objects.count(), 1)
        renamed = self._patch('/api/masters/customer-lokasi/CUST11/', {'nama': 'Toko A Baru'})
        self.assertEqual(renamed.status_code, 200, renamed.content)
        self.assertEqual(renamed.json()['nama'], 'Toko A Baru')
        recode = self._patch('/api/masters/customer-lokasi/CUST11/', {'id': 'CUST19'})
        self.assertEqual(recode.status_code, 400)

        created = self._post(
            '/api/masters/lokasi-stock/bulk/',
            {'rows': [
                {'id': 'gdg01', 'nama': 'Gudang', 'tipe': 'LANTAI'},
                {'id': 'RAK01', 'nama': 'Rak'},
            ]},
        )
        self.assertEqual(created.status_code, 201, created.content)
        konsinyasi = self._post(
            '/api/masters/konsinyasi-lokasi/bulk/',
            {'rows': [{'id': 'kns01', 'nama': 'Konsinyasi', 'customer_lokasi': str(lokasi_id)}]},
        )
        self.assertEqual(konsinyasi.status_code, 201, konsinyasi.content)
        paths = [master['path'] for master in self.client.get('/api/masters/schema/').json()['masters']]
        self.assertIn('konsinyasi-lokasi', paths)
        self.assertEqual(KonsinyasiLokasi.objects.get(pk='KNS01').customer_lokasi_id, lokasi_id)
        no_toko = self._post('/api/masters/konsinyasi-lokasi/bulk/', {'rows': [{'id': 'KNS02', 'nama': 'K'}]})
        self.assertEqual(no_toko.status_code, 400)
        old_tipe = self._post('/api/masters/lokasi-stock/bulk/', {'rows': [{'id': 'TOK01', 'nama': 'T', 'tipe': 'TOKO'}]})
        self.assertEqual(old_tipe.status_code, 400)
        self.assertEqual(LokasiStock.objects.get(pk='RAK01').tipe, 'RAK')  # the default tipe

        blocked = self._patch('/api/masters/lokasi-stock/RAK01/', {'tipe': 'LANTAI'})  # one gudang, one lantai
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(LokasiStock.objects.get(pk='RAK01').tipe, 'RAK')
        unknown = self._patch('/api/masters/lokasi-stock/RAK01/', {'gudang': 'GDG01'})
        self.assertEqual(unknown.status_code, 400)
        renamed = self._patch('/api/masters/lokasi-stock/GDG01/', {'nama': 'Gudang utama'})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()['nama'], 'Gudang utama')

        # The Lokasi Reference download is gone (owner, 2026-12-13).
        self.assertEqual(self.client.get('/api/masters/customer-lokasi/reference/').status_code, 404)

    def test_lokasi_csv_from_one_customer(self):
        """Owner 2026-12-13: a customer's page uploads Lokasi Customer CSV for that customer: preview,
        errors file, confirm, cancel, as everywhere else; the file has no customer column."""
        self._post('/api/masters/customers/', {'id': 'CUST01', 'nama': 'Toko', 'pics': [{'nama': 'Rina'}]})
        self._post('/api/masters/customers/', {'id': 'CUST02', 'nama': 'Lain', 'pics': [{'nama': 'Sari'}]})
        base = '/api/masters/customers/CUST01/lokasi'
        template = self.client.get(f'{base}/template/')
        self.assertEqual(template.content.decode(), 'id,nama,alamat_toko,alamat_kirim,nama_pic,jabatan_pic,no_hp,email\n')
        self.assertEqual(self.client.get('/api/masters/customers/NOPE00/lokasi/template/').status_code, 404)

        header = 'id,nama,alamat_toko,alamat_kirim,nama_pic\n'
        bad = self._upload(f'{base}/import/', header + 'CUST11,A,Toko A,Kirim A,Ani\nCUST12,B,Toko B,,Budi\n')
        self.assertFalse(bad.json()['can_confirm'])
        self.assertEqual([(e['row'], e['field']) for e in bad.json()['errors']], [(2, 'alamat_kirim')])
        errors = self.client.get(f'{base}/import/errors/')
        self.assertEqual(errors.status_code, 200)
        self.assertIn('kesalahan', errors.content.decode().splitlines()[0])
        self.assertEqual(self._post(f'{base}/import/confirm/', {}).status_code, 400)
        self.assertFalse(LokasiCustomer.objects.exists())

        # A pending file for CUST01 does not touch CUST02's, nor the list page's.
        self._upload('/api/masters/customers/CUST02/lokasi/import/', header + 'CUST21,X,X,Y,Z\n')
        good = self._upload(f'{base}/import/', header + 'CUST11,A,Toko A,Kirim A,Ani\nCUST12,B,Toko B,Kirim B,Budi\n')
        self.assertTrue(good.json()['can_confirm'], good.json())
        self.assertEqual(self._post(f'{base}/import/confirm/', {}).status_code, 201)
        self.assertEqual(
            sorted(LokasiCustomer.objects.values_list('customer_id', 'alamat_toko')), [('CUST01', 'Toko A'), ('CUST01', 'Toko B')],
        )
        self.assertEqual(self.client.delete('/api/masters/customers/CUST02/lokasi/import/', HTTP_X_CSRFTOKEN=self._csrf()).status_code, 200)
        self.assertFalse(PendingMasterFile.objects.exists())
        # The same rows again are duplicates.
        again = self._upload(f'{base}/import/', header + 'CUST13,A,Toko A,Kirim A,Ani\n')
        self.assertFalse(again.json()['can_confirm'])

    def test_csv_rules_preview_and_confirm(self):
        template = self.client.get('/api/masters/suppliers/template/')
        self.assertEqual(
            template.content.decode(),
            'id,nama,npwp,alamat,kota,no_telp,email,tanggal_daftar,aktif,keterangan,termin_hari,'
            'pic_nama,pic_jabatan,pic_no_hp,pic_email,pic_aktif\n',
        )

        semicolon = self._upload('/api/masters/suppliers/import/', 'id;nama\nSUP1,Nama\n')
        self.assertEqual(semicolon.status_code, 200)
        self.assertFalse(semicolon.json()['can_confirm'])
        self.assertTrue(all(item['row'] is None for item in semicolon.json()['errors']))
        self.assertIn('koma', semicolon.json()['errors'][0]['message'])

        reordered = self._upload('/api/masters/suppliers/import/', 'nama,id,pic_nama\nSumber,SUP1,Budi\n')
        self.assertIn('Urutan', reordered.json()['errors'][0]['message'])
        self.assertTrue(all(item['row'] is None for item in reordered.json()['errors']))

        unknown = self._upload(
            '/api/masters/barang/import/',
            'id,nama,supplier_default,supplier_terakhir\n0001234,Kertas,SUP1,\n',
        )
        self.assertIn('supplier_terakhir', unknown.json()['errors'][0]['message'])

        bom = self._upload('/api/masters/suppliers/import/', '\ufeffid,nama,pic_nama\r\nsup1,Sumber,Budi\r\n\r\n')
        self.assertTrue(bom.json()['can_confirm'], bom.json())
        self.assertEqual(bom.json()['data_rows'], 1)
        confirmed = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(confirmed.status_code, 201, confirmed.content)
        supplier = Supplier.objects.get()
        self.assertEqual(supplier.pk, 'SUP1')
        self.assertEqual(supplier.default_pic.nama, 'Budi')
        self.assertFalse(PendingMasterFile.objects.filter(model_key='supplier').exists())

        quoted = self._upload(
            '/api/masters/suppliers/import/',
            'id,nama,alamat,pic_nama,kesalahan\nSUP2,Lain,"Jl. A, B",Sari,abaikan\n',
        )
        self.assertTrue(quoted.json()['can_confirm'], quoted.json())
        self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(Supplier.objects.get(pk='SUP2').alamat, 'Jl. A, B')

        empty = self._upload('/api/masters/suppliers/import/', 'id,nama,pic_nama\n')
        self.assertEqual(empty.json()['data_rows'], 0)
        self.assertEqual(empty.json()['errors'], [])
        self.assertFalse(empty.json()['can_confirm'])
        refused = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(refused.status_code, 400)
        self.assertIn('Tidak ada baris', refused.json()['detail'])

        mixed = self._upload('/api/masters/suppliers/import/', 'id,nama,pic_nama\nSUP3,Baru,Ana\nNO,Rusak,Ani\n')
        self.assertFalse(mixed.json()['can_confirm'])
        self.assertEqual(self._post('/api/masters/suppliers/import/confirm/', {}).status_code, 400)
        self.assertFalse(Supplier.objects.filter(pk='SUP3').exists())
        errors = self.client.get('/api/masters/suppliers/import/errors/')
        self.assertEqual(errors.status_code, 200)
        text = errors.content.decode()
        self.assertIn('kesalahan', text.splitlines()[0])
        self.assertIn('SUP3,Baru,Ana,', text)
        self.assertTrue(text.strip().splitlines()[1].endswith(','))

        self._upload('/api/masters/suppliers/import/', 'id,nama,pic_nama\nSUP8,Baru,Ana\n')
        cancelled = self.client.delete(
            '/api/masters/suppliers/import/',
            HTTP_X_CSRFTOKEN=self._csrf(),
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertFalse(PendingMasterFile.objects.filter(model_key='supplier').exists())

    def test_confirm_sees_id_taken_after_preview(self):
        uploaded = self._upload('/api/masters/suppliers/import/', 'id,nama,pic_nama\nSUP1,Satu,A\nSUP2,Dua,B\n')
        self.assertTrue(uploaded.json()['can_confirm'])
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Lebih dulu', 'pics': [{'nama': 'Budi'}]})
        confirmed = self._post('/api/masters/suppliers/import/confirm/', {})
        self.assertEqual(confirmed.status_code, 400)
        self.assertFalse(Supplier.objects.filter(pk='SUP2').exists())
        self.assertTrue(Supplier.objects.filter(pk='SUP1', nama='Lebih dulu').exists())

    def test_child_file_and_same_file_gudang(self):
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber', 'pics': [{'nama': 'Budi'}]})
        # PIC CSV only from the supplier's page (owner, 2026-12-13); no supplier column.
        self.assertEqual(self.client.get('/api/masters/supplier-pics/template/').status_code, 404)
        self.assertEqual(self.client.get('/api/masters/suppliers/SUP1/pics/template/').content.decode(),
                         'nama,jabatan,no_hp,email,aktif\n')
        missing = self._upload('/api/masters/suppliers/SUP9/pics/import/', 'nama\nAna\n')
        self.assertEqual(missing.status_code, 404)
        duplicate = self._upload('/api/masters/suppliers/SUP1/pics/import/', 'nama,no_hp\nAna,\nAna,\n')
        self.assertFalse(duplicate.json()['can_confirm'])
        self._upload('/api/masters/suppliers/SUP1/pics/import/', 'nama\nAna\n')
        self.assertEqual(self._post('/api/masters/suppliers/SUP1/pics/import/confirm/', {}).status_code, 201)
        self.assertEqual(SupplierPIC.objects.count(), 2)
        again = self._upload('/api/masters/suppliers/SUP1/pics/import/', 'nama,no_hp\nAna,\n')
        self.assertFalse(again.json()['can_confirm'])

        second_lantai = self._upload(
            '/api/masters/lokasi-stock/import/',
            'id,nama,tipe\nGDG01,Gudang,LANTAI\nLNT02,Lantai 2,LANTAI\n',
        )
        self.assertFalse(second_lantai.json()['can_confirm'])
        ordered = self._upload(
            '/api/masters/lokasi-stock/import/',
            'id,nama,tipe\nRAK01,Rak,RAK\nGDG01,Gudang,LANTAI\nPCK01,Packing,PACKING\n',
        )
        self.assertTrue(ordered.json()['can_confirm'], ordered.json())
        self.assertEqual(self._post('/api/masters/lokasi-stock/import/confirm/', {}).status_code, 201)
        self.assertEqual(LokasiStock.objects.get(pk='PCK01').tipe, 'PACKING')

    def test_file_over_row_limit_is_rejected_before_insert(self):
        lines = ''.join(f'S{index:03d},Nama,Pic\n' for index in range(50_001))
        response = self._upload('/api/masters/suppliers/import/', f'id,nama,pic_nama\n{lines}')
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

    def _barang_with_kemasan(self, kemasan, barang_id='0001234', satuan='PCS'):
        return self._post(
            '/api/masters/barang/',
            {'id': barang_id, 'nama': 'Pena', 'satuan': satuan, 'supplier_default': 'SUP1', 'kemasan': kemasan},
        )

    def _tiers(self, barang_id='0001234'):
        return list(BarangKemasan.objects.filter(barang_id=barang_id).values_list('satuan', 'isi'))

    def test_kemasan_tiers_nest_in_base_units(self):
        """Owner 2026-12-17: a barang has any number of packaging tiers; isi counts the base unit,
        and each tier's isi is a multiple of the next smaller one's."""
        self._post('/api/masters/suppliers/', {'id': 'SUP1', 'nama': 'Sumber', 'pics': [{'nama': 'Budi'}]})
        # A pen: a pack of 12, a box of 10 packs, a karton of 20 boxes, entered out of order.
        created = self._barang_with_kemasan([
            {'satuan': 'karton', 'isi': '2400'},
            {'satuan': 'PACK', 'isi': '12'},
            {'satuan': 'BOX', 'isi': 120},
        ])
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(
            [(row['satuan'], row['isi'], row['rincian']) for row in created.json()['kemasan']],
            [('PACK', 12, '12 PCS'), ('BOX', 120, '10 PACK'), ('KARTON', 2400, '20 BOX')],
        )
        # A correction pen: a box of 12, a karton of 10 boxes. No tiers at all is fine too.
        self.assertEqual(
            self._barang_with_kemasan(
                [{'satuan': 'BOX', 'isi': '12'}, {'satuan': 'KARTON', 'isi': '120'}], barang_id='0001235',
            ).status_code,
            201,
        )
        self.assertEqual(self._barang_with_kemasan([], barang_id='0001236').status_code, 201)

        # Nothing is saved when a tier does not nest, repeats a satuan or isi, or is the base unit.
        for kemasan, field, message in (
            ([{'satuan': 'BOX', 'isi': '12'}, {'satuan': 'KARTON', 'isi': '100'}], 'isi', 'Isi harus kelipatan 12 (BOX).'),
            ([{'satuan': 'BOX', 'isi': '12'}, {'satuan': 'BOX', 'isi': '24'}], 'satuan', 'Satuan BOX sudah ada di barang ini.'),
            ([{'satuan': 'BOX', 'isi': '12'}, {'satuan': 'PAK', 'isi': '12'}], 'isi', 'Isi 12 sudah dipakai BOX.'),
            ([{'satuan': 'pcs', 'isi': '12'}], 'satuan', 'PCS adalah satuan dasar barang ini.'),
            ([{'satuan': 'BOX', 'isi': '1'}], 'isi', 'Harus bilangan bulat dari 2 sampai 2147483647.'),
        ):
            response = self._barang_with_kemasan(kemasan, barang_id='0001299')
            self.assertEqual(response.status_code, 400, kemasan)
            errors = [(e['child'], e['field'], e['message']) for e in response.json()['errors']]
            self.assertIn(('kemasan', field, message), errors)
        self.assertFalse(Barang.objects.filter(pk='0001299').exists())

        # Adding on the barang's page: a tier between two others must fit both.
        base = '/api/masters/barang/0001235/kemasan/'
        inner = self._post(base, {'rows': [{'satuan': 'INNER', 'isi': '60'}]})
        self.assertEqual(inner.status_code, 201, inner.content)
        bad = self._post(base, {'rows': [{'satuan': 'DUS', 'isi': '36'}]})
        self.assertEqual(bad.json()['errors'][0]['message'], 'Isi harus membagi habis 60 (INNER).')
        self.assertEqual(self._tiers('0001235'), [('BOX', 12), ('INNER', 60), ('KARTON', 120)])

        # Editing a tier is checked against the others, not itself.
        box = BarangKemasan.objects.get(barang_id='0001235', satuan='BOX')
        self.assertEqual(self._patch(f'/api/masters/barang-kemasan/{box.pk}/', {'isi': '20'}).status_code, 200)
        moved = self._patch(f'/api/masters/barang-kemasan/{box.pk}/', {'isi': '7'})
        self.assertEqual(moved.json()['errors'][0]['message'], 'Isi harus membagi habis 60 (INNER).')
        self.assertEqual(
            self._patch(f'/api/masters/barang-kemasan/{box.pk}/', {'barang': '0001234'}).status_code, 400,
        )

        # CSV from the barang's page has no barang column.
        upload = '/api/masters/barang/0001236/kemasan/import/'
        self.assertEqual(self.client.get('/api/masters/barang/0001236/kemasan/template/').content.decode(), 'satuan,isi\n')
        preview = self._upload(upload, 'satuan,isi\nPACK,12\nBOX,100\n')
        self.assertFalse(preview.json()['can_confirm'])
        self.assertEqual([(e['row'], e['field']) for e in preview.json()['errors']], [(2, 'isi')])
        self.assertTrue(self._upload(upload, 'satuan,isi\nPACK,12\nBOX,120\n').json()['can_confirm'])
        self.assertEqual(self._post(f'{upload}confirm/', {}).status_code, 201)
        self.assertEqual(self._tiers('0001236'), [('PACK', 12), ('BOX', 120)])

        # The base unit cannot become one of its own tiers.
        clash = self._patch('/api/masters/barang/0001236/', {'satuan': 'box'})
        self.assertEqual(clash.json()['errors'][0]['message'], 'BOX sudah dipakai sebagai kemasan barang ini.')

        # A tier can be deleted (nothing points at it); other masters cannot.
        pack = BarangKemasan.objects.get(barang_id='0001236', satuan='PACK')
        delete = self.client.delete(f'/api/masters/barang-kemasan/{pack.pk}/', HTTP_X_CSRFTOKEN=self._csrf())
        self.assertEqual(delete.status_code, 204)
        self.assertEqual(self._tiers('0001236'), [('BOX', 120)])
        self.assertEqual(
            self.client.delete('/api/masters/barang/0001236/', HTTP_X_CSRFTOKEN=self._csrf()).status_code, 405,
        )
        self.assertEqual(self.client.get('/api/masters/barang/0001236/').json()['kemasan'][0]['rincian'], '120 PCS')

        schema = self.client.get('/api/masters/schema/').json()
        barang = next(item for item in schema['masters'] if item['key'] == 'barang')
        self.assertEqual(
            [(c['tab_label'], c['read_only'], c['deletable']) for c in barang['children']],
            [('Kemasan', ['rincian'], True)],
        )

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
