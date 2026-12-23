import { CLASSIFICATION_COLORS, CLASSIFICATION_LABELS } from "../../utils/constants";

const HOLLOW_TYPES = new Set(["sighting", "near_miss"]);

function LegendContents() {
  return (
    <>
      <div className="space-y-1.5">
        {Object.entries(CLASSIFICATION_COLORS).map(([key, color]) => {
          const isHollow = HOLLOW_TYPES.has(key);
          return (
            <div key={key} className="flex items-center gap-2 text-xs text-slate-200">
              {isHollow ? (
                <span
                  className="h-3 w-3 flex-shrink-0 rounded-full border-2"
                  style={{
                    borderColor: color,
                    backgroundColor: `${color}28`,
                  }}
                />
              ) : (
                <span
                  className="h-2.5 w-2.5 flex-shrink-0 rounded-full border border-white/80"
                  style={{
                    backgroundColor: color,
                    boxShadow: `0 0 6px ${color}`,
                  }}
                />
              )}
              <span>{CLASSIFICATION_LABELS[key]}</span>
            </div>
          );
        })}
      </div>
      <div className="mt-2.5 flex items-center gap-2 border-t border-ocean-border pt-2.5 text-xs text-slate-200">
        <span className="relative flex h-3.5 w-3.5 flex-shrink-0 items-center justify-center">
          <span className="absolute h-3.5 w-3.5 rounded-full border border-[#e74c3c]/80" />
          <span className="h-2 w-2 rounded-full border border-white bg-[#e74c3c]" />
        </span>
        <span>Fatal (pulsing sonar)</span>
      </div>
    </>
  );
}

export default function MapLegend() {
  return (
    <>
      <div className="absolute bottom-6 right-4 z-[1000] hidden rounded-xl border border-ocean-border bg-ocean-abyss/95 p-3.5 text-white shadow-2xl backdrop-blur-md md:block">
        <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-ocean-cyan/80">
          Classification
        </h4>
        <LegendContents />
      </div>

      <details className="group absolute bottom-5 right-3 z-[1000] rounded-xl border border-ocean-border bg-ocean-abyss/95 text-white shadow-2xl backdrop-blur-md md:hidden">
        <summary className="cursor-pointer list-none px-3.5 py-2 text-xs font-semibold marker:hidden">
          <span className="group-open:hidden">Legend</span>
          <span className="hidden group-open:inline">Hide legend</span>
        </summary>
        <div className="max-h-[55dvh] overflow-y-auto border-t border-ocean-border px-3.5 pb-3 pt-2">
          <LegendContents />
        </div>
      </details>
    </>
  );
}
