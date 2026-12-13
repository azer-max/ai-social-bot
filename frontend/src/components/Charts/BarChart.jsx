import { shortDate } from "../../utils/format";
import "./Charts.css";

/** Stacked/simple SVG bar chart. `series` = [{ key, color, label }] */
export default function BarChart({ data = [], series, height = 180, format = (v) => v }) {
  const max = Math.max(1, ...data.map((d) => series.reduce((sum, s) => sum + (d[s.key] || 0), 0)));
  const barWidth = 100 / Math.max(data.length, 1);
  return (
    <div className="chart">
      <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className="chart-svg" style={{ height }} role="img" aria-label="Bar chart">
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" x2="100" y1={height * f} y2={height * f} className="chart-grid" vectorEffect="non-scaling-stroke" />
        ))}
        {data.map((d, i) => {
          let offset = 0;
          return series.map((s) => {
            const value = d[s.key] || 0;
            const h = (value / max) * (height - 6);
            const y = height - offset - h;
            offset += h;
            return (
              <rect key={`${i}-${s.key}`} x={i * barWidth + barWidth * 0.18} y={y} width={barWidth * 0.64} height={h} rx="0.6" fill={s.color}>
                <title>{`${d.date ? shortDate(d.date) : ""} ${s.label}: ${format(value)}`}</title>
              </rect>
            );
          });
        })}
      </svg>
      <div className="chart-axis">
        {data.map((d, i) => (
          <span key={d.date || i} className={i % Math.ceil(data.length / 7) === 0 ? "" : "chart-axis-hidden"}>
            {d.date ? shortDate(d.date) : ""}
          </span>
        ))}
      </div>
      {series.length > 1 && (
        <div className="chart-legend">
          {series.map((s) => (
            <span key={s.key}>
              <i style={{ background: s.color }} /> {s.label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
