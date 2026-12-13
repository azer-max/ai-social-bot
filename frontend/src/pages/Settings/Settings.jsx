import { RotateCcw, Save } from "lucide-react";
import { useEffect, useState } from "react";
import Button from "../../components/Button/Button";
import Loader from "../../components/Loader/Loader";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { settingsApi } from "../../services/endpoints";
import { toast } from "../../stores/toastStore";
import AccountSecurity from "./sections/AccountSecurity/AccountSecurity";
import AISettings from "./sections/AISettings/AISettings";
import AutomationSettings from "./sections/AutomationSettings/AutomationSettings";
import BrandingSettings from "./sections/BrandingSettings/BrandingSettings";
import EnvironmentInfo from "./sections/EnvironmentInfo/EnvironmentInfo";
import VideoSettings from "./sections/VideoSettings/VideoSettings";
import "./Settings.css";

export default function Settings() {
  const { data, setData, error, loading } = useApi(() => settingsApi.get(), []);
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (data) setForm(data.runtime);
  }, [data]);

  const changes = form && data ? Object.fromEntries(Object.entries(form).filter(([key, value]) => JSON.stringify(value) !== JSON.stringify(data.runtime[key]))) : {};
  const dirty = Object.keys(changes).length > 0;
  const update = (key, value) => setForm((f) => ({ ...f, [key]: value }));

  async function save() {
    setSaving(true);
    try {
      const result = await settingsApi.update(changes);
      setData((d) => ({ ...d, runtime: result.runtime }));
      toast.success("Settings saved", `${Object.keys(changes).length} value(s) updated. New jobs use them immediately.`);
    } catch (err) {
      toast.error("Could not save settings", err.message);
    } finally {
      setSaving(false);
    }
  }

  if (loading && !data) return <Loader label="Loading settings…" />;
  if (error && !data) return <p className="settings-error">{error.message}</p>;
  if (!form) return null;

  return (
    <div className="settings-page">
      <PageHeader title="Settings" description="Runtime settings are stored in the database and override .env defaults. API keys can only be changed in backend/.env." />
      <AISettings values={form} options={data.options} secrets={data.environment.secrets} onChange={update} />
      <BrandingSettings values={form} onChange={update} />
      <VideoSettings values={form} options={data.options} onChange={update} />
      <AutomationSettings values={form} options={data.options} onChange={update} />
      <EnvironmentInfo environment={data.environment} />
      <AccountSecurity />

      {dirty && (
        <div className="settings-savebar animate-fade-in" role="region" aria-label="Unsaved changes">
          <span>
            {Object.keys(changes).length} unsaved change{Object.keys(changes).length === 1 ? "" : "s"}
          </span>
          <Button variant="ghost" icon={RotateCcw} onClick={() => setForm(data.runtime)} disabled={saving}>
            Discard
          </Button>
          <Button variant="primary" icon={Save} loading={saving} onClick={save}>
            Save settings
          </Button>
        </div>
      )}
    </div>
  );
}
