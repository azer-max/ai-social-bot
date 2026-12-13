import { AudioLines, FolderSync } from "lucide-react";
import { useState } from "react";
import Button from "../../components/Button/Button";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { musicApi } from "../../services/endpoints";
import MusicLibrary from "./sections/MusicLibrary/MusicLibrary";
import MusicUpload from "./sections/MusicUpload/MusicUpload";
import "./Music.css";

export default function Music() {
  const [mood, setMood] = useState("");
  const { data: moods } = useApi(() => musicApi.moods(), []);
  const tracks = useApi(() => musicApi.list({ mood: mood || undefined }), [mood]);
  const [scan, scanning] = useAction(() => musicApi.scan(), { success: (r) => r.message, error: "Scan failed", onDone: tracks.reload });
  const [analyzeAll, analyzing] = useAction(() => musicApi.analyzeAll(), { success: (r) => r.message, error: "Analysis failed", onDone: tracks.reload });

  return (
    <div className="music-page">
      <PageHeader
        title="Music"
        description="Video soundtracks. Every track is listened to locally (tempo, energy, character, where it kicks in) and each video gets a random pick among the tracks that fit its photos best."
        actions={
          <>
            <Button variant="secondary" icon={AudioLines} loading={analyzing} disabled={scanning} onClick={analyzeAll}>
              Re-analyse all
            </Button>
            <Button icon={FolderSync} loading={scanning} disabled={analyzing} onClick={scan}>
              Scan assets/audio
            </Button>
          </>
        }
      />
      <div className="music-layout">
        <MusicUpload moods={moods || []} onUploaded={tracks.reload} />
        <MusicLibrary
          tracks={tracks.data}
          loading={tracks.loading}
          error={tracks.error}
          moods={moods || []}
          mood={mood}
          onMood={setMood}
          onChanged={tracks.reload}
        />
      </div>
    </div>
  );
}
