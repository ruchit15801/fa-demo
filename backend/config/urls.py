from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path, re_path
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView


@never_cache
def spa_index(request):
    index_file = settings.FRONTEND_DIST_DIR / "index.html"
    if index_file.exists():
        return TemplateView.as_view(template_name="index.html")(request)
    return HttpResponse(
        "Spotter Weather Routing API is running. Build the React frontend in frontend/dist to serve the UI here.",
        content_type="text/plain",
    )


urlpatterns = [
    path("api/", include("routing.urls")),
    re_path(r"^(?!api/|assets/).*$", spa_index, name="spa-index"),
]
