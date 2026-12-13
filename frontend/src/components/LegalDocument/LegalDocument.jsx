import { Link } from "react-router-dom";
import "./LegalDocument.css";

export default function LegalDocument({ document }) {
  return (
    <article className="legal-doc">
      <header className="legal-doc__header">
        <p className="legal-doc__brand">AI Social Studio</p>
        <h1 className="legal-doc__title">{document.title}</h1>
        <p className="legal-doc__updated">Last updated: {document.updated}</p>
        <p className="legal-doc__intro">{document.intro}</p>
      </header>

      {document.sections.map((section) => (
        <section key={section.heading} className="legal-doc__section">
          <h2>{section.heading}</h2>
          {section.body.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
        </section>
      ))}

      <footer className="legal-doc__footer">
        <Link to="/terms">Terms of Service</Link>
        <Link to="/privacy">Privacy Policy</Link>
      </footer>
    </article>
  );
}
