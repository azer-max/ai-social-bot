import { Link2, PlugZap, RefreshCw, Unlink } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { ACCOUNT_STATUS, metaFor } from "../../../../data/statusMeta";
import { useAction } from "../../../../hooks/useAction";
import { socialApi } from "../../../../services/endpoints";
import { toast } from "../../../../stores/toastStore";

function describeTest(result) {
  const skip = new Set(["ok", "status", "error"]);
  return Object.entries(result)
    .filter(([key, value]) => !skip.has(key) && value !== null && value !== undefined && typeof value !== "object")
    .map(([key, value]) => `${key.replaceAll("_", " ")}: ${value}`)
    .join(" · ");
}

export default function ConnectionCard({ service, info, mockMode, envPage, onChanged }) {
  const [testResult, setTestResult] = useState(null);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const status = metaFor(ACCOUNT_STATUS, info?.status);
  const connected = info?.status === "CONNECTED" || info?.status === "EXPIRED" || info?.status === "ERROR" || info?.status === "PERMISSION_ERROR";
  const hasDbAccount = Boolean(info?.account) && !(service.id === "facebook" && info.account.endsWith("(env)"));

  const [connect, connecting] = useAction(
    async () => {
      const { url } = await socialApi.connect(service.id);
      window.location.assign(url);
    },
    { error: `Could not start ${service.label} login` }
  );
  const [test, testing] = useAction(
    async () => {
      const result = await socialApi.test(service.id);
      setTestResult(result);
      if (result.ok) toast.success(`${service.label} connection OK`);
      else toast.error(`${service.label} test failed`, result.error);
      onChanged();
      return result;
    },
    { error: `${service.label} test failed` }
  );
  const [disconnect, disconnecting] = useAction(() => socialApi.disconnect(service.id), { success: `${service.label} disconnected`, error: "Disconnect failed", onDone: onChanged });

  return (
    <article className={`connection-card card-${service.id}`}>
      <header className="connection-head">
        <span className="connection-icon">
          <PlatformIcon platform={service.id} size={22} />
        </span>
        <div className="connection-title">
          <h3>{service.label}</h3>
          <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
        </div>
      </header>
      <p className="connection-desc">{service.description}</p>

      <dl className="connection-details">
        {info?.account && (
          <div>
            <dt>Account</dt>
            <dd>{info.account}</dd>
          </div>
        )}
        {info?.model && (
          <div>
            <dt>Model</dt>
            <dd className="mono">{info.model}</dd>
          </div>
        )}
        {info?.mode && (
          <div>
            <dt>Mode</dt>
            <dd>{info.mode}</dd>
          </div>
        )}
      </dl>

      {info?.error && <p className="connection-error">{info.error}</p>}
      {info?.status === "NOT_CONFIGURED" && (
        <p className="connection-hint">Add the credentials to backend/.env and restart the backend. See the README for step-by-step setup.</p>
      )}
      {envPage && <p className="connection-hint">Using FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN from .env.</p>}
      {mockMode && <p className="connection-hint is-mock">Mock mode — tests and posts are simulated.</p>}
      {testResult && (
        <p className={`connection-test ${testResult.ok ? "is-ok" : "is-fail"}`}>
          {testResult.ok ? "Test passed" : `Test failed: ${testResult.error || testResult.status}`}
          {testResult.ok && describeTest(testResult) && ` — ${describeTest(testResult)}`}
        </p>
      )}

      <footer className="connection-actions">
        {service.oauth && info?.configured !== false && !mockMode && (
          <Button size="sm" variant={connected ? "secondary" : "primary"} icon={connected ? RefreshCw : Link2} loading={connecting} onClick={connect}>
            {connected ? "Reconnect" : "Connect"}
          </Button>
        )}
        <Button size="sm" icon={PlugZap} loading={testing} onClick={test}>
          Test connection
        </Button>
        {service.oauth && hasDbAccount && (
          <Button size="sm" variant="ghost" icon={Unlink} onClick={() => setConfirmDisconnect(true)}>
            Disconnect
          </Button>
        )}
      </footer>

      <ConfirmDialog
        open={confirmDisconnect}
        title={`Disconnect ${service.label}?`}
        tone="danger"
        confirmLabel="Disconnect"
        loading={disconnecting}
        onClose={() => setConfirmDisconnect(false)}
        onConfirm={async () => {
          await disconnect();
          setConfirmDisconnect(false);
        }}
      >
        Stored tokens are deleted. Publishing to {service.label} stops until you connect again.
      </ConfirmDialog>
    </article>
  );
}
