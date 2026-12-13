import Card from "../../../../components/Card/Card";
import Toggle from "../../../../components/Toggle/Toggle";
import { PLATFORMS } from "../../../../data/statusMeta";
import "./AutomationSettings.css";

export default function AutomationSettings({ values, options, onChange }) {
  function togglePlatform(id, checked) {
    const next = new Set(values.default_platforms);
    if (checked) next.add(id);
    else next.delete(id);
    onChange(
      "default_platforms",
      PLATFORMS.map((p) => p.id).filter((p) => next.has(p))
    );
  }

  return (
    <div className="automation-settings">
      <Card title="Telegram" subtitle="What happens when photos arrive">
        <div className="automation-toggles">
          <Toggle
            id="set-tg-auto"
            label="Process automatically"
            description="Start as soon as a batch is received (ignored when the bot is set to ask first). Off = the bot always shows its Arabic options menu."
            checked={values.telegram_auto_process}
            onChange={(v) => onChange("telegram_auto_process", v)}
          />
          <div>
            <label className="label" htmlFor="set-tg-target">
              When new photos arrive
            </label>
            <select id="set-tg-target" className="field" value={values.telegram_default_target} onChange={(e) => onChange("telegram_default_target", e.target.value)}>
              <option value="ask">Ask first: show the options menu (default)</option>
              <option value="publish">Images → video → publish</option>
              <option value="video">Images → video (publish manually)</option>
              <option value="images">Images only</option>
            </select>
            <p className="settings-hint">
              Same as the /mode command in the bot. The menu offers: video only (no AI), AI-edit images (fast or economical batch), publish photos or video, or everything.
            </p>
          </div>
          <Toggle
            id="set-tg-images"
            label="Send images when ready"
            description="Send the processed photos back to the chat as albums"
            checked={values.telegram_send_images}
            onChange={(v) => onChange("telegram_send_images", v)}
          />
          <Toggle
            id="set-tg-video"
            label="Send video when ready"
            description="Upload the finished MP4 to the chat (Telegram limit 50MB)"
            checked={values.telegram_send_video}
            onChange={(v) => onChange("telegram_send_video", v)}
          />
          <Toggle
            id="set-tg-caption"
            label="Send caption when ready"
            description="Include the hook, caption and hashtags in the notification"
            checked={values.telegram_send_caption}
            onChange={(v) => onChange("telegram_send_caption", v)}
          />
        </div>
      </Card>

      <Card title="Publishing" subtitle="Platform behaviour (credentials are configured on Social Accounts)">
        <div className="automation-fields">
          <div>
            <label className="label" htmlFor="set-tt-mode">
              TikTok post mode
            </label>
            <select id="set-tt-mode" className="field" value={values.tiktok_post_mode} onChange={(e) => onChange("tiktok_post_mode", e.target.value)}>
              <option value="direct">Direct post (video.publish)</option>
              <option value="inbox">Send to inbox as draft (video.upload)</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="set-tt-privacy">
              TikTok privacy level
            </label>
            <select id="set-tt-privacy" className="field" value={values.tiktok_privacy_level} onChange={(e) => onChange("tiktok_privacy_level", e.target.value)}>
              {options.tiktok_privacy_levels.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <p className="settings-hint">Unaudited TikTok apps can only post as SELF_ONLY.</p>
          </div>
          <div>
            <label className="label" htmlFor="set-fb-mode">
              Facebook publish mode
            </label>
            <select id="set-fb-mode" className="field" value={values.facebook_publish_mode} onChange={(e) => onChange("facebook_publish_mode", e.target.value)}>
              <option value="reels">Reel</option>
              <option value="video">Regular Page video</option>
            </select>
          </div>
          <fieldset className="automation-platforms">
            <legend className="label">Pre-selected platforms (Telegram /publish)</legend>
            {PLATFORMS.map((p) => (
              <label key={p.id}>
                <input type="checkbox" checked={values.default_platforms.includes(p.id)} onChange={(e) => togglePlatform(p.id, e.target.checked)} />
                {p.label}
              </label>
            ))}
          </fieldset>
        </div>
      </Card>
    </div>
  );
}
