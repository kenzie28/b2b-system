from django.urls import path

from . import views

urlpatterns = [
    path('akses/', views.akses, name='system-akses'),
    path('karyawan/', views.karyawan_lookup, name='system-karyawan'),
    path('saran-dismiss/', views.saran_dismiss_akses, name='system-saran-dismiss'),
    path('opname-password/', views.opname_password, name='system-opname-password'),
]
