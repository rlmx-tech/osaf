import { useState, useCallback } from "react";
import { useNews } from "../api/useNews";
import NewsTabs from "../components/news/NewsTabs";
import NewsSearch from "../components/news/NewsSearch";
import NewsFeed from "../components/news/NewsFeed";
import { useSEO } from "../utils/useSEO";

export default function NewsPage() {
  useSEO({
    title: "Shark News",
    description:
      "Recent shark sightings, incidents, and coverage captured from across the web, curated by the Open Shark Attack File.",
    path: "/news",
  });
  const [eventType, setEventType] = useState("");
  const [search, setSearch] = useState("");
  const { items, loading, error, hasMore, loadMore } = useNews({ eventType, search });
  const handleSearch = useCallback((v) => setSearch(v), []);

  return (
    <div className="flex-1 overflow-y-auto ocean-grid-bg">
      <div className="max-w-3xl mx-auto px-4 py-7">
        <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-ocean-cyan">
          Automated Collector Wire
        </p>
        <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-white mb-1">Shark News</h1>
        <p className="text-sm text-slate-400 mb-5">
          Recent shark sightings, incidents, and coverage captured from across the web.
        </p>
        <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-2">
          <NewsTabs active={eventType} onChange={setEventType} />
          <div className="sm:ml-auto">
            <NewsSearch value={search} onChange={handleSearch} />
          </div>
        </div>
        <NewsFeed
          items={items}
          loading={loading}
          error={error}
          hasMore={hasMore}
          onLoadMore={loadMore}
        />
      </div>
    </div>
  );
}
