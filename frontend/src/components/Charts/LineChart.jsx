import { shortDate } from "../../utils/format";
import "./Charts.css";

export default function LineChart({ data = [], valueKey = "value", color = "var(--accent)", height = 180, format = (v) => v, maxValue }) {
  const values = data.map((d) => d[valueKey]);
  const numeric = values.filter((v) => v !== null && v !== undefined);
  const max = maxValue ?? Math.max(1, ...numeric);
  const step = data.length > 1 ? 100 / (data.length - 1) : 100;
  const points = data
    .map((d, i) => (d[valueKey] === null || d[valueKey] === undefined ? null : [i * step, height - 8 - (d[valueKey] / max) * (height - 16)]))
    .filter(Boolean);
  const path = points.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join(" ");
  const area = points.length ? `${path} L${points[points.length - 1][0]},${height} L${points[0][0]},${height} Z` : "";
  const gradientId = `grad-${valueKey}-${color.replace(/[^a-z]/gi, "")}`;

  return (
    <div className="chart">
      <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className="chart-svg" style={{ height }} role="img" aria-label="Line chart">
        <defs>
          <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.28" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" x2="100" y1={height * f} y2={height * f} className="chart-grid" vectorEffect="non-scaling-stroke" />
        ))}
        {area && <path d={area} fill={`url(#${gradientId})`} />}
        {path && <path d={path} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />}
        {points.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r="0.9" fill={color}>
            <title>{format(numeric[i])}</title>
          </circle>
        ))}
      </svg>
      <div className="chart-axis">
        {data.map((d, i) => (
          <span key={d.date || i} className={i % Math.ceil(data.length / 7) === 0 ? "" : "chart-axis-hidden"}>
            {d.date ? shortDate(d.date) : ""}
          </span>
        ))}
      </div>
      {!numeric.length && <p className="chart-empty">No data yet</p>}
    </div>
  );
}
