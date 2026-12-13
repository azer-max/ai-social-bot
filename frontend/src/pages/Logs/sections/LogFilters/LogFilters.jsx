import { Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Button from "../../../../components/Button/Button";
import { LOG_LEVEL } from "../../../../data/statusMeta";
import "./LogFilters.css";

export default function LogFilters({ filters, services, live, onChange }) {
  const [search, setSearch] = useState(filters.search);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => setSearch(filters.search), [filters.search]);
  useEffect(() => {
    if (search === filters.search) return undefined;
    const timer = setTimeout(() => onChangeRef.current({ search: search.trim() }), 400);
    return () => clearTimeout(timer);
  }, [search, filters.search]);

  const active = ["service", "level", "search", "job_number", "date_from", "date_to", "job"].some((k) => filters[k]);

  return (
    <div className="log-filters">
      <label className="log-search">
        <Search size={15} aria-hidden />
        <span className="sr-only">Search logs</span>
        <input type="search" placeholder="Search message or event" value={search} onChange={(e) => setSearch(e.target.value)} />
      </label>
      <label className="sr-only" htmlFor="log-service">
        Service
      </label>
      <select id="log-service" className="field" value={filters.service} onChange={(e) => onChange({ service: e.target.value })}>
        <option value="">All services</option>
        {services.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      <label className="sr-only" htmlFor="log-level">
        Level
      </label>
      <select id="log-level" className="field" value={filters.level} onChange={(e) => onChange({ level: e.target.value })}>
        <option value="">All levels</option>
        {Object.keys(LOG_LEVEL).map((l) => (
          <option key={l}>{l}</option>
        ))}
        <option value="WARNING,ERROR">Warnings + errors</option>
      </select>
      <label className="sr-only" htmlFor="log-job">
        Job number
      </label>
      <input id="log-job" className="field log-job" inputMode="numeric" placeholder="Job #" value={filters.job_number} onChange={(e) => onChange({ job_number: e.target.value.replace(/\D/g, "") })} />
      <label className="log-date">
        <span>From</span>
        <input type="date" className="field" value={filters.date_from} onChange={(e) => onChange({ date_from: e.target.value })} />
      </label>
      <label className="log-date">
        <span>To</span>
        <input type="date" className="field" value={filters.date_to} onChange={(e) => onChange({ date_to: e.target.value })} />
      </label>
      <label className="log-live">
        <input type="checkbox" checked={live} onChange={(e) => onChange({ live: e.target.checked ? "" : "off" })} />
        Live
      </label>
      {active && (
        <Button
          size="sm"
          variant="ghost"
          icon={X}
          onClick={() => onChange({ service: "", level: "", search: "", job_number: "", date_from: "", date_to: "", job: "" })}
        >
          Clear
        </Button>
      )}
      {filters.job && <span className="log-job-chip">Filtered to one job</span>}
    </div>
  );
}
