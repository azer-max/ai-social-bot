import { ExternalLink, RotateCcw } from "lucide-react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { PLATFORMS, PUBLICATION_STATUS, metaFor } from "../../../../data/statusMeta";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi } from "../../../../services/endpoints";
import { formatDateTime, formatTime } from "../../../../utils/format";
import "./PublicationsPanel.css";

export default function PublicationsPanel({ job, onChanged }) {
  const latest = Object.fromEntries(PLATFORMS.map((p) => [p.id, job.publication_list.find((pub) => pub.platform === p.id)]));
  const [retry, retrying] = useAction((platform) => jobsApi.publish(job.id, [platform]), {
    success: (r) => r.message,
    error: "Could not retry publishing",
    onDone: onChanged,
  });

  return (
    <Card title="Publishing" subtitle="Status per platform — only API-confirmed results are shown as published">
      <ul className="pub-panel">
        {PLATFORMS.map(({ id, label }) => {
          const pub = latest[id];
          const status = metaFor(PUBLICATION_STATUS, pub?.status || "PENDING");
          return (
            <li key={id} className="pub-panel-item">
              <div className="pub-panel-head">
                <span className="pub-panel-name">
                  <PlatformIcon platform={id} /> {label}
                </span>
                <StatusBadge tone={status.tone}>{pub ? status.label : "Not published"}</StatusBadge>
              </div>
              {pub?.is_mock && <p className="pub-panel-mock">Mock mode — nothing was posted.</p>}
              {pub?.published_at && <p className="pub-panel-line">Published {formatDateTime(pub.published_at)}</p>}
              {pub?.post_id && <p className="pub-panel-line mono">ID {pub.post_id}</p>}
              {pub?.url && (
                <a className="pub-panel-link" href={pub.url} target="_blank" rel="noreferrer">
                  Open post <ExternalLink size={12} aria-hidden />
                </a>
              )}
              {pub?.error && (
                <p className="pub-panel-error">
                  {pub.error_code && <strong>{pub.error_code}: </strong>}
                  {pub.error}
                </p>
              )}
              {pub?.status === "FAILED" && (
                <Button size="sm" icon={RotateCcw} loading={retrying} onClick={() => retry(id)}>
                  Retry {label}
                </Button>
              )}
              {pub?.logs?.length > 0 && (
                <details className="pub-panel-logs">
                  <summary>API log ({pub.logs.length})</summary>
                  <ol>
                    {pub.logs.map((log) => (
                      <li key={log.id} className={`level-${log.level.toLowerCase()}`}>
                        <span className="mono">{formatTime(log.created_at)}</span> <strong>{log.step}</strong>
                        {log.http_status ? ` [${log.http_status}]` : ""} {log.message}
                      </li>
                    ))}
                  </ol>
                </details>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
