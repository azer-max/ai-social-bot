import { useEffect, useState } from "react";
import Button from "../../../../components/Button/Button";
import Modal from "../../../../components/Modal/Modal";
import { useAction } from "../../../../hooks/useAction";
import { musicApi } from "../../../../services/endpoints";

export default function TrackEditModal({ track, moods, onClose, onSaved }) {
  const [form, setForm] = useState(null);

  useEffect(() => {
    if (track) setForm({ title: track.title, artist: track.artist || "", mood: track.mood, genre: track.genre || "", language: track.language || "", tags: track.tags.join(", ") });
  }, [track]);

  const [save, saving] = useAction(
    () =>
      musicApi.update(track.id, {
        ...form,
        tags: form.tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      }),
    {
      success: "Track updated",
      error: "Update failed",
      onDone: () => {
        onSaved();
        onClose();
      },
    }
  );
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <Modal
      open={Boolean(track)}
      onClose={onClose}
      title="Edit track"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={saving} onClick={save} disabled={!form?.title}>
            Save
          </Button>
        </>
      }
    >
      {form && (
        <div className="track-edit">
          {[
            ["title", "Title"],
            ["artist", "Artist"],
            ["genre", "Genre"],
            ["language", "Language"],
            ["tags", "Tags (comma separated)"],
          ].map(([key, label]) => (
            <div key={key}>
              <label className="label" htmlFor={`edit-${key}`}>
                {label}
              </label>
              <input id={`edit-${key}`} className="field" value={form[key]} onChange={set(key)} />
            </div>
          ))}
          <div>
            <label className="label" htmlFor="edit-mood">
              Mood
            </label>
            <select id="edit-mood" className="field" value={form.mood} onChange={set("mood")}>
              {moods.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </div>
        </div>
      )}
    </Modal>
  );
}
