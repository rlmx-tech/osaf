import { useMemo } from "react";
import L from "leaflet";
import { Marker } from "react-leaflet";
import { CLASSIFICATION_COLORS } from "../../utils/constants";
import IncidentPopup from "./IncidentPopup";

const HOLLOW_TYPES = new Set(["sighting", "near_miss"]);

function buildSonarIcon(color, isFatal, isHollow) {
  const safeColor = /^#[0-9a-fA-F]{3,8}$/.test(color) ? color : "#60a5fa";
  const inner = isHollow
    ? `<span class="osaf-sonar-ring"></span>`
    : `<span class="osaf-sonar-halo"></span>${
        isFatal ? `<span class="osaf-sonar-pulse"></span>` : ""
      }<span class="osaf-sonar-core"></span>`;

  return L.divIcon({
    className: "osaf-sonar-icon",
    html: `<div class="osaf-sonar-wrap${isFatal ? " is-fatal" : ""}" style="--ping-color:${safeColor}">${inner}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    popupAnchor: [0, -10],
  });
}

export default function IncidentMarker({ feature }) {
  const { properties, geometry } = feature;
  const [lon, lat] = geometry.coordinates;
  const color = CLASSIFICATION_COLORS[properties.classification] || "#95a5a6";
  const isFatal = Boolean(properties.fatal);
  const isHollow = !isFatal && HOLLOW_TYPES.has(properties.classification);

  const icon = useMemo(
    () => buildSonarIcon(color, isFatal, isHollow),
    [color, isFatal, isHollow]
  );

  return (
    <Marker
      position={[lat, lon]}
      icon={icon}
      zIndexOffset={isFatal ? 500 : isHollow ? 0 : 200}
    >
      <IncidentPopup properties={properties} />
    </Marker>
  );
}
