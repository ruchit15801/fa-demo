import type { AnalyzeResponse, LocationOption } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") || "";

export async function searchLocations(query: string): Promise<LocationOption[]> {
  const trimmed = query.trim();
  if (trimmed.length < 2) return [];

  const res = await fetch(`${API_BASE}/api/geocode/?q=${encodeURIComponent(trimmed)}`);
  if (!res.ok) {
    return [];
  }
  const data = (await res.json()) as { results?: LocationOption[] };
  return data.results ?? [];
}

export interface AnalyzePayload {
  origin: LocationOption | string;
  destination: LocationOption | string;
  departure_time: string;
  load_weight_lbs: number;
  sample_interval_miles: 10 | 25 | 50;
}

export async function analyzeRoutes(payload: AnalyzePayload): Promise<AnalyzeResponse> {
  const res = await fetch(`${API_BASE}/api/routes/analyze/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const data = await res.json();
  if (!res.ok) {
    const message =
      (typeof data.detail === "string" && data.detail) ||
      "Unable to analyze routes for these inputs.";
    throw new Error(message);
  }
  return data as AnalyzeResponse;
}
