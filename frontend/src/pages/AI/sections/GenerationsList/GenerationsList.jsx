import { BrainCircuit, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { useApi } from "../../../../hooks/useApi";
import { aiApi } from "../../../../services/endpoints";
import { formatDateTime, formatDuration } from "../../../../utils/format";
import "./GenerationsList.css";

export default function GenerationsList() {
  const { data, loading, reload } = useApi(() => aiApi.generations({ limit: 100 }), []);

  return (
    <Card
      title="Recent generations"
      subtitle="Every AI request with its parsed output or error"
      actions={
        <Button size="sm" variant="ghost" icon={RefreshCw} onClick={reload}>
          Refresh
        </Button>
      }
    >
      {loading && !data ? (
        <Loader />
      ) : !data?.length ? (
        <EmptyState icon={BrainCircuit} title="No generations yet" description="AI requests appear here when jobs are processed or prompts are tested." />
      ) : (
        <ul className="generations">
          {data.map((g) => (
            <li key={g.id} className="generation">
              <details>
                <summary>
                  <StatusBadge tone={g.status === "SUCCESS" ? "success" : "danger"}>{g.status}</StatusBadge>
                  <span className="generation-type">{g.request_type}</span>
                  {g.is_mock && <StatusBadge tone="warning">mock</StatusBadge>}
                  <span className="generation-model mono">{g.model}</span>
                  {g.prompt_version != null && <span className="generation-meta">prompt v{g.prompt_version}</span>}
                  {g.job_id && (
                    <Link to={`/jobs/${g.job_id}`} className="generation-job" onClick={(e) => e.stopPropagation()}>
                      Job
                    </Link>
                  )}
                  <span className="generation-meta generation-time">
                    {formatDuration(g.duration_ms)} · {formatDateTime(g.created_at)}
                  </span>
                </summary>
                {g.error && <p className="generation-error">{g.error}</p>}
                {g.output && <pre className="generation-output mono rtl-auto">{JSON.stringify(g.output, null, 2)}</pre>}
              </details>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
