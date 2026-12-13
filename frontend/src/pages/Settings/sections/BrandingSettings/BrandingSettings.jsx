import Card from "../../../../components/Card/Card";
import Toggle from "../../../../components/Toggle/Toggle";
import "./BrandingSettings.css";

const FIELDS = [
  { key: "branding_title", label: "Title (calligraphy)", maxLength: 60, placeholder: "مكتب نسر البرية" },
  { key: "branding_subtitle", label: "Subtitle", maxLength: 80, placeholder: "شتاء 2026 • جملة فقط" },
  { key: "branding_footer", label: "Footer (phones)", maxLength: 80, placeholder: "01033933544 - 01220381472" },
];

const MODES = [
  { value: "ai", label: "Gemini AI" },
  { value: "overlay", label: "System (exact fonts)" },
];

export default function BrandingSettings({ values, onChange }) {
  const aiDrawn = values.branding_mode === "ai";
  return (
    <Card title="Photo branding" subtitle="Brand name, season and phone numbers written on every processed photo">
      <div className="branding-settings">
        <Toggle
          id="set-branding-enabled"
          label="Add branding to photos"
          description="Applies to newly processed or regenerated images. Empty lines are skipped."
          checked={values.branding_enabled}
          onChange={(v) => onChange("branding_enabled", v)}
        />
        <div className="branding-mode">
          <label className="label" htmlFor="set-branding-mode">
            Text drawn by
          </label>
          <select
            id="set-branding-mode"
            className="field"
            value={values.branding_mode ?? "overlay"}
            disabled={!values.branding_enabled}
            onChange={(e) => onChange("branding_mode", e.target.value)}
          >
            {MODES.map((mode) => (
              <option key={mode.value} value={mode.value}>
                {mode.label}
              </option>
            ))}
          </select>
          <p className={`settings-hint${aiDrawn ? " branding-mode-warning" : ""}`}>
            {aiDrawn
              ? "Gemini writes the text as part of the photo. It may misspell Arabic or digits — check the results. Use an image prompt that contains {{branding_title}}."
              : "Drawn by the system after editing with real Arabic fonts — always spelled exactly."}
          </p>
        </div>
        <div className="branding-fields">
          {FIELDS.map((field) => (
            <div key={field.key}>
              <label className="label" htmlFor={`set-${field.key}`}>
                {field.label}
              </label>
              <input
                id={`set-${field.key}`}
                className="field branding-input"
                dir="auto"
                maxLength={field.maxLength}
                placeholder={field.placeholder}
                value={values[field.key] ?? ""}
                disabled={!values.branding_enabled}
                onChange={(e) => onChange(field.key, e.target.value)}
              />
            </div>
          ))}
        </div>
      </div>
    </Card>
  );
}
