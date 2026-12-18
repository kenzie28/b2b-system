"""The warehouse app: its own sign-in list, the Picker, Checker and Opname modules (owner, 2026-12-17)."""

from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from core import hrd
from core.errors import PostError
from core.models import (
    AksesGudang,
    BarangHilang,
    BarangKetemu,
    LokasiStock,
    OpnamePercobaan,
    OrderDitolak,
    ReferenceDocument,
    SaranPurchaseOrder,
    Stock,
    StockLog,
    StockOpname,
    StockReservasi,
    SuratJalan,
    TugasOpname,
    WorkOrder,
    WorkOrderDetail,
)
from core.opname import counting
from core.permissions import (
    APP_ADMIN,
    APP_GUDANG,
    SESSION_APLIKASI,
    SESSION_HRD_TOKEN,
    SESSION_MUST_CHANGE_PASSWORD,
)
from core.sales import checking, fulfillment, picking, reserve
from core.stock import lock_barang, write_off, write_off_balance
from core.tests.test_sales import SalesFixture, qty


class WarehouseFixture(SalesFixture):
    def setUp(self):
        super().setUp()
        self.picker = get_user_model().objects.create_user(username='0000011')
        self.other = get_user_model().objects.create_user(username='0000012')
        LokasiStock.objects.create(id='RAK01', nama='Rak satu', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi_id='RAK01', qty=2)
        Stock.objects.create(barang=self.barang2, lokasi_id='GDG01', qty=5)
        line = {'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '0'}
        self.first = WorkOrder.objects.get(order_id=self.make_order(lines=[
            line, {'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '0'},
        ]).pk)
        self.second = WorkOrder.objects.get(order_id=self.make_order(lines=[line]).pk)

    def items(self, user):
        return picking.current(user)['work_order']['items']


class PickerTests(WarehouseFixture):
    def test_terima_gives_the_oldest_and_keeps_it(self):
        empty = picking.current(self.picker)
        self.assertEqual((empty['work_order'], empty['antrian']), (None, 2))
        self.assertEqual(empty['packing'], [{'id': 'PCK01', 'nama': 'PCK01'}])

        taken = picking.terima(self.picker)
        self.assertEqual(taken['work_order']['id'], self.first.pk)
        self.assertEqual(taken['antrian'], 1)
        # Pressing again (or a double tap) keeps the same work order.
        self.assertEqual(picking.terima(self.picker)['work_order']['id'], self.first.pk)
        # Another picker gets the next one; then nothing is left.
        self.assertEqual(picking.terima(self.other)['work_order']['id'], self.second.pk)
        with self.assertRaises(PostError) as raised:
            picking.terima(get_user_model().objects.create_user(username='0000013'))
        self.assertEqual(raised.exception.status, 404)
        self.first.refresh_from_db()
        self.assertEqual(self.first.picker, self.picker)
        self.assertIsNotNone(self.first.diterima)

    def test_items_in_walking_order(self):
        picking.terima(self.picker)
        # Rak first (by id), then the lantai; the reservasi was made the same way.
        self.assertEqual(
            [(item['lokasi'], item['barang'], item['qty']) for item in self.items(self.picker)],
            [('RAK01', '0001234', 2), ('GDG01', '0001234', 2), ('GDG01', '0001235', 2)],
        )
        self.assertEqual(self.items(self.picker)[0]['lokasi_nama'], 'Rak satu')

    def test_selesai_closes_every_reservasi(self):
        picking.terima(self.picker)
        items = self.items(self.picker)
        found = [{'id': item['id'], 'qty': item['qty']} for item in items]
        found[1]['qty'] = 1  # one of the two on the lantai is not there
        result = picking.selesai(self.picker, self.first.pk, 'pck01', found)
        self.assertEqual((result['diambil'], result['kurang'], result['packing']), (5, 1, 'PCK01'))

        self.first.refresh_from_db()
        self.assertIsNotNone(self.first.selesai)
        self.assertEqual(self.first.packing_id, 'PCK01')
        claims = {(c.lokasi_id, c.barang_id): c for c in StockReservasi.objects.filter(work_order_detail__work_order=self.first)}
        self.assertEqual((claims[('GDG01', '0001234')].qty_dipakai, claims[('GDG01', '0001234')].qty_dibatal), (1, 1))
        self.assertEqual(sum(c.qty_sisa for c in claims.values()), 0)
        self.assertEqual(
            dict(self.first.details.values_list('barang_id', 'qty_dipick')), {'0001234': 3, '0001235': 2},
        )
        # Moves to packing are logged under the work order; the missing unit is an opname + hilang.
        self.assertEqual(qty('0001234', 'PCK01'), 3)
        self.assertEqual(qty('0001234', 'GDG01'), 4)  # 6 - 1 taken - 1 hilang
        self.assertTrue(all(log.reference_doc_id == self.first.pk for log in StockLog.objects.filter(ke_id='PCK01')))
        self.assertEqual(StockOpname.objects.get().user, self.picker)
        # Done: the picker has no work order and can take the next one.
        self.assertIsNone(picking.current(self.picker)['work_order'])
        self.assertEqual(picking.terima(self.picker)['work_order']['id'], self.second.pk)

    def test_selesai_checks(self):
        picking.terima(self.picker)
        items = self.items(self.picker)
        full = [{'id': item['id'], 'qty': item['qty']} for item in items]
        with self.assertRaises(PostError) as raised:
            picking.selesai(self.other, self.first.pk, 'PCK01', full)  # not theirs
        self.assertEqual(raised.exception.status, 403)
        for bad in (full[:2], [*full[:2], {'id': full[2]['id'], 'qty': 3}], [*full[:2], {'id': full[2]['id'], 'qty': '-1'}]):
            with self.assertRaises(PostError):
                picking.selesai(self.picker, self.first.pk, 'PCK01', bad)
        with self.assertRaises(PostError):
            picking.selesai(self.picker, self.first.pk, 'DLV01', full)  # not a packing area
        self.assertFalse(StockLog.objects.exists())
        picking.selesai(self.picker, self.first.pk, 'PCK01', full)
        with self.assertRaises(PostError) as raised:
            picking.selesai(self.picker, self.first.pk, 'PCK01', full)
        self.assertEqual(raised.exception.status, 409)

    def test_nothing_found_needs_no_packing_area(self):
        picking.terima(self.picker)
        nothing = [{'id': item['id'], 'qty': 0} for item in self.items(self.picker)]
        picking.selesai(self.picker, self.first.pk, '', nothing)
        self.first.refresh_from_db()
        self.assertIsNone(self.first.packing)
        self.assertEqual(self.state(self.first.order), 'CLOSED')


class CheckerTests(WarehouseFixture):
    """After the picker: a blind count by the checker, then the Surat Jalan."""

    def picked(self, found=None):
        """The picker takes self.first and brings everything (or {(lokasi, barang): qty})."""
        picking.terima(self.picker)
        items = self.items(self.picker)
        found = found or {}
        picking.selesai(self.picker, self.first.pk, 'PCK01', [
            {'id': item['id'], 'qty': found.get((item['lokasi'], item['barang']), item['qty'])} for item in items
        ])

    def count(self, counts, terima=False):
        return checking.selesai(
            self.other, self.first.pk, [{'barang': b, 'qty': q} for b, q in counts.items()], terima_selisih=terima,
        )

    def test_check_work_order_is_blind_and_names_the_picker(self):
        self.assertEqual(checking.current(self.other), {'work_order': None, 'antrian': 0})
        self.picked()
        self.assertEqual(self.state(self.first.order), 'PROSES_CHECKER')
        taken = checking.terima(self.other)
        work_order = taken['work_order']
        self.assertEqual((work_order['id'], work_order['picker'], work_order['area']), (self.first.pk, '0000011', 'PCK01'))
        self.assertTrue(work_order['picker_nama'])
        # The checker sees which barang, never a qty.
        self.assertEqual([row['barang'] for row in work_order['barang']], ['0001234', '0001235'])  # by nama
        self.assertFalse(any('qty' in key for row in work_order['barang'] for key in row))
        # self.second is not picked yet, so it is not offered to the checker.
        self.assertEqual(taken['antrian'], 0)

    def test_count_that_matches_makes_the_surat_jalan(self):
        self.picked()
        checking.terima(self.other)
        result = self.count({'0001234': 4, '0001235': 2})
        surat_jalan = SuratJalan.objects.get()
        self.assertEqual((result['surat_jalan'], surat_jalan.work_order_id), (surat_jalan.pk, self.first.pk))
        self.assertTrue(surat_jalan.pk.startswith('A80SJ'))
        self.assertEqual(dict(surat_jalan.details.values_list('barang_id', 'qty')), {'0001234': 4, '0001235': 2})
        self.assertEqual(self.state(self.first.order), 'READY')
        printed = fulfillment.print_data(self.first.pk)
        self.assertEqual(printed['surat_jalan'], surat_jalan.pk)
        self.assertEqual({row['barang']: row['qty'] for row in printed['lines']}, {'0001234': 4, '0001235': 2})

    def test_mismatch_writes_nothing_until_accepted(self):
        self.picked()
        checking.terima(self.other)
        with self.assertRaises(PostError) as raised:
            self.count({'0001234': 3})  # one short, and 0001235 not counted at all
        body = raised.exception.body()
        self.assertEqual(raised.exception.status, 409)
        self.assertTrue(body['bisa_terima'])
        # Blind: the answer names the barang, never the work order's qty or which way it is off.
        self.assertEqual(body['selisih'], [
            {'barang': '0001234', 'nama': 'Kertas', 'satuan': 'PCS'}, {'barang': '0001235', 'nama': 'Pena', 'satuan': 'PCS'},
        ])
        self.assertFalse(SuratJalan.objects.exists())
        # Barang Tidak Ketemu: the count stands. What the picker brought but is not on the area is hilang there.
        self.count({'0001234': 3, '0001235': 2}, terima=True)
        self.first.refresh_from_db()
        self.assertEqual(dict(self.first.details.values_list('barang_id', 'qty_ketemu')), {'0001234': 3, '0001235': 2})
        self.assertEqual(qty('0001234', 'PCK01'), 3)
        lost = BarangHilang.objects.get()
        self.assertEqual((lost.lokasi_id, lost.qty), ('PCK01', 1))
        self.assertEqual(fulfillment.work_order_detail(self.first.pk)['lines'][0]['qty_hilang'], 1)

    def test_more_than_the_work_order_is_never_accepted(self):
        self.picked()
        checking.terima(self.other)
        with self.assertRaises(PostError) as raised:
            self.count({'0001234': 5, '0001235': 2}, terima=True)
        self.assertFalse(raised.exception.body()['bisa_terima'])
        self.assertEqual([row['barang'] for row in raised.exception.body()['selisih']], ['0001234'])
        self.assertFalse(SuratJalan.objects.exists())

    def test_checker_finds_what_the_picker_missed(self):
        self.picked({('GDG01', '0001234'): 1})  # the picker brought 3 of 4: 1 hilang on the lantai
        self.assertEqual(write_off_balance(BarangHilang), {'0001234': 1})
        checking.terima(self.other)
        self.count({'0001234': 4, '0001235': 2})  # it was there after all
        self.assertEqual(write_off_balance(BarangHilang), {})
        self.assertEqual(qty('0001234', 'PCK01'), 4)
        claim = StockReservasi.objects.get(work_order_detail__work_order=self.first, lokasi_id='GDG01', barang_id='0001234')
        self.assertEqual((claim.qty_dipakai, claim.qty_dibatal), (2, 0))

    def test_a_picker_does_not_check_their_own_pick(self):
        self.picked()
        self.assertEqual(checking.current(self.picker)['antrian'], 0)
        with self.assertRaises(PostError) as raised:
            checking.terima(self.picker)
        self.assertEqual(raised.exception.status, 404)
        self.assertEqual(checking.current(self.other)['antrian'], 1)

    def test_only_the_checker_who_took_it(self):
        self.picked()
        checking.terima(self.other)
        with self.assertRaises(PostError) as raised:
            checking.selesai(self.picker, self.first.pk, [], terima_selisih=True)
        self.assertEqual(raised.exception.status, 403)
        with self.assertRaises(PostError):
            self.count({'0009999': 1})  # not on the work order


def _login_ok(karyawan_id):
    return {
        'token': 'tok',
        'must_change_password': False,
        'karyawan': {'karyawan_id': karyawan_id, 'nama': 'Budi', 'level': 3, 'must_change_password': False},
    }


@override_settings(B2B_LOGIN_ALLOWLIST=['0000013'], SYSTEM_ADMIN_ID='0000003')
class WarehouseSignInTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        admin = get_user_model().objects.create_user(username='0000003')
        AksesGudang.objects.create(karyawan_id='0000011', picker=True, ditambah_oleh=admin)

    def _post(self, path, payload=None):
        self.client.get('/api/auth/csrf/')
        return self.client.post(
            path, data=payload or {}, content_type='application/json',
            HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value,
        )

    def _login(self, path, karyawan_id):
        with mock.patch.object(hrd, 'login', return_value=_login_ok(karyawan_id)):
            return self._post(path, {'karyawan_id': karyawan_id, 'password': 'x'})

    def _me(self, path, karyawan_id):
        with mock.patch.object(hrd, 'me', return_value=_login_ok(karyawan_id)['karyawan']):
            return self.client.get(path)

    def test_each_app_has_its_own_list(self):
        # On the warehouse list only: the warehouse app opens, the admin app does not.
        self.assertEqual(self._login('/api/auth/login/', '0000011').status_code, 403)
        response = self._login('/api/warehouse/auth/login/', '0000011')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'karyawan_id': '0000011', 'nama': 'Budi', 'must_change_password': False, 'picker': True, 'checker': False,
            'retur': False,
        })
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 200)
        # A warehouse sign-in does not open the admin API, and the admin "me" says not signed in
        # without ending the warehouse session.
        self.assertEqual(self.client.get('/api/sales/orders/').status_code, 403)
        self.assertEqual(self._me('/api/auth/me/', '0000011').status_code, 401)
        self.assertEqual(self._me('/api/warehouse/auth/me/', '0000011').status_code, 200)

        # On the admin list only: the opposite.
        other = Client(enforce_csrf_checks=True)
        self.client = other
        self.assertEqual(self._login('/api/warehouse/auth/login/', '0000013').status_code, 403)
        self.assertEqual(self._login('/api/auth/login/', '0000013').status_code, 200)
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 403)

    def test_system_admin_signs_in_to_both(self):
        self.assertEqual(self._login('/api/auth/login/', '0000003').status_code, 200)
        self.assertEqual(self._login('/api/warehouse/auth/login/', '0000003').status_code, 200)
        self.assertEqual(set(self.client.session[SESSION_APLIKASI]), {APP_ADMIN, APP_GUDANG})
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 200)
        self.assertEqual(self.client.get('/api/sales/orders/').status_code, 200)

    def test_taken_off_the_warehouse_list_keeps_the_admin_app(self):
        AksesGudang.objects.create(karyawan_id='0000013', picker=True, ditambah_oleh=get_user_model().objects.get(username='0000003'))
        self.assertEqual(self._login('/api/auth/login/', '0000013').status_code, 200)
        self.assertEqual(self._login('/api/warehouse/auth/login/', '0000013').status_code, 200)
        AksesGudang.objects.filter(pk='0000013').delete()
        self.assertEqual(self._me('/api/warehouse/auth/me/', '0000013').status_code, 403)
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 403)
        self.assertEqual(self._me('/api/auth/me/', '0000013').status_code, 200)

    def test_picker_and_checker_follow_the_ticks(self):
        # 0000011: Picker ticked, Checker not.
        self.assertEqual(self._login('/api/warehouse/auth/login/', '0000011').status_code, 200)
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 200)
        refused = self.client.get('/api/warehouse/checker/')
        self.assertEqual(refused.status_code, 403)
        # A code, so the app shows the message instead of signing the worker out.
        self.assertEqual(refused.json(), {'detail': 'Anda tidak memiliki akses Checker.', 'code': 'no_module_access'})
        self.assertEqual(self._post('/api/warehouse/checker/terima/').status_code, 403)
        self.assertEqual(self._post('/api/warehouse/checker/selesai/', {}).status_code, 403)
        self.assertFalse(WorkOrder.objects.filter(checker__isnull=False).exists())
        # Opname needs no tick (Tugas Opname decides).
        self.assertEqual(self.client.get('/api/warehouse/opname/').status_code, 200)

        # The system admin changes the ticks: they apply on the next call, and "me" reports them.
        AksesGudang.objects.filter(pk='0000011').update(picker=False, checker=True)
        me = self._me('/api/warehouse/auth/me/', '0000011')
        self.assertEqual((me.json()['picker'], me.json()['checker']), (False, True))
        self.assertEqual(self._post('/api/warehouse/picker/terima/').json()['code'], 'no_module_access')
        self.assertEqual(self._post('/api/warehouse/picker/selesai/', {}).status_code, 403)
        self.assertEqual(self.client.get('/api/warehouse/checker/').status_code, 200)

    def test_system_admin_uses_every_module(self):
        response = self._login('/api/warehouse/auth/login/', '0000003')
        self.assertEqual((response.json()['picker'], response.json()['checker']), (True, True))
        self.assertEqual(self.client.get('/api/warehouse/picker/').status_code, 200)
        self.assertEqual(self.client.get('/api/warehouse/checker/').status_code, 200)


