import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import EmptyState from "../../components/EmptyState/EmptyState";
import Loader from "../../components/Loader/Loader";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { jobsApi } from "../../services/endpoints";
import PublishForm from "./sections/PublishForm/PublishForm";
import PublishPreview from "./sections/PublishPreview/PublishPreview";
import "./Publish.css";

export default function Publish() {
  const { jobId } = useParams();
  const { data: job, error, loading } = useApi(() => jobsApi.get(jobId), [jobId]);

  if (loading && !job) return <Loader label="Loading job…" />;
  if (error && !job) return <EmptyState title="Job not found" description={error.message} />;
  if (!job) return null;

  return (
    <div className="publish-page">
      <Link to={`/jobs/${job.id}`} className="publish-back">
        <ArrowLeft size={15} aria-hidden /> Back to JOB #{job.number}
      </Link>
      <PageHeader title={`Publish JOB #${job.number}`} description="Review the final video and text, choose platforms, then confirm." />
      {job.video?.status !== "READY" ? (
        <EmptyState title="No rendered video" description="This job does not have a ready video yet. Render it from the job page first." />
      ) : (
        <div className="publish-grid">
          <PublishPreview job={job} />
          <PublishForm job={job} />
        </div>
      )}
    </div>
  );
}
