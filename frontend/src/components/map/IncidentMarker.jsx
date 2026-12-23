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

function buildStackIcon(count, hasFatal) {
  const color = hasFatal ? "#e74c3c" : "#60a5fa";
  const size = count >= 50 ? 34 : count >= 10 ? 30 : 26;
  const label = count > 99 ? "99+" : String(count);

  return L.divIcon({
    className: "osaf-sonar-icon",
    html: `<div class="osaf-stack-badge${hasFatal ? " has-fatal" : ""}" style="--ping-color:${color};width:${size}px;height:${size}px">${label}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -(size / 2)],
  });
}

export default function IncidentMarker({ feature, stack }) {
  const features = stack && stack.length > 0 ? stack : [feature];
  const primary = features[0];
  const { properties, geometry } = primary;
  const [lon, lat] = geometry.coordinates;
  const isStack = features.length > 1;
  const hasFatal = features.some((f) => Boolean(f.properties.fatal));
  const color = CLASSIFICATION_COLORS[properties.classification] || "#95a5a6";
  const isFatal = Boolean(properties.fatal);
  const isHollow = !isFatal && HOLLOW_TYPES.has(properties.classification);

  const icon = useMemo(
    () =>
      isStack
        ? buildStackIcon(features.length, hasFatal)
        : buildSonarIcon(color, isFatal, isHollow),
    [isStack, features.length, hasFatal, color, isFatal, isHollow]
  );

  return (
    <Marker
      position={[lat, lon]}
      icon={icon}
      zIndexOffset={isStack ? 600 + features.length : isFatal ? 500 : isHollow ? 0 : 200}
    >
      <IncidentPopup properties={properties} stack={isStack ? features : undefined} />
    </Marker>
  );
}