@override_settings(SYSTEM_ADMIN_ID='0000003')
class AksesGudangControlsTests(TestCase):
    def client_for(self, username):
        client = APIClient()
        client.force_login(get_user_model().objects.get_or_create(username=username)[0])
        session = client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()
        return client

    def test_only_the_system_admin_edits_the_list(self):
        rows = {'rows': [{'karyawan_id': '0000011', 'keterangan': 'Picker'}]}
        with mock.patch('core.karyawan.lookup', return_value={}):
            self.assertEqual(self.client_for('0000013').put('/api/system/akses-gudang/', rows, format='json').status_code, 403)
            admin = self.client_for('0000003')
            response = admin.put('/api/system/akses-gudang/', rows, format='json')
            self.assertEqual(response.status_code, 200)
            self.assertEqual([row['karyawan_id'] for row in response.json()['rows']], ['0000011'])
            self.assertEqual(admin.put('/api/system/akses-gudang/', {'rows': []}, format='json').status_code, 200)
        self.assertFalse(AksesGudang.objects.exists())

    def test_picker_and_checker_ticks(self):
        admin = self.client_for('0000003')
        with mock.patch('core.karyawan.lookup', return_value={}):
            # A new row starts with both off; only true ticks one.
            response = admin.put('/api/system/akses-gudang/', {'rows': [
                {'karyawan_id': '0000011', 'keterangan': 'Picker', 'picker': True},
                {'karyawan_id': '0000012', 'keterangan': '', 'picker': 'true', 'checker': 1},
            ]}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(
                [(row['karyawan_id'], row['picker'], row['checker']) for row in response.json()['rows']],
                [('0000011', True, False), ('0000012', False, False)],
            )
            # Saving again changes the ticks of a row that stays.
            admin.put('/api/system/akses-gudang/', {'rows': [
                {'karyawan_id': '0000011', 'keterangan': 'Picker', 'picker': False, 'checker': True},
            ]}, format='json')
            self.assertEqual(list(AksesGudang.objects.values_list('pk', 'picker', 'checker')), [('0000011', False, True)])
            # A ticked row with no id is an error, not dropped.
            response = admin.put('/api/system/akses-gudang/', {'rows': [{'karyawan_id': '', 'picker': True}]}, format='json')
            self.assertEqual(response.status_code, 400)
            # The other lists have no ticks.
            self.assertNotIn('picker', admin.put('/api/system/akses/', {'rows': [
                {'karyawan_id': '0000011', 'keterangan': '', 'picker': True},
            ]}, format='json').json()['rows'][0])

    def upload(self, client, text):
        return client.post('/api/system/akses-gudang/csv/', {'file': SimpleUploadedFile('akses.csv', text.encode())}, format='multipart')

    def test_csv_reads_rows_and_saves_nothing(self):
        self.assertEqual(self.upload(self.client_for('0000013'), 'id_karyawan,picker,checker\n').status_code, 403)
        admin = self.client_for('0000003')
        response = self.upload(admin, 'id_karyawan,picker,checker\n0000011,TRUE,FALSE\n\n0000012,false,True\n')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['rows'], [
            {'karyawan_id': '0000011', 'picker': True, 'checker': False, 'retur': False},
            {'karyawan_id': '0000012', 'picker': False, 'checker': True, 'retur': False},
        ])
        self.assertFalse(AksesGudang.objects.exists())  # Save List writes it
        template = admin.get('/api/system/akses-gudang/template/')
        self.assertEqual(template.content.decode(), 'id_karyawan,picker,checker,retur\n')

    def test_csv_errors_refuse_the_whole_file(self):
        admin = self.client_for('0000003')
        response = self.upload(admin, (
            'id_karyawan,picker,checker\n'
            '0000011,TRUE,FALSE\n'
            '11,TRUE,FALSE\n'        # not 7 digits (a spreadsheet dropped the zeros)
            '0000011,TRUE,TRUE\n'    # duplicate
            '0000013,YES,\n'         # neither TRUE nor FALSE
        ))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            [(error['row'], error['field']) for error in response.json()['errors']],
            [(2, 'id_karyawan'), (3, 'id_karyawan'), (4, 'picker'), (4, 'checker')],
        )
        self.assertNotIn('rows', response.json())
        for text in ('id_karyawan,picker\n0000011,TRUE\n', 'id_karyawan,picker,checker\n', 'id_karyawan;picker;checker\n'):
            with self.subTest(text=text):
                self.assertEqual(self.upload(admin, text).status_code, 400)


