import {
  BarChart,
  Bar,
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

export default function AttacksByCountry({ data }) {
  if (!data || data.length === 0) return null;

  // API returns countries sorted by count desc, and recharts renders data[0] at
  // the top of a vertical axis. Show the top 10 so every bar gets a label —
  // rendering all 20 in this height makes recharts thin the labels and skip the
  // #1 country (United States), making #2 (Australia) look like #1.
  const chartData = data.slice(0, 10).map((d) => ({
    country: d.country,
    "Non-Fatal": d.count - d.fatal,
    Fatal: d.fatal,
  }));

  return (
    <div className="rounded-xl border border-ocean-border bg-ocean-panel/90 p-5 shadow-lg">
      <h3 className="text-sm font-semibold tracking-tight text-white mb-4">
        Incidents by Country
      </h3>
      <ResponsiveContainer width="100%" height={300}>
        <BarChart data={chartData} layout="vertical">
          <CartesianGrid strokeDasharray="3 3" stroke="#1e3352" horizontal={false} />
          <XAxis type="number" stroke="#94a3b8" fontSize={12} allowDecimals={false} />
          <YAxis
            type="category"
            dataKey="country"
            stroke="#94a3b8"
            fontSize={11}
            width={120}
            interval={0}
          />
          <Tooltip content={<CustomTooltip />} />
          <Legend wrapperStyle={{ fontSize: "12px", color: "#94a3b8" }} />
          <Bar dataKey="Non-Fatal" stackId="a" fill="#60a5fa" />
          <Bar dataKey="Fatal" stackId="a" fill="#e74c3c" radius={[0, 2, 2, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
