import { Link } from "react-router-dom";
import Card from "../../../../components/Card/Card";
import Loader from "../../../../components/Loader/Loader";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import { formatDateTime } from "../../../../utils/format";
import "./PublishApiLog.css";

export default function PublishApiLog({ logs, loading }) {
  return (
    <Card title="Publishing API log" subtitle="Raw step-by-step record of TikTok and Facebook API calls (latest 150)">
      {loading && !logs ? (
        <Loader />
      ) : !logs?.length ? (
        <p className="pub-api-empty">No API calls recorded yet.</p>
      ) : (
        <ol className="pub-api-log">
          {logs.map((log) => (
            <li key={log.id} className={`level-${log.level.toLowerCase()}`}>
              <span className="pub-api-time mono">{formatDateTime(log.created_at)}</span>
              {log.platform && <PlatformIcon platform={log.platform} size={13} />}
              <span className="pub-api-step mono">{log.step}</span>
              {log.http_status && <span className="pub-api-http mono">HTTP {log.http_status}</span>}
              <span className="pub-api-message">{log.message}</span>
              {log.job_id && (
                <Link to={`/jobs/${log.job_id}`} className="pub-api-job">
                  Job
                </Link>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
