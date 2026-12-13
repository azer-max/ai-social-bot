import { ChevronRight } from "lucide-react";
import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { LOG_LEVEL, metaFor } from "../../data/statusMeta";
import { formatDateTime, formatDuration, formatTime } from "../../utils/format";
import StatusBadge from "../StatusBadge/StatusBadge";
import "./LogTable.css";

export default function LogTable({ logs, showJob = true, compactTime = false, renderActions }) {
  const [open, setOpen] = useState(() => new Set());

  function toggle(id) {
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="log-table-wrap">
      <table className="log-table">
        <thead>
          <tr>
            <th scope="col" className="log-col-toggle">
              <span className="sr-only">Details</span>
            </th>
            <th scope="col">Time</th>
            <th scope="col">Level</th>
            <th scope="col">Service</th>
            {showJob && <th scope="col">Job</th>}
            <th scope="col">Message</th>
            <th scope="col" className="log-col-duration">
              Duration
            </th>
            {renderActions && (
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {logs.map((log) => {
            const level = metaFor(LOG_LEVEL, log.level);
            const expanded = open.has(log.id);
            const hasDetails = log.metadata && Object.keys(log.metadata).length > 0;
            return (
              <Fragment key={log.id}>
                <tr className={`log-row level-${log.level.toLowerCase()}`}>
                  <td className="log-col-toggle">
                    {hasDetails && (
                      <button type="button" className={`log-toggle ${expanded ? "is-open" : ""}`} onClick={() => toggle(log.id)} aria-expanded={expanded} aria-label="Show details">
                        <ChevronRight size={14} />
                      </button>
                    )}
                  </td>
                  <td className="log-time mono" title={log.created_at}>
                    {compactTime ? formatTime(log.created_at) : formatDateTime(log.created_at)}
                  </td>
                  <td>
                    <StatusBadge tone={level.tone} dot={false}>
                      {level.label}
                    </StatusBadge>
                  </td>
                  <td className="log-service">{log.service}</td>
                  {showJob && <td>{log.job_id ? <Link to={`/jobs/${log.job_id}`}>#{log.job_number ?? "job"}</Link> : "—"}</td>}
                  <td className="log-message">
                    <span className="log-event mono">{log.event}</span>
                    <span className="rtl-auto" dir="auto">
                      {log.message}
                    </span>
                  </td>
                  <td className="log-col-duration mono">{log.duration_ms != null ? formatDuration(log.duration_ms) : ""}</td>
                  {renderActions && <td className="log-actions">{renderActions(log)}</td>}
                </tr>
                {expanded && (
                  <tr className="log-details-row">
                    <td colSpan={6 + (showJob ? 1 : 0) + (renderActions ? 1 : 0)}>
                      <pre className="mono">{JSON.stringify(log.metadata, null, 2)}</pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
