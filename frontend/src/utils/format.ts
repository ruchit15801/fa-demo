import type { RiskLevel } from "../types";

export const RISK_META: Record<
  RiskLevel,
  {
    label: string;
    color: string;
    bgClass: string;
    textClass: string;
    borderClass: string;
    barClass: string;
  }
> = {
  low: {
    label: "Low",
    color: "#16a34a",
    bgClass: "bg-emerald-50",
    textClass: "text-emerald-800",
    borderClass: "border-emerald-200",
    barClass: "bg-emerald-500",
  },
  moderate: {
    label: "Moderate",
    color: "#d97706",
    bgClass: "bg-amber-50",
    textClass: "text-amber-800",
    borderClass: "border-amber-200",
    barClass: "bg-amber-500",
  },
  high: {
    label: "High",
    color: "#ea580c",
    bgClass: "bg-orange-50",
    textClass: "text-orange-800",
    borderClass: "border-orange-200",
    barClass: "bg-orange-500",
  },
  severe: {
    label: "Severe",
    color: "#dc2626",
    bgClass: "bg-red-50",
    textClass: "text-red-800",
    borderClass: "border-red-200",
    barClass: "bg-red-600",
  },
  no_travel: {
    label: "No Travel",
    color: "#7f1d1d",
    bgClass: "bg-rose-950",
    textClass: "text-rose-50",
    borderClass: "border-rose-900",
    barClass: "bg-rose-900",
  },
};

export function formatDuration(minutes: number): string {
  const totalMins = Math.round(minutes);
  const hours = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  if (hours === 0) return `${mins}m`;
  if (mins === 0) return `${hours}h`;
  return `${hours}h ${mins}m`;
}

export function formatEta(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

export function getDefaultDepartureLocal(): string {
  const now = new Date();
  now.setMinutes(0, 0, 0);
  now.setHours(now.getHours() + 1);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(
    now.getHours()
  )}:${pad(now.getMinutes())}`;
}

export const SAMPLE_TRIPS = [
  {
    name: "Denver to Salt Lake City",
    origin: { label: "Denver, Colorado, United States", lat: 39.7392, lon: -104.9903 },
    destination: { label: "Salt Lake City, Utah, United States", lat: 40.7608, lon: -111.891 },
    weight: 44000,
  },
  {
    name: "Cheyenne to Rapid City",
    origin: { label: "Cheyenne, Wyoming, United States", lat: 41.14, lon: -104.8202 },
    destination: { label: "Rapid City, South Dakota, United States", lat: 44.0805, lon: -103.231 },
    weight: 38000,
  },
  {
    name: "Chicago to Minneapolis",
    origin: { label: "Chicago, Illinois, United States", lat: 41.8781, lon: -87.6298 },
    destination: { label: "Minneapolis, Minnesota, United States", lat: 44.9778, lon: -93.265 },
    weight: 42000,
  },
];
