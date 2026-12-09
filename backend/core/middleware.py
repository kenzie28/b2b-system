from django.conf import settings
from django.http import JsonResponse

API_KEY_HEADER = 'HTTP_X_API_KEY'


class ApiKeyMiddleware:
    """Requires a matching X-Api-Key header on every /api/ request.

    Enforcement only happens when settings.API_KEY is set. Local manage.py
    leaves it blank, so those requests are not checked.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.API_KEY and request.path.startswith('/api/'):
            provided = request.META.get(API_KEY_HEADER, '')
            if provided != settings.API_KEY:
                return JsonResponse(
                    {'detail': 'Invalid or missing API key.'},
                    status=401,
                )
        return self.get_response(request)
