import { CheckCircle2, XCircle } from "lucide-react";
import Card from "../../../../components/Card/Card";
import "./EnvironmentInfo.css";

export default function EnvironmentInfo({ environment }) {
  const rows = [
    ["Environment", environment.env],
    ["Mock external APIs", environment.mock_external_apis ? "ON (simulated)" : "off"],
    ["Storage backend", environment.storage_backend],
    ["Storage root", environment.storage_root],
    ["Music folder", environment.audio_root],
    ["FFmpeg", environment.ffmpeg || "NOT FOUND"],
    ["Telegram mode", environment.telegram_mode],
    ["Graph API version", environment.graph_api_version],
  ];

  return (
    <Card title="Environment" subtitle="Read-only values from backend/.env. Secrets are shown only as set / not set.">
      <div className="env-layout">
        <dl className="env-list">
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd className={label === "FFmpeg" && !environment.ffmpeg ? "is-bad" : ""}>{value}</dd>
            </div>
          ))}
        </dl>
        <ul className="env-secrets" aria-label="Secrets">
          {Object.entries(environment.secrets).map(([name, present]) => (
            <li key={name} className={present ? "is-set" : "is-missing"}>
              {present ? <CheckCircle2 size={14} aria-hidden /> : <XCircle size={14} aria-hidden />}
              <span className="mono">{name}</span>
              <span className="env-secret-state">{present ? "set" : "not set"}</span>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
