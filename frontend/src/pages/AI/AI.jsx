import { useState } from "react";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { aiApi } from "../../services/endpoints";
import AIStatusPanel from "./sections/AIStatusPanel/AIStatusPanel";
import GenerationsList from "./sections/GenerationsList/GenerationsList";
import UsageBreakdown from "./sections/UsageBreakdown/UsageBreakdown";
import UsageOverview from "./sections/UsageOverview/UsageOverview";
import "./AI.css";

export default function AI() {
  const [days, setDays] = useState(30);
  const status = useApi(() => aiApi.status(), []);
  const usage = useApi(() => aiApi.usage(days), [days]);

  return (
    <div className="ai-page">
      <PageHeader title="AI" description="Gemini and image-provider configuration, token usage and every AI generation." />
      <AIStatusPanel status={status.data} error={status.error} />
      <UsageOverview usage={usage.data} loading={usage.loading} days={days} onDays={setDays} />
      {usage.data && <UsageBreakdown usage={usage.data} />}
      <GenerationsList />
    </div>
  );
}
