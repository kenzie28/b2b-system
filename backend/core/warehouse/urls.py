from django.urls import path

from core.views import logout_view, warehouse_change_password_view, warehouse_login_view, warehouse_me

from . import views

urlpatterns = [
    path('auth/login/', warehouse_login_view, name='warehouse-auth-login'),
    path('auth/me/', warehouse_me, name='warehouse-auth-me'),
    path('auth/change-password/', warehouse_change_password_view, name='warehouse-auth-change-password'),
    path('auth/logout/', logout_view, name='warehouse-auth-logout'),
    path('picker/', views.picker, name='warehouse-picker'),
    path('picker/terima/', views.picker_terima, name='warehouse-picker-terima'),
    path('picker/selesai/', views.picker_selesai, name='warehouse-picker-selesai'),
    path('checker/', views.checker, name='warehouse-checker'),
    path('checker/terima/', views.checker_terima, name='warehouse-checker-terima'),
    path('checker/selesai/', views.checker_selesai, name='warehouse-checker-selesai'),
    path('retur/', views.retur, name='warehouse-retur'),
    path('retur/terima/', views.retur_terima, name='warehouse-retur-terima'),
    path('retur/selesai/', views.retur_selesai, name='warehouse-retur-selesai'),
    path('opname/', views.opname, name='warehouse-opname'),
    path('opname/<str:rak>/', views.opname_rak, name='warehouse-opname-rak'),
    path('opname/<str:rak>/kirim/', views.opname_kirim, name='warehouse-opname-kirim'),
]
