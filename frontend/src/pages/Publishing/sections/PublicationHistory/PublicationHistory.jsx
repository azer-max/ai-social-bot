import { ExternalLink, Send } from "lucide-react";
import { Link } from "react-router-dom";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import Pagination from "../../../../components/Pagination/Pagination";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { PLATFORMS, PUBLICATION_STATUS, metaFor } from "../../../../data/statusMeta";
import { formatDateTime } from "../../../../utils/format";
import "./PublicationHistory.css";

export default function PublicationHistory({ data, loading, error, filters, pageSize, onFilters }) {
  return (
    <Card
      title="Publication history"
      subtitle={data ? `${data.total} publication attempt(s)` : ""}
      actions={
        <div className="pub-history-filters">
          <label className="sr-only" htmlFor="pub-platform">
            Platform
          </label>
          <select id="pub-platform" className="field" value={filters.platform} onChange={(e) => onFilters({ platform: e.target.value })}>
            <option value="">All platforms</option>
            {PLATFORMS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
          <label className="sr-only" htmlFor="pub-status">
            Status
          </label>
          <select id="pub-status" className="field" value={filters.status} onChange={(e) => onFilters({ status: e.target.value })}>
            <option value="">All statuses</option>
            {Object.entries(PUBLICATION_STATUS).map(([value, meta]) => (
              <option key={value} value={value}>
                {meta.label}
              </option>
            ))}
          </select>
        </div>
      }
    >
      {loading && !data ? (
        <Loader />
      ) : error && !data ? (
        <p className="pub-history-error">{error.message}</p>
      ) : !data?.items.length ? (
        <EmptyState icon={Send} title="Nothing published yet" description="Publish a ready job to TikTok or Facebook to see it here." />
      ) : (
        <>
          <div className="pub-history-wrap">
            <table className="pub-history">
              <thead>
                <tr>
                  <th scope="col">Job</th>
                  <th scope="col">Platform</th>
                  <th scope="col">Status</th>
                  <th scope="col">Post</th>
                  <th scope="col">Attempts</th>
                  <th scope="col">Started</th>
                  <th scope="col">Published</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((p) => {
                  const meta = metaFor(PUBLICATION_STATUS, p.status);
                  return (
                    <tr key={p.id}>
                      <td>
                        <Link to={`/jobs/${p.job_id}`}>#{p.job_number}</Link>
                      </td>
                      <td>
                        <span className="pub-history-platform">
                          <PlatformIcon platform={p.platform} size={14} /> {p.platform}
                        </span>
                      </td>
                      <td>
                        <div className="pub-history-status">
                          <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
                          {p.is_mock && <StatusBadge tone="warning">mock</StatusBadge>}
                        </div>
                        {p.error && (
                          <p className="pub-history-err" title={p.error}>
                            {p.error_code ? `${p.error_code}: ` : ""}
                            {p.error}
                          </p>
                        )}
                      </td>
                      <td>
                        {p.url ? (
                          <a href={p.url} target="_blank" rel="noreferrer" className="pub-history-link">
                            Open <ExternalLink size={12} aria-hidden />
                          </a>
                        ) : (
                          <span className="mono pub-history-id">{p.post_id || "—"}</span>
                        )}
                      </td>
                      <td>{p.attempts}</td>
                      <td className="pub-history-date">{formatDateTime(p.started_at || p.created_at)}</td>
                      <td className="pub-history-date">{formatDateTime(p.published_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination page={filters.page} pageSize={pageSize} total={data.total} onChange={(page) => onFilters({ page })} />
        </>
      )}
    </Card>
  );
}
