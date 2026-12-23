import {
  useOverview,
  useByYear,
  useByCountry,
  useBySpecies,
  useByActivity,
  useFatalityTrends,
} from "../api/useStats";
import OverviewCards from "../components/stats/OverviewCards";
import AttacksByYear from "../components/stats/AttacksByYear";
import AttacksByCountry from "../components/stats/AttacksByCountry";
import AttacksBySpecies from "../components/stats/AttacksBySpecies";
import AttacksByActivity from "../components/stats/AttacksByActivity";
import FatalityTrends from "../components/stats/FatalityTrends";
import { useSEO } from "../utils/useSEO";

export default function StatsPage() {
  useSEO({
    title: "Shark Attack Statistics & Trends",
    description:
      "Shark incident statistics and trends: attacks by year, country, species, and activity, plus fatality rates over time — from the Open Shark Attack File.",
    path: "/stats",
  });
  const overview = useOverview();
  const byYear = useByYear();
  const byCountry = useByCountry();
  const bySpecies = useBySpecies();
  const byActivity = useByActivity();
  const fatalityTrends = useFatalityTrends();

  const anyLoading =
    overview.loading ||
    byYear.loading ||
    byCountry.loading ||
    bySpecies.loading ||
    byActivity.loading ||
    fatalityTrends.loading;

  const anyError = [overview, byYear, byCountry, bySpecies, byActivity, fatalityTrends].find(
    (h) => h.error
  );

  if (anyLoading) {
    return (
      <div className="flex-1 flex items-center justify-center ocean-grid-bg">
        <div className="w-7 h-7 border-2 border-ocean-cyan border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (anyError) {
    return (
      <div className="flex-1 flex items-center justify-center ocean-grid-bg text-red-400">
        <div className="text-center">
          <p>Failed to load statistics</p>
          <p className="text-sm text-gray-500 mt-1">{anyError.error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto ocean-grid-bg text-white">
      <div className="max-w-7xl mx-auto px-4 py-6 sm:px-6 sm:py-8 space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3 border-b border-ocean-border/80 pb-4">
          <div>
            <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-ocean-cyan">
              Global Telemetry · Verified Records
            </p>
            <h1 className="mt-1 text-2xl font-extrabold tracking-tight sm:text-3xl">
              Statistics &amp; Trends
            </h1>
          </div>
          <span className="inline-flex items-center gap-2 rounded-full border border-ocean-border bg-ocean-panel/80 px-3 py-1 font-mono text-xs text-ocean-teal">
            <span className="h-2 w-2 rounded-full bg-ocean-teal" />
            ISAF-Compatible Dataset
          </span>
        </div>

        {/* Overview cards */}
        <OverviewCards data={overview.data} />

        {/* Charts row 1: Year + Fatality Trends */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <AttacksByYear data={byYear.data} />
          <FatalityTrends data={fatalityTrends.data} />
        </div>

        {/* Charts row 2: Country + Species */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <AttacksByCountry data={byCountry.data} />
          <AttacksBySpecies data={bySpecies.data} />
        </div>

        {/* Charts row 3: Activity (full width) */}
        <AttacksByActivity data={byActivity.data} />
      </div>
    </div>
  );
}
