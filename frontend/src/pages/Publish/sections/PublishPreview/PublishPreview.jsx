import Card from "../../../../components/Card/Card";
import VideoPlayer from "../../../../components/VideoPlayer/VideoPlayer";
import "./PublishPreview.css";

export default function PublishPreview({ job }) {
  return (
    <Card title="Final video" className="publish-preview">
      <VideoPlayer video={job.video} />
      {job.music_track && (
        <p className="publish-preview-music">
          Music: {job.music_track.title}
          {job.music_track.artist ? ` — ${job.music_track.artist}` : ""}
        </p>
      )}
    </Card>
  );
}
