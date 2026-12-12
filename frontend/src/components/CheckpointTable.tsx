import { AlertTriangle, CloudRain, CloudSnow, Wind } from "lucide-react";
import type { Checkpoint } from "../types";
import { RISK_META, formatEta } from "../utils/format";

interface CheckpointTableProps {
  checkpoints: Checkpoint[];
  selectedCheckpointIndex: number | null;
  onSelectCheckpoint: (cp: Checkpoint) => void;
}

export function CheckpointTable({
  checkpoints,
  selectedCheckpointIndex,
  onSelectCheckpoint,
}: CheckpointTableProps) {
  return (
    <div className="space-y-2">
      {checkpoints.map((cp) => {
        const meta = RISK_META[cp.risk_level];
        const isSelected = cp.index === selectedCheckpointIndex;

        return (
          <button
            key={cp.index}
            type="button"
            onClick={() => onSelectCheckpoint(cp)}
            className={`w-full text-left rounded-lg border p-2.5 transition-colors cursor-pointer ${
              isSelected
                ? "bg-sky-50/70 border-sky-500"
                : "bg-white border-stone-200 hover:border-stone-300"
            }`}
          >
            <div className="flex items-center justify-between gap-2 mb-1.5">
              <div className="flex items-center gap-2 min-w-0">
                <span className="font-mono text-xs font-semibold text-stone-900">
                  Mile {cp.mile_marker.toFixed(0)}
                </span>
                <span className="text-xs text-stone-500 truncate">{formatEta(cp.eta_iso)}</span>
              </div>
              <span
                className={`px-2 py-0.5 rounded text-[11px] font-semibold border shrink-0 ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
              >
                {meta.label}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-[11px] text-stone-600">
              <div className="flex items-center gap-1">
                <Wind className="w-3.5 h-3.5 text-stone-400 shrink-0" />
                <span className="font-mono">{cp.wind_mph.toFixed(0)} mph</span>
              </div>
              <div className="flex items-center gap-1">
                <CloudRain className="w-3.5 h-3.5 text-stone-400 shrink-0" />
                <span className="font-mono">{cp.rain_in_hr.toFixed(2)} in/h</span>
              </div>
              <div className="flex items-center gap-1">
                <CloudSnow className="w-3.5 h-3.5 text-stone-400 shrink-0" />
                <span className="font-mono">{cp.snow_in_hr.toFixed(2)} in/h</span>
              </div>
            </div>

            {cp.load_rule_applied && (
              <div className="mt-1.5 flex items-start gap-1 text-[11px] text-amber-800">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-600" />
                <span>{cp.load_rule_applied}</span>
              </div>
            )}
          </button>
        );
      })}
    </div>
  );
}
