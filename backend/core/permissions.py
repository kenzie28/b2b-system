from rest_framework.permissions import BasePermission

SESSION_HRD_TOKEN = 'hrd_token'
SESSION_MUST_CHANGE_PASSWORD = 'must_change_password'
SESSION_KARYAWAN = 'hrd_karyawan'


class HasChangedPassword(BasePermission):
    """Signed in through HRD and no longer on the default password."""

    message = 'Silakan ganti kata sandi bawaan Anda sebelum melanjutkan.'

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return False
        session = request.session
        return bool(session.get(SESSION_HRD_TOKEN)) and not session.get(
            SESSION_MUST_CHANGE_PASSWORD, True
        )
