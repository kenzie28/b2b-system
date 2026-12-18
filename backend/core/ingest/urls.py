from django.urls import path

from .views import ingest_view

urlpatterns = [
    path('<slug:entity>/', ingest_view, name='ingest'),
]
