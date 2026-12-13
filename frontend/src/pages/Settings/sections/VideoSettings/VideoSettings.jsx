import Card from "../../../../components/Card/Card";
import Toggle from "../../../../components/Toggle/Toggle";
import "./VideoSettings.css";

const MUSIC_MODES = [
  {
    value: "smart",
    label: "Smart random – best fits by track notes (recommended)",
    hint: "Scores every track's listening notes (energy, character, tempo, length, beat) against the photos' mood and the video length, then picks at random among the best fits. Never repeats the last few tracks. No AI cost.",
  },
  { value: "random", label: "Random – matching mood folder first", hint: "Random track from the mood Gemini detected, any track if that mood folder is empty. Never repeats the last few tracks. No AI cost." },
  { value: "any", label: "Random – any mood", hint: "Random track from the whole library, ignoring mood. Never repeats the last few tracks. No AI cost." },
  { value: "ai", label: "Gemini picks", hint: "Gemini chooses the track (one paid AI call per video); random if it is unavailable." },
];

const SMART_TOGGLES = [
  { key: "video_smart_motion", label: "Smart camera motion", description: "Varied zoom in / zoom out / pans aimed at the subject, with smooth easing and a quick zoom intro." },
  { key: "video_beat_sync", label: "Cut on the beat", description: "Detects the music's tempo and lands every transition on a beat. Photo length snaps to the beat." },
  { key: "video_smart_order", label: "Best photo first", description: "Opens with the sharpest, best-exposed photo; the rest keep your order." },
  { key: "video_end_card", label: "Branding end card", description: "Closing card with the branding lines. Only when branding is on and drawn by the system (AI-drawn photos already show it)." },
];

const NUMBER_FIELDS = [
  { key: "image_duration", label: "Seconds per image", min: 0.5, max: 6, step: 0.05 },
  { key: "transition_duration", label: "Transition seconds", min: 0, max: 1.5, step: 0.05 },
  { key: "zoom_intensity", label: "Ken Burns zoom", min: 0, max: 0.4, step: 0.01, hint: "0 = static, 0.12 = subtle, 0.4 = strong" },
  { key: "video_width", label: "Width (px)", min: 360, max: 2160, step: 2 },
  { key: "video_height", label: "Height (px)", min: 640, max: 3840, step: 2 },
  { key: "video_fps", label: "Frames per second", min: 15, max: 60, step: 1 },
];

const PRESETS = [
  { label: "1080×1920 (recommended)", width: 1080, height: 1920 },
  { label: "720×1280 (faster)", width: 720, height: 1280 },
];

export default function VideoSettings({ values, options, onChange }) {
  const musicMode = MUSIC_MODES.find((m) => m.value === values.music_selection) ?? MUSIC_MODES[0];
  return (
    <Card title="Video" subtitle="FFmpeg rendering for 9:16 vertical videos (H.264 / AAC)">
      <div className="settings-grid">
        {NUMBER_FIELDS.map((f) => (
          <div key={f.key}>
            <label className="label" htmlFor={`set-${f.key}`}>
              {f.label}
            </label>
            <input
              id={`set-${f.key}`}
              type="number"
              className="field"
              min={f.min}
              max={f.max}
              step={f.step}
              value={values[f.key]}
              onChange={(e) => onChange(f.key, Number(e.target.value))}
            />
            {f.hint && <p className="settings-hint">{f.hint}</p>}
          </div>
        ))}
        <div>
          <label className="label" htmlFor="set-transition">
            Transition
          </label>
          <select id="set-transition" className="field" value={values.video_transition} onChange={(e) => onChange("video_transition", e.target.value)}>
            {options.transitions.map((t) => (
              <option key={t} value={t}>
                {t === "mixed" ? "mixed (varied, recommended)" : t}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="set-music-selection">
            Music selection
          </label>
          <select id="set-music-selection" className="field" value={musicMode.value} onChange={(e) => onChange("music_selection", e.target.value)}>
            {MUSIC_MODES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
          <p className="settings-hint">{musicMode.hint}</p>
        </div>
        <div className="video-presets">
          <span className="label">Resolution presets</span>
          <div>
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                className={values.video_width === p.width && values.video_height === p.height ? "is-active" : ""}
                onClick={() => {
                  onChange("video_width", p.width);
                  onChange("video_height", p.height);
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="video-smart">
        <span className="label">Smart video (free, no AI calls)</span>
        <div className="video-smart-toggles">
          {SMART_TOGGLES.map((t) => (
            <Toggle
              key={t.key}
              id={`set-${t.key}`}
              label={t.label}
              description={t.description}
              checked={values[t.key] ?? true}
              onChange={(v) => onChange(t.key, v)}
            />
          ))}
        </div>
      </div>
      <p className="video-estimate">
        A 10-image video lasts about {(10 * values.image_duration).toFixed(1)}s{values.video_beat_sync ? " (each photo snaps to the nearest whole number of beats)" : ""}. Changes apply to new renders; use “Re-render” on a job, or
        “🎵 موسيقى أخرى” in Telegram, to apply them to an existing video.
      </p>
    </Card>
  );
}
