import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-ocean-abyss border border-ocean-border rounded-lg px-3 py-2 text-xs shadow-xl">
      <p className="text-gray-300 font-semibold mb-1">{label}</p>
      {payload.map((entry) => (
        <p key={entry.name} style={{ color: entry.color }}>
          {entry.name}: {entry.value}
        </p>
      ))}
    </div>
  );
};

export default function FatalityTrends({ data }) {
  if (!data || data.length === 0) return null;

  const chartData = data.map((d) => ({
    year: d.year,
    Fatal: d.fatal,
    "Non-Fatal": d.non_fatal,
  }));

  return (
    <div className="rounded-xl border border-ocean-border bg-ocean-panel/90 p-5 shadow-lg">
      <h3 className="text-sm font-semibold tracking-tight text-white mb-4">
        Fatality Trends
      </h3>
      <ResponsiveContainer width="100%" height={300}>
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id="colorFatal" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#e74c3c" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#e74c3c" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="colorNonFatal" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#60a5fa" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#60a5fa" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e3352" />
          <XAxis dataKey="year" stroke="#94a3b8" fontSize={12} />
          <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
          <Tooltip content={<CustomTooltip />} />
          <Legend wrapperStyle={{ fontSize: "12px", color: "#94a3b8" }} />
          <Area
            type="monotone"
            dataKey="Non-Fatal"
            stroke="#60a5fa"
            fill="url(#colorNonFatal)"
            strokeWidth={2}
          />
          <Area
            type="monotone"
            dataKey="Fatal"
            stroke="#e74c3c"
            fill="url(#colorFatal)"
            strokeWidth={2}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
