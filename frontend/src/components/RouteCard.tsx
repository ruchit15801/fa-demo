import { AlertTriangle, CheckCircle2, Clock, Route as RouteIcon } from "lucide-react";
import type { RouteOption } from "../types";
import { RISK_META, formatDuration } from "../utils/format";

interface RouteCardProps {
  route: RouteOption;
  selected: boolean;
  onSelect: () => void;
}

export function RouteCard({ route, selected, onSelect }: RouteCardProps) {
  const { risk_summary: s } = route;
  const maxMeta = RISK_META[s.max_risk_level];
  const total = Math.max(route.distance_miles, 0.1);

  const segments = [
    { key: "low", miles: s.low_miles, barClass: RISK_META.low.barClass },
    { key: "moderate", miles: s.moderate_miles, barClass: RISK_META.moderate.barClass },
    { key: "high", miles: s.high_miles, barClass: RISK_META.high.barClass },
    { key: "severe", miles: s.severe_miles, barClass: RISK_META.severe.barClass },
    { key: "no_travel", miles: s.no_travel_miles, barClass: RISK_META.no_travel.barClass },
  ].filter((seg) => seg.miles > 0);

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full text-left p-3.5 rounded-xl border transition-all cursor-pointer ${
        selected
          ? "bg-white border-sky-600 ring-2 ring-sky-600/15 shadow-sm"
          : "bg-white/80 border-stone-200 hover:border-stone-300 hover:bg-white"
      }`}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 flex-wrap">
            {route.is_recommended ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-emerald-700 text-white">
                <CheckCircle2 className="w-3 h-3" />
                Recommended
              </span>
            ) : (
              <span className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium bg-stone-100 text-stone-600 border border-stone-200">
                Option #{route.rank}
              </span>
            )}
            <span
              className={`inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-semibold border ${maxMeta.bgClass} ${maxMeta.textClass} ${maxMeta.borderClass}`}
            >
              Peak: {maxMeta.label}
            </span>
          </div>
          <h3 className="text-sm font-semibold text-stone-900 mt-1.5 truncate" title={route.name}>
            {route.name}
          </h3>
        </div>
      </div>

      <div className="flex items-center gap-4 text-xs text-stone-600 mb-2.5">
        <span className="inline-flex items-center gap-1 font-medium text-stone-800">
          <RouteIcon className="w-3.5 h-3.5 text-stone-400" />
          {route.distance_miles.toFixed(1)} mi
        </span>
        <span className="inline-flex items-center gap-1 font-medium text-stone-800">
          <Clock className="w-3.5 h-3.5 text-stone-400" />
          {formatDuration(route.duration_minutes)}
        </span>
        <span className="font-mono text-[11px] text-stone-500 ml-auto">
          Avg risk {s.average_risk.toFixed(2)}
        </span>
      </div>

      {/* Risk exposure breakdown bar */}
      <div className="h-2 w-full rounded-full overflow-hidden bg-stone-100 flex mb-2.5">
        {segments.map((seg) => (
          <div
            key={seg.key}
            style={{ width: `${(seg.miles / total) * 100}%` }}
            className={seg.barClass}
            title={`${seg.key}: ${seg.miles.toFixed(1)} mi`}
          />
        ))}
      </div>

      <div className="grid grid-cols-3 gap-2 text-[11px] text-stone-600">
        <div className="bg-stone-50 rounded-md px-2 py-1 border border-stone-200/70">
          <span className="text-stone-400 block">No Travel</span>
          <span className={`font-mono font-semibold ${s.no_travel_miles > 0 ? "text-rose-800" : "text-stone-700"}`}>
            {s.no_travel_miles.toFixed(1)} mi
          </span>
        </div>
        <div className="bg-stone-50 rounded-md px-2 py-1 border border-stone-200/70">
          <span className="text-stone-400 block">Severe</span>
          <span className={`font-mono font-semibold ${s.severe_miles > 0 ? "text-red-700" : "text-stone-700"}`}>
            {s.severe_miles.toFixed(1)} mi
          </span>
        </div>
        <div className="bg-stone-50 rounded-md px-2 py-1 border border-stone-200/70">
          <span className="text-stone-400 block">High</span>
          <span className={`font-mono font-semibold ${s.high_miles > 0 ? "text-orange-700" : "text-stone-700"}`}>
            {s.high_miles.toFixed(1)} mi
          </span>
        </div>
      </div>

      {s.has_load_upgrade && (
        <div className="mt-2 flex items-center gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200/80 rounded-md px-2 py-1">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-600" />
          <span>Load weight rule upgraded risk on one or more segments</span>
        </div>
      )}
    </button>
  );
}
