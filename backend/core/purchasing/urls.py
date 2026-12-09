from django.urls import path

from . import views

urlpatterns = [
    path('purchase-orders/', views.po_collection, name='purchasing-orders'),
    path('purchase-orders/<str:pk>/', views.po_detail, name='purchasing-order-detail'),
    path('purchase-orders/<str:pk>/cancel/', views.po_cancel, name='purchasing-order-cancel'),
    path('purchase-orders/<str:pk>/receive/', views.po_receive, name='purchasing-order-receive'),
    path('purchase-orders/<str:pk>/corrections/', views.po_correct, name='purchasing-order-correct'),
    path('lookup/suppliers/', views.supplier_lookup, name='purchasing-lookup-suppliers'),
    path('lookup/barang/', views.barang_lookup, name='purchasing-lookup-barang'),
    path('lookup/gudang/', views.gudang_lookup, name='purchasing-lookup-gudang'),
    path('stock/', views.stock_at, name='purchasing-stock'),
    path('putaway/', views.putaway_collection, name='purchasing-putaway'),
]
