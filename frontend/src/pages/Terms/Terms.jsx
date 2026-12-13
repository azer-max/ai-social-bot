import LegalDocument from "../../components/LegalDocument/LegalDocument";
import { terms } from "../../data/legal";
import "./Terms.css";

export default function Terms() {
  return (
    <main className="terms-page">
      <LegalDocument document={terms} />
    </main>
  );
}
