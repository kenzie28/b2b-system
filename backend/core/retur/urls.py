from django.urls import path

from . import views

urlpatterns = [
    path('customer/', views.customer_collection, name='retur-customer'),
    path('customer/preview/', views.customer_preview, name='retur-customer-preview'),
    path('customer/sumber/', views.customer_sumber, name='retur-customer-sumber'),
    path('customer/sumber/<str:code>/<str:pk>/', views.customer_sumber_detail, name='retur-customer-sumber-detail'),
    path('customer/<str:pk>/', views.customer_detail, name='retur-customer-detail'),
    path('customer/<str:pk>/cancel/', views.customer_cancel, name='retur-customer-cancel'),
    path('customer/<str:pk>/nota/', views.customer_nota, name='retur-customer-nota'),
    path('pembelian/', views.pembelian_collection, name='retur-pembelian'),
    path('pembelian/preview/', views.pembelian_preview, name='retur-pembelian-preview'),
    path('pembelian/<str:pk>/', views.pembelian_detail, name='retur-pembelian-detail'),
    path('pembelian/<str:pk>/nota/', views.pembelian_nota, name='retur-pembelian-nota'),
]
