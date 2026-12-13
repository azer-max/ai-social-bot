import { ImagePlus, Upload, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Button from "../../../../components/Button/Button";
import Modal from "../../../../components/Modal/Modal";
import { CAPTION_LANGUAGES } from "../../../../data/languages";
import { jobsApi } from "../../../../services/endpoints";
import { toast } from "../../../../stores/toastStore";
import { formatBytes } from "../../../../utils/format";
import "./UploadModal.css";

const LANGUAGES = [{ id: "", label: "Default (from settings)" }, ...CAPTION_LANGUAGES.map((l) => ({ id: l, label: l }))];

export default function UploadModal({ open, onClose, onCreated }) {
  const navigate = useNavigate();
  const inputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [language, setLanguage] = useState("");
  const [autoProcess, setAutoProcess] = useState(true);
  const [dragging, setDragging] = useState(false);
  const [pending, setPending] = useState(false);

  const previews = useMemo(() => files.map((file) => ({ file, url: URL.createObjectURL(file) })), [files]);
  useEffect(() => () => previews.forEach((p) => URL.revokeObjectURL(p.url)), [previews]);

  function addFiles(list) {
    const images = Array.from(list).filter((f) => f.type.startsWith("image/"));
    if (images.length < list.length) toast.warning("Some files were skipped", "Only image files can be uploaded.");
    setFiles((current) => [...current, ...images]);
  }

  function close() {
    if (pending) return;
    setFiles([]);
    onClose();
  }

  async function submit() {
    setPending(true);
    try {
      const job = await jobsApi.create(files, { language: language || undefined, autoProcess });
      toast.success(`Job #${job.number} created`, autoProcess ? "Processing has started." : "Start processing from the job page.");
      setFiles([]);
      onCreated?.();
      onClose();
      navigate(`/jobs/${job.id}`);
    } catch (err) {
      toast.error("Upload failed", err.message);
    } finally {
      setPending(false);
    }
  }

  const totalSize = files.reduce((sum, f) => sum + f.size, 0);

  return (
    <Modal
      open={open}
      onClose={close}
      title="Upload images"
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={close} disabled={pending}>
            Cancel
          </Button>
          <Button variant="primary" icon={Upload} loading={pending} disabled={!files.length} onClick={submit}>
            Create job ({files.length})
          </Button>
        </>
      }
    >
      <button
        type="button"
        className={`upload-drop ${dragging ? "is-dragging" : ""}`}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          addFiles(e.dataTransfer.files);
        }}
      >
        <ImagePlus size={28} aria-hidden />
        <span className="upload-drop-title">Drop images here or click to browse</span>
        <span className="upload-drop-hint">JPEG, PNG or WebP · all images become one video</span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          addFiles(e.target.files);
          e.target.value = "";
        }}
      />

      {previews.length > 0 && (
        <>
          <p className="upload-summary">
            {files.length} image{files.length === 1 ? "" : "s"} · {formatBytes(totalSize)}
          </p>
          <ul className="upload-previews">
            {previews.map(({ file, url }, index) => (
              <li key={url}>
                <img src={url} alt={file.name} />
                <span className="upload-index">{index + 1}</span>
                <button
                  type="button"
                  className="upload-remove"
                  aria-label={`Remove ${file.name}`}
                  onClick={() => setFiles((current) => current.filter((_, i) => i !== index))}
                >
                  <X size={13} />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <div className="upload-options">
        <div>
          <label className="label" htmlFor="upload-language">
            Caption language
          </label>
          <select id="upload-language" className="field" value={language} onChange={(e) => setLanguage(e.target.value)}>
            {LANGUAGES.map((l) => (
              <option key={l.id} value={l.id}>
                {l.label}
              </option>
            ))}
          </select>
        </div>
        <label className="upload-check">
          <input type="checkbox" checked={autoProcess} onChange={(e) => setAutoProcess(e.target.checked)} />
          Start AI processing immediately
        </label>
      </div>
    </Modal>
  );
}
