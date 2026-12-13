import { Music2, Pause, Pencil, Play, RefreshCw, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import Card from "../../../../components/Card/Card";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import EmptyState from "../../../../components/EmptyState/EmptyState";
import Loader from "../../../../components/Loader/Loader";
import { useAction } from "../../../../hooks/useAction";
import { trackUrl } from "../../../../services/api";
import { musicApi } from "../../../../services/endpoints";
import { formatBytes, formatSeconds } from "../../../../utils/format";
import TrackEditModal from "./TrackEditModal";
import TrackNotes from "./TrackNotes";
import "./MusicLibrary.css";

export default function MusicLibrary({ tracks, loading, error, moods, mood, onMood, onChanged }) {
  const audioRef = useRef(null);
  const [playingId, setPlayingId] = useState(null);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);

  const [toggleActive] = useAction((track) => musicApi.update(track.id, { active: !track.active }), { error: "Update failed", onDone: onChanged });
  const [remove, removing] = useAction((id) => musicApi.remove(id), { success: "Track deleted", error: "Delete failed", onDone: onChanged });
  const [analysingId, setAnalysingId] = useState(null);
  const [analyse] = useAction((id) => musicApi.analyze(id), { success: (t) => `Re-analysed “${t.title}”`, error: "Analysis failed", onDone: onChanged });

  async function reanalyse(track) {
    setAnalysingId(track.id);
    await analyse(track.id);
    setAnalysingId(null);
  }

  function play(track) {
    const audio = audioRef.current;
    if (playingId === track.id) {
      audio.pause();
      return;
    }
    audio.src = trackUrl(track.id);
    audio.play().then(() => setPlayingId(track.id)).catch(() => setPlayingId(null));
  }

  return (
    <Card
      title="Library"
      subtitle={tracks ? `${tracks.length} track(s)` : ""}
      actions={
        <>
          <label className="sr-only" htmlFor="mood-filter">
            Filter by mood
          </label>
          <select id="mood-filter" className="field music-mood-filter" value={mood} onChange={(e) => onMood(e.target.value)}>
            <option value="">All moods</option>
            {moods.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </>
      }
    >
      <audio ref={audioRef} onPause={() => setPlayingId(null)} onEnded={() => setPlayingId(null)} />
      {loading && !tracks ? (
        <Loader label="Loading tracks…" />
      ) : error && !tracks ? (
        <p className="music-error">{error.message}</p>
      ) : !tracks?.length ? (
        <EmptyState
          icon={Music2}
          title="No tracks"
          description="Upload a track, or put audio files in assets/audio/<Mood>/ and click “Scan assets/audio”."
        />
      ) : (
        <ul className="music-list">
          {tracks.map((track) => (
            <li key={track.id} className={`music-track ${track.active ? "" : "is-inactive"}`}>
              <button type="button" className="music-play" onClick={() => play(track)} aria-label={playingId === track.id ? `Pause ${track.title}` : `Play ${track.title}`}>
                {playingId === track.id ? <Pause size={15} /> : <Play size={15} />}
              </button>
              <div className="music-track-info">
                <p className="music-track-title">{track.title}</p>
                <p className="music-track-meta">
                  {[track.artist, track.genre, track.language].filter(Boolean).join(" · ") || "Unknown artist"} · {formatSeconds(track.duration)} · {formatBytes(track.size)}
                </p>
                {track.tags.length > 0 && <p className="music-track-tags">{track.tags.map((t) => `#${t}`).join(" ")}</p>}
                <TrackNotes track={track} />
              </div>
              <span className="music-mood">{track.mood}</span>
              <label className="music-active" title={track.active ? "Available for AI selection" : "Hidden from AI selection"}>
                <input type="checkbox" checked={track.active} onChange={() => toggleActive(track)} />
                <span className="sr-only">Active</span>
              </label>
              <div className="music-actions">
                <button
                  type="button"
                  className={analysingId === track.id ? "is-busy" : ""}
                  onClick={() => reanalyse(track)}
                  disabled={Boolean(analysingId)}
                  aria-label={`Re-analyse ${track.title}`}
                  title="Re-analyse (listen again: tempo, energy, start offset)"
                >
                  <RefreshCw size={14} />
                </button>
                <button type="button" onClick={() => setEditing(track)} aria-label={`Edit ${track.title}`}>
                  <Pencil size={14} />
                </button>
                <button type="button" className="danger" onClick={() => setDeleting(track)} aria-label={`Delete ${track.title}`}>
                  <Trash2 size={14} />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <TrackEditModal track={editing} moods={moods} onClose={() => setEditing(null)} onSaved={onChanged} />
      <ConfirmDialog
        open={Boolean(deleting)}
        title="Delete this track?"
        tone="danger"
        confirmLabel="Delete"
        loading={removing}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          await remove(deleting.id);
          setDeleting(null);
        }}
      >
        “{deleting?.title}” will be removed from the library and storage. Existing videos are not affected.
      </ConfirmDialog>
    </Card>
  );
}
