import { Inbox } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import JobCard from "../../../../components/JobCard/JobCard";
import JobPreviewModal from "../../../../components/JobPreviewModal/JobPreviewModal";
import "./RecentJobs.css";

export default function RecentJobs({ jobs }) {
  const [previewId, setPreviewId] = useState(null);

  return (
    <Card
      title="Recent jobs"
      actions={
        <Button size="sm" variant="ghost" to="/jobs">
          View all
        </Button>
      }
    >
      {jobs.length ? (
        <div className="recent-jobs-grid">
          {jobs.map((job) => (
            <JobCard key={job.id} job={job} onPreview={(j) => setPreviewId(j.id)} />
          ))}
        </div>
      ) : (
        <EmptyState icon={Inbox} title="No jobs yet" description="Send photos to your Telegram bot or upload them from the Jobs page." />
      )}
      <JobPreviewModal jobId={previewId} onClose={() => setPreviewId(null)} />
    </Card>
  );
}
