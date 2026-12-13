import { ScrollText } from "lucide-react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import LogTable from "../../../../components/LogTable/LogTable";
import { useApi } from "../../../../hooks/useApi";
import { useLiveEvents } from "../../../../hooks/useLiveEvents";
import { jobsApi } from "../../../../services/endpoints";
import "./JobLogs.css";

export default function JobLogs({ jobId }) {
  const { data: logs, loading, reload } = useApi(() => jobsApi.logs(jobId), [jobId]);
  useLiveEvents("log.created", reload, { jobId, throttleMs: 1000 });

  return (
    <Card
      title="Job logs"
      subtitle="Every operation recorded for this job"
      actions={
        <Button size="sm" variant="ghost" to={`/logs?job=${jobId}`}>
          Open in Logs
        </Button>
      }
    >
      {loading && !logs ? (
        <Loader label="Loading logs…" />
      ) : logs?.length ? (
        <div className="job-logs">
          <LogTable logs={logs} showJob={false} compactTime />
        </div>
      ) : (
        <EmptyState icon={ScrollText} title="No logs yet" />
      )}
    </Card>
  );
}
