import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { CLASSIFICATION_COLORS, CLASSIFICATION_LABELS } from "../utils/constants";
import client from "../api/client";
import { useSEO } from "../utils/useSEO";

export default function AboutPage() {
  useSEO({
    title: "About",
    description:
      "About the Open Shark Attack File (OSAF): an open-source, community-driven shark incident database and a transparent alternative to restricted academic shark attack files.",
    path: "/about",
  });
  const [stats, setStats] = useState(null);

  useEffect(() => {
    client
      .get("/stats/overview")
      .then((res) => setStats(res.data?.data || res.data))
      .catch(() => {});
  }, []);

  return (
    <div className="flex-1 overflow-y-auto ocean-grid-bg text-white">
      <div className="max-w-4xl mx-auto px-4 py-8 sm:px-6 sm:py-10">
        {/* Hero */}
        <div className="mb-10 rounded-2xl border border-ocean-border bg-ocean-panel/90 p-6 sm:p-8 shadow-xl">
          <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-ocean-cyan mb-2">
            Open Ocean Data · Verified Global Records
          </p>
          <h1 className="text-3xl font-extrabold tracking-tight mb-3 sm:text-4xl">
            About OSAF
          </h1>
          <p className="text-base text-slate-300 leading-relaxed sm:text-lg">
            The <strong>Open Shark Attack File</strong> is an open-source, community-driven
            shark incident database. It provides transparent, publicly accessible records of
            shark-human interactions worldwide — an open alternative to restricted academic
            databases.
          </p>
          <div className="mt-5 flex flex-wrap gap-2.5">
            <Link
              to="/"
              className="rounded-lg bg-ocean-cyan/20 border border-ocean-cyan/60 px-4 py-2 text-xs font-semibold text-ocean-cyan transition-colors hover:bg-ocean-cyan/30"
            >
              Explore Interactive Map
            </Link>
            <Link
              to="/stats"
              className="rounded-lg bg-ocean-elevated border border-ocean-border px-4 py-2 text-xs font-semibold text-slate-200 transition-colors hover:border-ocean-cyan/60 hover:text-white"
            >
              View Global Statistics
            </Link>
            <a
              href="https://www.youtube.com/@OpenSourceAttackFile"
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-lg bg-[#e74c3c]/15 border border-[#e74c3c]/60 px-4 py-2 text-xs font-semibold text-[#f87171] transition-colors hover:bg-[#e74c3c]/25"
            >
              Watch on YouTube &rarr;
            </a>
          </div>
        </div>

        {/* Live stats bar */}
        {stats && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-10">
            {[
              { label: "Total Incidents", value: stats.total_incidents?.toLocaleString(), color: "text-white" },
              { label: "Fatal Incidents", value: stats.total_fatal?.toLocaleString(), color: "text-[#f87171]" },
              { label: "Year Range", value: stats.year_range, color: "text-ocean-cyan" },
              { label: "Fatality Rate", value: stats.fatality_rate ? `${stats.fatality_rate}%` : "—", color: "text-amber-400" },
            ].map((s) => (
              <div key={s.label} className="rounded-xl border border-ocean-border bg-ocean-panel/90 p-4 text-center shadow-md">
                <div className={`text-2xl font-extrabold tabular-nums ${s.color}`}>{s.value || "—"}</div>
                <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400 mt-1">{s.label}</div>
              </div>
            ))}
          </div>
        )}

        {/* Why OSAF */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-4">Why OSAF?</h2>
          <div className="grid sm:grid-cols-2 gap-4">
            {[
              {
                title: "Open Data",
                desc: "Verified, data-minimized incident records are public without academic or institutional gatekeeping.",
              },
              {
                title: "Community-Driven",
                desc: "Anyone can submit incidents. Verified contributors auto-publish; public submissions go through admin review.",
              },
              {
                title: "Faster Coverage",
                desc: "Automated collectors monitor news, social media, and tracking sites for rapid documentation of new incidents.",
              },
              {
                title: "Open Source",
                desc: "The entire codebase, methodology, and dataset are transparent and available for review and contribution.",
              },
            ].map((item) => (
              <div key={item.title} className="rounded-xl border border-ocean-border bg-ocean-panel/85 p-5 shadow-md">
                <h3 className="font-semibold text-ocean-cyan mb-1.5">{item.title}</h3>
                <p className="text-sm text-slate-300 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Classification System */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">Classification System</h2>
          <p className="text-gray-400 mb-4">
            OSAF uses a classification methodology based on the system developed by the
            International Shark Attack File (ISAF) at the Florida Museum of Natural History.
            Classifications describe shark behavior in response to varying stimuli. They do
            not diminish the experiences of victims.
          </p>
          <div className="grid sm:grid-cols-2 gap-2">
            {[
              { key: "unprovoked", desc: "Bite on a live human with no provocation in the shark's natural habitat" },
              { key: "provoked", desc: "Human initiated interaction — touching, feeding, unhooking, spearfishing nearby" },
              { key: "boat_bite", desc: "Bite on a vessel of any size, from kayak to yacht" },
              { key: "scavenge", desc: "Feeding on a body after the person died from unrelated causes" },
              { key: "sighting", desc: "Shark spotted near humans but no physical contact" },
              { key: "near_miss", desc: "Shark approached closely but did not bite" },
              { key: "equipment_bite", desc: "Shark bites surfboard, fishing gear, etc. — not the person" },
              { key: "not_confirmed", desc: "Shark involvement unclear or unverified" },
            ].map((c) => (
              <div key={c.key} className="flex items-start gap-2.5 rounded-xl border border-ocean-border/80 bg-ocean-panel/75 px-3.5 py-2.5">
                <span
                  className="w-3 h-3 rounded-full flex-shrink-0 mt-1"
                  style={{ backgroundColor: CLASSIFICATION_COLORS[c.key] }}
                />
                <div>
                  <span className="text-sm font-semibold text-white">{CLASSIFICATION_LABELS[c.key]}</span>
                  <p className="text-xs text-slate-400 mt-0.5">{c.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Data Sources */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">Data Sources</h2>
          <p className="text-gray-400 mb-4">
            OSAF aggregates data from multiple verified sources to build a comprehensive record.
          </p>
          <div className="space-y-2">
            {[
              {
                name: "Global Shark Attack File (GSAF)",
                desc: "Primary historical dataset maintained by the Shark Research Institute. Covers incidents from 1900 to present.",
                type: "Historical database",
              },
              {
                name: "News Media (Google News RSS)",
                desc: "Automated monitoring of global news for shark incident reports across multiple regions and languages.",
                type: "Automated collector",
              },
              {
                name: "Tracking Sharks",
                desc: "The fastest public aggregator of shark incidents worldwide, cited by BBC, USA Today, and other major outlets.",
                type: "Automated collector",
              },
              {
                name: "YouTube Channels",
                desc: "Drone footage and incident analysis from TheMalibuArtist, DroneSharkApp, SharkBytes, SharksHappen, and others.",
                type: "Automated collector",
              },
              {
                name: "Hawaii DLNR Shark Incidents List",
                desc: "Official incident reports published by the Hawaii Department of Land and Natural Resources.",
                type: "Official agency",
              },
              {
                name: "Community Submissions",
                desc: "Public submissions verified by OSAF administrators before publication.",
                type: "User-contributed",
              },
            ].map((s) => (
              <div key={s.name} className="rounded-xl border border-ocean-border/80 bg-ocean-panel/85 px-4 py-3.5 flex items-start justify-between gap-4">
                <div>
                  <span className="font-semibold text-sm text-white">{s.name}</span>
                  <p className="text-xs text-slate-400 mt-0.5">{s.desc}</p>
                </div>
                <span className="font-mono text-[11px] text-ocean-cyan bg-ocean-elevated border border-ocean-border px-2.5 py-0.5 rounded-full flex-shrink-0">
                  {s.type}
                </span>
              </div>
            ))}
          </div>
        </section>

        {/* How to Contribute */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">How to Contribute</h2>
          <div className="rounded-xl border border-ocean-border bg-ocean-panel/85 p-5 shadow-md">
            <ol className="space-y-3 text-sm text-gray-300">
              <li className="flex gap-3">
                <span className="bg-blue-600 text-white w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0">1</span>
                <span><Link to="/login" className="text-blue-400 hover:underline">Create an account</Link> or sign in to OSAF.</span>
              </li>
              <li className="flex gap-3">
                <span className="bg-blue-600 text-white w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0">2</span>
                <span><Link to="/submit" className="text-blue-400 hover:underline">Submit an incident</Link> with location, date, classification, and at least one source URL.</span>
              </li>
              <li className="flex gap-3">
                <span className="bg-blue-600 text-white w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0">3</span>
                <span>An admin reviews your submission and approves, requests changes, or rejects it.</span>
              </li>
              <li className="flex gap-3">
                <span className="bg-blue-600 text-white w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0">4</span>
                <span>Once approved, the incident goes live with an OSAF case number (e.g., OSAF-2026-0042).</span>
              </li>
            </ol>
            <p className="text-xs text-gray-500 mt-4">
              Trusted contributors can be promoted to <strong>Verified Contributor</strong> status,
              which allows direct publishing without admin review.
            </p>
          </div>
        </section>

        {/* Contact */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">Privacy & Corrections</h2>
          <div className="space-y-3 text-gray-400 text-sm leading-relaxed">
            <p>
              Public records are limited to verified incidents and are data-minimized.
              Victim names, exact ages, narrative injury details, internal source notes,
              and submission metadata are not published. Map coordinates are rounded.
            </p>
            <p>
              To request a correction or removal, email{" "}
              <a href="mailto:contact@osaf.net" className="text-blue-400 hover:underline">
                contact@osaf.net
              </a>{" "}
              with the case number and supporting information. Requests involving minors
              or personal safety are prioritized.
            </p>
          </div>
        </section>

        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">Contact</h2>
          <p className="text-gray-400 text-sm">
            Questions, corrections, or partnership inquiries:{" "}
            <a href="mailto:contact@osaf.net" className="text-blue-400 hover:underline">
              contact@osaf.net
            </a>
          </p>
        </section>

        {/* Inspiration */}
        <section className="mb-10">
          <h2 className="text-2xl font-semibold mb-3">Inspiration & Acknowledgments</h2>
          <ul className="space-y-2 text-sm text-gray-400">
            <li>
              <strong className="text-gray-300">ISAF Classification System</strong> — Florida Museum of Natural History.
              The gold standard for shark incident classification methodology.
            </li>
            <li>
              <strong className="text-gray-300">Global Shark Attack File</strong> — Shark Research Institute.
              Historical incident data forming the backbone of OSAF's records.
            </li>
            <li>
              <strong className="text-gray-300">SharkBytes</strong> (Kristian Parton) — Marine biologist providing
              educational case analysis and research context on YouTube.
            </li>
            <li>
              <strong className="text-gray-300">SharksHappen</strong> (Hal Miller) — In-depth shark incident
              case studies and research on YouTube.
            </li>
          </ul>
        </section>

        {/* Disclaimer */}
        <section className="border-t border-gray-800 pt-6">
          <h2 className="text-lg font-semibold mb-2 text-gray-400">Disclaimer</h2>
          <p className="text-sm text-gray-500 leading-relaxed">
            OSAF is not affiliated with the International Shark Attack File (ISAF), the Florida
            Museum of Natural History, or the Shark Research Institute. It is an independent
            open-source effort. Incident data is aggregated from public sources and community
            submissions. While we strive for accuracy, records should not be considered
            authoritative for scientific research without independent verification. Case
            classifications may be updated as new information becomes available.
          </p>
        </section>
      </div>
    </div>
  );
}
