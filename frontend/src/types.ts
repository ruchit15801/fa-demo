export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export interface LocationOption {
  label: string;
  lat: number;
  lon: number;
  country?: string;
  state?: string;
}

export interface Checkpoint {
  index: number;
  mile_marker: number;
  segment_miles: number;
  lat: number;
  lon: number;
  eta_seconds: number;
  eta_iso: string;
  wind_mph: number;
  wind_gusts_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temperature_f: number;
  base_risk_level: RiskLevel;
  risk_level: RiskLevel;
  risk_label: string;
  risk_score: number;
  wind_level: RiskLevel;
  rain_level: RiskLevel;
  snow_level: RiskLevel;
  load_rule_applied: string | null;
}

export interface RiskSummary {
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  average_risk: number;
  max_risk_level: RiskLevel;
  max_risk_label: string;
  has_load_upgrade: boolean;
}

export interface RouteOption {
  id: string;
  name: string;
  rank: number;
  is_recommended: boolean;
  distance_miles: number;
  duration_minutes: number;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  risk_summary: RiskSummary;
  checkpoints: Checkpoint[];
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  // [risk_score, wind_mph, rain_in_hr, snow_in_hr]
  hourly: [number, number, number, number][];
}

export interface AnalyzeResponse {
  origin: LocationOption;
  destination: LocationOption;
  departure_time: string;
  load_weight_lbs: number;
  sample_interval_miles: 10 | 25 | 50;
  recommended_route_id: string;
  recommendation_reason: string;
  routes: RouteOption[];
  heatmap: {
    timestamps: string[];
    points: HeatmapPoint[];
  };
}

export type HeatmapLayerMetric = "risk" | "wind" | "precip";
