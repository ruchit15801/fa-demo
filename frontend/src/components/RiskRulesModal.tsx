import { X } from "lucide-react";

interface RiskRulesModalProps {
  open: boolean;
  onClose: () => void;
}

export function RiskRulesModal({ open, onClose }: RiskRulesModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-stone-950/45 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white border border-stone-200 rounded-2xl max-w-2xl w-full shadow-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-stone-200">
          <h2 className="text-base font-semibold text-stone-900">
            Weather Risk, Load Weight, and Ranking Rules
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-100 cursor-pointer"
            aria-label="Close rules dialog"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-5 text-xs text-stone-700 max-h-[75vh] overflow-y-auto">
          <div>
            <h3 className="text-xs font-semibold text-stone-900 mb-2">
              Checkpoint Weather Thresholds
            </h3>
            <div className="overflow-x-auto border border-stone-200 rounded-lg">
              <table className="w-full text-left border-collapse">
                <thead className="bg-stone-50 text-stone-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">Condition</th>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">Low</th>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">Moderate</th>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">High</th>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">Severe</th>
                    <th className="px-3 py-2 font-semibold border-b border-stone-200">No Travel</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-200 font-mono">
                  <tr>
                    <td className="px-3 py-2 font-sans font-medium text-stone-900">Wind</td>
                    <td className="px-3 py-2">&lt; 25 mph</td>
                    <td className="px-3 py-2">25 to 34 mph</td>
                    <td className="px-3 py-2">35 to 44 mph</td>
                    <td className="px-3 py-2">45 to 54 mph</td>
                    <td className="px-3 py-2">&gt;= 55 mph</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-sans font-medium text-stone-900">Rain</td>
                    <td className="px-3 py-2">&lt; 0.10 in/hr</td>
                    <td className="px-3 py-2">0.10 to 0.25</td>
                    <td className="px-3 py-2">0.25 to 0.50</td>
                    <td className="px-3 py-2">0.50 to 1.00</td>
                    <td className="px-3 py-2">&gt; 1.00 in/hr</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-sans font-medium text-stone-900">Snow</td>
                    <td className="px-3 py-2">&lt; 0.5 in/hr</td>
                    <td className="px-3 py-2">0.5 to 1.0</td>
                    <td className="px-3 py-2">1.0 to 2.0</td>
                    <td className="px-3 py-2">2.0 to 3.0</td>
                    <td className="px-3 py-2">&gt; 3.0 in/hr</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div className="bg-stone-50 border border-stone-200 rounded-lg p-3.5">
              <h3 className="text-xs font-semibold text-stone-900 mb-2">Load Weight Rules</h3>
              <ul className="space-y-1.5 list-disc pl-4 text-stone-700">
                <li>Wind at or above 55 mph triggers No Travel for any load.</li>
                <li>Wind 45 to 54 mph with load over 30,000 lb upgrades risk to No Travel.</li>
                <li>Wind 35 to 44 mph with load over 40,000 lb upgrades risk to Severe.</li>
              </ul>
            </div>

            <div className="bg-stone-50 border border-stone-200 rounded-lg p-3.5">
              <h3 className="text-xs font-semibold text-stone-900 mb-2">
                Route Ranking Priority
              </h3>
              <ol className="space-y-1.5 list-decimal pl-4 text-stone-700">
                <li>Avoid No Travel miles</li>
                <li>Fewest Severe miles</li>
                <li>Fewest High miles</li>
                <li>Lowest distance-weighted average risk</li>
                <li>Shortest travel time</li>
              </ol>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
