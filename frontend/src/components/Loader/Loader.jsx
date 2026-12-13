import "./Loader.css";

export default function Loader({ label, fullscreen = false, size = 22 }) {
  const spinner = (
    <div className="loader" role="status" aria-live="polite">
      <span className="loader-ring" style={{ width: size, height: size }} aria-hidden />
      {label && <span className="loader-label">{label}</span>}
      {!label && <span className="sr-only">Loading</span>}
    </div>
  );
  return fullscreen ? <div className="loader-fullscreen">{spinner}</div> : spinner;
}
