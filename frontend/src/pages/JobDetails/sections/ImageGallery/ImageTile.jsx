import { Download, Maximize2, RefreshCw, Replace, Trash2, Wand2 } from "lucide-react";
import { useRef, useState } from "react";
import { useAction } from "../../../../hooks/useAction";
import { mediaUrl } from "../../../../services/api";
import { mediaApi } from "../../../../services/endpoints";

export default function ImageTile({ pair, onPreview, onDelete, onChanged }) {
  const replaceRef = useRef(null);
  const [showOriginal, setShowOriginal] = useState(false);
  const current = !showOriginal && pair.processed ? pair.processed : pair.original;

  const [regenerate, regenerating] = useAction(() => mediaApi.regenerate(pair.original.id), { success: "Image regeneration queued", error: "Could not regenerate" });
  const [replace, replacing] = useAction((file) => mediaApi.replace(pair.original.id, file), { success: "Image replaced", error: "Replace failed", onDone: onChanged });

  return (
    <figure className="gallery-tile">
      <button type="button" className="gallery-image" onClick={onPreview} aria-label={`Preview image ${pair.position + 1}`}>
        <img src={mediaUrl(current.thumbnail_id || current.id)} alt={`Image ${pair.position + 1} (${current === pair.processed ? "processed" : "original"})`} loading="lazy" />
        <span className="gallery-position">{pair.position + 1}</span>
        <Maximize2 className="gallery-zoom" size={14} aria-hidden />
      </button>
      <figcaption className="gallery-caption">
        {pair.processed ? (
          <div className="gallery-toggle" role="group" aria-label="Version">
            <button type="button" className={showOriginal ? "" : "is-active"} onClick={() => setShowOriginal(false)}>
              <Wand2 size={11} aria-hidden /> AI
            </button>
            <button type="button" className={showOriginal ? "is-active" : ""} onClick={() => setShowOriginal(true)}>
              Original
            </button>
          </div>
        ) : (
          <span className="gallery-status">Original only</span>
        )}
        <div className="gallery-actions">
          <a href={mediaUrl(current.id, { download: true })} aria-label="Download image" title="Download">
            <Download size={14} />
          </a>
          <button type="button" onClick={regenerate} disabled={regenerating} aria-label="Regenerate AI version" title="Regenerate AI version">
            <RefreshCw size={14} className={regenerating ? "animate-spin-slow" : ""} />
          </button>
          <button type="button" onClick={() => replaceRef.current?.click()} disabled={replacing} aria-label="Replace image" title="Replace">
            <Replace size={14} />
          </button>
          <button type="button" className="danger" onClick={onDelete} aria-label="Delete image" title="Delete">
            <Trash2 size={14} />
          </button>
        </div>
        <input
          ref={replaceRef}
          type="file"
          accept="image/*"
          hidden
          onChange={(e) => {
            if (e.target.files[0]) replace(e.target.files[0]);
            e.target.value = "";
          }}
        />
      </figcaption>
    </figure>
  );
}
