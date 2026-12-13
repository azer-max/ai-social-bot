import { ScanSearch } from "lucide-react";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import "./AnalysisPanel.css";

const FIELDS = [
  ["subject", "Subject"],
  ["product", "Product"],
  ["style", "Style"],
  ["location", "Location"],
  ["audience", "Audience"],
  ["tone", "Tone"],
  ["content_angle", "Content angle"],
  ["music_mood", "Music mood"],
];

function display(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function AnalysisPanel({ analysis }) {
  if (!analysis) {
    return (
      <Card title="AI analysis">
        <EmptyState icon={ScanSearch} title="Not analyzed yet" description="Gemini's understanding of the images appears here." />
      </Card>
    );
  }
  const known = new Set([...FIELDS.map(([k]) => k), "colors"]);
  const extra = Object.entries(analysis).filter(([key, value]) => !known.has(key) && value !== null && value !== "");

  return (
    <Card title="AI analysis" subtitle="What Gemini understood from the images">
      <dl className="analysis-grid">
        {FIELDS.map(([key, label]) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd className="rtl-auto" dir="auto">
              {display(analysis[key])}
            </dd>
          </div>
        ))}
        <div>
          <dt>Colors</dt>
          <dd className="analysis-colors">
            {Array.isArray(analysis.colors) && analysis.colors.length
              ? analysis.colors.map((c) => (
                  <span key={c} className="analysis-chip">
                    {c}
                  </span>
                ))
              : "—"}
          </dd>
        </div>
        {extra.map(([key, value]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd className="rtl-auto" dir="auto">
              {display(value)}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
