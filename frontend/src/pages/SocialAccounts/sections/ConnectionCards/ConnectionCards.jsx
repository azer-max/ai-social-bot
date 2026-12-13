import ConnectionCard from "./ConnectionCard";
import "./ConnectionCards.css";

const SERVICES = [
  { id: "tiktok", label: "TikTok", oauth: true, description: "Content Posting API — direct post or send to the creator's inbox." },
  { id: "facebook", label: "Facebook Page", oauth: true, description: "Graph API — publishes Reels to a Facebook Page you manage." },
  { id: "telegram", label: "Telegram Bot", description: "Receives photos and sends notifications. Configured with TELEGRAM_BOT_TOKEN." },
  { id: "gemini", label: "Google Gemini", description: "Image analysis, captions, hooks, hashtags and music selection. Configured with GEMINI_API_KEY." },
];

export default function ConnectionCards({ overview, onChanged }) {
  return (
    <section className="connection-cards" aria-label="Integrations">
      {SERVICES.map((service) => (
        <ConnectionCard
          key={service.id}
          service={service}
          info={overview.status[service.id]}
          mockMode={overview.status.mock_mode}
          envPage={service.id === "facebook" && overview.config.facebook_env_page}
          onChanged={onChanged}
        />
      ))}
    </section>
  );
}
