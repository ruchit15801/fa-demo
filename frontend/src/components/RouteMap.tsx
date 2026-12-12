import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Eye, EyeOff, Pause, Play } from "lucide-react";
import type { AnalyzeResponse, Checkpoint, HeatmapLayerMetric, RouteOption } from "../types";
import { RISK_META, formatEta } from "../utils/format";

interface RouteMapProps {
  analysis: AnalyzeResponse | null;
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
  selectedCheckpoint: Checkpoint | null;
  onSelectCheckpoint: (cp: Checkpoint | null) => void;
}

const PRIMARY_MAP_STYLE = "https://tiles.openfreemap.org/styles/bright";

const FALLBACK_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    basemap: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "Tiles Esri, HERE, Garmin, OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "basemap-layer",
      type: "raster",
      source: "basemap",
      minzoom: 0,
      maxzoom: 18,
    },
  ],
};

function computeHeatmapWeight(
  frame: [number, number, number, number],
  metric: HeatmapLayerMetric
): number {
  const [riskScore, windMph, rainInHr, snowInHr] = frame;
  if (metric === "wind") {
    return Math.min(1, Math.max(0.05, windMph / 55));
  }
  if (metric === "precip") {
    const precipNorm = Math.max(rainInHr / 1.0, snowInHr / 3.0);
    return Math.min(1, Math.max(0.04, precipNorm));
  }
  // riskScore is 0..4
  const mapScore = [0.08, 0.34, 0.62, 0.85, 1.0];
  return mapScore[Math.min(4, Math.max(0, Math.round(riskScore)))] ?? 0.08;
}

function buildHeatmapGeoJson(
  analysis: AnalyzeResponse | null,
  hourIndex: number,
  metric: HeatmapLayerMetric
): GeoJSON.FeatureCollection {
  if (!analysis || !analysis.heatmap.points.length) {
    return { type: "FeatureCollection", features: [] };
  }

  return {
    type: "FeatureCollection",
    features: analysis.heatmap.points.map((pt) => {
      const frame = pt.hourly[hourIndex] ?? pt.hourly[0] ?? [0, 0, 0, 0];
      return {
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [pt.lon, pt.lat],
        },
        properties: {
          weight: computeHeatmapWeight(frame, metric),
          riskScore: frame[0],
          windMph: frame[1],
          rainInHr: frame[2],
          snowInHr: frame[3],
        },
      };
    }),
  };
}

function buildRoutesGeoJson(
  routes: RouteOption[],
  selectedRouteId: string | null
): GeoJSON.FeatureCollection {
  // Draw unselected routes first so the selected route sits cleanly on top
  const ordered = [...routes].sort((a, b) => {
    if (a.id === selectedRouteId) return 1;
    if (b.id === selectedRouteId) return -1;
    return b.rank - a.rank;
  });

  return {
    type: "FeatureCollection",
    features: ordered.map((route) => ({
      type: "Feature",
      geometry: route.geometry,
      properties: {
        id: route.id,
        name: route.name,
        isSelected: route.id === selectedRouteId ? 1 : 0,
        isRecommended: route.is_recommended ? 1 : 0,
        rank: route.rank,
      },
    })),
  };
}

function buildCheckpointsGeoJson(route: RouteOption | undefined): GeoJSON.FeatureCollection {
  if (!route) {
    return { type: "FeatureCollection", features: [] };
  }
  return {
    type: "FeatureCollection",
    features: route.checkpoints.map((cp) => ({
      type: "Feature",
      geometry: {
        type: "Point",
        coordinates: [cp.lon, cp.lat],
      },
      properties: {
        index: cp.index,
        mileMarker: cp.mile_marker,
        segmentMiles: cp.segment_miles,
        etaIso: cp.eta_iso,
        windMph: cp.wind_mph,
        windGustsMph: cp.wind_gusts_mph,
        rainInHr: cp.rain_in_hr,
        snowInHr: cp.snow_in_hr,
        temperatureF: cp.temperature_f,
        riskLevel: cp.risk_level,
        riskLabel: cp.risk_label,
        color: RISK_META[cp.risk_level].color,
        loadRule: cp.load_rule_applied || "",
      },
    })),
  };
}

