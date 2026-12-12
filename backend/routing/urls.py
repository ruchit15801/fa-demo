from django.urls import path
from routing import views

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("geocode/", views.geocode_search, name="geocode-search"),
    path("routes/analyze/", views.analyze_routes, name="analyze-routes"),
]
