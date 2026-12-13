import { Music2, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import { useAction } from "../../../../hooks/useAction";
import { useApi } from "../../../../hooks/useApi";
import { trackUrl } from "../../../../services/api";
import { musicApi, jobsApi } from "../../../../services/endpoints";
import "./MusicPicker.css";

export default function MusicPicker({ job, onChanged }) {
  const { data: tracks } = useApi(() => musicApi.list({ active: true }), []);
  const [selected, setSelected] = useState(job.music_track_id || "");
  const [playing, setPlaying] = useState(false);
  const audioRef = useRef(null);

  useEffect(() => setSelected(job.music_track_id || ""), [job.music_track_id]);
  useEffect(() => {
    audioRef.current?.pause();
    setPlaying(false);
  }, [selected]);

  const [save, saving] = useAction(() => jobsApi.setMusic(job.id, selected || null), { success: (r) => r.message, error: "Could not change music", onDone: onChanged });
  const changed = (job.music_track_id || "") !== selected;

  function togglePlay() {
    const audio = audioRef.current;
    if (!audio) return;
    if (playing) audio.pause();
    else audio.play().catch(() => setPlaying(false));
  }

  return (
    <Card title="Music" subtitle={job.music_track ? `${job.music_track.title} · ${job.music_track.mood}` : "No track selected — video uses silent audio"}>
      {tracks && !tracks.length ? (
        <p className="music-picker-empty">
          <Music2 size={15} aria-hidden /> Your music library is empty. Add tracks on the Music page.
        </p>
      ) : (
        <div className="music-picker">
          <label className="sr-only" htmlFor="music-select">
            Track
          </label>
          <select id="music-select" className="field" value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">No music</option>
            {(tracks || []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.title}
                {t.artist ? ` — ${t.artist}` : ""} ({t.mood})
              </option>
            ))}
          </select>
          {selected && (
            <>
              <button type="button" className="music-picker-play" onClick={togglePlay} aria-label={playing ? "Pause preview" : "Play preview"}>
                {playing ? <Pause size={15} /> : <Play size={15} />}
              </button>
              <audio ref={audioRef} src={trackUrl(selected)} preload="none" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
            </>
          )}
        </div>
      )}
      {changed && (
        <Button size="sm" variant="primary" loading={saving} onClick={save} className="music-picker-save">
          Save music
        </Button>
      )}
      {job.analysis?.music_mood && <p className="music-picker-hint">AI suggested mood: {job.analysis.music_mood}</p>}
    </Card>
  );
}