function buildTerminalsGeoJson(analysis: AnalyzeResponse | null): GeoJSON.FeatureCollection {
  if (!analysis) return { type: "FeatureCollection", features: [] };
  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [analysis.origin.lon, analysis.origin.lat],
        },
        properties: { role: "origin", label: analysis.origin.label },
      },
      {
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [analysis.destination.lon, analysis.destination.lat],
        },
        properties: { role: "destination", label: analysis.destination.label },
      },
    ],
  };
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderCheckpointPopupHtml(cp: Checkpoint): string {
  const meta = RISK_META[cp.risk_level];
  const loadNote = cp.load_rule_applied
    ? `<div style="margin-top:6px;padding:5px 7px;border-radius:6px;background:#fffbeb;border:1px solid #fde68a;color:#92400e;font-size:11px;">${escapeHtml(
        cp.load_rule_applied
      )}</div>`
    : "";

  return `
    <div style="min-width:210px;font-size:12px;color:#1c1917;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
        <strong>Mile ${cp.mile_marker.toFixed(0)}</strong>
        <span style="padding:2px 7px;border-radius:4px;font-size:11px;font-weight:600;background:${
          meta.color
        };color:#fff;">
          ${escapeHtml(meta.label)}
        </span>
      </div>
      <div style="color:#57534e;margin-bottom:8px;">ETA: ${escapeHtml(formatEta(cp.eta_iso))}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 10px;font-size:11px;">
        <div>Wind: <strong>${cp.wind_mph.toFixed(0)} mph</strong></div>
        <div>Gusts: <strong>${cp.wind_gusts_mph.toFixed(0)} mph</strong></div>
        <div>Rain: <strong>${cp.rain_in_hr.toFixed(2)} in/hr</strong></div>
        <div>Snow: <strong>${cp.snow_in_hr.toFixed(2)} in/hr</strong></div>
        <div>Temp: <strong>${cp.temperature_f.toFixed(0)} F</strong></div>
        <div>Segment: <strong>${cp.segment_miles.toFixed(1)} mi</strong></div>
      </div>
      ${loadNote}
    </div>
  `;
}

