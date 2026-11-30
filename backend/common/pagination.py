from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """{count, next, previous, results}; ?page=2&page_size=50 (max 100)."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def paged(view, request, items, serialize):
    """Paginate a queryset (or list) inside an APIView: same shape as every list endpoint."""
    pager = StandardPagination()
    page = pager.paginate_queryset(items, request, view=view)
    return pager.get_paginated_response(serialize(page))
