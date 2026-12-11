from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from core import hrd, karyawan

HRD_ROWS = {
    '0000003': {'nama': 'Kenzie', 'aktif': True},
    '0000012': {'nama': 'Sari', 'aktif': False},
}


def fake_call(method, path, *, token=None, payload=None, system=False):
    assert system and path.startswith('system/karyawan/')
    if '?ids=' in path:
        ids = path.split('?ids=')[1].split(',')
        rows = [{'karyawan_id': pk, **HRD_ROWS[pk]} for pk in ids if pk in HRD_ROWS]
    else:
        rows = [{'karyawan_id': pk, **row} for pk, row in HRD_ROWS.items()]
    return 200, {'karyawan': rows}


@override_settings(HRD_SYSTEM_KEY='sys-key')
class KaryawanNamesTests(TestCase):
    def setUp(self):
        cache.clear()
        get_user_model().objects.create_user(username='0000011', first_name='Local Budi')

    def test_names_from_hrd_and_cached(self):
        with mock.patch.object(hrd, 'call', side_effect=fake_call) as call:
            info = karyawan.lookup(['0000003', '0000012', '0000099'])
            karyawan.lookup(['0000003'])
        self.assertEqual(call.call_count, 1)
        self.assertEqual(info['0000003'], {'nama': 'Kenzie', 'aktif': True, 'di_hrd': True})
        self.assertEqual(info['0000012']['aktif'], False)
        self.assertEqual(info['0000099'], {'nama': '', 'aktif': None, 'di_hrd': False})

    def test_falls_back_to_local_names(self):
        with mock.patch.object(hrd, 'call', side_effect=hrd.HrdUnavailable('down')):
            info = karyawan.lookup(['0000011', '0000003'])
            options = karyawan.options()
        self.assertEqual(info['0000011'], {'nama': 'Local Budi', 'aktif': None, 'di_hrd': None})
        self.assertEqual(info['0000003']['nama'], '')
        self.assertEqual(options, [{'karyawan_id': '0000011', 'nama': 'Local Budi'}])

    @override_settings(HRD_SYSTEM_KEY='')
    def test_no_key_means_local_only(self):
        with mock.patch.object(hrd, 'call') as call:
            self.assertEqual(karyawan.names(['0000011']), {'0000011': 'Local Budi'})
        call.assert_not_called()

    def test_options_are_active_hrd_karyawan(self):
        with mock.patch.object(hrd, 'call', side_effect=fake_call):
            self.assertEqual(karyawan.options(), [{'karyawan_id': '0000003', 'nama': 'Kenzie'}])

    def test_short_ids_stay_local(self):
        with mock.patch.object(hrd, 'call', side_effect=fake_call) as call:
            info = karyawan.lookup(['1023'])
        call.assert_not_called()
        self.assertEqual(info['1023']['di_hrd'], False)

    def test_sends_system_key_header(self):
        captured = {}

        class Resp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"karyawan": []}'

        def fake_urlopen(req, timeout):
            captured.update(req.headers)
            return Resp()

        with mock.patch('urllib.request.urlopen', side_effect=fake_urlopen):
            hrd.karyawan(['0000003'])
        self.assertEqual(captured.get('X-system-key'), 'sys-key')
