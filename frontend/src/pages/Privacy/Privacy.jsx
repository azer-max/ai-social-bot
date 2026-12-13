import LegalDocument from "../../components/LegalDocument/LegalDocument";
import { privacy } from "../../data/legal";
import "./Privacy.css";

export default function Privacy() {
  return (
    <main className="privacy-page">
      <LegalDocument document={privacy} />
    </main>
  );
}
