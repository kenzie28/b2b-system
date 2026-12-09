from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core import hrd


class Command(BaseCommand):
    help = 'Check that HRD_API_URL is reachable and accepts HRD_API_KEY.'

    def handle(self, *args, **options):
        if not settings.HRD_API_KEY:
            raise CommandError('HRD_API_KEY is not set.')

        try:
            # No token: a valid key gets DRF's "credentials not provided" 401,
            # a bad key gets the API key middleware's 401.
            status, body = hrd.call('GET', 'portal/me/')
        except hrd.HrdUnavailable as exc:
            raise CommandError(str(exc)) from exc

        detail = body.get('detail', '')
        if detail == hrd.API_KEY_REJECTED:
            raise CommandError(
                f'HRD at {settings.HRD_API_URL} rejected HRD_API_KEY. '
                'It must equal API_KEY in the hrd-system docker/.env.'
            )
        if status in (401, 403):
            self.stdout.write(
                self.style.SUCCESS(f'HRD OK: {settings.HRD_API_URL} accepted HRD_API_KEY.')
            )
            return
        raise CommandError(
            f'Unexpected response from {settings.HRD_API_URL}/portal/me/: '
            f'HTTP {status} {detail}'.strip()
        )
