import { useState, useCallback, useMemo } from "react";
import { MapContainer, TileLayer, ZoomControl, useMapEvents } from "react-leaflet";
import { useMapData } from "../../api/useMap";
import IncidentMarker from "./IncidentMarker";
import MapLegend from "./MapLegend";
import MapFilters from "./MapFilters";

import "leaflet/dist/leaflet.css";

const DEFAULT_CENTER = [20, 0];
const DEFAULT_ZOOM = 2;
const MAP_THEME_KEY = "osaf_map_theme";

// Persist map viewport across navigation (survives unmount, not page refresh)
let savedCenter = null;
let savedZoom = null;

function MapViewTracker() {
  useMapEvents({
    moveend(e) {
      const map = e.target;
      const c = map.getCenter();
      savedCenter = [c.lat, c.lng];
      savedZoom = map.getZoom();
    },
    zoomend(e) {
      const map = e.target;
      const c = map.getCenter();
      savedCenter = [c.lat, c.lng];
      savedZoom = map.getZoom();
    },
  });
  return null;
}

export default function IncidentMap() {
  const [filters, setFilters] = useState({
    date_from: `${new Date().getFullYear()}-01-01`,
  });
  const [darkOcean, setDarkOcean] = useState(() => {
    try {
      const saved = window.localStorage.getItem(MAP_THEME_KEY);
      return saved ? saved === "dark" : true;
    } catch {
      return true;
    }
  });

  const { geojson, loading, error } = useMapData(filters);

  // Group incidents sharing identical rounded coordinates so hotspots show stack count badges
  const groupedMarkers = useMemo(() => {
    const feats = geojson?.features || [];
    const buckets = new Map();
    for (const feat of feats) {
      const coords = feat?.geometry?.coordinates;
      if (!coords || coords.length < 2) continue;
      const key = `${Number(coords[0]).toFixed(2)},${Number(coords[1]).toFixed(2)}`;
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(feat);
    }
    return Array.from(buckets.entries());
  }, [geojson]);

  const rangeLabel = useMemo(() => {
    const yr = new Date().getFullYear();
    if (!filters.date_from && !filters.date_to) return "All Time";
    if (filters.date_from === `${yr}-01-01` && !filters.date_to) return String(yr);
    if (filters.date_from && !filters.date_to) return `Since ${filters.date_from.slice(0, 4)}`;
    return "Filtered";
  }, [filters.date_from, filters.date_to]);

  const handleFilterChange = useCallback((newFilters) => {
    setFilters(newFilters);
  }, []);

  const toggleMapTheme = useCallback(() => {
    setDarkOcean((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(MAP_THEME_KEY, next ? "dark" : "light");
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  return (
    <div className={`relative w-full h-full ${darkOcean ? "osaf-map-dark" : ""}`}>
      <MapContainer
        center={savedCenter || DEFAULT_CENTER}
        zoom={savedZoom ?? DEFAULT_ZOOM}
        minZoom={2}
        maxZoom={18}
        zoomControl={false}
        className="w-full h-full"
        style={{ background: darkOcean ? "#070d18" : "#aad3df" }}
        worldCopyJump={true}
      >
        <MapViewTracker />
        <ZoomControl position="topright" />
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {groupedMarkers.map(([key, stack]) => (
          <IncidentMarker key={key} feature={stack[0]} stack={stack} />
        ))}
      </MapContainer>

      <MapFilters filters={filters} onFilterChange={handleFilterChange} />
      <MapLegend />

      {/* Dark Ocean / Classic Map toggle */}
      <button
        type="button"
        onClick={toggleMapTheme}
        className="absolute right-14 top-3 z-[1000] inline-flex items-center gap-2 rounded-xl border border-ocean-border bg-ocean-abyss/95 px-3 py-2 text-xs font-semibold text-slate-200 shadow-xl backdrop-blur-md transition-colors hover:border-ocean-cyan/70 hover:text-white md:top-4"
        title={darkOcean ? "Switch to Classic Light Map" : "Switch to Dark Ocean Mode"}
        aria-pressed={darkOcean}
      >
        <span
          className={`h-2 w-2 rounded-full ${
            darkOcean ? "bg-ocean-cyan shadow-[0_0_8px_#60a5fa]" : "bg-amber-400"
          }`}
        />
        <span>{darkOcean ? "Dark Ocean" : "Classic Map"}</span>
      </button>

      {loading && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-[1000] rounded-full border border-ocean-border bg-ocean-abyss/95 px-3.5 py-1.5 font-mono text-xs text-ocean-cyan shadow-xl backdrop-blur-md">
          Loading incidents...
        </div>
      )}

      {error && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-[1000] rounded-full border border-[#e74c3c]/60 bg-ocean-abyss/95 px-3.5 py-1.5 text-xs text-[#f87171] shadow-xl backdrop-blur-md">
          Error: {error}
        </div>
      )}

      {geojson && (
        <div className="absolute bottom-5 left-1/2 -translate-x-1/2 z-[1000] flex items-center gap-2 whitespace-nowrap rounded-full border border-ocean-border bg-ocean-abyss/95 px-4 py-1.5 font-mono text-xs text-ocean-cyan shadow-xl backdrop-blur-md">
          <span>
            {geojson.features.length.toLocaleString()} incident{geojson.features.length !== 1 ? "s" : ""} · {rangeLabel}
          </span>
          {filters.date_from && (
            <button
              type="button"
              onClick={() => handleFilterChange({ ...filters, date_from: undefined, date_to: undefined })}
              className="rounded border border-ocean-border bg-ocean-panel px-2 py-0.5 text-[11px] text-slate-200 hover:border-ocean-cyan hover:text-white"
            >
              All Time
            </button>
          )}
        </div>
      )}
    </div>
  );
}
