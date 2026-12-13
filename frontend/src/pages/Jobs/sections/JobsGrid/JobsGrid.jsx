import { Inbox, Upload } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import JobCard from "../../../../components/JobCard/JobCard";
import JobPreviewModal from "../../../../components/JobPreviewModal/JobPreviewModal";
import Pagination from "../../../../components/Pagination/Pagination";
import "./JobsGrid.css";

export default function JobsGrid({ data, error, loading, page, pageSize, onPage, onUpload }) {
  const [previewId, setPreviewId] = useState(null);

  if (loading && !data) {
    return (
      <div className="jobs-grid" aria-busy="true">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="skeleton jobs-grid-skeleton" />
        ))}
      </div>
    );
  }
  if (error && !data) return <p className="jobs-grid-error">Could not load jobs: {error.message}</p>;
  if (!data?.items.length) {
    return (
      <EmptyState
        icon={Inbox}
        title="No jobs found"
        description="Send photos to the Telegram bot, or upload images here to start a job."
        action={
          <Button variant="primary" icon={Upload} onClick={onUpload}>
            Upload images
          </Button>
        }
      />
    );
  }

  return (
    <>
      <div className="jobs-grid">
        {data.items.map((job) => (
          <JobCard key={job.id} job={job} onPreview={(j) => setPreviewId(j.id)} />
        ))}
      </div>
      <Pagination page={page} pageSize={pageSize} total={data.total} onChange={onPage} />
      <JobPreviewModal jobId={previewId} onClose={() => setPreviewId(null)} />
    </>
  );
}
