import Modal from "../../../../components/Modal/Modal";
import { mediaUrl } from "../../../../services/api";
import { formatBytes } from "../../../../utils/format";

function Pane({ label, media }) {
  return (
    <figure className="gallery-preview-pane">
      <figcaption>
        <strong>{label}</strong>
        {media && (
          <span>
            {media.width && media.height ? `${media.width}×${media.height} · ` : ""}
            {formatBytes(media.size)}
            {media.provider ? ` · ${media.provider}` : ""}
          </span>
        )}
      </figcaption>
      {media ? <img src={mediaUrl(media.id)} alt={label} /> : <div className="gallery-preview-empty">Not processed yet</div>}
    </figure>
  );
}

export default function ImagePreviewModal({ pair, onClose }) {
  return (
    <Modal open={Boolean(pair)} onClose={onClose} title={pair ? `Image ${pair.position + 1}` : ""} size="xl">
      {pair && (
        <div className="gallery-preview">
          <Pane label="Original" media={pair.original} />
          <Pane label="AI processed" media={pair.processed} />
        </div>
      )}
    </Modal>
  );
}
