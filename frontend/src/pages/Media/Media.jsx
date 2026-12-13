import { useState } from "react";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { mediaApi } from "../../services/endpoints";
import MediaFilters from "./sections/MediaFilters/MediaFilters";
import MediaGrid from "./sections/MediaGrid/MediaGrid";
import "./Media.css";

const PAGE_SIZE = 48;

export default function Media() {
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useApi(() => mediaApi.list({ type: type || undefined, page, page_size: PAGE_SIZE }), [type, page]);

  return (
    <div className="media-page">
      <PageHeader title="Media" description="All originals, AI-processed images and rendered videos stored by the studio." />
      <MediaFilters
        type={type}
        total={data?.total}
        onChange={(value) => {
          setType(value);
          setPage(1);
        }}
      />
      <MediaGrid data={data} error={error} loading={loading} page={page} pageSize={PAGE_SIZE} onPage={setPage} onChanged={reload} />
    </div>
  );
}
