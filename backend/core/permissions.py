from rest_framework.permissions import BasePermission

SESSION_HRD_TOKEN = 'hrd_token'
SESSION_MUST_CHANGE_PASSWORD = 'must_change_password'
SESSION_KARYAWAN = 'hrd_karyawan'
# Which apps this session signed in to (owner, 2026-12-17): the admin app and the warehouse
# app have their own sign-in lists, so a warehouse sign-in must not open the admin API.
SESSION_APLIKASI = 'aplikasi'

APP_ADMIN = 'admin'
APP_GUDANG = 'gudang'

WRONG_APP_DETAIL = {
    APP_ADMIN: 'Silakan masuk ke B2B System terlebih dahulu.',
    APP_GUDANG: 'Silakan masuk ke aplikasi gudang terlebih dahulu.',
}


def session_apps(session):
    """The apps this session signed in to. A session from before 2026-12-17 was an admin sign-in."""
    apps = session.get(SESSION_APLIKASI)
    if apps is None:
        return {APP_ADMIN} if session.get(SESSION_HRD_TOKEN) else set()
    return set(apps)


class HasChangedPassword(BasePermission):
    """Signed in to this app through HRD and no longer on the default password.

    The admin API uses it as is; the warehouse API uses WarehouseHasChangedPassword.
    """

    aplikasi = APP_ADMIN
    message = 'Silakan ganti kata sandi bawaan Anda sebelum melanjutkan.'

    def has_permission(self, request, view):
        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return False
        session = request.session
        if self.aplikasi not in session_apps(session):
            self.message = WRONG_APP_DETAIL[self.aplikasi]
            return False
        return bool(session.get(SESSION_HRD_TOKEN)) and not session.get(
            SESSION_MUST_CHANGE_PASSWORD, True
        )


class WarehouseHasChangedPassword(HasChangedPassword):
    aplikasi = APP_GUDANG
