import { useApi } from "../../hooks/useApi";
import { jobsApi } from "../../services/endpoints";
import Button from "../Button/Button";
import Loader from "../Loader/Loader";
import Modal from "../Modal/Modal";
import VideoPlayer from "../VideoPlayer/VideoPlayer";
import "./JobPreviewModal.css";

export default function JobPreviewModal({ jobId, onClose }) {
  const { data: job, loading, error } = useApi(() => jobsApi.get(jobId), [jobId], { enabled: Boolean(jobId) });

  return (
    <Modal
      open={Boolean(jobId)}
      onClose={onClose}
      title={job ? `JOB #${job.number} preview` : "Preview"}
      size="lg"
      footer={
        job && (
          <Button variant="primary" to={`/jobs/${job.id}`} onClick={onClose}>
            Open job
          </Button>
        )
      }
    >
      {loading && <Loader label="Loading preview…" />}
      {error && <p className="text-sm text-danger">{error.message}</p>}
      {job && !loading && (
        <div className="job-preview">
          <VideoPlayer video={job.video} showMeta={false} />
          <div className="job-preview-copy">
            {job.caption ? (
              <>
                <p className="job-preview-hook rtl-auto" dir="auto">
                  {job.caption.hook}
                </p>
                <p className="job-preview-caption rtl-auto" dir="auto">
                  {job.caption.caption}
                </p>
                {job.caption.cta && (
                  <p className="job-preview-cta rtl-auto" dir="auto">
                    {job.caption.cta}
                  </p>
                )}
                <p className="job-preview-tags">{job.caption.hashtags.join(" ")}</p>
              </>
            ) : (
              <p className="text-sm text-muted">No caption generated yet.</p>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
