import { Link } from "react-router-dom";
import Card from "../../../../components/Card/Card";
import { formatCost, formatNumber } from "../../../../utils/format";
import "./UsageBreakdown.css";

function Table({ rows, columns, empty }) {
  if (!rows.length) return <p className="usage-empty">{empty}</p>;
  return (
    <div className="usage-table-wrap">
      <table className="usage-table">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={c.numeric ? "is-num" : ""}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c.key} className={c.numeric ? "is-num" : ""}>
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const METRICS = [
  { key: "requests", label: "Requests", numeric: true, render: (r) => formatNumber(r.requests) },
  { key: "total_tokens", label: "Tokens", numeric: true, render: (r) => formatNumber(r.total_tokens) },
  { key: "failed", label: "Failed", numeric: true, render: (r) => formatNumber(r.failed) },
  { key: "cost", label: "Est. cost", numeric: true, render: (r) => formatCost(r.cost) },
];

export default function UsageBreakdown({ usage }) {
  return (
    <section className="usage-breakdown" aria-label="Usage breakdown">
      <Card title="By model" subtitle="This month">
        <Table
          rows={usage.by_provider}
          empty="No AI requests this month."
          columns={[{ key: "model", label: "Model", render: (r) => <span className="mono">{`${r.provider} / ${r.model}`}</span> }, ...METRICS]}
        />
      </Card>
      <Card title="By request type" subtitle="This month">
        <Table rows={usage.by_type} empty="No AI requests this month." columns={[{ key: "request_type", label: "Type" }, ...METRICS]} />
      </Card>
      <Card title="Most expensive jobs" subtitle="Top 20 this month" className="usage-span">
        <Table
          rows={usage.by_job}
          empty="No job-linked AI usage yet."
          columns={[{ key: "job", label: "Job", render: (r) => <Link to={`/jobs/${r.job_id}`}>#{r.job_number ?? "—"}</Link> }, ...METRICS]}
        />
      </Card>
    </section>
  );
}
