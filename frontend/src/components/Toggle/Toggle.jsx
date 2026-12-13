import "./Toggle.css";

export default function Toggle({ id, label, description, checked, onChange, disabled }) {
  return (
    <label className={`toggle ${disabled ? "is-disabled" : ""}`} htmlFor={id}>
      <span className="toggle-text">
        <span className="toggle-label">{label}</span>
        {description && <span className="toggle-desc">{description}</span>}
      </span>
      <input id={id} type="checkbox" role="switch" className="toggle-input" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="toggle-track" aria-hidden>
        <span className="toggle-thumb" />
      </span>
    </label>
  );
}
