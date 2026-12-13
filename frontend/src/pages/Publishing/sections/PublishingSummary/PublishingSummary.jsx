import Button from "../../../../components/Button/Button";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { ACCOUNT_STATUS, PLATFORMS, metaFor } from "../../../../data/statusMeta";
import { useStatusStore } from "../../../../stores/statusStore";
import "./PublishingSummary.css";

const NOTES = {
  tiktok: "Content Posting API. Unaudited apps can only post with SELF_ONLY privacy.",
  facebook: "Graph API Reels publishing to the connected Page.",
};

export default function PublishingSummary() {
  const status = useStatusStore((s) => s.status);

  return (
    <section className="publishing-summary" aria-label="Platform connections">
      {PLATFORMS.map(({ id, label }) => {
        const info = status?.[id];
        const meta = metaFor(ACCOUNT_STATUS, info?.status);
        return (
          <article key={id} className={`publishing-platform platform-${id}`}>
            <header>
              <span className="publishing-platform-name">
                <PlatformIcon platform={id} size={20} /> {label}
              </span>
              <StatusBadge tone={meta.tone}>{info ? meta.label : "Loading"}</StatusBadge>
            </header>
            <p className="publishing-platform-account">{info?.account ? `Account: ${info.account}` : "No account connected"}</p>
            {info?.error && <p className="publishing-platform-error">{info.error}</p>}
            <p className="publishing-platform-note">{NOTES[id]}</p>
            <Button size="sm" variant="ghost" to="/social-accounts">
              Manage connection
            </Button>
          </article>
        );
      })}
    </section>
  );
}
