"""Middleware: делает текущий запрос доступным сигналам аудита."""
from .services import reset_current_request, set_current_request


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = set_current_request(request)
        try:
            return self.get_response(request)
        finally:
            reset_current_request(token)
