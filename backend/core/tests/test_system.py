from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core.access import is_allowed
from core.models import AksesB2B, OpnameAkses
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD


@override_settings(SYSTEM_ADMIN_ID='0000003', B2B_LOGIN_ALLOWLIST=['0000010'])
class SystemControlsTests(TestCase):
    def client_for(self, username):
        user = get_user_model().objects.create_user(username=username, first_name=f'Nama {username}')
        client = APIClient()
        client.force_login(user)
        session = client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()
        return client

    def test_only_the_system_admin(self):
        other = self.client_for('0000010')
        self.assertEqual(other.get('/api/system/akses/').status_code, 403)
        self.assertEqual(other.post('/api/system/opname-password/', {}, format='json').status_code, 403)
        admin = self.client_for('0000003')
        self.assertEqual(admin.get('/api/system/akses/').status_code, 200)

    def test_allowlist_replace_and_sign_in_rule(self):
        admin = self.client_for('0000003')
        self.assertTrue(is_allowed('0000003'))  # the admin, always
        self.assertTrue(is_allowed('0000010'))  # from the environment
        self.assertFalse(is_allowed('0000020'))

        response = admin.put('/api/system/akses/', {'rows': [
            {'karyawan_id': '0000020', 'keterangan': 'Gudang'}, {'karyawan_id': '0000021'},
        ]}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row['karyawan_id'] for row in response.json()['rows']], ['0000020', '0000021'])
        self.assertTrue(is_allowed('0000020'))

        response = admin.put('/api/system/akses/', {'rows': [{'karyawan_id': '0000021', 'keterangan': 'Kasir'}]}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(is_allowed('0000020'))
        self.assertEqual(AksesB2B.objects.get().keterangan, 'Kasir')

        bad = admin.put('/api/system/akses/', {'rows': [{'karyawan_id': '12'}, {'karyawan_id': '0000021'}, {'karyawan_id': '0000021'}]}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(len(bad.json()['errors']), 2)
        self.assertEqual(AksesB2B.objects.count(), 1)

    def test_set_opname_password(self):
        admin = self.client_for('0000003')
        self.assertFalse(admin.get('/api/system/opname-password/').json()['password_set'])
        self.assertEqual(admin.post('/api/system/opname-password/', {'password': '', 'ulangi': ''}, format='json').status_code, 400)
        self.assertEqual(admin.post('/api/system/opname-password/', {'password': 'abcdef', 'ulangi': 'abcdeg'}, format='json').status_code, 400)
        self.assertFalse(OpnameAkses.objects.exists())
        # Any password, however short (owner, 2026-12-18).
        response = admin.post('/api/system/opname-password/', {'password': '1', 'ulangi': '1'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['password_set'])
        self.assertTrue(check_password('1', OpnameAkses.objects.get().password_hash))
