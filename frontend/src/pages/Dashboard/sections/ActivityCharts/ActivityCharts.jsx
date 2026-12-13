import Card from "../../../../components/Card/Card";
import BarChart from "../../../../components/Charts/BarChart";
import LineChart from "../../../../components/Charts/LineChart";
import { formatCost, formatNumber, formatSeconds } from "../../../../utils/format";
import "./ActivityCharts.css";

export default function ActivityCharts({ stats }) {
  const totalTokens = stats.ai_usage.reduce((sum, d) => sum + d.tokens, 0);
  const totalCost = stats.ai_usage.reduce((sum, d) => sum + d.cost, 0);

  return (
    <section className="activity-charts" aria-label="Activity charts">
      <Card title="Jobs per day" subtitle="Last 14 days">
        <BarChart data={stats.jobs_per_day} series={[{ key: "value", label: "Jobs", color: "var(--brand)" }]} />
      </Card>
      <Card title="Publishing results" subtitle="Successful vs failed platform posts">
        <BarChart
          data={stats.publishing_success}
          series={[
            { key: "success", label: "Successful", color: "var(--success)" },
            { key: "failed", label: "Failed", color: "var(--danger)" },
          ]}
        />
      </Card>
      <Card title="AI usage" subtitle={`${formatNumber(totalTokens)} tokens · ${formatCost(totalCost)} estimated`}>
        <LineChart data={stats.ai_usage} valueKey="tokens" color="var(--gemini)" format={(v) => `${formatNumber(v)} tokens`} />
      </Card>
      <Card title="Average processing time" subtitle="From queue to ready for review">
        <LineChart data={stats.processing_time} color="var(--accent)" format={formatSeconds} />
      </Card>
    </section>
  );
}
