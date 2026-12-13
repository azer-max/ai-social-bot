import { Upload } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import Button from "../../components/Button/Button";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { jobsApi } from "../../services/endpoints";
import JobsGrid from "./sections/JobsGrid/JobsGrid";
import JobsToolbar, { STATUS_FILTERS } from "./sections/JobsToolbar/JobsToolbar";
import UploadModal from "./sections/UploadModal/UploadModal";
import "./Jobs.css";

const PAGE_SIZE = 24;

export default function Jobs() {
  const [params, setParams] = useSearchParams();
  const [uploadOpen, setUploadOpen] = useState(false);
  const filter = params.get("filter") || "all";
  const search = params.get("q") || "";
  const source = params.get("source") || "";
  const page = Number(params.get("page") || 1);

  const statuses = STATUS_FILTERS.find((f) => f.id === filter)?.statuses;
  const { data, error, loading, reload } = useApi(
    () => jobsApi.list({ status: statuses?.join(","), search: search || undefined, source: source || undefined, page, page_size: PAGE_SIZE }),
    [filter, search, source, page]
  );
  useLiveEvents(["job.updated", "publication.updated"], reload, { throttleMs: 1200 });

  function update(changes) {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, value) : next.delete(key)));
    if (!("page" in changes)) next.delete("page");
    setParams(next, { replace: true });
  }

  return (
    <div className="jobs-page">
      <PageHeader
        title="Jobs"
        description="Every Telegram batch or dashboard upload becomes one job."
        actions={
          <Button variant="primary" icon={Upload} onClick={() => setUploadOpen(true)}>
            Upload images
          </Button>
        }
      />
      <JobsToolbar filter={filter} search={search} source={source} onChange={update} />
      <JobsGrid
        data={data}
        error={error}
        loading={loading}
        page={page}
        pageSize={PAGE_SIZE}
        onPage={(p) => update({ page: String(p) })}
        onUpload={() => setUploadOpen(true)}
      />
      <UploadModal open={uploadOpen} onClose={() => setUploadOpen(false)} onCreated={reload} />
    </div>
  );
}
