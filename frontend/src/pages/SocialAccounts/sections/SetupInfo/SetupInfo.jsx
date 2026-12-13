import { Copy } from "lucide-react";
import Card from "../../../../components/Card/Card";
import { toast } from "../../../../stores/toastStore";
import "./SetupInfo.css";

function CopyRow({ label, value }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      toast.success("Copied", label);
    } catch {
      toast.error("Copy failed", "Select the text and copy it manually.");
    }
  }
  return (
    <div className="setup-row">
      <dt>{label}</dt>
      <dd>
        <code className="mono">{value || "—"}</code>
        {value && (
          <button type="button" onClick={copy} aria-label={`Copy ${label}`}>
            <Copy size={13} />
          </button>
        )}
      </dd>
    </div>
  );
}

export default function SetupInfo({ config }) {
  return (
    <Card title="Developer app settings" subtitle="Register these exact values in the TikTok and Meta developer portals.">
      <dl className="setup-list">
        <CopyRow label="TikTok redirect URI" value={config.tiktok_redirect_uri} />
        <CopyRow label="TikTok scopes" value={config.tiktok_scopes} />
        <CopyRow label="Facebook redirect URI" value={config.facebook_redirect_uri} />
        <CopyRow label="Facebook permissions" value={config.facebook_scopes} />
        <CopyRow label="Graph API version" value={config.graph_api_version} />
      </dl>
      <p className="setup-note">TikTok requires an HTTPS redirect URI. For local development expose the backend with a tunnel (ngrok or cloudflared) and set TIKTOK_REDIRECT_URI accordingly.</p>
    </Card>
  );
}
