import { Check, Circle, Dot, Eye, ImageIcon, Send, X } from "lucide-react";
import { Link } from "react-router-dom";
import { ACTIVE_STATUSES, JOB_STATUS, PUBLICATION_STATUS, metaFor } from "../../data/statusMeta";
import { mediaUrl } from "../../services/api";
import { formatDateTime } from "../../utils/format";
import Button from "../Button/Button";
import PlatformIcon from "../PlatformIcon/PlatformIcon";
import ProgressBar from "../ProgressBar/ProgressBar";
import StatusBadge from "../StatusBadge/StatusBadge";
import "./JobCard.css";

const STAGES = [
  { label: "Telegram", steps: ["TELEGRAM_RECEIVED", "DOWNLOAD"] },
  { label: "AI Processing", steps: ["ANALYZE", "PROCESS_IMAGES", "GENERATE_COPY", "SELECT_MUSIC"] },
  { label: "Video", steps: ["RENDER_VIDEO"] },
  { label: "Review", steps: ["READY_FOR_REVIEW"] },
];

function stageState(steps, stepStatus) {
  const values = steps.map((s) => stepStatus[s]).filter(Boolean);
  if (values.some((v) => v === "FAILED")) return "failed";
  if (values.length && values.every((v) => v === "COMPLETED" || v === "SKIPPED")) return "done";
  if (values.some((v) => v === "RUNNING" || v === "COMPLETED")) return "active";
  return "pending";
}

const STAGE_ICON = { done: Check, failed: X, active: Dot, pending: Circle };

export default function JobCard({ job, onPreview }) {
  const status = metaFor(JOB_STATUS, job.status);
  const active = ACTIVE_STATUSES.has(job.status);
  const canPublish = ["READY_FOR_REVIEW", "PARTIALLY_PUBLISHED", "FAILED"].includes(job.status) && job.step_status?.RENDER_VIDEO === "COMPLETED";

  return (
    <article className="job-card animate-fade-in">
      <Link to={`/jobs/${job.id}`} className="job-card-thumb" aria-label={`Open job ${job.number}`}>
        {job.thumbnail_id ? (
          <img src={mediaUrl(job.thumbnail_id)} alt={`Job ${job.number} preview`} loading="lazy" />
        ) : (
          <ImageIcon size={22} aria-hidden />
        )}
      </Link>
      <div className="job-card-body">
        <header className="job-card-header">
          <Link to={`/jobs/${job.id}`} className="job-card-title">
            JOB #{job.number}
          </Link>
          <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
        </header>
        <p className="job-card-meta">
          {job.image_count} image{job.image_count === 1 ? "" : "s"} · {formatDateTime(job.created_at)}
          {job.source === "DASHBOARD" ? " · Upload" : job.telegram_username ? ` · @${job.telegram_username}` : ""}
        </p>

        {active ? (
          <div className="job-card-progress">
            <ProgressBar value={job.progress} active label={job.progress_message || status.label} />
          </div>
        ) : (
          <ul className="job-card-stages">
            {STAGES.map((stage) => {
              const state = stageState(stage.steps, job.step_status || {});
              const Icon = STAGE_ICON[state];
              return (
                <li key={stage.label} className={`stage stage-${state}`}>
                  <Icon size={13} aria-hidden /> {stage.label}
                </li>
              );
            })}
          </ul>
        )}

        <dl className="job-card-platforms">
          {["tiktok", "facebook"].map((platform) => {
            const pub = metaFor(PUBLICATION_STATUS, job.publication_status?.[platform] || "PENDING");
            return (
              <div key={platform}>
                <dt>
                  <PlatformIcon platform={platform} size={13} /> {platform === "tiktok" ? "TikTok" : "Facebook"}
                </dt>
                <dd className={`pub-${pub.tone}`}>{pub.label}</dd>
              </div>
            );
          })}
        </dl>

        {job.error_message && job.status === "FAILED" && <p className="job-card-error">{job.error_message}</p>}

        <footer className="job-card-actions">
          <Button size="sm" to={`/jobs/${job.id}`}>
            Open
          </Button>
          {onPreview && (
            <Button size="sm" variant="ghost" icon={Eye} onClick={() => onPreview(job)} disabled={job.step_status?.RENDER_VIDEO !== "COMPLETED"}>
              Preview
            </Button>
          )}
          {canPublish && (
            <Button size="sm" variant="primary" icon={Send} to={`/jobs/${job.id}/publish`}>
              Publish
            </Button>
          )}
        </footer>
      </div>
    </article>
  );
}
