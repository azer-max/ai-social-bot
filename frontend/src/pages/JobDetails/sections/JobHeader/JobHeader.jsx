import { ArrowLeft, Ban, Clapperboard, Play, RotateCcw, Send, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import Button from "../../../../components/Button/Button";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import ProgressBar from "../../../../components/ProgressBar/ProgressBar";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { ACTIVE_STATUSES, JOB_STATUS, metaFor } from "../../../../data/statusMeta";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi } from "../../../../services/endpoints";
import { formatDateTime, formatSeconds } from "../../../../utils/format";
import "./JobHeader.css";

export default function JobHeader({ job, onChanged }) {
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(null);
  const status = metaFor(JOB_STATUS, job.status);
  const active = ACTIVE_STATUSES.has(job.status);
  const videoReady = job.video?.status === "READY";

  const [process, processing] = useAction(() => jobsApi.process(job.id), { success: (r) => r.message, error: "Could not start processing", onDone: onChanged });
  const [makeVideo, makingVideo] = useAction(() => jobsApi.process(job.id, "video"), { success: (r) => r.message, error: "Could not start the video", onDone: onChanged });
  const [retry, retrying] = useAction(() => jobsApi.retry(job.id), { success: (r) => r.message, error: "Retry failed", onDone: onChanged });
  const [cancel, cancelling] = useAction(() => jobsApi.cancel(job.id), { success: "Job cancelled", error: "Cancel failed", onDone: onChanged });
  const [remove, removing] = useAction(() => jobsApi.remove(job.id), { success: "Job deleted", error: "Delete failed", onDone: () => navigate("/jobs") });

  const meta = [
    ["Source", job.source === "TELEGRAM" ? `Telegram${job.telegram_username ? ` · @${job.telegram_username}` : ""}` : "Dashboard upload"],
    ["Images", job.image_count],
    ["Language", job.language],
    ["Created", formatDateTime(job.created_at)],
    ["Processing", formatSeconds(job.processing_seconds)],
    ["Publishing", formatSeconds(job.publishing_seconds)],
    ["Retries", job.retry_count],
  ];

  return (
    <header className="job-header">
      <Link to="/jobs" className="job-header-back">
        <ArrowLeft size={15} aria-hidden /> All jobs
      </Link>
      <div className="job-header-row">
        <div className="job-header-title">
          <h1>JOB #{job.number}</h1>
          <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
          <span className="job-header-code mono">{job.code}</span>
        </div>
        <div className="job-header-actions">
          {["RECEIVED", "CANCELLED"].includes(job.status) && (
            <Button icon={Play} variant="primary" loading={processing} onClick={process}>
              Process
            </Button>
          )}
          {job.status === "IMAGES_READY" && (
            <Button icon={Clapperboard} variant="primary" loading={makingVideo} onClick={makeVideo}>
              Make video
            </Button>
          )}
          {["FAILED", "PARTIALLY_PUBLISHED"].includes(job.status) && (
            <Button icon={RotateCcw} loading={retrying} onClick={retry}>
              Retry failed steps
            </Button>
          )}
          {active && (
            <Button icon={Ban} variant="danger" onClick={() => setConfirm("cancel")}>
              Cancel
            </Button>
          )}
          {videoReady && !active && (
            <Button icon={Send} variant="primary" to={`/jobs/${job.id}/publish`}>
              Publish
            </Button>
          )}
          {!active && (
            <Button icon={Trash2} variant="ghost" onClick={() => setConfirm("delete")} aria-label="Delete job" />
          )}
        </div>
      </div>

      {(active || job.status === "QUEUED") && (
        <div className="job-header-progress">
          <ProgressBar value={job.progress} active label={job.progress_message || status.label} />
        </div>
      )}
      {job.status === "FAILED" && job.error_message && (
        <p className="job-header-error" role="alert">
          {job.error_message}
        </p>
      )}

      <dl className="job-header-meta">
        {meta.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? "—"}</dd>
          </div>
        ))}
      </dl>

      <ConfirmDialog
        open={confirm === "cancel"}
        title="Cancel this job?"
        tone="danger"
        confirmLabel="Cancel job"
        loading={cancelling}
        onClose={() => setConfirm(null)}
        onConfirm={async () => {
          await cancel();
          setConfirm(null);
        }}
      >
        Processing stops after the current step finishes. You can restart it later.
      </ConfirmDialog>
      <ConfirmDialog
        open={confirm === "delete"}
        title="Delete this job?"
        tone="danger"
        confirmLabel="Delete permanently"
        loading={removing}
        onClose={() => setConfirm(null)}
        onConfirm={async () => {
          await remove();
          setConfirm(null);
        }}
      >
        All images, the video, captions and publishing history for JOB #{job.number} will be deleted. Published posts on TikTok/Facebook are not removed.
      </ConfirmDialog>
    </header>
  );
}
