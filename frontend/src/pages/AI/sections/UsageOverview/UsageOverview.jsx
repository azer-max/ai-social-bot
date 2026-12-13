import { AlertTriangle, Coins, Cpu, Send } from "lucide-react";
import Card from "../../../../components/Card/Card";
import BarChart from "../../../../components/Charts/BarChart";
import StatCard from "../../../../components/StatCard/StatCard";
import { formatCost, formatNumber } from "../../../../utils/format";
import "./UsageOverview.css";

const RANGES = [7, 30, 90];

export default function UsageOverview({ usage, loading, days, onDays }) {
  if (loading && !usage) return <div className="skeleton usage-skeleton" />;
  if (!usage) return null;
  const { today, month } = usage;

  return (
    <section className="usage-overview" aria-label="AI usage">
      <div className="usage-stats">
        <StatCard label="Requests today" value={formatNumber(today.requests)} icon={Send} tone="brand" hint={`${formatNumber(month.requests)} this month`} />
        <StatCard label="Tokens today" value={formatNumber(today.total_tokens)} icon={Cpu} tone="accent" hint={`${formatNumber(month.total_tokens)} this month`} />
        <StatCard label="Estimated cost today" value={formatCost(today.cost)} icon={Coins} tone="success" hint={`${formatCost(month.cost)} this month`} />
        <StatCard label="Failed requests" value={formatNumber(today.failed)} icon={AlertTriangle} tone="danger" hint={`${formatNumber(month.failed)} this month`} />
      </div>
      <Card
        title="Daily tokens"
        subtitle="Input vs output tokens. Costs are estimates based on the per-million prices in .env."
        actions={
          <div className="usage-range" role="group" aria-label="Range">
            {RANGES.map((r) => (
              <button key={r} type="button" className={days === r ? "is-active" : ""} onClick={() => onDays(r)}>
                {r}d
              </button>
            ))}
          </div>
        }
      >
        <BarChart
          data={usage.daily}
          format={formatNumber}
          series={[
            { key: "input_tokens", label: "Input tokens", color: "var(--brand)" },
            { key: "output_tokens", label: "Output tokens", color: "var(--accent)" },
          ]}
        />
      </Card>
    </section>
  );
}
