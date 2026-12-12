"""Geocoding helpers backed by Photon with Nominatim fallback."""

import hashlib
import requests
from django.core.cache import cache

PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "SpotterWeatherRouting/1.0 (https://spotter-weather-routing.local)"


class GeocodingError(Exception):
    pass


def _format_photon_label(props: dict) -> str:
    parts = []
    name = props.get("name")
    city = props.get("city") or props.get("town") or props.get("village")
    state = props.get("state")
    country = props.get("country")
    for item in (name, city, state, country):
        if item and item not in parts:
            parts.append(item)
    return ", ".join(parts) if parts else "Unknown location"


def search_locations(query: str, limit: int = 6) -> list[dict]:
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    cache_key = "geo:" + hashlib.sha256(f"{cleaned.lower()}:{limit}".encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    results: list[dict] = []

    try:
        resp = requests.get(
            PHOTON_URL,
            params={"q": cleaned, "limit": limit, "lang": "en"},
            headers={"User-Agent": USER_AGENT},
            timeout=6,
        )
        if resp.ok:
            data = resp.json()
            for feature in data.get("features", []):
                coords = feature.get("geometry", {}).get("coordinates", [])
                props = feature.get("properties", {})
                if len(coords) >= 2:
                    results.append(
                        {
                            "label": _format_photon_label(props),
                            "lon": float(coords[0]),
                            "lat": float(coords[1]),
                            "country": props.get("country", ""),
                            "state": props.get("state", ""),
                        }
                    )
    except requests.RequestException:
        results = []

    if not results:
        try:
            resp = requests.get(
                NOMINATIM_URL,
                params={"q": cleaned, "format": "jsonv2", "limit": limit},
                headers={"User-Agent": USER_AGENT},
                timeout=8,
            )
            if resp.ok:
                for item in resp.json():
                    results.append(
                        {
                            "label": item.get("display_name", cleaned),
                            "lat": float(item["lat"]),
                            "lon": float(item["lon"]),
                            "country": "",
                            "state": "",
                        }
                    )
        except requests.RequestException as exc:
            raise GeocodingError("Location lookup service is temporarily unavailable. Please try again.") from exc

    cache.set(cache_key, results, 600)
    return results


def resolve_location(value: dict | str, field_name: str) -> dict:
    """Normalize either a coordinate payload or a text place query into {lat, lon, label}."""
    if isinstance(value, dict):
        lat = value.get("lat")
        lon = value.get("lon")
        label = (value.get("label") or "").strip()
        if lat is not None and lon is not None:
            return {
                "lat": float(lat),
                "lon": float(lon),
                "label": label or f"{float(lat):.4f}, {float(lon):.4f}",
            }
        query = label
    else:
        query = str(value).strip()

    if not query:
        raise GeocodingError(f"Please enter a valid {field_name}.")

    matches = search_locations(query, limit=1)
    if not matches:
        raise GeocodingError(f"Could not find location for {field_name}: '{query}'.")

    top = matches[0]
    return {"lat": top["lat"], "lon": top["lon"], "label": top["label"]}
