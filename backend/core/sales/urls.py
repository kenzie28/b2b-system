from django.urls import path

from . import views

urlpatterns = [
    path('orders/', views.order_collection, name='sales-orders'),
    path('orders/template/', views.order_template, name='sales-orders-template'),
    path('orders/import/', views.order_import, name='sales-orders-import'),
    path('orders/import/confirm/', views.order_import_confirm, name='sales-orders-import-confirm'),
    path('orders/<str:pk>/', views.order_detail, name='sales-order-detail'),
    path('orders/<str:pk>/alamat/', views.order_alamat, name='sales-order-alamat'),
    path('orders/<str:pk>/stock-check/preview/', views.stock_check_preview, name='sales-stock-check-preview'),
    path('orders/<str:pk>/stock-check/', views.stock_check_post, name='sales-stock-check'),
    path('grid-csv/', views.grid_csv, name='sales-grid-csv'),
    path('work-orders/<str:pk>/', views.work_order_detail, name='sales-work-order'),
    path('work-orders/<str:pk>/cancel/preview/', views.cancel_preview, name='sales-cancel-preview'),
    path('work-orders/<str:pk>/cancel/', views.cancel_post, name='sales-cancel'),
    path('work-orders/<str:pk>/checkout/preview/', views.checkout_preview, name='sales-checkout-preview'),
    path('work-orders/<str:pk>/checkout/', views.checkout_post, name='sales-checkout'),
    path('work-orders/<str:pk>/print/', views.print_view, name='sales-print'),
    path('work-orders/<str:pk>/load/', views.load_view, name='sales-load'),
    path('work-orders/<str:pk>/agreement/preview/', views.agreement_preview, name='sales-agreement-preview'),
    path('work-orders/<str:pk>/agreement/', views.agreement_post, name='sales-agreement'),
    path('work-orders/<str:pk>/delivery-edit/preview/', views.delivery_edit_preview, name='sales-delivery-edit-preview'),
    path('work-orders/<str:pk>/delivery-edit/', views.delivery_edit_post, name='sales-delivery-edit'),
    path('work-orders/<str:pk>/faktur/', views.faktur_view, name='sales-faktur'),
    path('konsinyasi-penjualan/', views.kp_collection, name='sales-kp'),
    path('konsinyasi-penjualan/preview/', views.kp_preview, name='sales-kp-preview'),
    path('konsinyasi-penjualan/template/', views.kp_template, name='sales-kp-template'),
    path('konsinyasi-penjualan/import/', views.kp_import, name='sales-kp-import'),
    path('konsinyasi-penjualan/import/confirm/', views.kp_import_confirm, name='sales-kp-import-confirm'),
    path('konsinyasi-penjualan/<str:pk>/', views.kp_detail, name='sales-kp-detail'),
    path('konsinyasi-penjualan/<str:pk>/download/', views.kp_download, name='sales-kp-download'),
]
