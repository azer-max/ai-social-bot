import { Clapperboard, Send } from "lucide-react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import VideoPlayer from "../../../../components/VideoPlayer/VideoPlayer";
import { ACTIVE_STATUSES } from "../../../../data/statusMeta";
import { useAction } from "../../../../hooks/useAction";
import { jobsApi } from "../../../../services/endpoints";
import { formatSeconds } from "../../../../utils/format";
import "./VideoPanel.css";

export default function VideoPanel({ job, onChanged }) {
  const video = job.video;
  const active = ACTIVE_STATUSES.has(job.status);
  const canRender = job.step_status?.PROCESS_IMAGES === "COMPLETED" || job.step_status?.RENDER_VIDEO === "COMPLETED";
  const [rerender, pending] = useAction(() => jobsApi.regenerateVideo(job.id), { success: "Video re-render queued", error: "Could not re-render", onDone: onChanged });

  return (
    <Card
      title="Video"
      subtitle={video?.render_seconds ? `Rendered in ${formatSeconds(video.render_seconds)}` : "1080×1920 · H.264 / AAC"}
      actions={
        <Button size="sm" icon={Clapperboard} loading={pending} disabled={active || !canRender} onClick={rerender}>
          Re-render
        </Button>
      }
    >
      <VideoPlayer video={video} />
      {video?.status === "FAILED" && video.ffmpeg_stderr && (
        <details className="video-panel-stderr">
          <summary>FFmpeg output</summary>
          <pre className="mono">{video.ffmpeg_stderr}</pre>
        </details>
      )}
      {video?.status === "READY" && !active && (
        <Button variant="primary" icon={Send} to={`/jobs/${job.id}/publish`} className="video-panel-publish">
          Review &amp; publish
        </Button>
      )}
    </Card>
  );
}
