import { Download, Film } from "lucide-react";
import { mediaUrl } from "../../services/api";
import { formatBytes } from "../../utils/format";
import EmptyState from "../EmptyState/EmptyState";
import "./VideoPlayer.css";

export default function VideoPlayer({ video, showMeta = true }) {
  if (!video || video.status !== "READY" || !video.media_file_id) {
    return (
      <div className="video-player-empty">
        <EmptyState icon={Film} title={video?.status === "RENDERING" ? "Rendering…" : "No video yet"} description={video?.error || "The 9:16 video appears here after rendering."} />
      </div>
    );
  }
  const meta = [
    ["Resolution", video.width && video.height ? `${video.width}×${video.height}` : "—"],
    ["Duration", video.duration ? `${video.duration.toFixed(1)}s` : "—"],
    ["File size", formatBytes(video.size)],
    ["FPS", video.fps ?? "—"],
    ["Codec", [video.codec, video.audio_codec].filter(Boolean).join(" / ") || "—"],
  ];
  return (
    <div className="video-player">
      <div className="video-frame">
        <video
          key={video.id}
          src={mediaUrl(video.media_file_id)}
          poster={mediaUrl(video.thumbnail_file_id) || undefined}
          controls
          playsInline
          preload="metadata"
          className="video-element"
        >
          <track kind="captions" />
        </video>
      </div>
      {showMeta && (
        <>
          <dl className="video-meta">
            {meta.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <a className="video-download" href={mediaUrl(video.media_file_id, { download: true })}>
            <Download size={14} aria-hidden /> Download MP4
          </a>
        </>
      )}
    </div>
  );
}