export function RouteMap({
  analysis,
  selectedRouteId,
  onSelectRoute,
  selectedCheckpoint,
  onSelectCheckpoint,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const [mapReady, setMapReady] = useState(false);

  const [hourIndex, setHourIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [heatmapMetric, setHeatmapMetric] = useState<HeatmapLayerMetric>("risk");

  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  const onSelectCheckpointRef = useRef(onSelectCheckpoint);
  onSelectCheckpointRef.current = onSelectCheckpoint;

  const selectedRoute = useMemo(
    () => analysis?.routes.find((r) => r.id === selectedRouteId) ?? analysis?.routes[0],
    [analysis, selectedRouteId]
  );

  // Initialize MapLibre once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    let loaded = false;
    let switchedToFallback = false;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: PRIMARY_MAP_STYLE,
      center: [-98.5, 39.8],
      zoom: 4,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    map.on("error", () => {
      if (!loaded && !switchedToFallback) {
        switchedToFallback = true;
        map.setStyle(FALLBACK_RASTER_STYLE);
      }
    });

    map.on("load", () => {
      loaded = true;
      map.addSource("corridor-heatmap", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("terminals-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "corridor-heatmap-layer",
        type: "heatmap",
        source: "corridor-heatmap",
        paint: {
          "heatmap-weight": ["get", "weight"],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.9, 9, 1.4],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 22, 6, 36, 9, 54],
          "heatmap-opacity": 0.72,
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0,
            "rgba(0,0,0,0)",
            0.12,
            "rgba(34, 197, 94, 0.25)",
            0.32,
            "rgba(245, 158, 11, 0.52)",
            0.55,
            "rgba(234, 88, 12, 0.72)",
            0.78,
            "rgba(220, 38, 38, 0.84)",
            1.0,
            "rgba(127, 29, 29, 0.92)",
          ],
        },
      });

      map.addLayer({
        id: "routes-unselected",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "isSelected"], 0],
        layout: {
          "line-join": "round",
          "line-cap": "round",
        },
        paint: {
          "line-color": "#64748b",
          "line-width": 4,
          "line-opacity": 0.65,
          "line-dasharray": [2, 1.5],
        },
      });

      map.addLayer({
        id: "routes-selected-casing",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "isSelected"], 1],
        layout: {
          "line-join": "round",
          "line-cap": "round",
        },
        paint: {
          "line-color": "#ffffff",
          "line-width": 8,
          "line-opacity": 0.95,
        },
      });

      map.addLayer({
        id: "routes-selected",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "isSelected"], 1],
        layout: {
          "line-join": "round",
          "line-cap": "round",
        },
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "isRecommended"], 1],
            "#0369a1",
            "#1e293b",
          ],
          "line-width": 4.5,
        },
      });

      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 5, 8, 7],
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });

      map.addLayer({
        id: "terminals-circle",
        type: "circle",
        source: "terminals-source",
        paint: {
          "circle-radius": 8,
          "circle-color": [
            "case",
            ["==", ["get", "role"], "origin"],
            "#059669",
            "#e11d48",
          ],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2.5,
        },
      });

      map.on("mouseenter", "routes-unselected", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-unselected", () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("click", "routes-unselected", (e) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "string") {
          onSelectRouteRef.current(id);
        }
      });

      map.on("mouseenter", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("click", "checkpoints-circle", (e) => {
        const feature = e.features?.[0];
        if (!feature || !feature.properties) return;
        const props = feature.properties;
        const cp: Checkpoint = {
          index: Number(props.index),
          mile_marker: Number(props.mileMarker),
          segment_miles: Number(props.segmentMiles || 0),
          lat: (feature.geometry as GeoJSON.Point).coordinates[1],
          lon: (feature.geometry as GeoJSON.Point).coordinates[0],
          eta_seconds: 0,
          eta_iso: String(props.etaIso),
          wind_mph: Number(props.windMph),
          wind_gusts_mph: Number(props.windGustsMph),
          rain_in_hr: Number(props.rainInHr),
          snow_in_hr: Number(props.snowInHr),
          temperature_f: Number(props.temperatureF),
          base_risk_level: props.riskLevel,
          risk_level: props.riskLevel,
          risk_label: String(props.riskLabel),
          risk_score: 0,
          wind_level: props.riskLevel,
          rain_level: props.riskLevel,
          snow_level: props.riskLevel,
          load_rule_applied: props.loadRule ? String(props.loadRule) : null,
        };
        onSelectCheckpointRef.current(cp);
      });

      setMapReady(true);
    });

    mapRef.current = map;

    return () => {
      popupRef.current?.remove();
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []);

  // Reset forecast slider when a new trip analysis arrives and fit map bounds
  useEffect(() => {
    setHourIndex(0);
    setIsPlaying(false);
    popupRef.current?.remove();

    const map = mapRef.current;
    if (!map || !mapReady || !analysis) return;

    const bounds = new maplibregl.LngLatBounds();
    for (const route of analysis.routes) {
      for (const coord of route.geometry.coordinates) {
        bounds.extend(coord);
      }
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, {
        padding: { top: 48, bottom: 130, left: 48, right: 48 },
        maxZoom: 9,
        duration: 650,
      });
    }
  }, [analysis, mapReady]);

  // Update routes, checkpoints, and terminals GeoJSON sources
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const routesSource = map.getSource("routes-source") as maplibregl.GeoJSONSource | undefined;
    const cpSource = map.getSource("checkpoints-source") as maplibregl.GeoJSONSource | undefined;
    const termSource = map.getSource("terminals-source") as maplibregl.GeoJSONSource | undefined;

    routesSource?.setData(buildRoutesGeoJson(analysis?.routes ?? [], selectedRouteId));
    cpSource?.setData(buildCheckpointsGeoJson(selectedRoute));
    termSource?.setData(buildTerminalsGeoJson(analysis));
  }, [analysis, selectedRoute, selectedRouteId, mapReady]);

  // Update 0-48h heatmap data smoothly at 60fps
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const heatSource = map.getSource("corridor-heatmap") as maplibregl.GeoJSONSource | undefined;
    heatSource?.setData(buildHeatmapGeoJson(analysis, hourIndex, heatmapMetric));

    if (map.getLayer("corridor-heatmap-layer")) {
      map.setLayoutProperty(
        "corridor-heatmap-layer",
        "visibility",
        showHeatmap && analysis ? "visible" : "none"
      );
    }
  }, [analysis, hourIndex, heatmapMetric, showHeatmap, mapReady]);

  // Open popup when a checkpoint is selected (from map or list)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    popupRef.current?.remove();
    if (!selectedCheckpoint) return;

    const popup = new maplibregl.Popup({ offset: 12, closeButton: true })
      .setLngLat([selectedCheckpoint.lon, selectedCheckpoint.lat])
      .setHTML(renderCheckpointPopupHtml(selectedCheckpoint))
      .addTo(map);

    map.panTo([selectedCheckpoint.lon, selectedCheckpoint.lat], { duration: 350 });

    popup.on("close", () => {
      onSelectCheckpointRef.current(null);
    });

    popupRef.current = popup;
  }, [selectedCheckpoint, mapReady]);

  // Playback loop for 0-48h forecast slider
  useEffect(() => {
    if (!isPlaying || !analysis) return;
    const timer = window.setInterval(() => {
      setHourIndex((prev) => (prev >= 48 ? 0 : prev + 1));
    }, 360);
    return () => window.clearInterval(timer);
  }, [isPlaying, analysis]);

  const currentTimestamp = analysis?.heatmap.timestamps[hourIndex];

  return (
    <div className="relative w-full h-full min-h-[460px] bg-stone-200">
      <div ref={containerRef} className="w-full h-full" />

      {/* Top-left compact risk legend */}
      <div className="absolute top-3 left-3 right-14 sm:right-auto z-10 bg-white/95 backdrop-blur-sm border border-stone-200 rounded-lg px-2.5 sm:px-3 py-2 shadow-sm flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px]">
        <span className="font-semibold text-stone-700">Risk Legend:</span>
        {(["low", "moderate", "high", "severe", "no_travel"] as const).map((level) => (
          <span key={level} className="inline-flex items-center gap-1.5 text-stone-700">
            <span
              className="w-2.5 h-2.5 rounded-full border border-white shadow-xs"
              style={{ backgroundColor: RISK_META[level].color }}
            />
            {RISK_META[level].label}
          </span>
        ))}
      </div>

      {/* Bottom floating 0-48h forecast slider */}
      {analysis && (
        <div className="absolute bottom-3 sm:bottom-4 left-2.5 right-2.5 md:left-6 md:right-6 z-10 bg-white/95 backdrop-blur-sm border border-stone-200 rounded-xl p-3 sm:p-3.5 shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setIsPlaying((p) => !p)}
                className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-stone-900 text-white hover:bg-stone-800 transition-colors cursor-pointer"
                aria-label={isPlaying ? "Pause forecast playback" : "Play forecast playback"}
              >
                {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
              </button>
              <div>
                <div className="text-xs font-semibold text-stone-900">
                  Corridor Weather Forecast: +{hourIndex}h
                </div>
                <div className="text-[11px] font-mono text-stone-500">
                  {currentTimestamp ? formatEta(currentTimestamp) : "0 to 48 hours"}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              <div className="inline-flex rounded-lg border border-stone-200 bg-stone-100 p-0.5 text-[11px]">
                {(
                  [
                    { key: "risk", label: "Risk" },
                    { key: "wind", label: "Wind" },
                    { key: "precip", label: "Rain/Snow" },
                  ] as const
                ).map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setHeatmapMetric(item.key)}
                    className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
                      heatmapMetric === item.key
                        ? "bg-white text-stone-900 shadow-xs"
                        : "text-stone-600 hover:text-stone-900"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setShowHeatmap((v) => !v)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-stone-200 text-[11px] font-medium text-stone-700 hover:bg-stone-50 cursor-pointer"
              >
                {showHeatmap ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
                Heatmap
              </button>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="font-mono text-[11px] text-stone-500 w-7">0h</span>
            <input
              type="range"
              min={0}
              max={48}
              step={1}
              value={hourIndex}
              onChange={(e) => {
                setIsPlaying(false);
                setHourIndex(Number(e.target.value));
              }}
              aria-label="0 to 48 hour weather forecast slider"
              className="flex-1 accent-sky-700 cursor-pointer"
            />
            <span className="font-mono text-[11px] text-stone-500 w-9 text-right">48h</span>
          </div>
        </div>
      )}
    </div>
  );
}
