import "./StatusBadge.css";

export default function StatusBadge({ tone = "neutral", children, dot = true, className = "" }) {
  return (
    <span className={`badge badge-${tone} ${className}`}>
      {dot && <span className={`badge-dot ${tone === "progress" ? "animate-pulse-dot" : ""}`} aria-hidden />}
      {children}
    </span>
  );
}
