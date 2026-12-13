import { AlertTriangle, Send } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { ACCOUNT_STATUS, PLATFORMS, metaFor } from "../../../../data/statusMeta";
import { jobsApi } from "../../../../services/endpoints";
import { useStatusStore } from "../../../../stores/statusStore";
import { toast } from "../../../../stores/toastStore";
import "./PublishForm.css";

const LIMITS = { tiktok: 2200, facebook: 5000 };
const READY_STATUSES = new Set(["CONNECTED", "MOCK"]);

function defaultText(caption, platform) {
  if (!caption) return "";
  const tags = caption.hashtags.join(" ");
  const body =
    platform === "tiktok"
      ? caption.tiktok_caption || caption.hook || caption.caption
      : caption.facebook_caption || [caption.hook, caption.caption, caption.cta].filter(Boolean).join("\n\n");
  return `${body}\n\n${tags}`.trim();
}

export default function PublishForm({ job }) {
  const navigate = useNavigate();
  const status = useStatusStore((s) => s.status);
  const initial = useMemo(() => Object.fromEntries(PLATFORMS.map((p) => [p.id, defaultText(job.caption, p.id)])), [job.caption]);
  const [texts, setTexts] = useState(initial);
  const [selected, setSelected] = useState(() => new Set());
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);

  const published = Object.fromEntries(job.publication_list.filter((p) => ["PUBLISHED", "DRAFT_SENT"].includes(p.status)).map((p) => [p.platform, p]));

  function toggle(id) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function publish() {
    setPending(true);
    try {
      const platforms = [...selected];
      const overrides = Object.fromEntries(platforms.filter((p) => texts[p] !== initial[p]).map((p) => [p, texts[p]]));
      const result = await jobsApi.publish(job.id, platforms, overrides);
      toast.success("Publishing started", result.message);
      navigate(`/jobs/${job.id}`);
    } catch (err) {
      toast.error("Could not publish", err.message);
    } finally {
      setPending(false);
      setConfirming(false);
    }
  }

  const overLimit = [...selected].some((p) => texts[p].length > LIMITS[p]);

  return (
    <Card title="Platforms & text" subtitle="Text edits here apply to this publish only. Edit the caption on the job page to save a new version.">
      <div className="publish-platforms">
        {PLATFORMS.map(({ id, label }) => {
          const account = status?.[id];
          const accountMeta = metaFor(ACCOUNT_STATUS, account?.status);
          const ready = READY_STATUSES.has(account?.status);
          const checked = selected.has(id);
          return (
            <section key={id} className={`publish-platform ${checked ? "is-selected" : ""}`}>
              <label className="publish-platform-head">
                <input type="checkbox" checked={checked} disabled={!ready} onChange={() => toggle(id)} />
                <PlatformIcon platform={id} size={18} />
                <span className="publish-platform-name">{label}</span>
                <StatusBadge tone={accountMeta.tone}>{accountMeta.label}</StatusBadge>
              </label>
              {account?.account && <p className="publish-platform-account">Account: {account.account}</p>}
              {!ready && (
                <p className="publish-platform-warning">
                  <AlertTriangle size={13} aria-hidden /> Connect {label} on the Social Accounts page before publishing.
                </p>
              )}
              {published[id] && (
                <p className="publish-platform-warning">
                  <AlertTriangle size={13} aria-hidden /> Already {published[id].status === "DRAFT_SENT" ? "sent to the TikTok inbox" : "published"} — publishing again creates a duplicate post.
                </p>
              )}
              <div className="publish-text-head">
                <label className="label" htmlFor={`text-${id}`}>
                  Post text
                </label>
                <span className={`publish-count ${texts[id].length > LIMITS[id] ? "is-over" : ""}`}>
                  {texts[id].length}/{LIMITS[id]}
                </span>
              </div>
              <textarea
                id={`text-${id}`}
                className="field rtl-auto"
                dir="auto"
                rows={7}
                value={texts[id]}
                onChange={(e) => setTexts((t) => ({ ...t, [id]: e.target.value }))}
              />
            </section>
          );
        })}
      </div>
      {status?.mock_mode && <p className="publish-mock">Mock mode is on: nothing will actually be posted.</p>}
      <div className="publish-footer">
        <Button variant="primary" icon={Send} disabled={!selected.size || overLimit} onClick={() => setConfirming(true)}>
          Publish to {selected.size ? [...selected].map((p) => PLATFORMS.find((x) => x.id === p).label).join(" + ") : "…"}
        </Button>
      </div>

      <ConfirmDialog
        open={confirming}
        title="Confirm publishing"
        confirmLabel="Publish now"
        loading={pending}
        onClose={() => setConfirming(false)}
        onConfirm={publish}
      >
        JOB #{job.number} will be posted to {[...selected].map((p) => PLATFORMS.find((x) => x.id === p).label).join(" and ")}. Results are reported only after each platform
        confirms them.
      </ConfirmDialog>
    </Card>
  );
}
