import { useCallback } from "react";
import { useParams } from "react-router-dom";
import EmptyState from "../../components/EmptyState/EmptyState";
import Loader from "../../components/Loader/Loader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { jobsApi } from "../../services/endpoints";
import { toast } from "../../stores/toastStore";
import AnalysisPanel from "./sections/AnalysisPanel/AnalysisPanel";
import CaptionEditor from "./sections/CaptionEditor/CaptionEditor";
import ImageGallery from "./sections/ImageGallery/ImageGallery";
import JobHeader from "./sections/JobHeader/JobHeader";
import JobLogs from "./sections/JobLogs/JobLogs";
import JobTimeline from "./sections/JobTimeline/JobTimeline";
import MusicPicker from "./sections/MusicPicker/MusicPicker";
import PublicationsPanel from "./sections/PublicationsPanel/PublicationsPanel";
import TelegramThread from "./sections/TelegramThread/TelegramThread";
import VideoPanel from "./sections/VideoPanel/VideoPanel";
import "./JobDetails.css";

export default function JobDetails() {
  const { jobId } = useParams();
  const { data: job, setData: setJob, error, loading, reload } = useApi(() => jobsApi.get(jobId), [jobId]);
  const media = useApi(() => jobsApi.media(jobId), [jobId]);
  const reloadMedia = media.reload;

  const reloadAll = useCallback(() => {
    reload();
    reloadMedia();
  }, [reload, reloadMedia]);

  useLiveEvents(
    "job.updated",
    (event) => setJob((current) => (current ? { ...current, status: event.status, progress: event.progress, progress_message: event.progress_message, error_message: event.error_message } : current)),
    { jobId }
  );
  useLiveEvents(["step.updated", "publication.updated", "caption.updated", "media.updated"], reloadAll, { jobId, throttleMs: 800 });
  useLiveEvents(
    ["caption.failed", "media.failed"],
    (event) => {
      toast.error(event.type === "caption.failed" ? "Caption regeneration failed" : "Image regeneration failed", event.error);
      reload();
    },
    { jobId }
  );

  if (loading && !job) return <Loader label="Loading job…" />;
  if (error && !job) return <EmptyState title="Job not found" description={error.message} />;
  if (!job) return null;

  return (
    <div className="job-details">
      <JobHeader job={job} onChanged={reloadAll} />
      <div className="job-details-grid">
        <div className="job-details-side">
          <VideoPanel job={job} onChanged={reload} />
          <MusicPicker job={job} onChanged={reload} />
          <PublicationsPanel job={job} onChanged={reload} />
        </div>
        <div className="job-details-main">
          <JobTimeline steps={job.step_list} />
          <ImageGallery job={job} media={media.data} loading={media.loading} onChanged={reloadAll} />
          <CaptionEditor job={job} onChanged={reload} />
          <AnalysisPanel analysis={job.analysis} />
          <TelegramThread messages={job.telegram_messages} />
          <JobLogs jobId={job.id} />
        </div>
      </div>
    </div>
  );
}
