import { Popup } from "react-leaflet";
import { Link } from "react-router-dom";
import { CLASSIFICATION_COLORS, CLASSIFICATION_LABELS } from "../../utils/constants";
import { formatDate, formatSpecies } from "../../utils/formatters";

function SingleIncidentCard({ properties }) {
  const {
    id,
    case_number,
    incident_date,
    classification,
    classification_subtype,
    species,
    activity,
    severity,
    fatal,
    location,
    country,
  } = properties;

  return (
    <div className="text-sm text-slate-100">
      <div className="flex items-center justify-between gap-2 mb-1">
        <span className="font-mono text-xs font-bold text-ocean-cyan">{case_number}</span>
        {fatal && (
          <span className="rounded-full border border-[#e74c3c]/60 bg-[#e74c3c]/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#f87171]">
            Fatal
          </span>
        )}
      </div>

      <div className="text-slate-400 text-xs mb-2">
        {formatDate(incident_date)}
      </div>

      <div className="space-y-1 text-xs">
        <div>
          <span className="font-medium text-slate-400">Location: </span>
          <span className="text-slate-100">{location}, {country}</span>
        </div>
        <div>
          <span className="font-medium text-slate-400">Classification: </span>
          <span className="text-slate-100">{CLASSIFICATION_LABELS[classification] || classification}</span>
          {classification_subtype && (
            <span className="text-slate-400"> ({classification_subtype.replace(/_/g, " ")})</span>
          )}
        </div>
        {species && (
          <div>
            <span className="font-medium text-slate-400">Species: </span>
            <span className="text-slate-100">{formatSpecies(species)}</span>
          </div>
        )}
        {activity && (
          <div>
            <span className="font-medium text-slate-400">Activity: </span>
            <span className="capitalize text-slate-100">{activity}</span>
          </div>
        )}
        {severity && (
          <div>
            <span className="font-medium text-slate-400">Severity: </span>
            <span className="capitalize text-slate-100">{severity.replace(/_/g, " ")}</span>
          </div>
        )}
      </div>

      <Link
        to={`/incidents/${id}`}
        className="mt-2.5 block rounded-lg border border-ocean-border bg-ocean-panel py-1.5 text-center text-xs font-semibold text-ocean-cyan transition-colors hover:border-ocean-cyan/60 hover:bg-ocean-elevated hover:text-white"
      >
        View Full Details &rarr;
      </Link>
    </div>
  );
}

export default function IncidentPopup({ properties, stack }) {
  if (stack && stack.length > 1) {
    const fatalCount = stack.filter((f) => f.properties.fatal).length;
    const sample = stack[0].properties;
    return (
      <Popup maxWidth={340} className="osaf-popup">
        <div className="text-slate-100">
          <div className="flex items-center justify-between gap-2 border-b border-ocean-border pb-2 mb-2">
            <div>
              <p className="font-mono text-xs font-bold text-ocean-cyan">
                {stack.length} INCIDENTS AT THIS COORDINATE
              </p>
              <p className="text-[11px] text-slate-400 truncate max-w-[230px]">
                {sample.location}, {sample.country}
              </p>
            </div>
            {fatalCount > 0 && (
              <span className="rounded-full border border-[#e74c3c]/60 bg-[#e74c3c]/20 px-2 py-0.5 text-[10px] font-semibold text-[#f87171]">
                {fatalCount} fatal
              </span>
            )}
          </div>

          <div className="max-h-56 overflow-y-auto space-y-1.5 pr-1">
            {stack.map((feat) => {
              const p = feat.properties;
              const color = CLASSIFICATION_COLORS[p.classification] || "#60a5fa";
              return (
                <Link
                  key={p.id}
                  to={`/incidents/${p.id}`}
                  className="block rounded-lg border border-ocean-border/70 bg-ocean-panel/80 px-2.5 py-2 transition-colors hover:border-ocean-cyan/60 hover:bg-ocean-elevated"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-ocean-cyan">
                      <span
                        className="h-2 w-2 rounded-full flex-shrink-0"
                        style={{ backgroundColor: color }}
                      />
                      {p.case_number}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {formatDate(p.incident_date)}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-slate-200">
                    <span className="truncate">{p.location}</span>
                    {p.fatal && (
                      <span className="text-[10px] font-semibold uppercase text-[#f87171] flex-shrink-0">
                        Fatal
                      </span>
                    )}
                  </div>
                </Link>
              );
            })}
          </div>
        </div>
      </Popup>
    );
  }

  return (
    <Popup maxWidth={320} className="osaf-popup">
      <SingleIncidentCard properties={properties} />
    </Popup>
  );
}
