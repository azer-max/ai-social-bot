import "./Card.css";

export default function Card({ title, subtitle, actions, children, className = "", padded = true, as: Tag = "section", ...props }) {
  return (
    <Tag className={`card ${className}`} {...props}>
      {(title || actions) && (
        <header className="card-header">
          <div className="min-w-0">
            {title && <h2 className="card-title">{title}</h2>}
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      <div className={padded ? "card-body" : ""}>{children}</div>
    </Tag>
  );
}
