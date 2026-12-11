from django.urls import path

from . import views

urlpatterns = [
    path('akses/', views.akses, name='system-akses'),
    path('karyawan/', views.karyawan_lookup, name='system-karyawan'),
    path('opname-password/', views.opname_password, name='system-opname-password'),
]
