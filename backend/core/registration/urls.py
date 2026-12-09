from django.urls import path

from .registry import SPECS
from .views import (
    bulk_view,
    collection_view,
    confirm_view,
    detail_view,
    errors_view,
    import_view,
    parent_children_view,
    reference_view,
    schema_view,
    template_view,
)

urlpatterns = [
    path('schema/', schema_view, name='masters-schema'),
    path('customer-lokasi/reference/', reference_view, name='masters-customer-lokasi-reference'),
]

for _key, _spec in SPECS.items():
    urlpatterns.extend([
        path(f'{_spec.path}/', collection_view, {'model_key': _key}, name=f'masters-{_spec.path}'),
        path(f'{_spec.path}/bulk/', bulk_view, {'model_key': _key}, name=f'masters-{_spec.path}-bulk'),
        path(
            f'{_spec.path}/template/',
            template_view,
            {'model_key': _key},
            name=f'masters-{_spec.path}-template',
        ),
        path(
            f'{_spec.path}/import/',
            import_view,
            {'model_key': _key},
            name=f'masters-{_spec.path}-import',
        ),
        path(
            f'{_spec.path}/import/confirm/',
            confirm_view,
            {'model_key': _key},
            name=f'masters-{_spec.path}-import-confirm',
        ),
        path(
            f'{_spec.path}/import/errors/',
            errors_view,
            {'model_key': _key},
            name=f'masters-{_spec.path}-import-errors',
        ),
        path(
            f'{_spec.path}/<str:pk>/',
            detail_view,
            {'model_key': _key},
            name=f'masters-{_spec.path}-detail',
        ),
    ])

urlpatterns.extend([
    path(
        'suppliers/<str:pk>/pics/',
        parent_children_view,
        {'model_key': 'supplier', 'child_key': 'supplier_pic'},
        name='masters-supplier-pics-add',
    ),
    path(
        'customers/<str:pk>/pics/',
        parent_children_view,
        {'model_key': 'customer', 'child_key': 'customer_pic'},
        name='masters-customer-pics-add',
    ),
    path(
        'customers/<str:pk>/lokasi/',
        parent_children_view,
        {'model_key': 'customer', 'child_key': 'customer_lokasi'},
        name='masters-customer-lokasi-add',
    ),
])
