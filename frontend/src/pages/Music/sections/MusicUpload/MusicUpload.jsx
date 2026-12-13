import { Upload } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import { musicApi } from "../../../../services/endpoints";
import { toast } from "../../../../stores/toastStore";
import "./MusicUpload.css";

const EMPTY = { title: "", artist: "", mood: "Trending", genre: "", language: "", tags: "" };

export default function MusicUpload({ moods, onUploaded }) {
  const [file, setFile] = useState(null);
  const [meta, setMeta] = useState(EMPTY);
  const [pending, setPending] = useState(false);
  const [inputKey, setInputKey] = useState(0);
  const set = (key) => (e) => setMeta((m) => ({ ...m, [key]: e.target.value }));

  async function submit(event) {
    event.preventDefault();
    if (!file) return;
    setPending(true);
    try {
      const track = await musicApi.upload(file, meta);
      toast.success(`"${track.title}" added`, `Mood: ${track.mood}`);
      setFile(null);
      setMeta(EMPTY);
      setInputKey((k) => k + 1);
      onUploaded();
    } catch (err) {
      toast.error("Upload failed", err.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card title="Add a track" subtitle="MP3, M4A, WAV or OGG up to 40MB. Only upload music you have the rights to use.">
      <form className="music-upload" onSubmit={submit}>
        <div>
          <label className="label" htmlFor="track-file">
            Audio file
          </label>
          <input key={inputKey} id="track-file" type="file" accept="audio/*" className="field" required onChange={(e) => setFile(e.target.files[0] || null)} />
        </div>
        <div>
          <label className="label" htmlFor="track-title">
            Title
          </label>
          <input id="track-title" className="field" placeholder="Defaults to file name" value={meta.title} onChange={set("title")} />
        </div>
        <div>
          <label className="label" htmlFor="track-artist">
            Artist
          </label>
          <input id="track-artist" className="field" value={meta.artist} onChange={set("artist")} />
        </div>
        <div className="music-upload-row">
          <div>
            <label className="label" htmlFor="track-mood">
              Mood
            </label>
            <select id="track-mood" className="field" value={meta.mood} onChange={set("mood")}>
              {moods.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="track-genre">
              Genre
            </label>
            <input id="track-genre" className="field" value={meta.genre} onChange={set("genre")} />
          </div>
        </div>
        <div className="music-upload-row">
          <div>
            <label className="label" htmlFor="track-language">
              Language
            </label>
            <input id="track-language" className="field" placeholder="Instrumental" value={meta.language} onChange={set("language")} />
          </div>
          <div>
            <label className="label" htmlFor="track-tags">
              Tags
            </label>
            <input id="track-tags" className="field" placeholder="comma, separated" value={meta.tags} onChange={set("tags")} />
          </div>
        </div>
        <Button type="submit" variant="primary" icon={Upload} loading={pending} disabled={!file}>
          Upload track
        </Button>
      </form>
    </Card>
  );
}
