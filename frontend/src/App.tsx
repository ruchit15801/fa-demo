import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowUpDown,
  Info,
  Loader2,
  Map as MapIcon,
  Navigation,
  Scale,
  Truck,
} from "lucide-react";
import { analyzeRoutes } from "./api";
import { CheckpointTable } from "./components/CheckpointTable";
import { LocationInput } from "./components/LocationInput";
import { RiskRulesModal } from "./components/RiskRulesModal";
import { RouteCard } from "./components/RouteCard";
import { RouteMap } from "./components/RouteMap";
import type { AnalyzeResponse, Checkpoint, LocationOption } from "./types";
import { SAMPLE_TRIPS, getDefaultDepartureLocal } from "./utils/format";

export function App() {
  const [originText, setOriginText] = useState(SAMPLE_TRIPS[0].origin.label);
  const [originLoc, setOriginLoc] = useState<LocationOption | null>(SAMPLE_TRIPS[0].origin);

  const [destText, setDestText] = useState(SAMPLE_TRIPS[0].destination.label);
  const [destLoc, setDestLoc] = useState<LocationOption | null>(SAMPLE_TRIPS[0].destination);

  const [departureLocal, setDepartureLocal] = useState(getDefaultDepartureLocal);
  const [loadWeight, setLoadWeight] = useState<string>(String(SAMPLE_TRIPS[0].weight));
  const [sampleInterval, setSampleInterval] = useState<10 | 25 | 50>(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);

  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [selectedCheckpoint, setSelectedCheckpoint] = useState<Checkpoint | null>(null);
  const [activeTab, setActiveTab] = useState<"routes" | "checkpoints">("routes");
  const [mobileView, setMobileView] = useState<"planner" | "map">("planner");
  const [rulesOpen, setRulesOpen] = useState(false);

  const selectedRoute = useMemo(
    () => analysis?.routes.find((r) => r.id === selectedRouteId) ?? analysis?.routes[0] ?? null,
    [analysis, selectedRouteId]
  );

  const handleSwapLocations = () => {
    setOriginText(destText);
    setOriginLoc(destLoc);
    setDestText(originText);
    setDestLoc(originLoc);
  };

  const applySampleTrip = (sample: (typeof SAMPLE_TRIPS)[number]) => {
    setOriginText(sample.origin.label);
    setOriginLoc(sample.origin);
    setDestText(sample.destination.label);
    setDestLoc(sample.destination);
    setLoadWeight(String(sample.weight));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const parsedWeight = Number(loadWeight);
    if (!Number.isFinite(parsedWeight) || parsedWeight < 0 || parsedWeight > 200000) {
      setError("Enter a valid load weight between 0 and 200,000 lb.");
      return;
    }

    const departureDate = new Date(departureLocal);
    if (Number.isNaN(departureDate.getTime())) {
      setError("Choose a valid departure date and time.");
      return;
    }

    setLoading(true);
    try {
      const result = await analyzeRoutes({
        origin: originLoc ?? originText,
        destination: destLoc ?? destText,
        departure_time: departureDate.toISOString(),
        load_weight_lbs: parsedWeight,
        sample_interval_miles: sampleInterval,
      });
      setAnalysis(result);
      setSelectedRouteId(result.recommended_route_id);
      setSelectedCheckpoint(null);
      setActiveTab("routes");
      setMobileView("map");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to evaluate routes.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="h-dvh flex flex-col bg-stone-100 text-stone-900 overflow-hidden">
      {/* Header */}
      <header className="h-14 bg-white border-b border-stone-200 px-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-sky-700 text-white flex items-center justify-center">
            <Truck className="w-4 h-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-stone-900 leading-tight">
              Spotter Weather Routing
            </h1>
            <p className="text-[11px] text-stone-500 hidden sm:block">
              ETA weather checkpoints, load wind limits, and 48h corridor forecast
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex lg:hidden rounded-lg border border-stone-200 bg-stone-100 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setMobileView("planner")}
              className={`px-2.5 py-1 rounded-md font-medium cursor-pointer ${
                mobileView === "planner" ? "bg-white text-stone-900 shadow-xs" : "text-stone-600"
              }`}
            >
              Planner
            </button>
            <button
              type="button"
              onClick={() => setMobileView("map")}
              className={`px-2.5 py-1 rounded-md font-medium inline-flex items-center gap-1 cursor-pointer ${
                mobileView === "map" ? "bg-white text-stone-900 shadow-xs" : "text-stone-600"
              }`}
            >
              <MapIcon className="w-3.5 h-3.5" />
              Map
            </button>
          </div>

          <button
            type="button"
            onClick={() => setRulesOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-stone-200 text-xs font-medium text-stone-700 hover:bg-stone-50 cursor-pointer"
          >
            <Info className="w-3.5 h-3.5 text-stone-500" />
            <span className="hidden sm:inline">Risk Rules</span>
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="flex-1 flex min-h-0">
        {/* Left Dispatch Panel */}
        <aside
          className={`w-full lg:w-[440px] xl:w-[470px] bg-stone-50 border-r border-stone-200 flex-col min-h-0 shrink-0 overflow-x-hidden ${
            mobileView === "planner" ? "flex" : "hidden lg:flex"
          }`}
        >
          <div className="flex-1 overflow-y-auto thin-scroll p-4 space-y-4">
            <form
              onSubmit={handleSubmit}
              className="bg-white border border-stone-200 rounded-xl p-4 shadow-2xs space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-stone-800">Trip Parameters</span>
                <div className="flex items-center gap-1 flex-wrap justify-end">
                  {SAMPLE_TRIPS.map((sample) => (
                    <button
                      key={sample.name}
                      type="button"
                      onClick={() => applySampleTrip(sample)}
                      className="text-[11px] px-2 py-0.5 rounded bg-stone-100 hover:bg-stone-200 text-stone-600 transition-colors cursor-pointer"
                    >
                      {sample.name.split(" to ")[0]}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2.5 relative">
                <LocationInput
                  id="origin-input"
                  label="Origin"
                  placeholder="City, state or address"
                  value={originText}
                  onTextChange={(txt) => {
                    setOriginText(txt);
                    setOriginLoc(null);
                  }}
                  onSelectLocation={(loc) => {
                    setOriginText(loc.label);
                    setOriginLoc(loc);
                  }}
                  accentColor="emerald"
                />

                <div className="flex justify-end -my-1">
                  <button
                    type="button"
                    onClick={handleSwapLocations}
                    className="inline-flex items-center gap-1 text-[11px] text-stone-500 hover:text-stone-800 px-2 py-0.5 rounded hover:bg-stone-100 cursor-pointer"
                    title="Swap origin and destination"
                  >
                    <ArrowUpDown className="w-3 h-3" />
                    Swap
                  </button>
                </div>

                <LocationInput
                  id="dest-input"
                  label="Destination"
                  placeholder="City, state or address"
                  value={destText}
                  onTextChange={(txt) => {
                    setDestText(txt);
                    setDestLoc(null);
                  }}
                  onSelectLocation={(loc) => {
                    setDestText(loc.label);
                    setDestLoc(loc);
                  }}
                  accentColor="rose"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <label
                    htmlFor="departure-input"
                    className="block text-xs font-medium text-stone-600 mb-1"
                  >
                    Departure
                  </label>
                  <input
                    id="departure-input"
                    type="datetime-local"
                    value={departureLocal}
                    onChange={(e) => setDepartureLocal(e.target.value)}
                    required
                    className="w-full px-2.5 py-2 text-xs bg-white border border-stone-300 rounded-lg text-stone-900 focus:outline-none focus:ring-2 focus:ring-sky-600/20 focus:border-sky-600"
                  />
                </div>

                <div>
                  <label
                    htmlFor="weight-input"
                    className="block text-xs font-medium text-stone-600 mb-1"
                  >
                    Load Weight (lb)
                  </label>
                  <div className="relative">
                    <Scale className="w-3.5 h-3.5 text-stone-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      id="weight-input"
                      type="number"
                      min={0}
                      max={200000}
                      step={500}
                      value={loadWeight}
                      onChange={(e) => setLoadWeight(e.target.value)}
                      required
                      className="w-full pl-8 pr-2.5 py-2 text-xs font-mono bg-white border border-stone-300 rounded-lg text-stone-900 focus:outline-none focus:ring-2 focus:ring-sky-600/20 focus:border-sky-600"
                    />
                  </div>
                </div>
              </div>

              <div>
                <span className="block text-xs font-medium text-stone-600 mb-1">
                  Weather Sample Interval
                </span>
                <div className="grid grid-cols-3 gap-1.5 bg-stone-100 p-1 rounded-lg border border-stone-200">
                  {([10, 25, 50] as const).map((miles) => (
                    <button
                      key={miles}
                      type="button"
                      onClick={() => setSampleInterval(miles)}
                      className={`py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                        sampleInterval === miles
                          ? "bg-white text-stone-900 shadow-xs"
                          : "text-stone-600 hover:text-stone-900"
                      }`}
                    >
                      Every {miles} mi
                    </button>
                  ))}
                </div>
              </div>

              {error && (
                <div className="flex items-start gap-2 text-xs text-red-800 bg-red-50 border border-red-200 rounded-lg p-2.5 min-w-0">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
                  <span className="min-w-0 break-words leading-relaxed">{error}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-lg bg-sky-700 hover:bg-sky-800 disabled:bg-sky-400 text-white text-sm font-medium inline-flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Evaluating 3 routes and weather...
                  </>
                ) : (
                  <>
                    <Navigation className="w-4 h-4" />
                    Find Safest Route
                  </>
                )}
              </button>
            </form>

            {analysis ? (
              <div className="space-y-3">
                <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3 text-xs text-emerald-950">
                  <div className="font-semibold mb-0.5">Route Recommendation</div>
                  <p className="text-emerald-900 leading-relaxed">
                    {analysis.recommendation_reason}
                  </p>
                </div>

                <div className="flex items-center gap-1 border-b border-stone-200">
                  <button
                    type="button"
                    onClick={() => setActiveTab("routes")}
                    className={`px-3 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer ${
                      activeTab === "routes"
                        ? "border-sky-700 text-sky-800"
                        : "border-transparent text-stone-500 hover:text-stone-800"
                    }`}
                  >
                    Route Options ({analysis.routes.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveTab("checkpoints")}
                    className={`px-3 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer ${
                      activeTab === "checkpoints"
                        ? "border-sky-700 text-sky-800"
                        : "border-transparent text-stone-500 hover:text-stone-800"
                    }`}
                  >
                    Checkpoints ({selectedRoute?.checkpoints.length ?? 0})
                  </button>
                </div>

                {activeTab === "routes" ? (
                  <div className="space-y-2.5">
                    {analysis.routes.map((route) => (
                      <RouteCard
                        key={route.id}
                        route={route}
                        selected={route.id === selectedRoute?.id}
                        onSelect={() => {
                          setSelectedRouteId(route.id);
                          setSelectedCheckpoint(null);
                        }}
                      />
                    ))}
                  </div>
                ) : selectedRoute ? (
                  <CheckpointTable
                    checkpoints={selectedRoute.checkpoints}
                    selectedCheckpointIndex={selectedCheckpoint?.index ?? null}
                    onSelectCheckpoint={(cp) => {
                      setSelectedCheckpoint(cp);
                      setMobileView("map");
                    }}
                  />
                ) : null}
              </div>
            ) : (
              <div className="bg-white border border-stone-200 rounded-xl p-4 text-xs text-stone-600 leading-relaxed">
                <div className="font-semibold text-stone-800 mb-1">
                  How this planner evaluates a trip
                </div>
                <p>
                  Enter an origin, destination, departure time, and load weight to generate three
                  driving routes. Each route is sampled every 10, 25, or 50 miles at the truck's
                  estimated arrival time, scored against wind, rain, snow, and load rules, and
                  mapped alongside a 48 hour corridor weather forecast.
                </p>
              </div>
            )}
          </div>
        </aside>

        {/* Right Map Workspace */}
        <main
          className={`flex-1 min-w-0 relative ${
            mobileView === "map" ? "block" : "hidden lg:block"
          }`}
        >
          <RouteMap
            analysis={analysis}
            selectedRouteId={selectedRoute?.id ?? null}
            onSelectRoute={(id) => {
              setSelectedRouteId(id);
              setSelectedCheckpoint(null);
            }}
            selectedCheckpoint={selectedCheckpoint}
            onSelectCheckpoint={setSelectedCheckpoint}
          />
        </main>
      </div>

      <RiskRulesModal open={rulesOpen} onClose={() => setRulesOpen(false)} />
    </div>
  );
}

export default App;
