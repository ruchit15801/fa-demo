"""Open-Meteo weather fetching, ETA interpolation, and 0-48h corridor heatmap generation."""

from datetime import datetime, timedelta, timezone
import hashlib
import math
import requests
from django.core.cache import cache

from routing.risk import RISK_LABELS, evaluate_checkpoint_risk
from routing.services.routing import haversine_miles

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
USER_AGENT = "SpotterWeatherRouting/1.0"


class WeatherError(Exception):
    pass


def _parse_iso_hour(time_str: str) -> datetime:
    dt = datetime.fromisoformat(time_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_open_meteo_batch(
    points: list[tuple[float, float]],
    start_date: str,
    end_date: str,
) -> list[dict]:
    """Fetch hourly forecast arrays for multiple lat/lon pairs in batches."""
    results: list[dict] = []
    batch_size = 50

    for offset in range(0, len(points), batch_size):
        chunk = points[offset : offset + batch_size]
        lat_str = ",".join(f"{lat:.4f}" for lat, _ in chunk)
        lon_str = ",".join(f"{lon:.4f}" for _, lon in chunk)

        cache_key = "wx:" + hashlib.sha256(
            f"{lat_str}|{lon_str}|{start_date}|{end_date}".encode()
        ).hexdigest()
        cached = cache.get(cache_key)
        if cached is not None:
            results.extend(cached)
            continue

        try:
            resp = requests.get(
                OPEN_METEO_URL,
                params={
                    "latitude": lat_str,
                    "longitude": lon_str,
                    "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall,temperature_2m",
                    "wind_speed_unit": "mph",
                    "temperature_unit": "fahrenheit",
                    "timezone": "UTC",
                    "start_date": start_date,
                    "end_date": end_date,
                },
                headers={"User-Agent": USER_AGENT},
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
        except requests.RequestException as exc:
            raise WeatherError(f"Weather forecast service unavailable: {exc}") from exc

        chunk_results = payload if isinstance(payload, list) else [payload]
        if len(chunk_results) != len(chunk):
            raise WeatherError("Unexpected weather response count from Open-Meteo.")

        cache.set(cache_key, chunk_results, 600)
        results.extend(chunk_results)

    return results


def _interpolate_hourly(series: dict, target_utc: datetime) -> dict[str, float]:
    """Linearly interpolate weather metrics at target_utc from Open-Meteo hourly arrays."""
    hourly = series.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {
            "wind_mph": 0.0,
            "wind_gusts_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temperature_f": 50.0,
        }

    start_dt = _parse_iso_hour(times[0])
    hours_from_start = (target_utc - start_dt).total_seconds() / 3600.0
    if hours_from_start <= 0:
        idx0, idx1, frac = 0, 0, 0.0
    elif hours_from_start >= len(times) - 1:
        last = len(times) - 1
        idx0, idx1, frac = last, last, 0.0
    else:
        idx0 = int(math.floor(hours_from_start))
        idx1 = min(idx0 + 1, len(times) - 1)
        frac = hours_from_start - idx0

    def interp(field: str, default: float = 0.0) -> float:
        arr = hourly.get(field, [])
        v0 = float(arr[idx0]) if idx0 < len(arr) and arr[idx0] is not None else default
        v1 = float(arr[idx1]) if idx1 < len(arr) and arr[idx1] is not None else v0
        return v0 + (v1 - v0) * frac

    return {
        "wind_mph": round(max(0.0, interp("wind_speed_10m", 0.0)), 1),
        "wind_gusts_mph": round(max(0.0, interp("wind_gusts_10m", 0.0)), 1),
        "rain_in_hr": round(max(0.0, interp("rain", 0.0) / MM_PER_INCH), 3),
        "snow_in_hr": round(max(0.0, interp("snowfall", 0.0) / CM_PER_INCH), 3),
        "temperature_f": round(interp("temperature_2m", 50.0), 1),
    }


def _deduplicate_grid_points(
    candidates: list[tuple[float, float]],
    min_spacing_miles: float = 12.0,
    max_points: int = 85,
) -> list[tuple[float, float]]:
    chosen: list[tuple[float, float]] = []
    for lat, lon in candidates:
        if len(chosen) >= max_points:
            break
        if all(haversine_miles(lat, lon, c_lat, c_lon) >= min_spacing_miles for c_lat, c_lon in chosen):
            chosen.append((round(lat, 4), round(lon, 4)))
    return chosen


def _build_corridor_grid(routes_coords: list[list[list[float]]]) -> list[tuple[float, float]]:
    """
    Sample points along each route plus lateral offsets so the 0-48h heatmap
    covers the travel corridor rather than a single thin line.
    """
    candidates: list[tuple[float, float]] = []
    for coords in routes_coords:
        if len(coords) < 2:
            continue
        step = max(1, len(coords) // 18)
        sampled = coords[::step]
        if sampled[-1] != coords[-1]:
            sampled.append(coords[-1])

        for idx, pt in enumerate(sampled):
            lon, lat = float(pt[0]), float(pt[1])
            candidates.append((lat, lon))

            if idx < len(sampled) - 1:
                next_lon, next_lat = float(sampled[idx + 1][0]), float(sampled[idx + 1][1])
                dx = (next_lon - lon) * max(math.cos(math.radians(lat)), 0.25)
                dy = next_lat - lat
                norm = math.hypot(dx, dy)
                if norm > 1e-6:
                    # ~18 mile lateral swath left and right of the corridor
                    offset_deg = 0.25
                    perp_lat = (dx / norm) * offset_deg
                    perp_lon = (-dy / norm) * offset_deg / max(math.cos(math.radians(lat)), 0.25)
                    candidates.append((lat + perp_lat, lon + perp_lon))
                    candidates.append((lat - perp_lat, lon - perp_lon))

    return _deduplicate_grid_points(candidates, min_spacing_miles=14.0, max_points=75)


def enrich_routes_and_heatmap(
    route_items: list[dict],
    departure_utc: datetime,
    load_weight_lbs: float,
) -> dict:
    """
    Fetch weather for all route checkpoints and corridor grid points in one batch,
    evaluate checkpoint risk at ETA, and assemble the 0-48h forecast heatmap payload.
    """
    max_eta_utc = departure_utc + timedelta(hours=48)
    for route in route_items:
        for cp in route["checkpoints"]:
            eta_utc = cp["eta_dt"].astimezone(timezone.utc)
            if eta_utc > max_eta_utc:
                max_eta_utc = eta_utc

    start_date = (departure_utc - timedelta(hours=1)).date().isoformat()
    end_date = (max_eta_utc + timedelta(hours=2)).date().isoformat()

    # Quantize checkpoint coordinates slightly (~0.03 deg ~ 2 mi) to collapse near-identical lookups
    point_index: dict[tuple[float, float], int] = {}
    unique_points: list[tuple[float, float]] = []

    def register_point(lat: float, lon: float) -> int:
        key = (round(lat, 2), round(lon, 2))
        if key not in point_index:
            point_index[key] = len(unique_points)
            unique_points.append((round(lat, 4), round(lon, 4)))
        return point_index[key]

    cp_point_indices: list[list[int]] = []
    for route in route_items:
        indices = [register_point(cp["lat"], cp["lon"]) for cp in route["checkpoints"]]
        cp_point_indices.append(indices)

    corridor_points = _build_corridor_grid(
        [route["geometry"]["coordinates"] for route in route_items]
    )
    corridor_indices = [register_point(lat, lon) for lat, lon in corridor_points]

    weather_series = _fetch_open_meteo_batch(unique_points, start_date, end_date)

    # Enrich each route's checkpoints at their exact ETA
    for r_idx, route in enumerate(route_items):
        for c_idx, cp in enumerate(route["checkpoints"]):
            series = weather_series[cp_point_indices[r_idx][c_idx]]
            eta_utc = cp["eta_dt"].astimezone(timezone.utc)
            wx = _interpolate_hourly(series, eta_utc)
            risk = evaluate_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            cp.pop("eta_dt", None)
            cp.update(
                {
                    **wx,
                    "base_risk_level": risk.base_level,
                    "risk_level": risk.level,
                    "risk_label": RISK_LABELS[risk.level],
                    "risk_score": risk.score,
                    "wind_level": risk.wind_level,
                    "rain_level": risk.rain_level,
                    "snow_level": risk.snow_level,
                    "load_rule_applied": risk.load_rule_applied,
                }
            )

    # Build 0-48h hourly corridor heatmap data
    timestamps = [
        (departure_utc + timedelta(hours=h)).isoformat() for h in range(49)
    ]
    heatmap_points = []
    for point_idx, (lat, lon) in zip(corridor_indices, corridor_points):
        series = weather_series[point_idx]
        hourly_frames = []
        for h in range(49):
            t_utc = departure_utc + timedelta(hours=h)
            wx = _interpolate_hourly(series, t_utc)
            risk = evaluate_checkpoint_risk(
                wind_mph=wx["wind_mph"],
                rain_in_hr=wx["rain_in_hr"],
                snow_in_hr=wx["snow_in_hr"],
                load_weight_lbs=load_weight_lbs,
            )
            # Compact tuple: [risk_score, wind_mph, rain_in_hr, snow_in_hr]
            hourly_frames.append(
                [risk.score, wx["wind_mph"], wx["rain_in_hr"], wx["snow_in_hr"]]
            )
        heatmap_points.append({"lat": lat, "lon": lon, "hourly": hourly_frames})

    return {
        "timestamps": timestamps,
        "points": heatmap_points,
    }
