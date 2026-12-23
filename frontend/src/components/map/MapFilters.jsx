import { useState } from "react";
import {
  CLASSIFICATION_COLORS,
  CLASSIFICATION_LABELS,
  SEVERITY_OPTIONS,
  ACTIVITY_OPTIONS,
} from "../../utils/constants";

export default function MapFilters({ filters, onFilterChange }) {
  const [expanded, setExpanded] = useState(() =>
    typeof window === "undefined" ? true : window.innerWidth >= 768
  );

  const toggleClassification = (key) => {
    const current = filters.classification ? filters.classification.split(",") : [];
    const updated = current.includes(key)
      ? current.filter((c) => c !== key)
      : [...current, key];
    onFilterChange({
      ...filters,
      classification: updated.length > 0 ? updated.join(",") : undefined,
    });
  };

  const activeClassifications = filters.classification
    ? filters.classification.split(",")
    : [];

  return (
    <div className="absolute left-3 top-3 z-[1000] w-[calc(100%-1.5rem)] max-w-72 md:left-4 md:top-4">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between rounded-xl border border-ocean-border bg-ocean-abyss/90 px-3.5 py-2.5 text-left text-sm font-semibold text-white shadow-xl backdrop-blur-md transition-colors hover:border-ocean-cyan/60"
        aria-expanded={expanded}
      >
        <span>Filters</span>
        <span className="text-gray-400">{expanded ? "−" : "+"}</span>
      </button>

      {expanded && (
        <div className="mt-1.5 max-h-[calc(100dvh-8.5rem)] overflow-y-auto overflow-x-hidden rounded-xl border border-ocean-border bg-ocean-abyss/95 p-3.5 text-white shadow-2xl backdrop-blur-md">
          {/* Classification */}
          <div className="mb-3">
            <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80 mb-2">
              Classification
            </h4>
            <div className="space-y-1">
              {Object.entries(CLASSIFICATION_LABELS).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center gap-2 text-xs cursor-pointer hover:bg-ocean-panel rounded-md px-1.5 py-1 transition-colors"
                >
                  <input
                    type="checkbox"
                    checked={
                      activeClassifications.length === 0 ||
                      activeClassifications.includes(key)
                    }
                    onChange={() => toggleClassification(key)}
                    className="rounded border-gray-600 text-blue-500 focus:ring-blue-500 focus:ring-offset-0 bg-gray-700"
                  />
                  <span
                    className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                    style={{ backgroundColor: CLASSIFICATION_COLORS[key] }}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Fatal toggle */}
          <div className="mb-3">
            <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80 mb-2">
              Outcome
            </h4>
            <div className="grid grid-cols-3 gap-1">
              {[
                { value: undefined, label: "All" },
                { value: true, label: "Fatal" },
                { value: false, label: "Non-fatal" },
              ].map((opt) => (
                <button
                  key={String(opt.value)}
                  onClick={() => onFilterChange({ ...filters, fatal: opt.value })}
                  className={`rounded px-2 py-1.5 text-xs ${
                    filters.fatal === opt.value
                      ? "bg-ocean-cyan/20 text-ocean-cyan border border-ocean-cyan/60 font-medium"
                      : "bg-ocean-panel text-slate-300 border border-ocean-border hover:bg-ocean-elevated"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Date range */}
          <div className="mb-3">
            <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80 mb-2">
              Date Range
            </h4>
            <div className="grid grid-cols-3 gap-1 mb-2">
              {(() => {
                const yr = new Date().getFullYear();
                const thisYearFrom = `${yr}-01-01`;
                const fiveYrFrom = `${yr - 4}-01-01`;
                const presets = [
                  { label: "This Yr", from: thisYearFrom },
                  { label: "5 Years", from: fiveYrFrom },
                  { label: "All Time", from: undefined },
                ];
                return presets.map((p) => {
                  const active = filters.date_from === p.from && !filters.date_to;
                  return (
                    <button
                      key={p.label}
                      type="button"
                      onClick={() =>
                        onFilterChange({ ...filters, date_from: p.from, date_to: undefined })
                      }
                      className={`rounded px-2 py-1.5 text-[11px] transition-colors ${
                        active
                          ? "bg-ocean-cyan/20 text-ocean-cyan border border-ocean-cyan/60 font-semibold"
                          : "bg-ocean-panel text-slate-300 border border-ocean-border hover:bg-ocean-elevated"
                      }`}
                    >
                      {p.label}
                    </button>
                  );
                });
              })()}
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              <input
                type="date"
                value={filters.date_from || ""}
                onChange={(e) =>
                  onFilterChange({ ...filters, date_from: e.target.value || undefined })
                }
                aria-label="Start date"
                className="min-w-0 w-full rounded-lg border border-ocean-border bg-ocean-panel px-2.5 py-1.5 text-xs text-white focus:border-ocean-cyan"
              />
              <input
                type="date"
                value={filters.date_to || ""}
                onChange={(e) =>
                  onFilterChange({ ...filters, date_to: e.target.value || undefined })
                }
                aria-label="End date"
                className="min-w-0 w-full rounded-lg border border-ocean-border bg-ocean-panel px-2.5 py-1.5 text-xs text-white focus:border-ocean-cyan"
              />
            </div>
          </div>

          {/* Severity */}
          <div className="mb-3">
            <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80 mb-2">
              Severity
            </h4>
            <select
              value={filters.severity || ""}
              onChange={(e) =>
                onFilterChange({ ...filters, severity: e.target.value || undefined })
              }
              className="bg-ocean-panel text-white text-xs rounded-lg px-2.5 py-1.5 w-full border border-ocean-border focus:border-ocean-cyan"
            >
              <option value="">All severities</option>
              {SEVERITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Activity */}
          <div className="mb-3">
            <h4 className="text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80 mb-2">
              Activity
            </h4>
            <select
              value={filters.activity || ""}
              onChange={(e) =>
                onFilterChange({ ...filters, activity: e.target.value || undefined })
              }
              className="bg-ocean-panel text-white text-xs rounded-lg px-2.5 py-1.5 w-full border border-ocean-border focus:border-ocean-cyan"
            >
              <option value="">All activities</option>
              {ACTIVITY_OPTIONS.map((act) => (
                <option key={act} value={act}>
                  {act.charAt(0).toUpperCase() + act.slice(1)}
                </option>
              ))}
            </select>
          </div>

          {/* Clear filters */}
          <button
            type="button"
            onClick={() => onFilterChange({ date_from: `${new Date().getFullYear()}-01-01` })}
            className="w-full rounded-lg border border-ocean-border bg-ocean-panel/60 py-2 text-center text-xs font-medium text-slate-300 transition-colors hover:border-ocean-cyan/60 hover:bg-ocean-elevated hover:text-white"
          >
            Reset to this year
          </button>
        </div>
      )}
    </div>
  );
}
