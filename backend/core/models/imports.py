from django.conf import settings
from django.db import models
from django.utils import timezone


class PendingMasterFile(models.Model):
    """Temporary CSV held between preview and confirm. Not a master row."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='pending_master_files',
    )
    model_key = models.CharField(max_length=40)
    body = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'model_key'],
                name='pending_master_file_user_model',
            ),
        ]
        verbose_name = 'pending master file'
        verbose_name_plural = 'pending master files'

    def __str__(self):
        return f'{self.user_id} {self.model_key}'
