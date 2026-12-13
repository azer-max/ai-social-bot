import { formatSeconds } from "../../../../utils/format";

const CURVE_LABELS = { builds: "Builds up", fades: "Fades", steady: "Steady", calm: "Calm throughout" };
const BEAT_LABELS = { clear: "clear beat", moderate: "moderate beat", weak: "no clear beat" };

/** Listening notes from the local analysis: what smart music selection uses to fit a track to a video. */
export default function TrackNotes({ track }) {
  const notes = track.analysis;
  if (!notes) {
    return (
      <p className={`track-notes-empty ${track.analysis_error ? "is-error" : ""}`}>
        {track.analysis_error ? `Analysis failed: ${track.analysis_error}` : "Not analysed yet – analysed automatically before its first use."}
      </p>
    );
  }
  return (
    <div className="track-notes">
      <span className="track-note" title={`Energy ${notes.energy} of 5 (score ${notes.energy_score})`}>
        <span className="track-energy" aria-label={`Energy ${notes.energy} of 5`}>
          {[1, 2, 3, 4, 5].map((level) => (
            <span key={level} className={level <= notes.energy ? "is-on" : ""} />
          ))}
        </span>
        Energy {notes.energy}/5
      </span>
      <span className="track-note" title={`Beat confidence ${notes.beat_confidence}`}>
        {notes.bpm ? `${Math.round(notes.bpm)} BPM` : "No steady tempo"} · {BEAT_LABELS[notes.beat_clarity] ?? notes.beat_clarity}
      </span>
      <span className="track-note">{formatSeconds(notes.duration)}</span>
      <span className="track-note" title="The video's music starts here (where the track really kicks in)">
        Starts at {notes.start_offset.toFixed(2)}s
      </span>
      <span className="track-note" title={`Loudness ${notes.loudness_lufs ?? "?"} LUFS, brightness ~${Math.round(notes.brightness_hz)} Hz`}>
        {CURVE_LABELS[notes.curve] ?? notes.curve} · {notes.brightness}
      </span>
      {notes.tags.map((tag) => (
        <span key={tag} className={`track-tag tag-${tag}`}>
          {tag}
        </span>
      ))}
    </div>
  );
}
