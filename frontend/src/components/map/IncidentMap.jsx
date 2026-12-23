import { useState, useCallback } from "react";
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

        {geojson?.features?.map((feature) => (
          <IncidentMarker key={feature.properties.id} feature={feature} />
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
        <div className="absolute bottom-6 left-4 z-[1000] rounded-xl border border-ocean-border bg-ocean-abyss/95 px-3.5 py-1.5 font-mono text-xs text-ocean-cyan shadow-xl backdrop-blur-md">
          {geojson.features.length.toLocaleString()} incident{geojson.features.length !== 1 ? "s" : ""}
        </div>
      )}
    </div>
  );
}
