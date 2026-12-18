"""
URL configuration for b2b_system project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.urls import include, path

from core.views import change_password_view, csrf, health, login_view, logout_view, me

urlpatterns = [
    path('healthz', health, name='healthz'),
    path('healthz/', health, name='healthz-slash'),
    path('api/health/', health, name='api-health'),
    path('api/auth/csrf/', csrf, name='auth-csrf'),
    path('api/auth/login/', login_view, name='auth-login'),
    path('api/auth/logout/', logout_view, name='auth-logout'),
    path('api/auth/me/', me, name='auth-me'),
    path('api/auth/change-password/', change_password_view, name='auth-change-password'),
    path('api/masters/', include('core.registration.urls')),
    path('api/sales/', include('core.sales.urls')),
    path('api/purchasing/', include('core.purchasing.urls')),
    path('api/retur/', include('core.retur.urls')),
    path('api/gudang/', include('core.gudang.urls')),
    path('api/opname/', include('core.opname.urls')),
    path('api/system/', include('core.system.urls')),
    # The transformer's way in until cutover (map/processes/transformer-sync.md).
    path('api/ingest/', include('core.ingest.urls')),
    # The warehouse app (warehouse-frontend): its own sign-in and modules.
    path('api/warehouse/', include('core.warehouse.urls')),
]
