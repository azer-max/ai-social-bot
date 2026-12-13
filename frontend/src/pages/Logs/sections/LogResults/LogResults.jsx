import { Link2, RotateCcw, ScrollText } from "lucide-react";
import Button from "../../../../components/Button/Button";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import LogTable from "../../../../components/LogTable/LogTable";
import Pagination from "../../../../components/Pagination/Pagination";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi } from "../../../../services/endpoints";
import "./LogResults.css";

const AUTH_PATTERN = /TOKEN_EXPIRED|PERMISSION_ERROR|expired|permission|NOT CONNECTED|reconnect/i;

export default function LogResults({ data, loading, error, page, pageSize, onPage, onChanged }) {
  const [retry, retrying] = useAction((jobId) => jobsApi.retry(jobId), { success: (r) => r.message, error: "Retry failed", onDone: onChanged });

  function renderActions(log) {
    if (log.level !== "ERROR") return null;
    const needsReconnect = /tiktok|facebook|publish|social/i.test(log.service) && AUTH_PATTERN.test(log.message);
    return (
      <div className="log-result-actions">
        {needsReconnect && (
          <Button size="sm" variant="ghost" icon={Link2} to="/social-accounts">
            Reconnect
          </Button>
        )}
        {log.job_id && (
          <Button size="sm" variant="ghost" icon={RotateCcw} loading={retrying} onClick={() => retry(log.job_id)}>
            Retry job
          </Button>
        )}
      </div>
    );
  }

  if (loading && !data) return <Loader label="Loading logs…" />;
  if (error && !data) return <p className="log-results-error">{error.message}</p>;
  if (!data?.items.length) return <EmptyState icon={ScrollText} title="No logs match" description="Try clearing filters." />;

  return (
    <div className="log-results">
      <p className="log-results-count">{data.total} entries</p>
      <LogTable logs={data.items} renderActions={renderActions} />
      <Pagination page={page} pageSize={pageSize} total={data.total} onChange={onPage} />
    </div>
  );
}
