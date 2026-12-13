import { useEffect, useState } from "react";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { aiApi } from "../../services/endpoints";
import PromptEditor from "./sections/PromptEditor/PromptEditor";
import PromptList from "./sections/PromptList/PromptList";
import PromptTester from "./sections/PromptTester/PromptTester";
import "./Prompts.css";

export default function Prompts() {
  const { data: prompts, loading, reload } = useApi(() => aiApi.prompts(), []);
  const [selectedId, setSelectedId] = useState(null);
  const selected = prompts?.find((p) => p.id === selectedId) || null;

  useEffect(() => {
    if (prompts?.length && !prompts.some((p) => p.id === selectedId)) {
      setSelectedId((prompts.find((p) => p.active) || prompts[0]).id);
    }
  }, [prompts, selectedId]);

  async function handleChanged(nextId) {
    await reload();
    if (nextId) setSelectedId(nextId);
  }

  return (
    <div className="prompts-page">
      <PageHeader title="Prompts" description="Every AI prompt is versioned in the database. Edit, test and activate versions without redeploying." />
      <div className="prompts-layout">
        <PromptList prompts={prompts} loading={loading} selectedId={selectedId} onSelect={setSelectedId} />
        <div className="prompts-main">
          {selected && <PromptEditor key={selected.id} prompt={selected} onChanged={handleChanged} />}
          {selected && <PromptTester key={`test-${selected.id}`} prompt={selected} />}
        </div>
      </div>
    </div>
  );
}
