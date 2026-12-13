import { ArrowDownLeft, ArrowUpRight, MessageCircle, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import Pagination from "../../../../components/Pagination/Pagination";
import { formatDateTime } from "../../../../utils/format";
import "./MessageLog.css";

const FILTERS = [
  { id: "", label: "All" },
  { id: "IN", label: "Incoming" },
  { id: "OUT", label: "Outgoing" },
];

export default function MessageLog({ data, loading, direction, page, pageSize, onDirection, onPage, onRefresh }) {
  return (
    <Card
      title="Messages"
      subtitle={data ? `${data.total} message(s)` : ""}
      actions={
        <div className="msg-log-actions">
          <div className="msg-log-tabs" role="tablist" aria-label="Direction">
            {FILTERS.map((f) => (
              <button key={f.id} type="button" role="tab" aria-selected={direction === f.id} className={direction === f.id ? "is-active" : ""} onClick={() => onDirection(f.id)}>
                {f.label}
              </button>
            ))}
          </div>
          <Button size="sm" variant="ghost" icon={RefreshCw} onClick={onRefresh} aria-label="Refresh" />
        </div>
      }
    >
      {loading && !data ? (
        <Loader />
      ) : !data?.items.length ? (
        <EmptyState icon={MessageCircle} title="No messages yet" description="Send /start or a photo to your bot to see messages here." />
      ) : (
        <>
          <ul className="msg-log">
            {data.items.map((m) => {
              const incoming = m.direction === "IN";
              return (
                <li key={m.id} className={`msg ${incoming ? "is-in" : "is-out"}`}>
                  <span className="msg-icon" aria-label={incoming ? "Incoming" : "Outgoing"}>
                    {incoming ? <ArrowDownLeft size={13} /> : <ArrowUpRight size={13} />}
                  </span>
                  <div className="msg-body">
                    <p className="msg-meta">
                      <strong>{m.message_type}</strong> · chat {m.telegram_chat_id}
                      {m.telegram_user_id ? ` · user ${m.telegram_user_id}` : ""}
                      {m.media_group_id ? ` · album ${m.media_group_id}` : ""} · {formatDateTime(m.received_at)}
                      {m.job_id && (
                        <>
                          {" · "}
                          <Link to={`/jobs/${m.job_id}`}>job</Link>
                        </>
                      )}
                    </p>
                    {m.text && (
                      <p className="msg-text rtl-auto" dir="auto">
                        {m.text}
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          <Pagination page={page} pageSize={pageSize} total={data.total} onChange={onPage} />
        </>
      )}
    </Card>
  );
}
