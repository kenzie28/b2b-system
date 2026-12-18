from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIRequestFactory

from core import hrd
from core.permissions import HasChangedPassword


def _karyawan(karyawan_id='0000003', must_change=False):
    return {
        'karyawan_id': karyawan_id,
        'nama': 'Budi',
        'level': 3,
        'must_change_password': must_change,
        'cuti_tahunan': 12,
    }


def _login_ok(karyawan_id='0000003', must_change=False, token='tok-1'):
    return {
        'token': token,
        'must_change_password': must_change,
        'karyawan': _karyawan(karyawan_id, must_change),
    }


@override_settings(B2B_LOGIN_ALLOWLIST=['0000003'])
class AuthApiTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def _csrf(self):
        response = self.client.get('/api/auth/csrf/')
        self.assertEqual(response.status_code, 200)
        return self.client.cookies['csrftoken'].value

    def _post(self, path, payload=None):
        return self.client.post(
            path,
            data=payload or {},
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self._csrf(),
        )

    def _login(self, **kwargs):
        with mock.patch.object(hrd, 'login', return_value=_login_ok(**kwargs)):
            return self._post(
                '/api/auth/login/',
                {'karyawan_id': kwargs.get('karyawan_id', '0000003'), 'password': '123'},
            )

    def test_login_me_and_logout(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 403)

        logged_in = self._login()
        self.assertEqual(logged_in.status_code, 200)
        self.assertEqual(logged_in.json()['karyawan_id'], '0000003')
        self.assertFalse(logged_in.json()['must_change_password'])

        user = get_user_model().objects.get(username='0000003')
        self.assertFalse(user.has_usable_password())
        self.assertFalse(user.is_staff)

        with mock.patch.object(hrd, 'me', return_value=_karyawan()) as hrd_me:
            me = self.client.get('/api/auth/me/')
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()['nama'], 'Budi')
        hrd_me.assert_called_once_with('tok-1')

        logged_out = self.client.post(
            '/api/auth/logout/',
            HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value,
        )
        self.assertEqual(logged_out.status_code, 200)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 403)

    def test_missing_hrd_name_shows_question_mark(self):
        login_data = _login_ok()
        login_data['karyawan']['nama'] = ''
        with mock.patch.object(hrd, 'login', return_value=login_data):
            logged_in = self._post('/api/auth/login/', {'karyawan_id': '0000003', 'password': '123'})
        self.assertEqual(logged_in.status_code, 200)
        self.assertEqual(logged_in.json()['nama'], '?')
        user = get_user_model().objects.get(username='0000003')
        self.assertEqual(user.username, '0000003')
        self.assertEqual(user.first_name, '?')

        karyawan = _karyawan()
        del karyawan['nama']
        with mock.patch.object(hrd, 'me', return_value=karyawan):
            me = self.client.get('/api/auth/me/')
        self.assertEqual(me.json()['nama'], '?')

    def test_missing_hrd_name_keeps_earlier_name(self):
        self._login()
        login_data = _login_ok()
        login_data['karyawan']['nama'] = '  '
        with mock.patch.object(hrd, 'login', return_value=login_data):
            self._post('/api/auth/login/', {'karyawan_id': '0000003', 'password': '123'})
        self.assertEqual(get_user_model().objects.get(username='0000003').first_name, 'Budi')

    def test_hrd_credential_errors_pass_through(self):
        for code, field in (('invalid_username', 'karyawan_id'), ('invalid_password', 'password')):
            body = {'detail': 'x', 'field': field, 'code': code}
            with mock.patch.object(hrd, 'login', side_effect=hrd.HrdAuthError(401, body)):
                response = self._post(
                    '/api/auth/login/', {'karyawan_id': '0000003', 'password': 'bad'}
                )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json(), body)

    def test_missing_fields(self):
        response = self._post('/api/auth/login/', {'karyawan_id': '', 'password': 'x'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['field'], 'karyawan_id')
        response = self._post('/api/auth/login/', {'karyawan_id': '0000003', 'password': ''})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['field'], 'password')

    def test_not_on_allowlist_is_forbidden(self):
        response = self._login(karyawan_id='1234567')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 403)

    def test_hrd_unavailable(self):
        with mock.patch.object(hrd, 'login', side_effect=hrd.HrdUnavailable('down')):
            response = self._post(
                '/api/auth/login/', {'karyawan_id': '0000003', 'password': '123'}
            )
        self.assertEqual(response.status_code, 503)

    def test_must_change_password_flow(self):
        logged_in = self._login(must_change=True)
        self.assertTrue(logged_in.json()['must_change_password'])

        with mock.patch.object(
            hrd, 'change_password', return_value={'token': 'tok-2', 'must_change_password': False}
        ) as change:
            changed = self._post('/api/auth/change-password/', {'new_password': 'n3w-pass'})
        self.assertEqual(changed.status_code, 200)
        self.assertFalse(changed.json()['must_change_password'])
        change.assert_called_once_with('tok-1', 'n3w-pass')

        with mock.patch.object(hrd, 'me', return_value=_karyawan()) as hrd_me:
            self.client.get('/api/auth/me/')
        hrd_me.assert_called_once_with('tok-2')

    def test_admin_reset_in_hrd_forces_change(self):
        self._login()
        with mock.patch.object(hrd, 'me', return_value=_karyawan(must_change=True)):
            me = self.client.get('/api/auth/me/')
        self.assertTrue(me.json()['must_change_password'])

    def test_revoked_hrd_token_logs_out(self):
        self._login()
        with mock.patch.object(
            hrd, 'me', side_effect=hrd.HrdAuthError(401, {'detail': 'Invalid token.'})
        ):
            me = self.client.get('/api/auth/me/')
        self.assertEqual(me.status_code, 401)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 403)


class HasChangedPasswordTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='u')

    def _request(self, session):
        request = APIRequestFactory().get('/')
        request.user = self.user
        request.session = session
        return request

    def test_permission(self):
        perm = HasChangedPassword()
        self.assertFalse(perm.has_permission(self._request({}), None))
        self.assertFalse(
            perm.has_permission(
                self._request({'hrd_token': 't', 'must_change_password': True}), None
            )
        )
        self.assertTrue(
            perm.has_permission(
                self._request({'hrd_token': 't', 'must_change_password': False}), None
            )
        )
