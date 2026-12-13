import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import "./AIStatusPanel.css";

const PROVIDERS = [
  ["gemini", "Gemini", "GEMINI_API_KEY"],
  ["fal", "Fal.ai", "FAL_API_KEY"],
  ["replicate", "Replicate", "REPLICATE_API_TOKEN"],
  ["local", "Local (Pillow)", null],
];

export default function AIStatusPanel({ status, error }) {
  if (error) return <Card title="AI configuration">{error.message}</Card>;
  if (!status) return <div className="skeleton ai-status-skeleton" />;

  return (
    <Card
      title="AI configuration"
      subtitle="Models and the image provider can be changed in Settings. API keys live only in backend/.env."
      actions={
        <Button size="sm" variant="ghost" to="/settings">
          Settings
        </Button>
      }
    >
      {status.mock_mode && <p className="ai-status-mock">MOCK_EXTERNAL_APIS=true — AI responses are simulated and marked as mock.</p>}
      <div className="ai-status-grid">
        <div className="ai-status-item">
          <span className="ai-status-label">
            <PlatformIcon platform="gemini" size={14} /> Gemini text model
          </span>
          <span className="ai-status-value mono">{status.text_model}</span>
          <StatusBadge tone={status.gemini_configured ? "success" : "neutral"}>{status.gemini_configured ? "Configured" : "Not configured"}</StatusBadge>
        </div>
        <div className="ai-status-item">
          <span className="ai-status-label">Gemini image model</span>
          <span className="ai-status-value mono">{status.image_model}</span>
          <StatusBadge tone={status.image_enhancement_enabled ? "info" : "neutral"}>
            Enhancement {status.image_enhancement_enabled ? "on" : "off"}
          </StatusBadge>
        </div>
        <div className="ai-status-item">
          <span className="ai-status-label">Active image provider</span>
          <span className="ai-status-value">{status.image_provider}</span>
          <StatusBadge tone={status.providers[status.image_provider] ? "success" : "danger"}>
            {status.providers[status.image_provider] ? "Ready" : "Missing key"}
          </StatusBadge>
        </div>
      </div>
      <ul className="ai-providers">
        {PROVIDERS.map(([id, label, env]) => (
          <li key={id}>
            <span>{label}</span>
            {status.providers[id] ? <StatusBadge tone="success">Available</StatusBadge> : <StatusBadge tone="neutral">Set {env}</StatusBadge>}
          </li>
        ))}
      </ul>
    </Card>
  );
}
