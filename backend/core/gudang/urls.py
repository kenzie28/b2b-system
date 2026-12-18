from django.urls import path, re_path

from . import views

urlpatterns = [
    path('ringkasan/', views.ringkasan, name='gudang-ringkasan'),
    path('lokasi/', views.lokasi, name='gudang-lokasi'),
    path('pindah/', views.pindah, name='gudang-pindah'),
    path('available/', views.available, name='gudang-available'),
    path('belum-di-rak/', views.belum_di_rak, name='gudang-belum-di-rak'),
    path('stock/', views.stock_per_lokasi, name='gudang-stock'),
    path('denah/', views.denah_gudang, name='gudang-denah'),
    path('denah/<int:pk>/', views.denah_blok, name='gudang-denah-blok'),
    re_path(r'^(?P<jenis>rusak|hilang)/$', views.write_off, name='gudang-write-off'),
    re_path(r'^(?P<jenis>rusak|hilang)/kembali/$', views.write_off_kembali, name='gudang-write-off-kembali'),
    path('barcode/cek/', views.barcode_cek, name='gudang-barcode-cek'),
    path('barcode/ganda/', views.barcode_ganda, name='gudang-barcode-ganda'),
    path('barcode/<str:pk>/', views.barcode_barang, name='gudang-barcode-barang'),
    path('barcode/<str:pk>/saran/', views.barcode_saran, name='gudang-barcode-saran'),
    path('barcode/<str:pk>/cetak/', views.cetak_barcode, name='gudang-barcode-cetak'),
]
