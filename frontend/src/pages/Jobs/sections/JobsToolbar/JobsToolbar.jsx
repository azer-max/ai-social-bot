import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import "./JobsToolbar.css";

export const STATUS_FILTERS = [
  { id: "all", label: "All" },
  {
    id: "processing",
    label: "Processing",
    statuses: ["RECEIVED", "QUEUED", "DOWNLOADING", "ANALYZING", "PROCESSING_IMAGES", "WAITING_FOR_AI_BATCH", "GENERATING_COPY", "SELECTING_MUSIC", "RENDERING_VIDEO", "PUBLISHING"],
  },
  { id: "ready", label: "Ready", statuses: ["READY_FOR_REVIEW", "IMAGES_READY"] },
  { id: "published", label: "Published", statuses: ["PUBLISHED"] },
  { id: "partial", label: "Partial", statuses: ["PARTIALLY_PUBLISHED"] },
  { id: "failed", label: "Failed", statuses: ["FAILED"] },
  { id: "cancelled", label: "Cancelled", statuses: ["CANCELLED"] },
];

export default function JobsToolbar({ filter, search, source, onChange }) {
  const [term, setTerm] = useState(search);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => setTerm(search), [search]);
  useEffect(() => {
    if (term === search) return undefined;
    const timer = setTimeout(() => onChangeRef.current({ q: term.trim() }), 350);
    return () => clearTimeout(timer);
  }, [term, search]);

  return (
    <div className="jobs-toolbar">
      <div className="jobs-tabs" role="tablist" aria-label="Filter by status">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            role="tab"
            aria-selected={filter === f.id}
            className={`jobs-tab ${filter === f.id ? "is-active" : ""}`}
            onClick={() => onChange({ filter: f.id === "all" ? "" : f.id })}
          >
            {f.label}
          </button>
        ))}
      </div>
      <div className="jobs-toolbar-right">
        <label className="jobs-search">
          <Search size={15} aria-hidden />
          <span className="sr-only">Search jobs</span>
          <input type="search" placeholder="Job number, code or @user" value={term} onChange={(e) => setTerm(e.target.value)} />
        </label>
        <label className="sr-only" htmlFor="jobs-source">
          Source
        </label>
        <select id="jobs-source" className="field jobs-source" value={source} onChange={(e) => onChange({ source: e.target.value })}>
          <option value="">All sources</option>
          <option value="TELEGRAM">Telegram</option>
          <option value="DASHBOARD">Dashboard</option>
        </select>
      </div>
    </div>
  );
}
