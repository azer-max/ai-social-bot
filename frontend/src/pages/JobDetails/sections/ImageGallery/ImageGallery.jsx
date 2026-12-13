import { ImagePlus, Images } from "lucide-react";
import { useRef, useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi, mediaApi } from "../../../../services/endpoints";
import ImagePreviewModal from "./ImagePreviewModal";
import ImageTile from "./ImageTile";
import "./ImageGallery.css";

export default function ImageGallery({ job, media, loading, onChanged }) {
  const addRef = useRef(null);
  const [preview, setPreview] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const pairs = media?.pairs || [];
  const processedCount = pairs.filter((p) => p.processed).length;

  const [addImage, adding] = useAction((file) => jobsApi.addImage(job.id, file), { success: "Image added", error: "Upload failed", onDone: onChanged });
  const [remove, removing] = useAction((id) => mediaApi.remove(id), { success: "Image deleted", error: "Delete failed", onDone: onChanged });

  return (
    <Card
      title="Images"
      subtitle={`${pairs.length} original · ${processedCount} AI processed`}
      actions={
        <>
          <Button size="sm" icon={ImagePlus} loading={adding} onClick={() => addRef.current?.click()}>
            Add image
          </Button>
          <input
            ref={addRef}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              if (e.target.files[0]) addImage(e.target.files[0]);
              e.target.value = "";
            }}
          />
        </>
      }
    >
      {loading && !media ? (
        <div className="gallery-grid">
          {Array.from({ length: Math.min(job.image_count || 4, 8) }, (_, i) => (
            <div key={i} className="skeleton gallery-skeleton" />
          ))}
        </div>
      ) : pairs.length ? (
        <div className="gallery-grid">
          {pairs.map((pair) => (
            <ImageTile key={pair.original.id} pair={pair} onPreview={() => setPreview(pair)} onDelete={() => setDeleting(pair.original)} onChanged={onChanged} />
          ))}
        </div>
      ) : (
        <EmptyState icon={Images} title="No images" description="Images appear here once they are downloaded from Telegram or uploaded." />
      )}
      {pairs.length > 0 && <p className="gallery-hint">After replacing, deleting or adding images, regenerate the video to apply the changes.</p>}

      <ImagePreviewModal pair={preview} onClose={() => setPreview(null)} />
      <ConfirmDialog
        open={Boolean(deleting)}
        title="Delete this image?"
        tone="danger"
        confirmLabel="Delete"
        loading={removing}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          await remove(deleting.id);
          setDeleting(null);
        }}
      >
        Image {deleting ? deleting.position + 1 : ""} and its AI-processed version will be removed from this job.
      </ConfirmDialog>
    </Card>
  );
}
