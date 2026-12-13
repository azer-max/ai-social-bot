import { useState } from "react";
import PageHeader from "../../components/PageHeader/PageHeader";
import { useApi } from "../../hooks/useApi";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { telegramApi } from "../../services/endpoints";
import BotCommands from "./sections/BotCommands/BotCommands";
import BotSummary from "./sections/BotSummary/BotSummary";
import MessageLog from "./sections/MessageLog/MessageLog";
import "./Telegram.css";

const PAGE_SIZE = 50;

export default function Telegram() {
  const [direction, setDirection] = useState("");
  const [page, setPage] = useState(1);
  const summary = useApi(() => telegramApi.summary(), []);
  const messages = useApi(() => telegramApi.messages({ direction: direction || undefined, page, page_size: PAGE_SIZE }), [direction, page]);

  useLiveEvents(
    ["job.updated"],
    () => {
      summary.reload();
      messages.reload();
    },
    { throttleMs: 2000 }
  );

  return (
    <div className="telegram-page">
      <PageHeader title="Telegram" description="Bot status, every incoming and outgoing message, and the commands your bot understands." />
      <BotSummary summary={summary.data} error={summary.error} />
      <div className="telegram-layout">
        <MessageLog
          data={messages.data}
          loading={messages.loading}
          direction={direction}
          page={page}
          pageSize={PAGE_SIZE}
          onDirection={(d) => {
            setDirection(d);
            setPage(1);
          }}
          onPage={setPage}
          onRefresh={messages.reload}
        />
        <BotCommands />
      </div>
    </div>
  );
}
