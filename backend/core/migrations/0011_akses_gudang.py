"""Who may sign in to the warehouse app, edited by the system admin on System Controls (owner, 2026-12-17)."""

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0010_reservasi_qty'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='AksesGudang',
            fields=[
                ('karyawan_id', models.CharField(max_length=7, primary_key=True, serialize=False)),
                ('keterangan', models.CharField(blank=True, max_length=150)),
                ('ditambah', models.DateTimeField(default=django.utils.timezone.now)),
                ('ditambah_oleh', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'akses gudang',
                'verbose_name_plural': 'akses gudang',
                'ordering': ['karyawan_id'],
            },
        ),
    ]
