import { FlaskConical, Menu, Radio } from "lucide-react";
import { Link } from "react-router-dom";
import { ACCOUNT_STATUS, metaFor } from "../../data/statusMeta";
import { useLiveStore } from "../../stores/liveStore";
import { useStatusStore } from "../../stores/statusStore";
import "./Topbar.css";

function Indicator({ label, tone, title }) {
  return (
    <Link to="/social-accounts" className={`topbar-indicator tone-${tone}`} title={title}>
      <span className="topbar-dot" aria-hidden />
      <span className="topbar-indicator-label">{label}</span>
    </Link>
  );
}

export default function Topbar({ onMenu }) {
  const status = useStatusStore((s) => s.status);
  const connected = useLiveStore((s) => s.connected);
  const system = status?.system;
  const item = (key) => metaFor(ACCOUNT_STATUS, status?.[key]?.status);

  return (
    <header className="topbar">
      <button type="button" className="topbar-menu" onClick={onMenu} aria-label="Open navigation">
        <Menu size={20} />
      </button>
      {status?.mock_mode && (
        <span className="topbar-mock" title="MOCK_EXTERNAL_APIS=true — Gemini, TikTok and Facebook calls are simulated">
          <FlaskConical size={14} aria-hidden /> MOCK MODE
        </span>
      )}
      <div className="topbar-indicators">
        <Indicator
          label="System"
          tone={!system ? "neutral" : system.status === "OK" ? "success" : "danger"}
          title={system ? `DB ${system.database ? "ok" : "down"} · Redis ${system.redis ? "ok" : "down"} · FFmpeg ${system.ffmpeg ? "ok" : "missing"}${system.queued != null ? ` · ${system.queued} queued` : ""}` : "Loading"}
        />
        <Indicator label="AI" tone={item("gemini").tone} title={`Gemini: ${item("gemini").label}`} />
        <Indicator label="TikTok" tone={item("tiktok").tone} title={`TikTok: ${item("tiktok").label}`} />
        <Indicator label="Facebook" tone={item("facebook").tone} title={`Facebook: ${item("facebook").label}`} />
        <Indicator label="Telegram" tone={item("telegram").tone} title={`Telegram: ${item("telegram").label}`} />
      </div>
      <span className={`topbar-live ${connected ? "is-live" : ""}`} title={connected ? "Live updates connected" : "Live updates reconnecting"}>
        <Radio size={14} aria-hidden /> {connected ? "Live" : "Offline"}
      </span>
    </header>
  );
}
