import { formatNumber } from "../../../../utils/format";
import "./MediaFilters.css";

const TYPES = [
  { id: "", label: "All" },
  { id: "ORIGINAL_IMAGE", label: "Originals" },
  { id: "PROCESSED_IMAGE", label: "AI processed" },
  { id: "VIDEO", label: "Videos" },
];

export default function MediaFilters({ type, total, onChange }) {
  return (
    <div className="media-filters">
      <div className="media-tabs" role="tablist" aria-label="Media type">
        {TYPES.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={type === t.id} className={`media-tab ${type === t.id ? "is-active" : ""}`} onClick={() => onChange(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      {total != null && <span className="media-total">{formatNumber(total)} files</span>}
    </div>
  );
}
