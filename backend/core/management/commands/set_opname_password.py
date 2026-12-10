import getpass
import os

from django.core.management.base import BaseCommand, CommandError

from core.opname.service import set_password


class Command(BaseCommand):
    help = 'Set the password that unlocks the Opname module in admin-frontend.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--from-env',
            metavar='VAR',
            help='Read the password from this environment variable instead of prompting.',
        )

    def handle(self, *args, **options):
        if options['from_env']:
            raw = os.environ.get(options['from_env'], '')
        else:
            raw = getpass.getpass('Password opname: ')
            if raw != getpass.getpass('Ulangi password: '):
                raise CommandError('Password tidak sama.')
        try:
            set_password(raw)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS('Password opname disimpan.'))
