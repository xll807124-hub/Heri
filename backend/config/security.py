from django.conf import settings
from django.http import HttpResponse
from rest_framework.pagination import PageNumberPagination


class ApiQueryLimitsMiddleware:
    """Bound query parsing work before API views inspect request.GET."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/api/"):
            query = request.META.get("QUERY_STRING", "")
            if len(query.encode("latin-1", errors="replace")) > settings.API_MAX_QUERY_BYTES:
                return HttpResponse(status=414)
            if query.count("&") + bool(query) > settings.API_MAX_QUERY_PARAMS:
                return HttpResponse(status=400)
        return self.get_response(request)


class BoundedPageNumberPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
