from django.http import HttpResponse
from django.urls import include, path
from django.db import DatabaseError
from apps.courses.models import StudyTask


def healthz(request):
    try:
        StudyTask.objects.exists()
    except DatabaseError:
        return HttpResponse("unavailable", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("healthz/", healthz),
    path("", include("apps.schedify.urls")),
    path("courses/", include("apps.courses.urls")),
]
