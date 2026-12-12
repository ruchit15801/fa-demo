"""Route generation via OSRM and distance/ETA checkpoint sampling."""

from datetime import datetime, timedelta
import hashlib
import math
import requests
from django.core.cache import cache

OSRM_BASE_URL = "https://router.project-osrm.org/route/v1/driving"
EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344
USER_AGENT = "SpotterWeatherRouting/1.0"


class RoutingError(Exception):
    pass


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _offset_waypoint(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    fraction_along: float,
    perp_fraction: float,
) -> tuple[float, float]:
    """Compute a lat/lon offset perpendicular to the origin-destination chord."""
    mid_lat = lat1 + (lat2 - lat1) * fraction_along
    mid_lon = lon1 + (lon2 - lon1) * fraction_along

    cos_lat = max(math.cos(math.radians(mid_lat)), 0.2)
    dx = (lon2 - lon1) * cos_lat
    dy = lat2 - lat1

    perp_x = -dy * perp_fraction
    perp_y = dx * perp_fraction

    via_lat = max(-85.0, min(85.0, mid_lat + perp_y))
    via_lon = max(-180.0, min(180.0, mid_lon + perp_x / cos_lat))
    return via_lat, via_lon


def _route_signature_midpoint(coords: list[list[float]]) -> tuple[float, float]:
    if not coords:
        return (0.0, 0.0)
    mid = coords[len(coords) // 2]
    return (float(mid[1]), float(mid[0]))


def _is_duplicate_route(candidate: dict, existing: list[dict]) -> bool:
    cand_miles = candidate["distance"] / METERS_PER_MILE
    cand_mid = _route_signature_midpoint(candidate["geometry"]["coordinates"])

    for route in existing:
        other_miles = route["distance"] / METERS_PER_MILE
        other_mid = _route_signature_midpoint(route["geometry"]["coordinates"])
        mid_sep = haversine_miles(cand_mid[0], cand_mid[1], other_mid[0], other_mid[1])
        rel_diff = abs(cand_miles - other_miles) / max(other_miles, 1.0)
        threshold = max(2.0, min(12.0, other_miles * 0.025))
        if rel_diff < 0.015 and mid_sep < threshold:
            return True
    return False


def _query_osrm(coords_list: list[tuple[float, float]], alternatives: bool = False) -> list[dict]:
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords_list)
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "true",
        "alternatives": "3" if alternatives else "false",
    }
    try:
        resp = requests.get(
            f"{OSRM_BASE_URL}/{coord_str}",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=12,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise RoutingError("Routing service is temporarily unavailable. Please try again.") from exc

    if payload.get("code") != "Ok":
        raise RoutingError(payload.get("message") or "Could not compute a driving route.")
    return payload.get("routes", [])


def fetch_three_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> list[dict]:
    """Fetch up to 3 distinct driving routes using OSRM alternatives and via-point fallbacks."""
    cache_key = "routes:" + hashlib.sha256(
        f"{origin_lat:.4f},{origin_lon:.4f}->{dest_lat:.4f},{dest_lon:.4f}".encode()
    ).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    raw_routes = _query_osrm([(origin_lat, origin_lon), (dest_lat, dest_lon)], alternatives=True)
    selected: list[dict] = []
    for route in raw_routes:
        if not _is_duplicate_route(route, selected):
            selected.append(route)
        if len(selected) == 3:
            break

    # If OSRM returns fewer than 3 alternatives, probe corridor detours to build 3 options.
    if len(selected) < 3:
        detour_probes = [
            (0.50, 0.14),
            (0.50, -0.14),
            (0.38, 0.22),
            (0.62, -0.22),
            (0.50, 0.30),
            (0.50, -0.30),
        ]
        for along, perp in detour_probes:
            if len(selected) >= 3:
                break
            via_lat, via_lon = _offset_waypoint(
                origin_lat, origin_lon, dest_lat, dest_lon, along, perp
            )
            try:
                candidates = _query_osrm(
                    [(origin_lat, origin_lon), (via_lat, via_lon), (dest_lat, dest_lon)],
                    alternatives=False,
                )
            except RoutingError:
                continue
            for route in candidates:
                if not _is_duplicate_route(route, selected):
                    selected.append(route)
                    break

    if not selected:
        raise RoutingError("No driving route found between the selected origin and destination.")

    cache.set(cache_key, selected, 600)
    return selected


def _build_cumulative_track(raw_route: dict) -> list[tuple[float, float, float, float]]:
    """
    Build a list of (lat, lon, cum_miles, cum_seconds) along the route using OSRM step speeds.
    """
    track: list[tuple[float, float, float, float]] = []
    cum_miles = 0.0
    cum_seconds = 0.0

    for leg in raw_route.get("legs", []):
        for step in leg.get("steps", []):
            coords = step.get("geometry", {}).get("coordinates", [])
            step_duration = float(step.get("duration", 0.0))
            if len(coords) < 2:
                cum_seconds += step_duration
                continue

            sub_lengths = []
            for idx in range(len(coords) - 1):
                lon_a, lat_a = coords[idx]
                lon_b, lat_b = coords[idx + 1]
                sub_lengths.append(haversine_miles(lat_a, lon_a, lat_b, lon_b))

            total_sub = sum(sub_lengths)
            if not track:
                lon0, lat0 = coords[0]
                track.append((float(lat0), float(lon0), 0.0, 0.0))

            for idx, seg_miles in enumerate(sub_lengths):
                lon_b, lat_b = coords[idx + 1]
                cum_miles += seg_miles
                if total_sub > 0:
                    cum_seconds += step_duration * (seg_miles / total_sub)
                elif idx == len(sub_lengths) - 1:
                    cum_seconds += step_duration
                track.append((float(lat_b), float(lon_b), cum_miles, cum_seconds))

    # Fallback to overview geometry if steps were absent
    if len(track) < 2:
        coords = raw_route.get("geometry", {}).get("coordinates", [])
        total_duration = float(raw_route.get("duration", 0.0))
        seg_lengths = [
            haversine_miles(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
            for i in range(max(0, len(coords) - 1))
        ]
        total_len = sum(seg_lengths) or 1.0
        track = [(float(coords[0][1]), float(coords[0][0]), 0.0, 0.0)]
        cum_m = 0.0
        cum_s = 0.0
        for i, seg_m in enumerate(seg_lengths):
            cum_m += seg_m
            cum_s += total_duration * (seg_m / total_len)
            track.append((float(coords[i + 1][1]), float(coords[i + 1][0]), cum_m, cum_s))

    # Rescale cumulative miles & seconds slightly so totals match OSRM authoritative summary
    osrm_miles = float(raw_route["distance"]) / METERS_PER_MILE
    osrm_seconds = float(raw_route["duration"])
    raw_miles = track[-1][2] or 1.0
    raw_seconds = track[-1][3] or 1.0
    mile_scale = osrm_miles / raw_miles
    sec_scale = osrm_seconds / raw_seconds

    return [
        (lat, lon, m * mile_scale, s * sec_scale)
        for (lat, lon, m, s) in track
    ]


def _interpolate_at_mile(
    track: list[tuple[float, float, float, float]],
    target_mile: float,
) -> tuple[float, float, float]:
    """Return (lat, lon, eta_seconds) interpolated along the track at target_mile."""
    if target_mile <= 0.0:
        return track[0][0], track[0][1], track[0][3]
    if target_mile >= track[-1][2]:
        return track[-1][0], track[-1][1], track[-1][3]

    lo, hi = 0, len(track) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if track[mid][2] <= target_mile:
            lo = mid
        else:
            hi = mid

    lat_a, lon_a, mile_a, sec_a = track[lo]
    lat_b, lon_b, mile_b, sec_b = track[hi]
    span = mile_b - mile_a
    t = ((target_mile - mile_a) / span) if span > 1e-9 else 0.0
    return (
        lat_a + (lat_b - lat_a) * t,
        lon_a + (lon_b - lon_a) * t,
        sec_a + (sec_b - sec_a) * t,
    )


def sample_route_checkpoints(
    raw_route: dict,
    departure_dt: datetime,
    interval_miles: int,
) -> tuple[list[dict], float, float]:
    """
    Sample checkpoints every `interval_miles` (10 / 25 / 50) along the route,
    computing ETA and Voronoi segment mileage for each checkpoint.
    """
    track = _build_cumulative_track(raw_route)
    total_miles = track[-1][2]
    total_seconds = track[-1][3]

    mile_markers = [0.0]
    cursor = float(interval_miles)
    while cursor < total_miles - 0.5:
        mile_markers.append(cursor)
        cursor += float(interval_miles)
    if total_miles > 0.25:
        mile_markers.append(total_miles)

    checkpoints: list[dict] = []
    for idx, mile in enumerate(mile_markers):
        lat, lon, eta_sec = _interpolate_at_mile(track, mile)
        eta_dt = departure_dt + timedelta(seconds=eta_sec)

        left_bound = 0.0 if idx == 0 else (mile_markers[idx - 1] + mile) / 2.0
        right_bound = total_miles if idx == len(mile_markers) - 1 else (mile + mile_markers[idx + 1]) / 2.0
        segment_miles = max(0.0, right_bound - left_bound)

        checkpoints.append(
            {
                "index": idx,
                "mile_marker": round(mile, 1),
                "segment_miles": round(segment_miles, 2),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "eta_seconds": round(eta_sec),
                "eta_dt": eta_dt,
                "eta_iso": eta_dt.isoformat(),
            }
        )

    return checkpoints, round(total_miles, 1), round(total_seconds / 60.0, 1)


def extract_route_display_name(raw_route: dict, index: int) -> str:
    """Build a readable route title from primary highway names in OSRM steps."""
    road_miles: dict[str, float] = {}
    for leg in raw_route.get("legs", []):
        for step in leg.get("steps", []):
            ref = (step.get("ref") or "").split(";")[0].strip()
            name = ref or (step.get("name") or "").strip()
            if not name:
                continue
            road_miles[name] = road_miles.get(name, 0.0) + float(step.get("distance", 0.0))

    if road_miles:
        top_roads = [
            road
            for road, _ in sorted(road_miles.items(), key=lambda item: item[1], reverse=True)[:2]
        ]
        return f"Route {index + 1} via {' / '.join(top_roads)}"
    return f"Route {index + 1}"
