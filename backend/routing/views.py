from datetime import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from routing.risk import (
    build_recommendation_reason,
    route_sort_key,
    summarize_route_risk,
)
from routing.serializers import AnalyzeRouteSerializer
from routing.services.geocoding import GeocodingError, resolve_location, search_locations
from routing.services.routing import (
    RoutingError,
    extract_route_display_name,
    fetch_three_routes,
    haversine_miles,
    sample_route_checkpoints,
)
from routing.services.weather import WeatherError, enrich_routes_and_heatmap


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_search(request):
    query = (request.query_params.get("q") or "").strip()
    if len(query) < 2:
        return Response({"results": []})
    try:
        results = search_locations(query, limit=6)
    except GeocodingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return Response({"results": results})


@api_view(["POST"])
def analyze_routes(request):
    serializer = AnalyzeRouteSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"detail": "Invalid trip parameters.", "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data
    departure_dt = data["departure_time"]
    departure_utc = departure_dt.astimezone(timezone.utc)
    load_weight_lbs = float(data["load_weight_lbs"])
    interval_miles = int(data["sample_interval_miles"])

    try:
        origin = resolve_location(data["origin"], "origin")
        destination = resolve_location(data["destination"], "destination")
    except GeocodingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    if haversine_miles(origin["lat"], origin["lon"], destination["lat"], destination["lon"]) < 1.0:
        return Response(
            {"detail": "Origin and destination must be at least 1 mile apart."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        raw_routes = fetch_three_routes(
            origin["lat"], origin["lon"], destination["lat"], destination["lon"]
        )
    except RoutingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    route_items = []
    for idx, raw_route in enumerate(raw_routes):
        checkpoints, total_miles, total_minutes = sample_route_checkpoints(
            raw_route, departure_dt, interval_miles
        )
        route_items.append(
            {
                "id": f"route-{idx + 1}",
                "name": extract_route_display_name(raw_route, idx),
                "distance_miles": total_miles,
                "duration_minutes": total_minutes,
                "geometry": raw_route["geometry"],
                "checkpoints": checkpoints,
            }
        )

    try:
        heatmap = enrich_routes_and_heatmap(
            route_items, departure_utc, load_weight_lbs
        )
    except WeatherError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    for route in route_items:
        route["risk_summary"] = summarize_route_risk(route["checkpoints"])

    ranked_routes = sorted(route_items, key=route_sort_key)
    for rank, route in enumerate(ranked_routes, start=1):
        route["rank"] = rank
        route["is_recommended"] = rank == 1

    best_route = ranked_routes[0]
    recommendation_reason = build_recommendation_reason(best_route, ranked_routes)

    return Response(
        {
            "origin": origin,
            "destination": destination,
            "departure_time": departure_dt.isoformat(),
            "load_weight_lbs": load_weight_lbs,
            "sample_interval_miles": interval_miles,
            "recommended_route_id": best_route["id"],
            "recommendation_reason": recommendation_reason,
            "routes": ranked_routes,
            "heatmap": heatmap,
        }
    )
