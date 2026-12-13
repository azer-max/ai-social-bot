import { AlertTriangle, CalendarDays, CheckCircle2, Clapperboard, Layers, Loader2, MessageCircle, SplitSquareHorizontal } from "lucide-react";
import PlatformIcon from "../../../../components/PlatformIcon/PlatformIcon";
import StatCard from "../../../../components/StatCard/StatCard";
import { formatNumber } from "../../../../utils/format";
import "./StatsOverview.css";

const TikTokIcon = (props) => <PlatformIcon platform="tiktok" {...props} />;
const FacebookIcon = (props) => <PlatformIcon platform="facebook" {...props} />;

export default function StatsOverview({ stats }) {
  const jobCards = [
    { label: "Total jobs", value: stats.total_jobs, icon: Layers, tone: "brand" },
    { label: "Today", value: stats.today_jobs, icon: CalendarDays, tone: "info" },
    { label: "Processing", value: stats.processing, icon: Loader2, tone: "accent" },
    { label: "Ready for review", value: stats.ready_for_review, icon: Clapperboard, tone: "success" },
    { label: "Published", value: stats.published, icon: CheckCircle2, tone: "brand" },
    { label: "Partially published", value: stats.partially_published, icon: SplitSquareHorizontal, tone: "warning" },
    { label: "Failed", value: stats.failed, icon: AlertTriangle, tone: "danger" },
  ];
  const platformCards = [
    { label: "TikTok posts", value: stats.tiktok_published, icon: TikTokIcon, tone: "tiktok", hint: "Published or sent to inbox" },
    { label: "Facebook posts", value: stats.facebook_published, icon: FacebookIcon, tone: "facebook", hint: "Published Reels / videos" },
    { label: "Telegram messages", value: stats.telegram_received, icon: MessageCircle, tone: "telegram", hint: "Incoming photos & commands" },
  ];

  return (
    <section className="stats-overview" aria-label="Statistics">
      <div className="stats-grid stats-grid-jobs">
        {jobCards.map((card) => (
          <StatCard key={card.label} {...card} value={formatNumber(card.value)} />
        ))}
      </div>
      <div className="stats-grid stats-grid-platforms">
        {platformCards.map((card) => (
          <StatCard key={card.label} {...card} value={formatNumber(card.value)} />
        ))}
      </div>
    </section>
  );
}
