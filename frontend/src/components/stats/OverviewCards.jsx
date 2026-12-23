import { formatSpecies } from "../../utils/formatters";

function StatCard({ label, value, sub, color = "text-white", accent = "bg-ocean-cyan" }) {
  return (
    <div className="relative overflow-hidden rounded-xl border border-ocean-border bg-ocean-panel/90 p-5 shadow-lg transition-colors hover:border-ocean-cyan/50">
      <div className={`absolute inset-x-0 top-0 h-[3px] ${accent}`} />
      <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
        {label}
      </p>
      <p className={`text-2xl font-extrabold tracking-tight tabular-nums ${color}`}>
        {value}
      </p>
      {sub && <p className="mt-1 truncate text-xs italic text-slate-400">{sub}</p>}
    </div>
  );
}

export default function OverviewCards({ data }) {
  if (!data) return null;

  return (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
      <StatCard
        label="Total Incidents"
        value={data.total_incidents.toLocaleString()}
        accent="bg-ocean-cyan"
      />
      <StatCard
        label="Fatal Incidents"
        value={data.total_fatal.toLocaleString()}
        color="text-[#f87171]"
        accent="bg-[#e74c3c]"
      />
      <StatCard
        label="Fatality Rate"
        value={`${data.fatality_rate}%`}
        color="text-amber-400"
        accent="bg-amber-400"
      />
      <StatCard
        label="Most Active Country"
        value={data.most_active_country || "—"}
        color="text-ocean-cyan"
        accent="bg-ocean-cyan"
      />
      <StatCard
        label="Most Common Species"
        value={data.most_common_species ? formatSpecies(data.most_common_species) : "—"}
        sub={data.most_common_species}
        color="text-ocean-teal"
        accent="bg-ocean-teal"
      />
      <StatCard
        label="Year Range"
        value={data.year_range || "—"}
        accent="bg-slate-400"
      />
    </div>
  );
}
