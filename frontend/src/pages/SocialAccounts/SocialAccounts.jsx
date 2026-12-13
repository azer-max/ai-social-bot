import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import Loader from "../../components/Loader/Loader";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { socialApi } from "../../services/endpoints";
import { useStatusStore } from "../../stores/statusStore";
import { toast } from "../../stores/toastStore";
import ConnectedAccounts from "./sections/ConnectedAccounts/ConnectedAccounts";
import ConnectionCards from "./sections/ConnectionCards/ConnectionCards";
import SetupInfo from "./sections/SetupInfo/SetupInfo";
import "./SocialAccounts.css";

export default function SocialAccounts() {
  const [params, setParams] = useSearchParams();
  const refreshStatus = useStatusStore((s) => s.refresh);
  const { data, error, loading, reload } = useApi(() => socialApi.overview(), []);

  useEffect(() => {
    const result = params.get("result");
    if (!result) return;
    const platform = params.get("platform") || "Account";
    const label = platform.charAt(0).toUpperCase() + platform.slice(1);
    if (result === "connected") toast.success(`${label} connected`, params.get("message"));
    else toast.error(`${label} connection failed`, params.get("message"));
    setParams({}, { replace: true });
    refreshStatus();
  }, [params, setParams, refreshStatus]);

  async function handleChanged() {
    await reload();
    refreshStatus();
  }

  return (
    <div className="social-page">
      <PageHeader title="Social Accounts" description="Connect publishing platforms and verify every external integration. Secrets are never sent to the browser." />
      {loading && !data && <Loader label="Loading connections…" />}
      {error && !data && <p className="social-error">{error.message}</p>}
      {data && (
        <>
          <ConnectionCards overview={data} onChanged={handleChanged} />
          <ConnectedAccounts accounts={data.accounts} onChanged={handleChanged} />
          <SetupInfo config={data.config} />
        </>
      )}
    </div>
  );
}
