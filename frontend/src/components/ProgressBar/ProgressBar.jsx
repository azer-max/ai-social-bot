import "./ProgressBar.css";

export default function ProgressBar({ value = 0, active = false, tone = "brand", label, showValue = true }) {
  const pct = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div className="progress">
      {(label || showValue) && (
        <div className="progress-meta">
          <span className="progress-label">{label}</span>
          {showValue && <span className="progress-value">{pct}%</span>}
        </div>
      )}
      <div className="progress-track" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={label || "Progress"}>
        <div className={`progress-fill progress-${tone} ${active ? "progress-active" : ""}`} style={{ transform: `scaleX(${pct / 100})` }} />
      </div>
    </div>
  );
}
