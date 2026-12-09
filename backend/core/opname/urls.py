from django.urls import path

from . import views

urlpatterns = [
    path('akses/', views.akses, name='opname-akses'),
    path('unlock/', views.unlock, name='opname-unlock'),
    path('lock/', views.lock, name='opname-lock'),
    path('karyawan/', views.karyawan, name='opname-karyawan'),
    path('tugas/', views.tugas, name='opname-tugas'),
    path('tugas/salin/', views.tugas_salin, name='opname-tugas-salin'),
    path('tugas/template/', views.tugas_template, name='opname-tugas-template'),
    path('tugas/download/', views.tugas_download, name='opname-tugas-download'),
    path('tugas/import/', views.tugas_import, name='opname-tugas-import'),
    path('tugas/import/confirm/', views.tugas_import_confirm, name='opname-tugas-import-confirm'),
]
