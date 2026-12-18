from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from core.errors import PostError
from core.models import OrderDitolak, PurchaseOrder, SaranDismissAkses, SaranPurchaseOrder, Supplier
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.purchasing import saran, service
from core.tests.test_sales import SalesFixture


class SaranPurchaseOrderTests(SalesFixture):
    """map/objects/inbound/saran-purchase-order.md: every Order Ditolak line is a suggestion to buy."""

    def rejected(self):
        # 0001234: asked 10, stock 6 -> 4 STOCK_KURANG. 0001235: no stock -> 3 STOCK_KOSONG.
        return self.make_order(lines=[
            {'barang': '0001234', 'qty_diminta': '10', 'min_qty_diminta': '0'},
            {'barang': '0001235', 'qty_diminta': '3', 'min_qty_diminta': '0'},
        ])

    def po(self, lines, saran_ids, supplier='SUP1'):
        return service.create_po(
            {'supplier': supplier, 'tanggal': '2026-12-12', 'saran': saran_ids},
            [{'barang': barang, 'qty': str(qty), 'dpp': '', 'ppn': ''} for barang, qty in lines],
            self.user,
        )

    def test_order_ditolak_writes_one_saran_per_line(self):
        order = self.rejected()
        od = OrderDitolak.objects.get(order_id=order.pk)
        rows = {row.barang_id: row for row in SaranPurchaseOrder.objects.all()}
        self.assertEqual({b: (r.qty, r.status) for b, r in rows.items()}, {'0001234': (4, 'PENDING'), '0001235': (3, 'PENDING')})
        self.assertEqual({r.order_ditolak_detail.order_ditolak_id for r in rows.values()}, {od.pk})
        self.assertEqual(
            saran.suppliers(),
            [{'supplier': 'SUP1', 'nama': 'Sumber', 'aktif': True, 'saran': 2, 'barang': 2, 'qty': 7}],
        )
        # A PENDING order writes no OD, so no saran.
        self.make_order(min_qty_ditunggu='1', lines=[{'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '5'}])
        self.assertEqual(SaranPurchaseOrder.objects.count(), 2)

    def test_purchase_order_from_saran(self):
        self.rejected()
        ids = list(SaranPurchaseOrder.objects.order_by('pk').values_list('pk', flat=True))
        po = self.po([('0001234', 4), ('0001235', 5)], ids)  # the qty may differ from the saran
        self.assertEqual(set(SaranPurchaseOrder.objects.values_list('status', 'purchase_order_id')), {('DALAM_PROSES', po.pk)})
        self.assertEqual(saran.suppliers(), [])
        self.assertEqual(service.serialize_po(service.load_po(po.pk), detail=True)['saran'], ids)

        # A used saran cannot go on a second PO.
        with self.assertRaises(PostError) as caught:
            self.po([('0001234', 1)], ids[:1])
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(PurchaseOrder.objects.count(), 1)

        # Removing a barang from the PO puts its saran back to PENDING; cancelling the PO does the rest.
        service.edit_po(po.pk, {'tanggal': '2026-12-12'}, [{'barang': '0001234', 'qty': '4', 'dpp': '', 'ppn': ''}], self.user)
        self.assertEqual(
            list(SaranPurchaseOrder.objects.order_by('pk').values_list('status', flat=True)), ['DALAM_PROSES', 'PENDING'],
        )
        service.cancel_po(po.pk, self.user)
        self.assertEqual(saran.queryset({}).count(), 2)
        self.assertFalse(SaranPurchaseOrder.objects.filter(purchase_order__isnull=False).exists())
        again = self.po([('0001234', 4)], ids[:1])
        self.assertEqual(SaranPurchaseOrder.objects.get(pk=ids[0]).purchase_order_id, again.pk)

    def correct(self, po, barang, delta):
        edit, _ = service.correct(po.pk, {'keterangan': 'SALAH_KIRIM', 'lines': [
            {'barang': barang, 'qty_delta': str(delta), 'dpp_terbaru': '', 'ppn_terbaru': ''},
        ]}, self.user)
        return edit

    def test_penerimaan_barang_fulfils(self):
        """Owner 2026-12-12: a PO made -> Dalam Proses; its PB created -> Fulfilled."""
        self.rejected()
        ids = list(SaranPurchaseOrder.objects.order_by('pk').values_list('pk', flat=True))
        po = self.po([('0001234', 6), ('0001235', 3)], ids)
        self.assertEqual(set(SaranPurchaseOrder.objects.values_list('status', flat=True)), {'DALAM_PROSES'})
        service.receive(po.pk, {'lines': [{'barang': '0001234', 'qty': '6'}, {'barang': '0001235', 'qty': '3'}]}, self.user)
        self.assertEqual(set(SaranPurchaseOrder.objects.values_list('status', flat=True)), {'FULFILLED'})
        self.assertEqual(saran.counts()['FULFILLED'], 2)

    def test_penerimaan_barang_edit_makes_a_new_saran(self):
        """Owner 2026-12-12: a PE that lowers a received qty writes a new PENDING saran; the old one stays FULFILLED."""
        self.rejected()
        first, second = SaranPurchaseOrder.objects.order_by('pk')  # 0001234 qty 4, 0001235 qty 3
        po = self.po([('0001234', 6), ('0001235', 3)], [first.pk, second.pk])
        service.receive(po.pk, {'lines': [{'barang': '0001234', 'qty': '6'}, {'barang': '0001235', 'qty': '3'}]}, self.user)

        # 6 received for a saran of 4: losing 2 still covers it, so nothing is remade.
        self.correct(po, '0001234', -2)
        self.assertEqual(SaranPurchaseOrder.objects.count(), 2)
        # Down to 1: 3 short.
        edit = self.correct(po, '0001234', -3)
        remade = SaranPurchaseOrder.objects.get(asal=first)
        self.assertEqual((remade.status, remade.qty, remade.penerimaan_barang_edit_id, remade.order_ditolak_detail_id),
                         ('PENDING', 3, edit.pk, first.order_ditolak_detail_id))
        first.refresh_from_db()
        self.assertEqual((first.status, first.purchase_order_id), ('FULFILLED', po.pk))
        # Never more than the saran asked for, and an increase does not undo it.
        self.correct(po, '0001234', -1)
        self.correct(po, '0001234', 5)
        self.assertEqual(sum(SaranPurchaseOrder.objects.filter(asal=first).values_list('qty', flat=True)), 4)
        # The remade saran is an ordinary pending one: it can go on a new PO.
        again = self.po([('0001234', 4)], list(SaranPurchaseOrder.objects.filter(asal=first).values_list('pk', flat=True)))
        self.assertEqual(set(SaranPurchaseOrder.objects.filter(asal=first).values_list('status', flat=True)), {'DALAM_PROSES'})
        self.assertEqual(again.saran.count(), 2)

    def test_saran_must_match_supplier_and_lines(self):
        self.rejected()
        first, second = SaranPurchaseOrder.objects.order_by('pk')
        Supplier.objects.create(id='SUP2', nama='Lain')
        with self.assertRaises(PostError):
            self.po([('0001234', 4)], [first.pk], supplier='SUP2')
        with self.assertRaises(PostError):
            self.po([('0001234', 4)], [second.pk])  # 0001235 is not on the PO
        with self.assertRaises(PostError):
            self.po([('0001234', 4)], ['x'])
        self.assertFalse(PurchaseOrder.objects.exists())


@override_settings(SYSTEM_ADMIN_ID='0000003')
class SaranDismissTests(SalesFixture):
    """Owner 2026-12-12: only people on the System Controls list dismiss; a saran is never deleted."""

    def setUp(self):
        super().setUp()
        self.make_order(lines=[
            {'barang': '0001234', 'qty_diminta': '10', 'min_qty_diminta': '0'},
            {'barang': '0001235', 'qty_diminta': '3', 'min_qty_diminta': '0'},
        ])
        self.first, self.second = SaranPurchaseOrder.objects.order_by('pk')

    def test_only_the_dismiss_list_and_the_system_admin(self):
        self.assertFalse(saran.can_dismiss(self.user))
        with self.assertRaises(PostError) as caught:
            saran.dismiss([self.first.pk], 'Tidak dijual lagi', self.user)
        self.assertEqual(caught.exception.status, 403)
        admin = get_user_model().objects.create_user(username='0000003')
        self.assertTrue(saran.can_dismiss(admin))
        SaranDismissAkses.objects.create(karyawan_id=self.user.username, ditambah_oleh=admin)
        self.assertTrue(saran.can_dismiss(self.user))

    def test_dismiss_keeps_the_row_and_only_pending(self):
        SaranDismissAkses.objects.create(karyawan_id=self.user.username, ditambah_oleh=self.user)
        with self.assertRaises(PostError):
            saran.dismiss([self.first.pk], '', self.user)  # alasan required
        saran.dismiss([self.first.pk], 'Tidak dijual lagi', self.user)
        self.first.refresh_from_db()
        self.assertEqual((self.first.status, self.first.dismissed_by, self.first.alasan_dismiss), ('DISMISSED', self.user, 'Tidak dijual lagi'))
        self.assertIsNotNone(self.first.dismissed_at)
        # Every status can still be looked at.
        self.assertEqual([r.pk for r in saran.queryset({'status': 'DISMISSED'})], [self.first.pk])
        self.assertEqual([r.pk for r in saran.queryset({})], [self.second.pk])
        self.assertEqual(saran.queryset({'status': 'ALL'}).count(), 2)
        self.assertEqual(saran.counts(), {'PENDING': 1, 'DALAM_PROSES': 0, 'FULFILLED': 0, 'DISMISSED': 1})
        # A dismissed saran cannot be dismissed again nor go on a PO; a fulfilled one cannot be dismissed.
        with self.assertRaises(PostError):
            saran.dismiss([self.first.pk], 'Lagi', self.user)
        with self.assertRaises(PostError):
            service.create_po({'supplier': 'SUP1', 'tanggal': '2026-12-12', 'saran': [self.first.pk]},
                              [{'barang': '0001234', 'qty': '4', 'dpp': '', 'ppn': ''}], self.user)
        service.create_po({'supplier': 'SUP1', 'tanggal': '2026-12-12', 'saran': [self.second.pk]},
                          [{'barang': '0001235', 'qty': '3', 'dpp': '', 'ppn': ''}], self.user)
        with self.assertRaises(PostError) as caught:
            saran.dismiss([self.second.pk], 'x', self.user)
        self.assertEqual(caught.exception.status, 409)

    def test_never_deleted(self):
        with self.assertRaises(ValidationError):
            self.first.delete()
        with self.assertRaises(ValidationError):
            SaranPurchaseOrder.objects.all().delete()
        self.assertEqual(SaranPurchaseOrder.objects.count(), 2)


class SaranApiTests(SalesFixture):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()

    def test_lists_and_make_po(self):
        self.make_order(lines=[{'barang': '0001235', 'qty_diminta': '3', 'min_qty_diminta': '0'}])
        summary = self.client.get(reverse('purchasing-saran-suppliers')).json()['results']
        self.assertEqual([(r['supplier'], r['qty']) for r in summary], [('SUP1', 3)])
        rows = self.client.get(reverse('purchasing-saran-supplier', args=['SUP1'])).json()['results']
        self.assertEqual([(r['barang'], r['qty'], r['alasan'], r['status']) for r in rows], [('0001235', 3, 'STOCK_KOSONG', 'PENDING')])
        response = self.client.post(reverse('purchasing-orders'), {
            'header': {'supplier': 'SUP1', 'tanggal': '2026-12-12', 'saran': [rows[0]['id']]},
            'lines': [{'barang': '0001235', 'qty': '3', 'dpp': '', 'ppn': ''}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['saran'], [rows[0]['id']])
        listing = self.client.get(reverse('purchasing-saran'), {'status': 'DALAM_PROSES'}).json()
        self.assertEqual([r['purchase_order'] for r in listing['results']], [response.json()['id']])
        self.assertEqual(self.client.get(reverse('purchasing-saran')).json()['count'], 0)

    def test_dismiss_api_and_system_controls_list(self):
        self.make_order(lines=[{'barang': '0001235', 'qty_diminta': '3', 'min_qty_diminta': '0'}])
        row = SaranPurchaseOrder.objects.get()
        body = {'saran': [row.pk], 'alasan': 'Barang diganti'}
        self.assertEqual(self.client.post(reverse('purchasing-saran-dismiss'), body, format='json').status_code, 403)
        self.assertFalse(self.client.get(reverse('purchasing-saran-suppliers')).json()['can_dismiss'])
        # Only the system admin edits the list on System Controls.
        self.assertEqual(self.client.put('/api/system/saran-dismiss/', {'rows': []}, format='json').status_code, 403)
        with override_settings(SYSTEM_ADMIN_ID='0000003'):
            admin = APIClient()
            admin.force_login(get_user_model().objects.create_user(username='0000003'))
            session = admin.session
            session[SESSION_HRD_TOKEN] = 'token'
            session[SESSION_MUST_CHANGE_PASSWORD] = False
            session.save()
            response = admin.put('/api/system/saran-dismiss/', {'rows': [
                {'karyawan_id': self.user.username, 'keterangan': 'Purchasing'},
            ]}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual([r['karyawan_id'] for r in response.json()['rows']], [self.user.username])
        response = self.client.post(reverse('purchasing-saran-dismiss'), body, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['counts']['DISMISSED'], 1)
        listing = self.client.get(reverse('purchasing-saran'), {'status': 'DISMISSED'}).json()
        self.assertEqual([(r['status'], r['dismissed_by'], r['alasan_dismiss']) for r in listing['results']],
                         [('DISMISSED', self.user.username, 'Barang diganti')])
