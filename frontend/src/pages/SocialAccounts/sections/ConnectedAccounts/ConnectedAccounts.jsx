import { CheckCircle2 } from "lucide-react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { ACCOUNT_STATUS, metaFor } from "../../../../data/statusMeta";
import { useAction } from "../../../../hooks/useAction";
import { socialApi } from "../../../../services/endpoints";
import { formatDateTime } from "../../../../utils/format";
import "./ConnectedAccounts.css";

export default function ConnectedAccounts({ accounts, onChanged }) {
  const [activate, activating] = useAction((id) => socialApi.activate(id), { success: (r) => r.message, error: "Could not switch account", onDone: onChanged });
  if (!accounts.length) return null;

  return (
    <Card title="Connected accounts" subtitle="When several Facebook Pages are connected, choose which one receives posts.">
      <ul className="accounts-list">
        {accounts.map((account) => {
          const status = metaFor(ACCOUNT_STATUS, account.status);
          return (
            <li key={account.id} className={`account-row ${account.is_active ? "is-active" : ""}`}>
              {account.avatar_url ? (
                <img src={account.avatar_url} alt="" className="account-avatar" referrerPolicy="no-referrer" />
              ) : (
                <span className="account-avatar">
                  <PlatformIcon platform={account.platform} size={16} />
                </span>
              )}
              <div className="account-info">
                <p className="account-name">
                  {account.name || account.username || account.external_id}
                  {account.is_active && (
                    <span className="account-active">
                      <CheckCircle2 size={12} aria-hidden /> Publishing target
                    </span>
                  )}
                </p>
                <p className="account-meta">
                  {account.platform} · ID {account.external_id}
                  {account.expires_at ? ` · token expires ${formatDateTime(account.expires_at)}` : ""}
                  {account.last_checked_at ? ` · checked ${formatDateTime(account.last_checked_at)}` : ""}
                </p>
                {account.scopes && <p className="account-scopes mono">{account.scopes}</p>}
                {account.last_error && <p className="account-error">{account.last_error}</p>}
              </div>
              <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
              {!account.is_active && (
                <Button size="sm" loading={activating} onClick={() => activate(account.id)}>
                  Use for publishing
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
