import { CLASSIFICATION_COLORS, CLASSIFICATION_LABELS } from "../../utils/constants";

function LegendContents() {
  return (
    <>
      <div className="space-y-1">
        {Object.entries(CLASSIFICATION_COLORS).map(([key, color]) => (
          <div key={key} className="flex items-center gap-2 text-xs">
            <span
              className="h-3 w-3 flex-shrink-0 rounded-full border border-gray-600"
              style={{ backgroundColor: color }}
            />
            <span>{CLASSIFICATION_LABELS[key]}</span>
          </div>
        ))}
      </div>
      <div className="mt-2 flex items-center gap-2 border-t border-ocean-border pt-2 text-xs text-slate-300">
        <span className="h-3 w-3 flex-shrink-0 rounded-full border-2 border-ocean-abyss bg-[#e74c3c]" />
        <span>Fatal (bold ring)</span>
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