class OpnameCountTests(SalesFixture):
    """The opname count on the warehouse app (owner, 2026-12-17). Map: map/processes/opname.md."""

    def setUp(self):
        super().setUp()
        from core.opname import service as opname

        self.worker = get_user_model().objects.create_user(username='0000011')
        self.other = get_user_model().objects.create_user(username='0000012')
        for pk in ('RAK01', 'RAK02'):
            LokasiStock.objects.create(id=pk, nama=pk, tipe='RAK')
        # Walk: RAK01, RAK02, then the floor. Start with nothing on the floor.
        Stock.objects.filter(lokasi_id='GDG01').update(qty=0)
        Stock.objects.create(barang=self.barang, lokasi_id='RAK01', qty=5)
        opname.save_tugas(opname.current_periode(), [
            {'lokasi': 'RAK01', 'karyawan_id': '0000011'},
            {'lokasi': 'RAK02', 'karyawan_id': '0000012'},
        ], self.user)

    def kirim(self, qty, barang='0001234', rak='RAK01', user=None):
        return counting.kirim(user or self.worker, rak, barang, qty)

    def count(self, qty, barang='0001234', rak='RAK01'):
        """Three tries at ``qty``: the third is final."""
        for _ in range(3):
            result = self.kirim(qty, barang, rak)
            if result['hasil'] == counting.TERCATAT:
                return result
        raise AssertionError('never Tercatat')

    def order(self, diminta, tanggal='2026-12-08', barang='0001234', **header):
        return self.make_order(tanggal=tanggal, lines=[
            {'barang': barang, 'qty_diminta': str(diminta), 'min_qty_diminta': '0'},
        ], **header)

    def claims(self, order):
        return sorted(
            StockReservasi.objects.filter(order_id=order.pk).values_list('barang_id', 'lokasi_id', 'qty_reservasi')
        )

    def wo_lines(self, order):
        return sorted(WorkOrderDetail.objects.filter(work_order__order_id=order.pk).values_list('barang_id', 'qty_order'))

    # The rak ------------------------------------------------------------------------------

    def test_only_your_rak_this_month_by_code(self):
        TugasOpname.objects.create(
            periode=date(2020, 1, 1), lokasi_id='RAK02', karyawan_id='0000011', diubah_oleh=self.user,
        )
        self.assertEqual(counting.my_rak(self.worker)['rak'], [{'rak': 'RAK01', 'total': 1, 'dihitung': 0}])
        with self.assertRaises(PostError) as caught:
            counting.rak(self.worker, 'RAK02')
        self.assertEqual(caught.exception.status, 404)
        with self.assertRaises(PostError):
            self.kirim(5, rak='RAK02')
        self.assertFalse(OpnamePercobaan.objects.exists())

    def test_barang_with_stock_only_and_never_its_qty(self):
        Stock.objects.create(barang=self.barang2, lokasi_id='RAK01', qty=0)
        state = counting.rak(self.worker, 'RAK01')
        self.assertEqual((state['total'], state['dihitung'], state['sisa_percobaan']), (1, 0, 3))
        self.assertEqual(state['barang'], {'barang': '0001234', 'nama': 'Kertas', 'satuan': self.barang.satuan, 'barcode': ''})
        with self.assertRaises(PostError) as caught:
            self.kirim(0, barang='0001235')
        self.assertEqual(caught.exception.status, 404)

    def test_a_match_is_tercatat(self):
        result = self.kirim(5)
        self.assertEqual((result['hasil'], result['rak']['barang'], result['rak']['dihitung']), ('TERCATAT', None, 1))
        opname = StockOpname.objects.get()
        self.assertEqual((opname.qty_komputer, opname.qty_fisik, opname.tugas.lokasi_id, opname.dokumen_selisih), (5, 5, 'RAK01', None))
        self.assertEqual(OpnamePercobaan.objects.get().opname, opname)
        self.assertFalse(BarangHilang.objects.exists() or BarangKetemu.objects.exists())
        with self.assertRaises(PostError) as caught:
            self.kirim(5)
        self.assertEqual(caught.exception.status, 409)

    def test_three_tries_then_barang_hilang(self):
        first = self.kirim(3)
        self.assertEqual((first['hasil'], first['sisa_percobaan']), ('TIDAK_SESUAI', 2))
        self.assertNotIn('5', str(first))  # no qty, no more / less
        self.assertEqual(self.kirim(4)['sisa_percobaan'], 1)
        # A reload keeps the tries.
        self.assertEqual(counting.rak(self.worker, 'RAK01')['sisa_percobaan'], 1)
        self.assertFalse(StockOpname.objects.exists())
        last = self.kirim(2)
        self.assertEqual(last['hasil'], 'TERCATAT')
        opname = StockOpname.objects.get()
        hilang = BarangHilang.objects.get()
        self.assertEqual((opname.qty_komputer, opname.qty_fisik), (5, 2))
        self.assertEqual((hilang.qty, hilang.lokasi_id, opname.dokumen_selisih_id), (3, 'RAK01', hilang.pk))
        self.assertTrue(hilang.pk.startswith('A80BH'))
        self.assertEqual(qty('0001234', 'RAK01'), 2)
        self.assertEqual(
            list(OpnamePercobaan.objects.values_list('ke', 'qty', 'qty_komputer', 'sesuai', 'opname')),
            [(1, 3, 5, False, None), (2, 4, 5, False, None), (3, 2, 5, False, opname.pk)],
        )

    def test_a_later_match_on_try_two(self):
        self.kirim(4)
        self.assertEqual(self.kirim(5)['hasil'], 'TERCATAT')
        self.assertFalse(BarangHilang.objects.exists())

    def test_surplus_is_barang_ketemu_and_an_old_hilang_stays(self):
        with transaction.atomic():
            lock_barang(['0001234'])
            old = write_off(BarangHilang, barang_id='0001234', lokasi_id='RAK01', qty=2, user=self.user)
        self.assertEqual(qty('0001234', 'RAK01'), 3)
        self.count(7)
        found = BarangKetemu.objects.get()
        self.assertEqual((found.qty, found.lokasi_id, found.pk[3:5]), (4, 'RAK01', 'BK'))
        self.assertEqual(StockOpname.objects.get().dokumen_selisih_id, found.pk)
        self.assertEqual(qty('0001234', 'RAK01'), 7)
        # History: the earlier Barang Hilang is not touched.
        self.assertEqual(BarangHilang.objects.get(), old)
        self.assertEqual(write_off_balance(BarangHilang), {'0001234': 2})

    def test_reserved_units_are_counted(self):
        order = self.order(3)
        self.assertEqual(self.claims(order), [('0001234', 'RAK01', 3)])
        self.assertEqual(self.kirim(5)['hasil'], 'TERCATAT')
        self.assertEqual(self.claims(order), [('0001234', 'RAK01', 3)])

    # Less than the reservasi hold: the newest order is decided again ------------------------

    def test_shortfall_covered_by_the_rest_touches_no_order(self):
        order = self.order(3)
        self.count(4)  # 4 left, 3 reserved
        self.assertEqual(self.claims(order), [('0001234', 'RAK01', 3)])
        self.assertFalse(OrderDitolak.objects.exists())

    def test_newest_order_loses_first(self):
        older = self.order(3, tanggal='2026-12-08')
        newer = self.order(2, tanggal='2026-12-09')
        self.count(3)
        # The newer order gets nothing: its work order is gone and the order is CLOSED.
        self.assertEqual((self.claims(newer), self.wo_lines(newer)), ([], []))
        self.assertFalse(WorkOrder.objects.filter(order_id=newer.pk).exists())
        self.assertEqual(self.state(newer), 'CLOSED')
        line = self.line(newer)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (0, 0))
        od = OrderDitolak.objects.get(order_id=newer.pk).details.get()
        self.assertEqual((od.qty_ditolak, od.alasan), (2, 'STOCK_KOSONG'))
        self.assertEqual(list(SaranPurchaseOrder.objects.values_list('qty', 'status')), [(2, 'PENDING')])
        # The older keeps all of it.
        self.assertEqual((self.claims(older), self.wo_lines(older)), ([('0001234', 'RAK01', 3)], [('0001234', 3)]))

    def test_then_the_next_newest_with_its_work_order_revised(self):
        older = self.order(3, tanggal='2026-12-08')
        newer = self.order(2, tanggal='2026-12-09')
        work_order = WorkOrder.objects.get(order_id=older.pk)
        self.count(1)
        self.assertEqual(self.state(newer), 'CLOSED')
        self.assertEqual((self.claims(older), self.wo_lines(older)), ([('0001234', 'RAK01', 1)], [('0001234', 1)]))
        self.assertEqual(WorkOrder.objects.get(order_id=older.pk), work_order)  # revised, not remade
        line = self.line(older)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (1, 1))
        od = OrderDitolak.objects.get(order_id=older.pk).details.get()
        self.assertEqual((od.qty_ditolak, od.alasan), (2, 'STOCK_KURANG'))

    def test_stock_on_another_rak_is_used_but_never_more_than_before(self):
        order = self.order(10)  # 5 on RAK01: 5 allocated, 5 refused
        Stock.objects.create(barang=self.barang, lokasi_id='RAK02', qty=20)
        self.count(2)
        # Decided again with 22 in stock, it still gets 5: once refused, always refused.
        self.assertEqual(self.claims(order), [('0001234', 'RAK01', 2), ('0001234', 'RAK02', 3)])
        self.assertEqual(self.wo_lines(order), [('0001234', 5)])
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk).details.get().qty_ditolak, 5)
        self.assertEqual(SaranPurchaseOrder.objects.get().qty, 5)

    def test_one_order_ditolak_that_grows_and_its_saran(self):
        order = self.order(8)  # 5 allocated, 3 refused
        od = OrderDitolak.objects.get(order_id=order.pk)
        saran_row = SaranPurchaseOrder.objects.get()
        self.count(4)
        # The same OD, its line grown by 1, and the PENDING saran raised.
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk), od)
        self.assertEqual(od.details.get().qty_ditolak, 4)
        saran_row.refresh_from_db()
        self.assertEqual((saran_row.qty, SaranPurchaseOrder.objects.count()), (4, 1))

    def test_a_dismissed_saran_gets_a_new_one_for_the_growth(self):
        order = self.order(8)
        original = SaranPurchaseOrder.objects.get()
        SaranPurchaseOrder.objects.filter(pk=original.pk).update(
            status='DISMISSED', dismissed_by=self.user, dismissed_at=timezone.now(), alasan_dismiss='x',
        )
        self.count(3)
        added = SaranPurchaseOrder.objects.exclude(pk=original.pk).get()
        self.assertEqual((added.qty, added.status, added.asal, added.penerimaan_barang_edit), (2, 'PENDING', original, None))
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk).details.get().qty_ditolak, 5)

    def test_pending_again_deletes_the_work_order_and_keeps_the_od(self):
        Stock.objects.create(barang=self.barang2, lokasi_id='RAK02', qty=2)
        order = self.make_order(min_qty_ditunggu='1', lines=[
            {'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '3'},
            {'barang': '0001235', 'qty_diminta': '4', 'min_qty_diminta': '0'},
        ])
        wo = WorkOrder.objects.get(order_id=order.pk)
        od = OrderDitolak.objects.get(order_id=order.pk)
        self.count(2)  # below min 3: the order waits again
        self.assertEqual(self.state(order), 'PENDING')
        self.assertEqual([(l.qty_komputer, l.qty_alokasi) for l in order.details.order_by('barang_id')], [(None, None)] * 2)
        self.assertFalse(WorkOrder.objects.filter(order_id=order.pk).exists())
        self.assertFalse(ReferenceDocument.objects.filter(pk=wo.pk).exists())
        self.assertEqual(self.claims(order), [])
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk), od)
        # Stock comes back: released into the same OD, with a new work order, never more than before.
        Stock.objects.filter(barang=self.barang, lokasi_id='RAK01').update(qty=9)
        Stock.objects.filter(barang=self.barang2, lokasi_id='RAK02').update(qty=1)
        with transaction.atomic():
            released = reserve.release_pending(reserve.pending_candidates(['0001234']), self.user)
        self.assertEqual(len(released), 1)
        self.assertEqual(WorkOrder.objects.filter(order_id=order.pk).count(), 1)
        self.assertEqual(self.wo_lines(order), [('0001234', 5), ('0001235', 1)])
        self.assertEqual(OrderDitolak.objects.filter(order_id=order.pk).count(), 1)
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk).details.get().qty_ditolak, 3)
        self.assertEqual(SaranPurchaseOrder.objects.get().qty, 3)

    def test_a_held_pending_order_holds_again_from_free_stock(self):
        waiting = self.make_order(min_qty_ditunggu='1', lines=[
            {'barang': '0001234', 'qty_diminta': '9', 'min_qty_diminta': '8'},
        ])
        reserve.post_reserve([waiting.pk], self.user)
        self.assertEqual(self.claims(waiting), [('0001234', 'RAK01', 5)])
        Stock.objects.create(barang=self.barang, lokasi_id='RAK02', qty=1)
        self.count(3)
        self.assertEqual(self.state(waiting), 'PENDING')
        self.assertEqual(self.claims(waiting), [('0001234', 'RAK01', 3), ('0001234', 'RAK02', 1)])

    def test_a_ketemu_releases_a_pending_order(self):
        waiting = self.make_order(min_qty_ditunggu='1', lines=[
            {'barang': '0001234', 'qty_diminta': '7', 'min_qty_diminta': '7'},
        ])
        self.assertEqual(self.state(waiting), 'PENDING')
        self.count(8)
        self.assertEqual(self.state(waiting), 'PROSES_GUDANG')
        self.assertEqual(self.wo_lines(waiting), [('0001234', 7)])

    def test_a_reprocess_frees_other_barang_for_pending_orders(self):
        Stock.objects.create(barang=self.barang2, lokasi_id='RAK02', qty=2)
        self.make_order(min_qty_ditunggu='1', tanggal='2026-12-09', lines=[
            {'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '5'},
            {'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '0'},
        ])
        waiting = self.make_order(min_qty_ditunggu='1', tanggal='2026-12-10', lines=[
            {'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '2'},
        ])
        self.assertEqual(self.state(waiting), 'PENDING')
        self.count(4)  # the first order waits again and lets go of its Pena
        self.assertEqual(self.state(waiting), 'PROSES_GUDANG')

    # API --------------------------------------------------------------------------------

    def test_api(self):
        AksesGudang.objects.create(karyawan_id='0000011', ditambah_oleh=self.user)
        client = APIClient()
        client.force_login(self.worker)
        session = client.session
        session.update({SESSION_HRD_TOKEN: 'tok', SESSION_MUST_CHANGE_PASSWORD: False, SESSION_APLIKASI: [APP_GUDANG]})
        session.save()
        listed = client.get('/api/warehouse/opname/')
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual(listed.json()['rak'], [{'rak': 'RAK01', 'total': 1, 'dihitung': 0}])
        self.assertEqual(client.get('/api/warehouse/opname/RAK02/').status_code, 404)
        self.assertEqual(client.get('/api/warehouse/opname/rak01/').json()['barang']['barang'], '0001234')
        miss = client.post('/api/warehouse/opname/RAK01/kirim/', {'barang': '0001234', 'qty': 1}, format='json')
        self.assertEqual(miss.status_code, 200, miss.content)
        self.assertEqual((miss.json()['hasil'], miss.json()['sisa_percobaan']), ('TIDAK_SESUAI', 2))
        self.assertEqual(client.post('/api/warehouse/opname/RAK01/kirim/', {'barang': '0001234', 'qty': 'x'}, format='json').status_code, 400)
        hit = client.post('/api/warehouse/opname/RAK01/kirim/', {'barang': '0001234', 'qty': 5}, format='json')
        self.assertEqual(hit.json()['hasil'], 'TERCATAT')
        # The admin app's sign-in does not open it.
        admin = APIClient()
        admin.force_login(self.user)
        admin_session = admin.session
        admin_session.update({SESSION_HRD_TOKEN: 'tok', SESSION_MUST_CHANGE_PASSWORD: False, SESSION_APLIKASI: [APP_ADMIN]})
        admin_session.save()
        self.assertEqual(admin.get('/api/warehouse/opname/').status_code, 403)
