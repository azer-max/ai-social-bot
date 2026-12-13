import { Download, Film, Images, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Modal from "../../../../components/Modal/Modal";
import Pagination from "../../../../components/Pagination/Pagination";
import { useAction } from "../../../../hooks/useAction";
import { mediaUrl } from "../../../../services/api";
import { mediaApi } from "../../../../services/endpoints";
import { formatBytes, formatDateTime } from "../../../../utils/format";
import "./MediaGrid.css";

const TYPE_LABEL = { ORIGINAL_IMAGE: "Original", PROCESSED_IMAGE: "AI processed", VIDEO: "Video", AUDIO: "Audio", THUMBNAIL: "Thumbnail" };

export default function MediaGrid({ data, error, loading, page, pageSize, onPage, onChanged }) {
  const [preview, setPreview] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [remove, removing] = useAction((id) => mediaApi.remove(id), { success: "File deleted", error: "Delete failed", onDone: onChanged });

  if (loading && !data) {
    return (
      <div className="media-grid">
        {Array.from({ length: 12 }, (_, i) => (
          <div key={i} className="skeleton media-skeleton" />
        ))}
      </div>
    );
  }
  if (error && !data) return <p className="media-error">Could not load media: {error.message}</p>;
  if (!data?.items.length) return <EmptyState icon={Images} title="No media yet" description="Files appear here as jobs are created and processed." />;

  return (
    <>
      <div className="media-grid">
        {data.items.map((item) => {
          const isVideo = item.type === "VIDEO";
          return (
            <figure key={item.id} className="media-tile">
              <button type="button" className="media-thumb" onClick={() => setPreview(item)} aria-label={`Preview ${item.original_filename || TYPE_LABEL[item.type]}`}>
                {isVideo ? (
                  <span className="media-video-icon">
                    <Film size={26} aria-hidden />
                  </span>
                ) : (
                  <img src={mediaUrl(item.thumbnail_id || item.id)} alt={item.original_filename || TYPE_LABEL[item.type]} loading="lazy" />
                )}
                <span className={`media-type type-${item.type.toLowerCase()}`}>{TYPE_LABEL[item.type] || item.type}</span>
              </button>
              <figcaption className="media-info">
                <span className="media-meta">
                  {item.width && item.height ? `${item.width}×${item.height} · ` : ""}
                  {formatBytes(item.size)}
                </span>
                <span className="media-date">{formatDateTime(item.created_at)}</span>
                <div className="media-actions">
                  {item.job_id && (
                    <Link to={`/jobs/${item.job_id}`} className="media-job">
                      Open job
                    </Link>
                  )}
                  <a href={mediaUrl(item.id, { download: true })} aria-label="Download" title="Download">
                    <Download size={14} />
                  </a>
                  <button type="button" className="danger" onClick={() => setDeleting(item)} aria-label="Delete" title="Delete">
                    <Trash2 size={14} />
                  </button>
                </div>
              </figcaption>
            </figure>
          );
        })}
      </div>
      <Pagination page={page} pageSize={pageSize} total={data.total} onChange={onPage} />

      <Modal open={Boolean(preview)} onClose={() => setPreview(null)} title={preview ? preview.original_filename || TYPE_LABEL[preview.type] : ""} size="lg">
        {preview &&
          (preview.type === "VIDEO" ? (
            <video className="media-preview" src={mediaUrl(preview.id)} controls playsInline autoPlay>
              <track kind="captions" />
            </video>
          ) : (
            <img className="media-preview" src={mediaUrl(preview.id)} alt={preview.original_filename || "Preview"} />
          ))}
      </Modal>
      <ConfirmDialog
        open={Boolean(deleting)}
        title="Delete this file?"
        tone="danger"
        confirmLabel="Delete"
        loading={removing}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          await remove(deleting.id);
          setDeleting(null);
        }}
      >
        The file is removed from storage. Jobs using it may need their video re-rendered.
      </ConfirmDialog>
    </>
  );
}
