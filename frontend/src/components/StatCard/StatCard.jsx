import "./StatCard.css";

export default function StatCard({ label, value, icon: Icon, tone = "brand", hint }) {
  return (
    <div className={`stat-card stat-${tone}`}>
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        {Icon && (
          <span className="stat-icon" aria-hidden>
            <Icon size={16} />
          </span>
        )}
      </div>
      <p className="stat-value">{value ?? "—"}</p>
      {hint && <p className="stat-hint">{hint}</p>}
    </div>
  );
}
