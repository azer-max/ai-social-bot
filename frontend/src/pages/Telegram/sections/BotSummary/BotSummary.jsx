import { ArrowDownLeft, ArrowUpRight, Images, Layers, MessagesSquare } from "lucide-react";
import Card from "../../../../components/Card/Card";
import StatCard from "../../../../components/StatCard/StatCard";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { formatNumber } from "../../../../utils/format";
import "./BotSummary.css";

export default function BotSummary({ summary, error }) {
  if (error) return <Card title="Bot status">{error.message}</Card>;
  if (!summary) return <div className="skeleton bot-summary-skeleton" />;

  const state = !summary.configured
    ? { tone: "neutral", label: "Not configured" }
    : summary.running
      ? { tone: "success", label: "Running" }
      : { tone: "danger", label: "Stopped" };

  return (
    <section className="bot-summary" aria-label="Bot status">
      <Card className="bot-summary-status">
        <div className="bot-summary-head">
          <h2>Bot</h2>
          <StatusBadge tone={state.tone}>{state.label}</StatusBadge>
        </div>
        <dl className="bot-summary-details">
          <div>
            <dt>Mode</dt>
            <dd>{summary.mode}</dd>
          </div>
          <div>
            <dt>Album window</dt>
            <dd>{summary.album_window_seconds}s</dd>
          </div>
          <div>
            <dt>Pending batches</dt>
            <dd>{summary.pending_batches}</dd>
          </div>
          <div>
            <dt>Allowed users</dt>
            <dd>{summary.allowed_users.length ? summary.allowed_users.join(", ") : "Everyone"}</dd>
          </div>
        </dl>
        {!summary.configured && <p className="bot-summary-hint">Set TELEGRAM_BOT_TOKEN in backend/.env and restart the backend.</p>}
        {summary.configured && !summary.running && (
          <p className="bot-summary-hint">The bot is configured but not running. Check RUN_TELEGRAM_BOT and the backend logs.</p>
        )}
      </Card>
      <div className="bot-summary-stats">
        <StatCard label="Incoming" value={formatNumber(summary.incoming_messages)} icon={ArrowDownLeft} tone="telegram" />
        <StatCard label="Outgoing" value={formatNumber(summary.outgoing_messages)} icon={ArrowUpRight} tone="brand" />
        <StatCard label="Albums" value={formatNumber(summary.media_groups)} icon={Images} tone="accent" />
        <StatCard label="Chats" value={formatNumber(summary.chats)} icon={MessagesSquare} tone="info" />
        <StatCard label="Jobs from Telegram" value={formatNumber(summary.jobs)} icon={Layers} tone="success" />
      </div>
    </section>
  );
}
