import { ArrowDownLeft, ArrowUpRight } from "lucide-react";
import Card from "../../../../components/Card/Card";
import { formatDateTime } from "../../../../utils/format";
import "./TelegramThread.css";

export default function TelegramThread({ messages }) {
  if (!messages.length) return null;
  return (
    <Card title="Telegram messages" subtitle={`${messages.length} message(s) linked to this job`}>
      <ol className="tg-thread">
        {messages.map((m) => {
          const incoming = m.direction === "IN";
          return (
            <li key={m.id} className={`tg-message ${incoming ? "is-in" : "is-out"}`}>
              <span className="tg-message-icon" aria-label={incoming ? "Incoming" : "Outgoing"}>
                {incoming ? <ArrowDownLeft size={13} /> : <ArrowUpRight size={13} />}
              </span>
              <div className="tg-message-body">
                <p className="tg-message-meta">
                  {m.message_type}
                  {m.media_group_id ? ` · album ${m.media_group_id}` : ""} · #{m.telegram_message_id} · {formatDateTime(m.received_at)}
                </p>
                {m.text && (
                  <p className="tg-message-text rtl-auto" dir="auto">
                    {m.text}
                  </p>
                )}
                {m.file_name && <p className="tg-message-file mono">{m.file_name}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
