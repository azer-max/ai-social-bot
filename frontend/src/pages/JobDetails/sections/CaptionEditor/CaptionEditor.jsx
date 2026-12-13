import { Hash, RefreshCw, Save, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi } from "../../../../services/endpoints";
import { formatDateTime } from "../../../../utils/format";
import "./CaptionEditor.css";

const EMPTY = { hook: "", caption: "", cta: "", hashtags: "", tiktok_caption: "", facebook_caption: "" };

function toForm(caption) {
  if (!caption) return EMPTY;
  return {
    hook: caption.hook,
    caption: caption.caption,
    cta: caption.cta,
    hashtags: caption.hashtags.join(" "),
    tiktok_caption: caption.tiktok_caption,
    facebook_caption: caption.facebook_caption,
  };
}

function parseHashtags(text) {
  return text
    .split(/[\s,]+/)
    .map((tag) => tag.trim())
    .filter(Boolean)
    .map((tag) => (tag.startsWith("#") ? tag : `#${tag}`));
}

function Field({ id, label, value, onChange, rows = 1, limit }) {
  const Tag = rows > 1 ? "textarea" : "input";
  return (
    <div className="caption-field">
      <div className="caption-field-head">
        <label className="label" htmlFor={id}>
          {label}
        </label>
        {limit && (
          <span className={`caption-count ${value.length > limit ? "is-over" : ""}`}>
            {value.length}/{limit}
          </span>
        )}
      </div>
      <Tag id={id} className="field rtl-auto" dir="auto" rows={rows > 1 ? rows : undefined} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}

export default function CaptionEditor({ job, onChanged }) {
  const [form, setForm] = useState(() => toForm(job.caption));
  const [regenerating, setRegenerating] = useState(null);
  const captionId = job.caption?.id;

  useEffect(() => {
    setForm(toForm(job.caption));
    setRegenerating(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [captionId]);

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));
  const dirty = JSON.stringify(form) !== JSON.stringify(toForm(job.caption));

  const [save, saving] = useAction(() => jobsApi.saveCaption(job.id, { ...form, hashtags: parseHashtags(form.hashtags) }), {
    success: (c) => `Caption v${c.version} saved`,
    error: "Could not save caption",
    onDone: onChanged,
  });
  const [regenerate] = useAction(
    async (mode) => {
      setRegenerating(mode);
      try {
        return await jobsApi.regenerateCaption(job.id, mode);
      } catch (err) {
        setRegenerating(null);
        throw err;
      }
    },
    { success: (r) => r.message, error: "Could not regenerate" }
  );

  return (
    <Card
      title="Caption"
      subtitle={
        job.caption
          ? `Version ${job.caption.version} of ${job.caption_versions} · ${job.caption.source} · ${job.caption.language} · ${formatDateTime(job.caption.created_at)}`
          : "Not generated yet"
      }
      actions={
        <div className="caption-actions">
          <Button size="sm" icon={Sparkles} loading={regenerating === "hook"} disabled={Boolean(regenerating)} onClick={() => regenerate("hook")}>
            New hook
          </Button>
          <Button size="sm" icon={Hash} loading={regenerating === "hashtags"} disabled={Boolean(regenerating)} onClick={() => regenerate("hashtags")}>
            New hashtags
          </Button>
          <Button size="sm" icon={RefreshCw} loading={regenerating === "full"} disabled={Boolean(regenerating)} onClick={() => regenerate("full")}>
            Regenerate all
          </Button>
        </div>
      }
    >
      <div className="caption-grid">
        <Field id="cap-hook" label="Hook" value={form.hook} onChange={set("hook")} limit={150} />
        <Field id="cap-cta" label="Call to action" value={form.cta} onChange={set("cta")} />
        <div className="caption-span">
          <Field id="cap-caption" label="Caption" value={form.caption} onChange={set("caption")} rows={4} />
        </div>
        <div className="caption-span">
          <Field id="cap-tags" label="Hashtags (space separated)" value={form.hashtags} onChange={set("hashtags")} />
        </div>
        <Field id="cap-tiktok" label="TikTok caption" value={form.tiktok_caption} onChange={set("tiktok_caption")} rows={4} limit={2200} />
        <Field id="cap-facebook" label="Facebook caption" value={form.facebook_caption} onChange={set("facebook_caption")} rows={4} limit={5000} />
      </div>
      <div className="caption-footer">
        {regenerating && <span className="caption-status">Gemini is writing a new {regenerating === "full" ? "caption" : regenerating}…</span>}
        <Button variant="primary" icon={Save} loading={saving} disabled={!dirty} onClick={save}>
          Save as new version
        </Button>
      </div>
    </Card>
  );
}
