import { Check, Circle, Loader2, MinusCircle, X } from "lucide-react";
import Card from "../../../../components/Card/Card";
import { STEP_LABELS } from "../../../../data/statusMeta";
import { formatDuration, formatTime } from "../../../../utils/format";
import "./JobTimeline.css";

const ICONS = { COMPLETED: Check, FAILED: X, RUNNING: Loader2, SKIPPED: MinusCircle, PENDING: Circle };

export default function JobTimeline({ steps }) {
  const sorted = [...steps].sort((a, b) => a.position - b.position);
  return (
    <Card title="Timeline" subtitle="Pipeline steps with timings">
      <ol className="timeline">
        {sorted.map((step) => {
          const Icon = ICONS[step.status] || Circle;
          return (
            <li key={step.id} className={`timeline-step is-${step.status.toLowerCase()}`}>
              <span className="timeline-icon" aria-hidden>
                <Icon size={13} className={step.status === "RUNNING" ? "animate-spin-slow" : ""} />
              </span>
              <div className="timeline-body">
                <div className="timeline-line">
                  <span className="timeline-name">{STEP_LABELS[step.name] || step.name}</span>
                  <span className="timeline-time">
                    {step.completed_at ? formatTime(step.completed_at) : step.started_at ? formatTime(step.started_at) : ""}
                    {step.duration_ms != null && ` · ${formatDuration(step.duration_ms)}`}
                    {step.attempts > 1 && ` · ${step.attempts} attempts`}
                  </span>
                </div>
                {step.error && <p className="timeline-error">{step.error}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
