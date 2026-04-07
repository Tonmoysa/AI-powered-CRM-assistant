from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


def favicon_noop(_request):
    return HttpResponse(status=204)


urlpatterns = [
    path("favicon.ico", favicon_noop),
    path("admin/", admin.site.urls),
    path("api/", include("chat.urls")),
    path("", include("chat.web_urls")),
]
