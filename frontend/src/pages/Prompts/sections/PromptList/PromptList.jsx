import Card from "../../../../components/Card/Card";
import Loader from "../../../../components/Loader/Loader";
import "./PromptList.css";

export default function PromptList({ prompts, loading, selectedId, onSelect }) {
  const groups = {};
  (prompts || []).forEach((p) => {
    (groups[p.type] ||= []).push(p);
  });

  return (
    <Card title="Prompt library" padded={false} className="prompt-list-card">
      {loading && !prompts ? (
        <Loader />
      ) : (
        <nav className="prompt-list" aria-label="Prompts">
          {Object.entries(groups).map(([type, versions]) => (
            <div key={type} className="prompt-group">
              <p className="prompt-group-title">{type.replaceAll("_", " ")}</p>
              <ul>
                {versions.map((p) => (
                  <li key={p.id}>
                    <button type="button" className={`prompt-item ${p.id === selectedId ? "is-selected" : ""}`} onClick={() => onSelect(p.id)} aria-current={p.id === selectedId}>
                      <span className="prompt-item-version">v{p.version}</span>
                      <span className="prompt-item-name">{p.name}</span>
                      {p.active && <span className="prompt-item-active">Active</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      )}
    </Card>
  );
}
