import { useSearchParams } from "react-router-dom";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { logsApi } from "../../services/endpoints";
import LogFilters from "./sections/LogFilters/LogFilters";
import LogResults from "./sections/LogResults/LogResults";
import "./Logs.css";

const PAGE_SIZE = 100;
const FILTER_KEYS = ["service", "level", "search", "job_number", "date_from", "date_to", "job", "live"];

export default function Logs() {
  const [params, setParams] = useSearchParams();
  const filters = Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) || ""]));
  const page = Number(params.get("page") || 1);
  const live = filters.live !== "off";

  const services = useApi(() => logsApi.services(), []);
  const logs = useApi(
    () =>
      logsApi.list({
        service: filters.service || undefined,
        level: filters.level || undefined,
        search: filters.search || undefined,
        job_number: filters.job_number || undefined,
        job_id: filters.job || undefined,
        date_from: filters.date_from || undefined,
        date_to: filters.date_to || undefined,
        page,
        page_size: PAGE_SIZE,
      }),
    [filters.service, filters.level, filters.search, filters.job_number, filters.job, filters.date_from, filters.date_to, page]
  );

  useLiveEvents("log.created", () => live && page === 1 && logs.reload(), { throttleMs: 1500 });

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, value) : next.delete(key)));
    if (!("page" in changes)) next.delete("page");
    setParams(next, { replace: true });
  }

  return (
    <div className="logs-page">
      <PageHeader title="Logs" description="Every operation across Telegram, AI, video rendering and publishing." />
      <LogFilters filters={filters} services={services.data || []} live={live} onChange={update} />
      <LogResults
        data={logs.data}
        loading={logs.loading}
        error={logs.error}
        page={page}
        pageSize={PAGE_SIZE}
        onPage={(p) => update({ page: String(p) })}
        onChanged={logs.reload}
      />
    </div>
  );
}
