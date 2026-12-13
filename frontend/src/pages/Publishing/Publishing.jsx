import { useState } from "react";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { logsApi } from "../../services/endpoints";
import PublicationHistory from "./sections/PublicationHistory/PublicationHistory";
import PublishApiLog from "./sections/PublishApiLog/PublishApiLog";
import PublishingSummary from "./sections/PublishingSummary/PublishingSummary";
import "./Publishing.css";

const PAGE_SIZE = 25;

export default function Publishing() {
  const [filters, setFilters] = useState({ platform: "", status: "", page: 1 });
  const history = useApi(
    () => logsApi.publicationHistory({ platform: filters.platform || undefined, status: filters.status || undefined, page: filters.page, page_size: PAGE_SIZE }),
    [filters.platform, filters.status, filters.page]
  );
  const apiLog = useApi(() => logsApi.publications({ platform: filters.platform || undefined, limit: 150 }), [filters.platform]);

  useLiveEvents(
    "publication.updated",
    () => {
      history.reload();
      apiLog.reload();
    },
    { throttleMs: 1500 }
  );

  return (
    <div className="publishing-page">
      <PageHeader title="Publishing" description="TikTok and Facebook publishing history, with every API call that was made." />
      <PublishingSummary />
      <PublicationHistory
        data={history.data}
        loading={history.loading}
        error={history.error}
        filters={filters}
        pageSize={PAGE_SIZE}
        onFilters={(changes) => setFilters((f) => ({ ...f, page: 1, ...changes }))}
      />
      <PublishApiLog logs={apiLog.data} loading={apiLog.loading} />
    </div>
  );
}
