import Card from "../../../../components/Card/Card";
import Toggle from "../../../../components/Toggle/Toggle";
import "./AISettings.css";

const PROVIDER_KEYS = { gemini: "GEMINI_API_KEY", fal: "FAL_API_KEY", replicate: "REPLICATE_API_TOKEN" };

export default function AISettings({ values, options, secrets, onChange }) {
  const providerKey = PROVIDER_KEYS[values.image_provider];
  const missingKey = providerKey && !secrets[providerKey];
  const batchApplies = values.image_provider === "gemini" && values.image_enhancement_enabled;

  return (
    <Card title="AI" subtitle="Gemini models, image enhancement and captions">
      <div className="settings-grid">
        <div>
          <label className="label" htmlFor="set-gemini-model">
            Gemini text/vision model
          </label>
          <input id="set-gemini-model" className="field mono" value={values.gemini_model} onChange={(e) => onChange("gemini_model", e.target.value.trim())} />
        </div>
        <div>
          <label className="label" htmlFor="set-gemini-image-model">
            Gemini image model
          </label>
          <input id="set-gemini-image-model" className="field mono" value={values.gemini_image_model} onChange={(e) => onChange("gemini_image_model", e.target.value.trim())} />
        </div>
        <div>
          <label className="label" htmlFor="set-gemini-fallbacks">
            Fallback text models
          </label>
          <input
            id="set-gemini-fallbacks"
            className="field mono"
            placeholder="gemini-3-flash-preview,gemini-3.1-flash-lite"
            value={values.gemini_fallback_models ?? ""}
            onChange={(e) => onChange("gemini_fallback_models", e.target.value.replace(/\s+/g, ""))}
          />
          <p className="settings-hint">Comma-separated. Tried in order when the main model is overloaded or rate limited.</p>
        </div>
        <div>
          <label className="label" htmlFor="set-language">
            Default caption language
          </label>
          <select id="set-language" className="field" value={values.caption_language} onChange={(e) => onChange("caption_language", e.target.value)}>
            {options.languages.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="set-provider">
            Image provider
          </label>
          <select id="set-provider" className="field" value={values.image_provider} onChange={(e) => onChange("image_provider", e.target.value)}>
            {options.image_providers.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          {missingKey && <p className="ai-settings-warning">{providerKey} is not set in .env — image processing will fail as NOT CONFIGURED. Choose "local" or disable enhancement.</p>}
        </div>
        <div>
          <label className="label" htmlFor="set-concurrency">
            Image concurrency
          </label>
          <input id="set-concurrency" type="number" min={1} max={20} className="field" value={values.image_concurrency} onChange={(e) => onChange("image_concurrency", Number(e.target.value))} />
          <p className="settings-hint">Parallel image AI requests (1–20)</p>
        </div>
        <div>
          <label className="label" htmlFor="set-max-images">
            Max images per job
          </label>
          <input id="set-max-images" type="number" min={1} max={100} className="field" value={values.max_images_per_job} onChange={(e) => onChange("max_images_per_job", Number(e.target.value))} />
        </div>
        <div>
          <label className="label" htmlFor="set-retries">
            Max retries per API call
          </label>
          <input id="set-retries" type="number" min={0} max={10} className="field" value={values.max_retries} onChange={(e) => onChange("max_retries", Number(e.target.value))} />
          <p className="settings-hint">Exponential backoff on transient errors</p>
        </div>
        <div className="ai-settings-toggle">
          <Toggle
            id="set-enhance"
            label="AI image enhancement"
            description="Improve lighting and composition before rendering"
            checked={values.image_enhancement_enabled}
            onChange={(v) => onChange("image_enhancement_enabled", v)}
          />
        </div>
        <div className="ai-settings-toggle">
          <Toggle
            id="set-batch-mode"
            label="Batch mode (≈50% cheaper, slower)"
            description={
              batchApplies
                ? "Sends all photos of a job as one Gemini Batch API job. Results usually arrive within minutes to a few hours (up to 24h). Single-photo redo stays instant."
                : "Only used when the image provider is gemini and AI enhancement is on."
            }
            checked={values.image_batch_mode}
            disabled={!batchApplies}
            onChange={(v) => onChange("image_batch_mode", v)}
          />
        </div>
      </div>
    </Card>
  );
}
