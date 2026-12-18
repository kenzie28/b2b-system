from django.urls import path

from . import views

urlpatterns = [
    path('akses/', views.akses, name='system-akses'),
    path('akses-gudang/', views.akses_gudang, name='system-akses-gudang'),
    path('akses-gudang/csv/', views.akses_gudang_csv, name='system-akses-gudang-csv'),
    path('akses-gudang/template/', views.akses_gudang_template, name='system-akses-gudang-template'),
    path('karyawan/', views.karyawan_lookup, name='system-karyawan'),
    path('saran-dismiss/', views.saran_dismiss_akses, name='system-saran-dismiss'),
    path('opname-password/', views.opname_password, name='system-opname-password'),
]
