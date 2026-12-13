import { RefreshCw } from "lucide-react";
import Button from "../../components/Button/Button";
import Loader from "../../components/Loader/Loader";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { jobsApi } from "../../services/endpoints";
import ActivityCharts from "./sections/ActivityCharts/ActivityCharts";
import RecentJobs from "./sections/RecentJobs/RecentJobs";
import StatsOverview from "./sections/StatsOverview/StatsOverview";
import "./Dashboard.css";

export default function Dashboard() {
  const { data, error, loading, reload } = useApi(() => jobsApi.stats(), []);
  useLiveEvents(["job.updated", "publication.updated"], reload, { throttleMs: 1500 });

  return (
    <div className="dashboard-page">
      <PageHeader
        title="Dashboard"
        description="Pipeline overview across Telegram, AI processing and publishing."
        actions={
          <Button icon={RefreshCw} onClick={reload}>
            Refresh
          </Button>
        }
      />
      {loading && !data && <Loader label="Loading dashboard…" />}
      {error && !data && <p className="dashboard-error">Could not load dashboard: {error.message}</p>}
      {data && (
        <>
          <StatsOverview stats={data} />
          <ActivityCharts stats={data} />
          <RecentJobs jobs={data.recent_jobs} />
        </>
      )}
    </div>
  );
}
