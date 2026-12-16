from django.urls import path

from .registry import MASTER_KEYS, SPECS
from .views import (
    bulk_view,
    collection_view,
    confirm_view,
    detail_view,
    errors_view,
    import_view,
    parent_children_view,
    schema_view,
    template_view,
)

urlpatterns = [
    path('schema/', schema_view, name='masters-schema'),
]

for _key, _spec in SPECS.items():
    urlpatterns.extend([
        path(f'{_spec.path}/', collection_view, {'model_key': _key}, name=f'masters-{_spec.path}'),
        path(f'{_spec.path}/bulk/', bulk_view, {'model_key': _key}, name=f'masters-{_spec.path}-bulk'),
    ])
    if _spec.parent_field is None:
        # A child (PIC, Lokasi Customer) has CSV routes only under one parent, below (owner, 2026-12-13).
        urlpatterns.extend([
            path(f'{_spec.path}/template/', template_view, {'model_key': _key}, name=f'masters-{_spec.path}-template'),
            path(f'{_spec.path}/import/', import_view, {'model_key': _key}, name=f'masters-{_spec.path}-import'),
            path(
                f'{_spec.path}/import/confirm/', confirm_view, {'model_key': _key},
                name=f'masters-{_spec.path}-import-confirm',
            ),
            path(
                f'{_spec.path}/import/errors/', errors_view, {'model_key': _key},
                name=f'masters-{_spec.path}-import-errors',
            ),
        ])
    urlpatterns.append(
        path(f'{_spec.path}/<str:pk>/', detail_view, {'model_key': _key}, name=f'masters-{_spec.path}-detail'),
    )

# Children of one parent, from its detail page: add rows, and CSV for that parent only (the file has no
# parent column; every row is for this parent). Supplier → pics; Customer → pics, lokasi.
for _key in MASTER_KEYS:
    _spec = SPECS[_key]
    for _child_key in _spec.children:
        _child = SPECS[_child_key]
        _base = f'{_spec.path}/<str:pk>/{_child.form_key}'
        _kwargs = {'model_key': _key, 'child_key': _child_key}
        _name = f'masters-{_spec.path}-{_child.form_key}'
        urlpatterns.extend([
            path(f'{_base}/', parent_children_view, _kwargs, name=f'{_name}-add'),
            path(f'{_base}/template/', template_view, _kwargs, name=f'{_name}-template'),
            path(f'{_base}/import/', import_view, _kwargs, name=f'{_name}-import'),
            path(f'{_base}/import/confirm/', confirm_view, _kwargs, name=f'{_name}-import-confirm'),
            path(f'{_base}/import/errors/', errors_view, _kwargs, name=f'{_name}-import-errors'),
        ])
