import Card from "../../../../components/Card/Card";
import { TELEGRAM_COMMANDS } from "../../../../data/telegramCommands";
import "./BotCommands.css";

export default function BotCommands() {
  return (
    <Card title="Bot commands" subtitle="Send photos (single or albums) to create a job.">
      <dl className="bot-commands">
        {TELEGRAM_COMMANDS.map(([command, description]) => (
          <div key={command}>
            <dt className="mono">{command}</dt>
            <dd>{description}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
